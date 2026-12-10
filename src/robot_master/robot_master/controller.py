"""Coordinate the tour with injected navigation, speech and time."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from enum import auto, Enum
import logging
from math import isfinite
from typing import Protocol

from .fsm import Event, next_state, State
from .plants_db import normalize_key, PlantsDb, Pose2D


class NavigationPort(Protocol):
    """Define the nonblocking navigation interface."""

    def send_goal(self, pose: Pose2D, frame_id: str) -> int:
        """Submit a destination and return a unique token."""
        ...

    def cancel_goal(self, token: int) -> None:
        """Request cancellation."""
        ...


class LogPort(Protocol):
    """Accept preformatted controller messages."""

    def debug(self, msg: str) -> None:
        """Record a repeated attempt."""
        ...

    def info(self, msg: str) -> None:
        """Record normal operation."""
        ...

    def warning(self, msg: str) -> None:
        """Report an interruption."""
        ...


class SpeechPort(Protocol):
    """Define the speech output interface."""

    def say(self, text: str) -> None:
        """Queue text for the visitor."""
        ...


class NavResult(Enum):
    """Represent a terminal navigation outcome."""

    SUCCEEDED = auto()
    ABORTED = auto()
    CANCELED = auto()
    REJECTED = auto()


@dataclass(frozen=True)
class MasterConfig:
    """Configure timings, speech and tour repetition."""

    stop_keywords: tuple[str, ...] = ('berhenti', 'stop')
    nav_timeout_s: float = 120.0
    fallback_reset_s: float = 3.0
    stop_hold_s: float = 10.0
    post_narration_wait_s: float = 5.0
    tts_words_per_second: float = 2.5
    tour_loop: bool = True
    tour_retry_s: float = 5.0
    confirm_template: str = 'Baik, mari ikuti saya menuju tanaman {display_name}.'
    unknown_text: str = 'Maaf, saya belum mengerti. Silakan ulangi pertanyaannya.'
    stop_text: str = 'Baik, saya berhenti.'
    nav_failed_text: str = 'Maaf, saya belum bisa menuju tanaman tersebut.'
    narration_template: str = (
        '{display_name}. Nama ilmiah: {scientific_name}. Syarat tumbuh: {growing_requirements}. '
        'Masa panen: {harvest_period}. Manfaat: {benefits}.'
    )

    def __post_init__(self) -> None:
        """Reject invalid timings and speech templates before starting the tour."""
        for name in ('nav_timeout_s', 'tts_words_per_second', 'tour_retry_s'):
            value = getattr(self, name)
            if not isfinite(value) or value <= 0:
                raise ValueError(f'{name} must be finite and positive')
        for name in ('fallback_reset_s', 'stop_hold_s', 'post_narration_wait_s'):
            value = getattr(self, name)
            if not isfinite(value) or value < 0:
                raise ValueError(f'{name} must be finite and nonnegative')
        narration_fields = (
            'scientific_name', 'growing_requirements', 'harvest_period', 'benefits',
        )
        for name, keys in (
            ('confirm_template', ('display_name',)),
            ('narration_template', ('display_name', *narration_fields)),
        ):
            try:
                getattr(self, name).format(**dict.fromkeys(keys, 'example'))
            except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
                raise ValueError(f'{name}: {exc}') from exc


class MasterController:
    """Advance the FSM on visitor input, action results and timer ticks."""

    def __init__(
        self, db: PlantsDb, config: MasterConfig, nav: NavigationPort, speech: SpeechPort,
        on_transition: Callable[[State, Event, State], None] | None = None,
        *, logger: LogPort | None = None,
    ) -> None:
        """Bind ports and initialize a stationary tour."""
        self._db = db
        self._cfg = config
        self._nav = nav
        self._speech = speech
        self._log = logging.getLogger(__name__) if logger is None else logger
        self._tour_failures = 0
        self._notify = on_transition
        self._state = State.GUIDED_TOUR
        self._token: int | None = None
        self._target: str | None = None
        self._index = 0
        self._sent = 0.0
        self._deadline = 0.0
        self._paused = False
        self._retry_at = 0.0
        self._started = False
        self._stops = {normalize_key(word) for word in config.stop_keywords}

    @property
    def state(self) -> State:
        """Return the current state."""
        return self._state

    @property
    def active_goal_token(self) -> int | None:
        """Return the token awaiting a result."""
        return self._token

    @property
    def tour_index(self) -> int:
        """Return the next guided stop index."""
        return self._index

    @property
    def target_key(self) -> str | None:
        """Return the plant currently requested."""
        return self._target

    @property
    def started(self) -> bool:
        """Return whether tour startup has been requested."""
        return self._started

    def start(self, now: float) -> None:
        """Begin the route once."""
        if self._started:
            return
        self._started = True
        if not self._db.tour_route:
            self._log.info('Tour route is empty; waiting for visitor requests')
        elif self._state != State.GUIDED_TOUR:
            self._log.info(
                f'Tour will start when the FSM returns to GUIDED_TOUR (now {self._state.name})'
            )
        elif self._token is None:
            self._log.info(f'Starting tour at stop {self._index}')
            self._tour_goal(now)

    def _send(self, pose: Pose2D, now: float) -> None:
        self._token = self._nav.send_goal(pose, self._db.frame_id)
        self._sent = now

    def _tour_goal(self, now: float) -> None:
        if self._started and not self._paused and self._index < len(self._db.tour_route):
            self._send(self._db.tour_route[self._index].pose, now)

    def _cancel(self) -> None:
        if self._token is not None:
            token, self._token = self._token, None
            self._nav.cancel_goal(token)

    def _event(self, event: Event, now: float) -> None:
        old = self._state
        self._state = next_state(old, event)
        if old == self._state:
            return
        if self._notify:
            self._notify(old, event, self._state)
        if self._state == State.VOICE_INTERRUPT:
            if old == State.GUIDED_TOUR:
                self._tour_failures = 0
            self._cancel()
        elif self._state == State.GUIDED_TOUR:
            self._target = None
            self._paused = False
            self._tour_goal(now)
        elif self._state == State.FALLBACK:
            self._target = None
            self._cancel()
            text = {
                Event.STOP: self._cfg.stop_text,
                Event.NAV_FAILED: self._cfg.nav_failed_text,
                Event.TARGET_UNKNOWN: self._cfg.unknown_text,
            }[event]
            self._speech.say(text)
            delay = self._cfg.stop_hold_s if event == Event.STOP else self._cfg.fallback_reset_s
            self._deadline = now + delay
        else:
            plant = self._db.plants[self._target]
            if self._state == State.NAVIGATE_TO_TARGET:
                confirmation = self._cfg.confirm_template.format(display_name=plant.display_name)
                self._speech.say(confirmation)
                self._send(plant.pose, now)
            else:
                text = self._cfg.narration_template.format(
                    display_name=plant.display_name, **asdict(plant.narration),
                )
                self._speech.say(text)
                self._deadline = (
                    now + len(text.split()) / self._cfg.tts_words_per_second
                    + self._cfg.post_narration_wait_s
                )

    def on_target_text(self, text: str, now: float) -> None:
        """Classify a visitor request or stop an active trip."""
        key = normalize_key(text)
        if not key:
            return
        if self._state == State.NAVIGATE_TO_TARGET:
            if key in self._stops:
                self._event(Event.STOP, now)
            else:
                self._log.info(f'Ignored request during navigation: {key}')
            return
        self._event(Event.SPEECH_DETECTED, now)
        if key in self._stops:
            self._event(Event.STOP, now)
        elif key in self._db.plants:
            self._target = key
            self._event(Event.TARGET_FOUND, now)
        else:
            self._event(Event.TARGET_UNKNOWN, now)

    def on_nav_result(self, token: int, result: NavResult, now: float) -> None:
        """Apply a result only to its owning goal."""
        if token != self._token:
            return
        self._token = None
        if self._state == State.NAVIGATE_TO_TARGET:
            event = Event.NAV_SUCCEEDED if result == NavResult.SUCCEEDED else Event.NAV_FAILED
            self._event(event, now)
        elif self._state == State.GUIDED_TOUR:
            if result != NavResult.SUCCEEDED:
                self._tour_failures += 1
                message = (
                    f'Tour paused at stop {self._index}: {result.name}; '
                    f'retrying every {self._cfg.tour_retry_s} s'
                )
                if self._tour_failures == 1:
                    self._log.warning(message)
                else:
                    self._log.debug(message)
                self._paused = True
                self._retry_at = now + self._cfg.tour_retry_s
                return
            if self._tour_failures:
                self._log.info(
                    f'Tour stop {self._index} reached after {self._tour_failures} failed attempts'
                )
                self._tour_failures = 0
            route = self._db.tour_route
            if route[self._index].narration:
                self._speech.say(route[self._index].narration)
            self._index += 1
            if self._index == len(route) and self._cfg.tour_loop:
                self._index = 0
            self._tour_goal(now)

    def tick(self, now: float) -> None:
        """Expire navigation, fallback and explanation deadlines."""
        if self._token is not None and now - self._sent > self._cfg.nav_timeout_s:
            token = self._token
            self._nav.cancel_goal(token)
            self.on_nav_result(token, NavResult.ABORTED, now)
        elif self._state == State.FALLBACK and now >= self._deadline:
            self._event(Event.RESET, now)
        elif self._state == State.EXPLAIN_TARGET and now >= self._deadline:
            self._event(Event.NARRATION_DONE, now)
        elif (
            self._state == State.GUIDED_TOUR and self._paused
            and self._token is None and now >= self._retry_at
        ):
            self._paused = False
            self._log.debug(f'Retrying tour stop {self._index}')
            self._tour_goal(now)

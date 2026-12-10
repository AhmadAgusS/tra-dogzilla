"""Exercise the master through ports with a manually advanced clock."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from robot_master import controller as controller_module
from robot_master.controller import MasterConfig, MasterController, NavResult
from robot_master.fsm import Event, State
from robot_master.plants_db import load_plants_db, Pose2D

EXAMPLE = Path(__file__).resolve().parents[2] / 'robot_bringup/config/plants_db.example.json'


class FakeNavigation:
    """Record each destination and cancellation."""

    def __init__(self) -> None:
        """Start with no requests."""
        self.goals: list[tuple[Pose2D, str]] = []
        self.canceled: list[int] = []

    def send_goal(self, pose: Pose2D, frame_id: str) -> int:
        """Issue a new token."""
        self.goals.append((pose, frame_id))
        return len(self.goals)

    def cancel_goal(self, token: int) -> None:
        """Record the canceled token."""
        self.canceled.append(token)


class FakeSpeech:
    """Capture visitor-facing speech."""

    def __init__(self) -> None:
        """Create an empty transcript."""
        self.texts: list[str] = []

    def say(self, text: str) -> None:
        """Append an utterance."""
        self.texts.append(text)


@pytest.fixture
def rig() -> tuple:
    """Start the example tour with recording ports."""
    db = load_plants_db(EXAMPLE)
    nav, speech = FakeNavigation(), FakeSpeech()
    events = []
    cfg = MasterConfig()
    controller = MasterController(db, cfg, nav, speech, lambda *args: events.append(args))
    controller.start(0)
    return controller, nav, speech, cfg, db, events


def test_visit_then_resume(rig: tuple) -> None:
    """Resume the interrupted stop only after narration and wait time."""
    c, nav, speech, cfg, db, events = rig
    c.on_target_text('cabai_rawit', 1)
    assert nav.canceled == [1]
    assert nav.goals == [(db.tour_route[0].pose, db.frame_id),
                         (db.plants['cabai_rawit'].pose, db.frame_id)]
    assert speech.texts == [cfg.confirm_template.format(display_name='cabai rawit')]
    c.on_nav_result(2, NavResult.SUCCEEDED, 2)
    assert c.state == State.EXPLAIN_TARGET
    assert speech.texts[-1].startswith('cabai rawit. Nama ilmiah: BELUM DIISI')
    end = 2 + len(speech.texts[-1].split()) / cfg.tts_words_per_second + cfg.post_narration_wait_s
    c.tick(end - 0.01)
    assert c.state == State.EXPLAIN_TARGET
    c.tick(end)
    assert c.state == State.GUIDED_TOUR and c.tour_index == 0
    assert nav.goals[-1] == nav.goals[0] and c.active_goal_token == 3
    assert [row[1] for row in events] == [
        Event.SPEECH_DETECTED, Event.TARGET_FOUND, Event.NAV_SUCCEEDED, Event.NARRATION_DONE,
    ]


def test_unknown(rig: tuple) -> None:
    """Recover after the fallback delay."""
    c, _, speech, cfg, _, _ = rig
    c.on_target_text('cabe', 1)
    assert c.state == State.FALLBACK and speech.texts[-1] == cfg.unknown_text
    c.tick(1 + cfg.fallback_reset_s)
    assert c.state == State.GUIDED_TOUR


def test_stop_and_stale_result(rig: tuple) -> None:
    """Cancel a target and retain the stop hold despite stale results."""
    c, nav, speech, cfg, _, _ = rig
    c.on_target_text('tomat', 1)
    c.on_nav_result(1, NavResult.CANCELED, 1.1)
    assert c.active_goal_token == 2
    c.on_target_text('berhenti', 2)
    assert nav.canceled == [1, 2] and c.active_goal_token is None
    assert speech.texts[-1] == cfg.stop_text
    c.on_nav_result(2, NavResult.SUCCEEDED, 3)
    c.tick(2 + cfg.stop_hold_s - 0.01)
    assert c.state == State.FALLBACK
    c.tick(2 + cfg.stop_hold_s)
    assert c.state == State.GUIDED_TOUR


@pytest.mark.parametrize('timeout', [False, True])
def test_target_failure(rig: tuple, timeout: bool) -> None:
    """Fall back on rejection of progress or expiry."""
    c, nav, speech, cfg, _, _ = rig
    c.on_target_text('tomat', 1)
    if timeout:
        c.tick(2 + cfg.nav_timeout_s)
        assert nav.canceled == [1, 2]
    else:
        c.on_nav_result(2, NavResult.ABORTED, 2)
    assert c.state == State.FALLBACK and speech.texts[-1] == cfg.nav_failed_text


@pytest.mark.parametrize('explaining', [False, True])
def test_new_request(rig: tuple, explaining: bool) -> None:
    """Accept a request during fallback or explanation."""
    c, _, _, _, _, _ = rig
    c.on_target_text('tomat' if explaining else 'unknown', 1)
    if explaining:
        c.on_nav_result(2, NavResult.SUCCEEDED, 2)
    c.on_target_text('cabai_rawit', 3)
    assert c.state == State.NAVIGATE_TO_TARGET and c.target_key == 'cabai_rawit'


def test_ignore_during_navigation(rig: tuple) -> None:
    """Keep the active plant when a second plant is requested en route."""
    c, nav, _, _, _, _ = rig
    c.on_target_text('tomat', 1)
    c.on_target_text('cabai_rawit', 2)
    assert c.target_key == 'tomat' and c.active_goal_token == 2 and len(nav.goals) == 2


@pytest.mark.parametrize('text', ['', 'stop', 'tomat', 'unknown'])
def test_interrupt_is_transient(rig: tuple, text: str) -> None:
    """Finish classifying within the input callback."""
    c = rig[0]
    c.on_target_text(text, 1)
    assert c.state != State.VOICE_INTERRUPT


def test_empty_route(rig: tuple) -> None:
    """Stay idle with no guided stops."""
    _, nav, speech, cfg, db, _ = rig
    c = MasterController(replace(db, tour_route=()), cfg, nav, speech)
    c.start(0)
    assert c.state == State.GUIDED_TOUR and c.active_goal_token is None
    assert len(nav.goals) == 1


def test_tour_failure(rig: tuple) -> None:
    """Retry the same destination after each failed attempt."""
    c, nav, _, cfg, _, _ = rig
    now = 1.0
    for token, result in enumerate((NavResult.REJECTED, NavResult.ABORTED), start=1):
        c.on_nav_result(token, result, now)
        now += cfg.tour_retry_s
        c.tick(now - 0.01)
        assert c.active_goal_token is None and len(nav.goals) == token
        c.tick(now)
        assert c.active_goal_token == token + 1 and c.tour_index == 0
        assert nav.goals == [nav.goals[0]] * (token + 1)


def test_tour_timeout(rig: tuple) -> None:
    """Cancel an overdue stop before scheduling the next attempt."""
    c, nav, _, cfg, _, _ = rig
    now = cfg.nav_timeout_s + 0.01
    c.tick(now)
    assert nav.canceled == [1] and c.active_goal_token is None
    c.tick(now + cfg.tour_retry_s - 0.01)
    assert len(nav.goals) == 1
    c.tick(now + cfg.tour_retry_s)
    assert c.active_goal_token == 2 and c.tour_index == 0
    assert nav.goals == [nav.goals[0]] * 2


@pytest.mark.parametrize('start_in_fallback', [False, True])
def test_delayed_start(rig: tuple, start_in_fallback: bool) -> None:
    """Send exactly one tour goal once both startup conditions hold."""
    _, _, speech, cfg, db, _ = rig
    nav = FakeNavigation()
    c = MasterController(db, cfg, nav, speech)
    c.on_target_text('unknown', 0)
    assert c.state == State.FALLBACK
    if start_in_fallback:
        c.start(0)
    assert not nav.goals
    c.tick(cfg.fallback_reset_s)
    assert c.state == State.GUIDED_TOUR
    if not start_in_fallback:
        assert not nav.goals
        c.start(cfg.fallback_reset_s)
    c.start(cfg.fallback_reset_s)
    assert nav.goals == [(db.tour_route[0].pose, db.frame_id)]


@pytest.mark.parametrize('name,value', [
    ('nav_timeout_s', 0.0), ('tts_words_per_second', -1.0), ('tour_retry_s', float('nan')),
    ('fallback_reset_s', -1.0), ('stop_hold_s', float('inf')),
    ('post_narration_wait_s', float('nan')), ('confirm_template', '{nama}'),
    ('narration_template', '{nama}'), ('confirm_template', '{}'), ('narration_template', '{'),
])
def test_invalid_config(name: str, value: object) -> None:
    """Identify the invalid parameter at startup."""
    with pytest.raises(ValueError, match=name):
        MasterConfig(**{name: value})


def test_default_config() -> None:
    """Accept the default settings and a five-second retry interval."""
    assert MasterConfig().tour_retry_s == 5.0


@pytest.mark.parametrize('loop', [True, False])
def test_end_of_route(rig: tuple, loop: bool) -> None:
    """Advance both stops and honor the repetition setting."""
    _, _, speech, cfg, db, _ = rig
    nav = FakeNavigation()
    c = MasterController(db, replace(cfg, tour_loop=loop), nav, speech)
    c.start(0)
    c.on_nav_result(1, NavResult.SUCCEEDED, 1)
    c.on_nav_result(2, NavResult.SUCCEEDED, 2)
    assert speech.texts == [stop.narration for stop in db.tour_route]
    assert c.active_goal_token == (3 if loop else None)


class FakeLogger:
    """Record levels and messages from the controller."""

    def __init__(self):
        """Start an empty log."""
        self.entries = []

    def debug(self, msg):
        """Record diagnostic messages."""
        self.entries.append(('debug', msg))

    def info(self, msg):
        """Record progress."""
        self.entries.append(('info', msg))

    def warning(self, msg):
        """Record interruptions."""
        self.entries.append(('warning', msg))


@pytest.mark.parametrize('scenario,expected', [
    ('normal', 'Starting tour at stop 0'),
    ('empty', 'Tour route is empty; waiting for visitor requests'),
    ('fallback', 'Tour will start when the FSM returns to GUIDED_TOUR (now FALLBACK)'),
])
def test_start_logs_once(rig, scenario, expected):
    """Describe the route or the reason for waiting exactly once."""
    _, _, speech, cfg, db, _ = rig
    logger = FakeLogger()
    if scenario == 'empty':
        db = replace(db, tour_route=())
    controller = MasterController(db, cfg, FakeNavigation(), speech, logger=logger)
    if scenario == 'fallback':
        controller.on_target_text('unknown', 0)
    controller.start(0)
    controller.start(0)
    assert logger.entries == [('info', expected)]


def test_repeated_failure_log(rig):
    """Warn once per interrupted stop and report recovery."""
    _, _, speech, cfg, db, _ = rig
    logger = FakeLogger()
    controller = MasterController(db, cfg, FakeNavigation(), speech, logger=logger)
    controller.start(0)
    controller.on_nav_result(1, NavResult.REJECTED, 1)
    controller.tick(6)
    controller.on_nav_result(2, NavResult.ABORTED, 7)
    controller.tick(12)
    controller.on_nav_result(3, NavResult.SUCCEEDED, 13)
    controller.on_nav_result(4, NavResult.REJECTED, 14)
    assert logger.entries[1:] == [
        ('warning', 'Tour paused at stop 0: REJECTED; retrying every 5.0 s'),
        ('debug', 'Retrying tour stop 0'),
        ('debug', 'Tour paused at stop 0: ABORTED; retrying every 5.0 s'),
        ('debug', 'Retrying tour stop 0'),
        ('info', 'Tour stop 0 reached after 2 failed attempts'),
        ('warning', 'Tour paused at stop 1: REJECTED; retrying every 5.0 s'),
    ]


def test_default_logger(monkeypatch):
    """Request the module logger and use it to report ignored requests."""
    logger = FakeLogger()
    get_logger = Mock(return_value=logger)
    monkeypatch.setattr(controller_module, 'logging', SimpleNamespace(getLogger=get_logger))
    controller = MasterController(
        load_plants_db(EXAMPLE), MasterConfig(), FakeNavigation(), FakeSpeech(),
    )
    controller.start(0)
    controller.on_target_text('tomat', 1)
    controller.on_target_text('cabai_rawit', 2)
    get_logger.assert_called_once_with('robot_master.controller')
    assert ('info', 'Ignored request during navigation: cabai_rawit') in logger.entries


@pytest.mark.parametrize('request_text', ['tomat', 'stop'])
def test_interruption_restarts_failure_count(rig, request_text):
    """Warn again on the first failure after the visitor interrupts a paused tour."""
    _, _, speech, cfg, db, _ = rig
    logger = FakeLogger()
    controller = MasterController(db, cfg, FakeNavigation(), speech, logger=logger)
    controller.start(0)
    controller.on_nav_result(1, NavResult.REJECTED, 1)
    controller.on_target_text(request_text, 2)
    if request_text == 'tomat':
        controller.on_nav_result(2, NavResult.ABORTED, 3)
    controller.tick(20)
    controller.on_nav_result(controller.active_goal_token, NavResult.REJECTED, 21)
    assert [level for level, _ in logger.entries].count('warning') == 2

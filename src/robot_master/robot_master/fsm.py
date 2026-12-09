"""State transitions for the guided tour."""

from enum import auto, Enum
from types import MappingProxyType


class State(Enum):
    """Operating states."""

    GUIDED_TOUR = auto()
    VOICE_INTERRUPT = auto()
    NAVIGATE_TO_TARGET = auto()
    EXPLAIN_TARGET = auto()
    FALLBACK = auto()


class Event(Enum):
    """Inputs accepted by the state machine."""

    SPEECH_DETECTED = auto()
    TARGET_FOUND = auto()
    TARGET_UNKNOWN = auto()
    STOP = auto()
    NAV_SUCCEEDED = auto()
    NAV_FAILED = auto()
    NARRATION_DONE = auto()
    RESET = auto()


TRANSITIONS = MappingProxyType({
    (State.GUIDED_TOUR, Event.SPEECH_DETECTED): State.VOICE_INTERRUPT,
    (State.VOICE_INTERRUPT, Event.TARGET_FOUND): State.NAVIGATE_TO_TARGET,
    (State.VOICE_INTERRUPT, Event.TARGET_UNKNOWN): State.FALLBACK,
    (State.VOICE_INTERRUPT, Event.STOP): State.FALLBACK,
    (State.NAVIGATE_TO_TARGET, Event.NAV_SUCCEEDED): State.EXPLAIN_TARGET,
    (State.NAVIGATE_TO_TARGET, Event.NAV_FAILED): State.FALLBACK,
    (State.NAVIGATE_TO_TARGET, Event.STOP): State.FALLBACK,
    (State.EXPLAIN_TARGET, Event.NARRATION_DONE): State.GUIDED_TOUR,
    (State.EXPLAIN_TARGET, Event.SPEECH_DETECTED): State.VOICE_INTERRUPT,
    (State.FALLBACK, Event.RESET): State.GUIDED_TOUR,
    (State.FALLBACK, Event.SPEECH_DETECTED): State.VOICE_INTERRUPT,
})


def next_state(state: State, event: Event) -> State:
    """Return the destination, retaining the state for unhandled events."""
    return TRANSITIONS.get((state, event), state)


def is_handled(state: State, event: Event) -> bool:
    """Check whether an explicit transition exists."""
    return (state, event) in TRANSITIONS

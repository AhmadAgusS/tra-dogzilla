"""Check the full transition contract."""

import pytest
from robot_master.fsm import Event, is_handled, next_state, State


@pytest.mark.parametrize('source,event,destination', [
    (State.GUIDED_TOUR, Event.SPEECH_DETECTED, State.VOICE_INTERRUPT),
    (State.VOICE_INTERRUPT, Event.TARGET_FOUND, State.NAVIGATE_TO_TARGET),
    (State.VOICE_INTERRUPT, Event.TARGET_UNKNOWN, State.FALLBACK),
    (State.VOICE_INTERRUPT, Event.STOP, State.FALLBACK),
    (State.NAVIGATE_TO_TARGET, Event.NAV_SUCCEEDED, State.EXPLAIN_TARGET),
    (State.NAVIGATE_TO_TARGET, Event.NAV_FAILED, State.FALLBACK),
    (State.NAVIGATE_TO_TARGET, Event.STOP, State.FALLBACK),
    (State.EXPLAIN_TARGET, Event.NARRATION_DONE, State.GUIDED_TOUR),
    (State.EXPLAIN_TARGET, Event.SPEECH_DETECTED, State.VOICE_INTERRUPT),
    (State.FALLBACK, Event.RESET, State.GUIDED_TOUR),
    (State.FALLBACK, Event.SPEECH_DETECTED, State.VOICE_INTERRUPT),
])
def test_transition(source: State, event: Event, destination: State) -> None:
    """Match the proposal transition table."""
    assert is_handled(source, event)
    assert next_state(source, event) == destination


@pytest.mark.parametrize('source,event', [
    (State.GUIDED_TOUR, Event.RESET),
    (State.EXPLAIN_TARGET, Event.NAV_FAILED),
    (State.NAVIGATE_TO_TARGET, Event.SPEECH_DETECTED),
])
def test_unhandled(source: State, event: Event) -> None:
    """Keep the state stable for an irrelevant event."""
    assert not is_handled(source, event)
    assert next_state(source, event) == source

"""Check the local policy with synthetic scans and an explicit monotonic clock."""

from math import inf, nan, radians
from struct import pack, unpack
from types import SimpleNamespace

import pytest
from robot_bridge.checkpoint_policy import Checkpoint, Config, front_distance, State


def clear_and_resume(policy):
    """Deliver three clear scans before the first resume."""
    for now in (0.0, 0.1, 0.2):
        policy.observe(0.6, now, now)
    assert policy.resume(0.2)


@pytest.mark.parametrize('distance,state,command', [
    (0.199, State.LOCKED, (0, 0, 0)),
    (0.200, State.LOCKED, (0, 0, 0)),
    (unpack('!f', pack('!f', 0.2))[0], State.LOCKED, (0, 0, 0)),
    (0.201, State.TURN_RIGHT, (0, 0, -0.10)),
    (0.349, State.TURN_RIGHT, (0, 0, -0.10)),
    (0.350, State.TURN_RIGHT, (0, 0, -0.10)),
    (0.351, State.FORWARD, (0.10, 0, 0)),
])
def test_zones(distance, state, command):
    """Apply inclusive stop and turn boundaries immediately."""
    policy = Checkpoint(Config())
    assert policy.state == State.LOCKED and policy.command == (0, 0, 0)
    assert not policy.resume(0)
    clear_and_resume(policy)
    policy.observe(distance, 0.3, 0.3)
    assert (policy.state, policy.command) == (state, command)


def test_turn_hysteresis():
    """Require separate consecutive scans and restart the count on noise."""
    policy = Checkpoint(Config())
    clear_and_resume(policy)
    for index, distance in enumerate((0.3, 0.4, 0.4, 0.34, 0.4, 0.4), start=3):
        policy.observe(distance, index / 10, index / 10)
        policy.tick(index / 10)
        assert policy.state == State.TURN_RIGHT
    policy.observe(0.4, 0.9, 0.9)
    assert policy.state == State.FORWARD


@pytest.mark.parametrize('turn_first', [False, True])
def test_stop_latch(turn_first):
    """Moving the obstacle away cannot restart a stopped robot."""
    policy = Checkpoint(Config())
    clear_and_resume(policy)
    if turn_first:
        policy.observe(0.3, 0.25, 0.25)
    policy.observe(0.2, 0.3, 0.3)
    assert not policy.resume(0.3)
    for now in (0.4, 0.5):
        policy.observe(0.6, now, now)
        assert not policy.resume(now)
    policy.observe(0.6, 0.6, 0.6)
    assert policy.command == (0, 0, 0)
    assert policy.resume(0.6)


@pytest.mark.parametrize('failure', ['silence', 'invalid', 'old', 'duplicate'])
def test_scan_failure(failure):
    """Latch on silence or invalid acquisition and discard the clear history."""
    policy = Checkpoint(Config())
    clear_and_resume(policy)
    if failure == 'silence':
        policy.tick(0.71)
    elif failure == 'invalid':
        policy.observe(None, 0.3, 0.3)
    elif failure == 'old':
        policy.observe(0.6, 0.21, 0.72)
    else:
        policy.observe(0.6, 0.2, 0.25)
    assert policy.command == (0, 0, 0) and policy.distance is None
    assert not policy.resume(0.8)
    policy.observe(0.6, 0.9, 0.9)
    assert not policy.resume(0.9)


def test_turn_timeout_with_fresh_scans():
    """Repeated turn requests cannot extend the turn deadline."""
    policy = Checkpoint(Config(max_turn_s=0.4))
    clear_and_resume(policy)
    policy.observe(0.3, 0.3, 0.3)
    policy.observe(0.3, 0.6, 0.6)
    policy.tick(0.71)
    assert policy.state == State.LOCKED and not policy.resume(0.71)


def scan():
    """Provide five beams with a ten-degree step across zero."""
    return SimpleNamespace(angle_min=radians(-20), angle_max=radians(20),
                           angle_increment=radians(10), range_min=0.1, range_max=3.0,
                           scan_time=0.1, time_increment=0.02, ranges=[0.11, 0.4, inf, 0.2, 0.15])


def test_sector_geometry():
    """Choose the nearest usable beam on either side of a circular seam."""
    raw = scan()
    cfg = Config(front_center_deg=0, front_width_deg=25)
    assert front_distance(raw, cfg) == 0.2
    raw.angle_min += radians(360)
    raw.angle_max += radians(360)
    assert front_distance(raw, cfg) == 0.2
    assert front_distance(raw, Config(front_center_deg=-20, front_width_deg=5)) == 0.11
    assert front_distance(raw, Config()) is None
    raw.ranges.reverse()
    raw.angle_min, raw.angle_max = raw.angle_max, raw.angle_min
    raw.angle_increment *= -1
    assert front_distance(raw, cfg) == 0.2


def test_sector_outside_declared_sweep():
    """Extra entries past the declared endpoint cannot prove a clear sector."""
    raw = scan()
    raw.angle_max = radians(-10)
    assert front_distance(raw, Config(front_center_deg=10, front_width_deg=5)) is None


@pytest.mark.parametrize('field,value', [
    ('ranges', []), ('ranges', [nan, inf, 0.01, 4.0, -inf]), ('angle_min', nan),
    ('angle_max', inf), ('angle_increment', 0), ('angle_increment', -1),
    ('range_min', -1), ('range_max', 0.05), ('scan_time', -1), ('time_increment', nan),
])
def test_bad_scan(field, value):
    """A missing or malformed sector supplies no clearance evidence."""
    raw = scan()
    setattr(raw, field, value)
    assert front_distance(raw, Config(front_width_deg=360)) is None


@pytest.mark.parametrize('field,value', [
    ('stop_distance_m', 0), ('stop_distance_m', 0.35), ('turn_distance_m', -1),
    ('turn_distance_m', 1e100),
    ('forward_speed_mps', 0), ('forward_speed_mps', 0.16), ('turn_speed_radps', 0),
    ('turn_speed_radps', 0.1), ('turn_speed_radps', -0.51), ('front_center_deg', 181),
    ('front_width_deg', 0), ('front_width_deg', 361), ('scan_timeout_s', 0),
    ('max_turn_s', -1), ('publish_rate_hz', 2), ('clear_confirm_scans', 0),
    ('clear_confirm_scans', True), ('clear_confirm_scans', 1.5),
])
def test_invalid_config(field, value):
    """Reject out-of-envelope settings before creating any motion publisher."""
    with pytest.raises(ValueError):
        Config(**{field: value})


@pytest.mark.parametrize('field', list(vars(Config())))
@pytest.mark.parametrize('value', [nan, inf, -inf])
def test_nonfinite_config(field, value):
    """Reject nonfinite values in every field."""
    with pytest.raises(ValueError):
        Config(**{field: value})

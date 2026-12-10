"""Check robot motion policies with explicit times and no ROS graph."""

from math import inf, nan, pi

import pytest
from robot_bridge.motion import CommandGuard, CommandOdometry, ZERO


def test_guard_expiry_and_recovery():
    """Clamp before expiry and signal each timeout once."""
    guard = CommandGuard()
    assert guard.sample(1) == (ZERO, False)
    guard.receive(1, 2, -3, -2)
    assert guard.sample(1.499) == ((0.15, 0.0, -0.5), False)
    assert guard.sample(1.5) == (ZERO, True)
    assert guard.sample(2) == (ZERO, False)
    guard.receive(2, -1, 1, 1)
    assert guard.sample(2) == ((-0.15, 0.0, 0.5), False)
    assert guard.sample(3) == (ZERO, True)


@pytest.mark.parametrize('invalid', [nan, inf, -inf])
def test_guard_invalid(invalid):
    """An invalid twist, including a nonplanar axis, clears a previous command."""
    guard = CommandGuard()
    for values in [(invalid, 0, 0), (0.1, 0, 0, invalid)]:
        guard.receive(1, 0.1, 0, 0)
        guard.receive(1.1, *values)
        assert guard.sample(1.1)[0] == ZERO


@pytest.mark.parametrize('sign', [-1, 1])
@pytest.mark.parametrize('yaw,expected', [(0.049999, 0.0), (0.05, 0.05), (0.051, 0.051)])
def test_angular_deadband(sign, yaw, expected):
    """Suppress only small rotations while retaining forward velocity."""
    guard = CommandGuard()
    guard.receive(1, 0.10, 0, sign * yaw)
    assert guard.sample(1.1) == ((0.10, 0.0, sign * expected), False)


@pytest.mark.parametrize('deadband', [nan, inf, -inf, -0.01, 0.21])
def test_invalid_angular_deadband(deadband):
    """Reject invalid settings relative to the configured angular limit."""
    with pytest.raises(ValueError, match='angular_deadband'):
        CommandGuard(limits=(0.15, 0.0, 0.2), angular_deadband=deadband)


@pytest.mark.parametrize('deadband,yaw,expected', [(0.0, 0.01, 0.01), (0.2, 0.3, 0.2)])
def test_deadband_configuration_endpoints(deadband, yaw, expected):
    """Accept zero and the angular limit itself as configured thresholds."""
    guard = CommandGuard(limits=(0.15, 0.0, 0.2), angular_deadband=deadband)
    guard.receive(1, 0, 0, yaw)
    assert guard.sample(1)[0] == (0.0, 0.0, expected)


@pytest.mark.parametrize('command,expected', [
    ((1, 0, 0), (0.2, 0, 0)), ((0, 1, 0), (0, 0.3, 0)), ((0, 0, 1), (0, 0, 0.4)),
])
def test_odometry_axes(command, expected):
    """Integrate scaled longitudinal, lateral and angular commands."""
    model = CommandOdometry(scales=(2, 3, 4))
    model.receive(0, command)
    model.advance(0.1)
    assert (model.x, model.y, model.yaw) == pytest.approx(expected)


def test_turn_and_stop():
    """Wrap heading and integrate translation in the rotated body frame."""
    model = CommandOdometry()
    for step in range(20):
        model.receive(step / 10, (0, 0, pi))
    model.receive(2.0, (1, 0, 0))
    assert model.yaw == pytest.approx(0, abs=1e-9)
    model.receive(2.1, ZERO)
    model.advance(2.3)
    assert model.x == pytest.approx(0.1)
    assert model.velocity == ZERO


def test_odometry_freshness_and_gaps():
    """Expire input precisely and discard oversized or reversed time steps."""
    model = CommandOdometry(timeout_s=0.12)
    model.receive(0, (1, 0, 0))
    model.advance(0.2)
    model.advance(0.3)
    assert model.x == pytest.approx(0.12) and model.velocity == ZERO
    model.receive(0.3, (1, 0, 0))
    model.advance(1)
    model.receive(1, (1, 0, 0))
    model.advance(0.9)
    assert model.x == pytest.approx(0.12) and model.velocity == ZERO

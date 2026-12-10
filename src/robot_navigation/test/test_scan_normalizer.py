"""Exercise circular binning and metadata handling without ROS."""

from math import inf, nan, tau
from types import SimpleNamespace

import pytest
from robot_navigation.scan_normalizer import normalize_scan


def sample(count):
    """Make one complete revolution with a unique range per ray."""
    step = tau / count
    return SimpleNamespace(header=('laser_frame', 123), angle_min=0.0, angle_increment=step,
                           angle_max=tau - step, range_min=0.1, range_max=20.0,
                           scan_time=0.1, time_increment=0.1 / count, intensities=[25] * count,
                           ranges=[1 + i / count for i in range(count)])


@pytest.mark.parametrize('count', [448, 450, 456])
def test_full_turn(count):
    """Retain acquisition metadata and preserve holes on the fixed grid."""
    raw = sample(count)
    result = normalize_scan(raw)
    assert len(result.ranges) == 450 and result.header == raw.header
    assert result.angle_min == 0 and result.angle_max == pytest.approx(449 * tau / 450)
    assert result.angle_increment == pytest.approx(tau / 450)
    assert result.time_increment == pytest.approx(raw.scan_time / 450)
    assert (result.scan_time, result.range_min, result.range_max) == (0.1, 0.1, 20.0)
    assert result.intensities == [] and len(raw.intensities) == count
    assert result.ranges.count(inf) == max(0, 450 - count)


def test_seam_and_invalid_returns():
    """Select the nearest valid return across the seam and leave other bins empty."""
    scan = sample(5)
    scan.angle_min, scan.angle_increment = -0.02, 0.01
    scan.angle_max = 0.02
    scan.ranges = [nan, 1.0, 0.4, inf, 25.0]
    assert normalize_scan(scan, 4).ranges == [0.4, inf, inf, inf]


@pytest.mark.parametrize('field,value', [
    ('ranges', []), ('ranges', [nan, inf]), ('angle_increment', 0.0),
    ('angle_min', nan), ('angle_max', inf), ('range_max', inf), ('range_min', -1.0),
])
def test_reject_malformed(field, value):
    """Reject invalid geometry or a scan with no usable returns."""
    scan = sample(450)
    setattr(scan, field, value)
    with pytest.raises(ValueError):
        normalize_scan(scan)

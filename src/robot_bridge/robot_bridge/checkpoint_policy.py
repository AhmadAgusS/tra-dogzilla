"""Reactive obstacle policy for a single front sector, independent of ROS."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite, radians, remainder, tau
from struct import pack, unpack


class State(Enum):
    """Checkpoint states reported to the operator."""

    LOCKED = 'LOCKED'
    FORWARD = 'FORWARD'
    TURN_RIGHT = 'TURN_RIGHT'


@dataclass(frozen=True)
class Config:
    """Distances, motion limits, sensor geometry and timing."""

    stop_distance_m: float = 0.20
    turn_distance_m: float = 0.35
    forward_speed_mps: float = 0.10
    turn_speed_radps: float = -0.10
    front_center_deg: float = 45.0
    front_width_deg: float = 30.0
    scan_timeout_s: float = 0.5
    max_turn_s: float = 5.0
    clear_confirm_scans: int = 3
    publish_rate_hz: float = 20.0

    def __post_init__(self):
        """Reject unusable thresholds, timing and commands outside the guard envelope."""
        for key, value in vars(self).items():
            if not isfinite(value):
                raise ValueError(f'{key} must be finite')
        if not 0 < self.stop_distance_m < self.turn_distance_m <= 3.4028234663852886e38:
            raise ValueError('require ordered positive distances within LaserScan float32 range')
        if not 0 < self.forward_speed_mps <= 0.15 or not -0.5 <= self.turn_speed_radps < 0:
            raise ValueError('forward_speed_mps or turn_speed_radps outside guard limits')
        if not -180 <= self.front_center_deg <= 180 or not 0 < self.front_width_deg <= 360:
            raise ValueError('invalid front sector')
        if self.scan_timeout_s <= 0 or self.max_turn_s <= 0 or self.publish_rate_hz <= 2:
            raise ValueError('timeouts must be positive and publish_rate_hz must exceed 2 Hz')
        if type(self.clear_confirm_scans) is not int or self.clear_confirm_scans < 1:
            raise ValueError('clear_confirm_scans must be a positive integer')


def front_distance(scan, config):
    """Find the minimum usable return inside the circular sector, or None."""
    metadata = (scan.angle_min, scan.angle_max, scan.angle_increment, scan.range_min,
                scan.range_max, scan.scan_time, scan.time_increment)
    if not scan.ranges or not all(isfinite(value) for value in metadata):
        return None
    if (scan.angle_increment == 0
            or (scan.angle_max - scan.angle_min) * scan.angle_increment < 0
            or not 0 <= scan.range_min < scan.range_max
            or min(scan.scan_time, scan.time_increment) < 0):
        return None
    center = radians(config.front_center_deg)
    half_width = radians(config.front_width_deg) / 2
    nearest = None
    for index, distance in enumerate(scan.ranges):
        angle = scan.angle_min + index * scan.angle_increment
        if not isfinite(angle):
            return None
        if (angle - scan.angle_max) * scan.angle_increment > 0.5 * scan.angle_increment ** 2:
            break
        if not isfinite(distance) or not scan.range_min <= distance <= scan.range_max:
            continue
        if abs(remainder(angle - center, tau)) <= half_width:
            nearest = distance if nearest is None else min(nearest, distance)
    return nearest


class Checkpoint:
    """Latch stops until an explicit resume backed by fresh clear observations."""

    def __init__(self, config):
        """Start locked with no scan history."""
        self.config = config
        self.state = State.LOCKED
        self.distance = None
        self.scan_at = None
        self.turn_at = None
        self.clear_count = 0
        # LaserScan ranges are float32; include the wire representation of each boundary.
        self.stop_limit = self._inclusive_limit(config.stop_distance_m)
        self.turn_limit = self._inclusive_limit(config.turn_distance_m)

    @staticmethod
    def _inclusive_limit(value):
        return max(value, unpack('!f', pack('!f', value))[0])

    def _lock(self):
        self.state = State.LOCKED
        self.turn_at = None
        self.clear_count = 0

    def tick(self, now):
        """Apply deadlines independently of scan arrivals."""
        if self.scan_at is None or not 0 <= now - self.scan_at < self.config.scan_timeout_s:
            self.distance = None
            self._lock()
        elif self.turn_at is not None and now - self.turn_at > self.config.max_turn_s:
            self._lock()

    def observe(self, distance, captured, now):
        """Apply one new scan and count consecutive clear acquisitions."""
        self.tick(now)
        if (distance is None or not isfinite(distance) or distance < 0
                or not 0 <= now - captured < self.config.scan_timeout_s
                or (self.scan_at is not None and captured <= self.scan_at)):
            self.distance = None
            self._lock()
            return
        self.scan_at, self.distance = captured, distance
        if distance <= self.stop_limit:
            self._lock()
        elif distance <= self.turn_limit:
            self.clear_count = 0
            if self.state == State.FORWARD:
                self.state, self.turn_at = State.TURN_RIGHT, now
        else:
            self.clear_count = min(self.clear_count + 1, self.config.clear_confirm_scans)
            if (self.state == State.TURN_RIGHT
                    and self.clear_count == self.config.clear_confirm_scans):
                self.state, self.turn_at = State.FORWARD, None

    def resume(self, now):
        """Unlock only after the configured number of consecutive fresh clear scans."""
        self.tick(now)
        if self.state != State.LOCKED or self.clear_count < self.config.clear_confirm_scans:
            return False
        self.state = State.FORWARD
        return True

    @property
    def command(self):
        """Return linear x, linear y and angular z for the current state."""
        if self.state == State.FORWARD:
            return self.config.forward_speed_mps, 0.0, 0.0
        if self.state == State.TURN_RIGHT:
            return 0.0, 0.0, self.config.turn_speed_radps
        return 0.0, 0.0, 0.0

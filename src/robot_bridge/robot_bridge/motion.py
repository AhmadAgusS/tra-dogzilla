"""Time-based motion policies without ROS or hardware dependencies."""

from math import atan2, cos, isfinite, sin

ZERO = (0.0, 0.0, 0.0)


def positive(value, name):
    """Validate a positive, finite duration or rate."""
    if not isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be finite and positive')
    return value


class CommandGuard:
    """Hold only the most recent valid, bounded command until expiry."""

    def __init__(self, timeout_s=0.5, limits=(0.15, 0.0, 0.5), angular_deadband=0.05):
        """Set the maximum command age and planar velocity limits."""
        self.timeout = positive(timeout_s, 'timeout_s')
        for limit, maximum in zip(limits, (0.15, 0.0, 0.5)):
            if not isfinite(limit) or not 0 <= limit <= maximum:
                raise ValueError('velocity limits exceed the initial test envelope')
        if not isfinite(angular_deadband) or not 0 <= angular_deadband <= limits[2]:
            raise ValueError('angular_deadband must be finite and between zero and max_angular_z')
        self.angular_deadband = angular_deadband
        self.limits = limits
        self.received = None
        self.command = ZERO

    def receive(self, now, x, y, yaw, *unused_axes):
        """Reject the entire twist if any component is invalid."""
        if not all(isfinite(v) for v in (now, x, y, yaw, *unused_axes)):
            self.received = None
            self.command = ZERO
            return
        self.received = now
        x, y, yaw = (max(-cap, min(v, cap)) for v, cap in zip((x, y, yaw), self.limits))
        self.command = (x, y, 0.0 if abs(yaw) < self.angular_deadband else yaw)

    def sample(self, now):
        """Return the safe command and whether it just timed out."""
        if self.received is None:
            return ZERO, False
        if 0 <= now - self.received < self.timeout:
            return self.command, False
        self.received = None
        self.command = ZERO
        return ZERO, True


class CommandOdometry:
    """Integrate the previously held body velocity over its valid time interval."""

    def __init__(self, scales=(1.0, 1.0, 1.0), max_dt_s=0.25, timeout_s=0.5):
        """Initialize an origin and bound integration across scheduling gaps."""
        if not all(isfinite(v) for v in scales):
            raise ValueError('odometry scales must be finite')
        self.scales = scales
        self.max_dt = positive(max_dt_s, 'max_dt_s')
        self.timeout = positive(timeout_s, 'timeout_s')
        self.x = self.y = self.yaw = 0.0
        self.last = None
        self.expires = 0.0
        self.velocity = ZERO

    def advance(self, now):
        """Expire stale input and integrate valid constant-twist motion."""
        last, self.last = self.last, now
        if last is None or not 0 <= now - last <= self.max_dt:
            self.velocity = ZERO
            return
        dt = max(0.0, min(now, self.expires) - last)
        vx, vy, wz = self.velocity
        turn = wz * dt
        half = turn * 0.5
        distance_factor = dt * (sin(half) / half if half else 1.0)
        heading = self.yaw + half
        self.x += distance_factor * (vx * cos(heading) - vy * sin(heading))
        self.y += distance_factor * (vx * sin(heading) + vy * cos(heading))
        self.yaw = atan2(sin(self.yaw + turn), cos(self.yaw + turn))
        if now >= self.expires:
            self.velocity = ZERO

    def receive(self, now, command):
        """Apply a new body velocity only from its arrival time onward."""
        self.advance(now)
        scaled = tuple(v * scale for v, scale in zip(command, self.scales))
        self.velocity = scaled if all(isfinite(v) for v in scaled) else ZERO
        self.expires = now + self.timeout

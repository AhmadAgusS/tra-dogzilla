"""Resample full-turn scans into a fixed circular grid for mapping and navigation."""

from copy import copy
from math import floor, inf, isfinite, tau


def normalize_scan(scan, beam_count=450):
    """Return a new scan, preserving the header, frame, limits and sweep duration."""
    if beam_count < 2 or not scan.ranges:
        raise ValueError('empty scan or invalid beam_count')
    metadata = (scan.angle_min, scan.angle_max, scan.angle_increment,
                scan.range_min, scan.range_max, scan.scan_time, scan.time_increment)
    if not all(isfinite(v) for v in metadata):
        raise ValueError('non-finite scan metadata')
    if (scan.angle_increment <= 0 or scan.angle_max < scan.angle_min
            or not 0 <= scan.range_min < scan.range_max
            or min(scan.scan_time, scan.time_increment) < 0):
        raise ValueError('invalid scan geometry, timing or range limits')
    spacing = tau / beam_count
    ranges = [inf] * beam_count
    for index, distance in enumerate(scan.ranges):
        if not isfinite(distance) or not scan.range_min <= distance <= scan.range_max:
            continue
        angle = scan.angle_min + index * scan.angle_increment
        if not isfinite(angle):
            raise ValueError('non-finite beam angle')
        target = floor((angle % tau) / spacing + 0.5) % beam_count
        ranges[target] = min(distance, ranges[target])
    if all(r == inf for r in ranges):
        raise ValueError('no usable ranges')
    result = copy(scan)
    result.angle_min = 0.0
    result.angle_max = (beam_count - 1) * spacing
    result.angle_increment = spacing
    duration = scan.scan_time or scan.time_increment * len(scan.ranges)
    result.time_increment = duration / beam_count
    result.ranges = ranges
    result.intensities = []
    return result


def main(args=None):
    """Run the ROS adapter while keeping the resampler importable without ROS."""
    import rclpy
    from rclpy.node import Node
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import LaserScan

    rclpy.init(args=args)
    node = Node('scan_normalizer')
    try:
        count = node.declare_parameter('beam_count', 450).value
        if count < 2:
            raise ValueError('beam_count must be at least two')
        publisher = node.create_publisher(LaserScan, '/scan_normalized', 1)

        def receive(scan):
            try:
                result = normalize_scan(scan, count)
            except ValueError as exc:
                node.get_logger().warning(
                    f'Dropped invalid scan: {exc}', throttle_duration_sec=2.0,
                )
                return
            publisher.publish(result)

        node.create_subscription(LaserScan, '/scan', receive, qos_profile_sensor_data)
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()

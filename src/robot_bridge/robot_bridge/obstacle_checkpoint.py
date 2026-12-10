"""Run the local obstacle checkpoint using the raw LiDAR and guarded motion input."""

from dataclasses import fields
import signal
from time import monotonic, sleep

from geometry_msgs.msg import Twist
import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Float32, String
from std_srvs.srv import Trigger

from .checkpoint_policy import Checkpoint, Config, front_distance


class ObstacleCheckpoint(Node):
    """Publish guarded motion and service operator resume requests."""

    def __init__(self):
        """Load configuration and start locked."""
        super().__init__('obstacle_checkpoint')
        config = Config(**{
            field.name: self.declare_parameter(field.name, field.default).value
            for field in fields(Config)
        })
        self.policy = Checkpoint(config)
        self.reported = None
        self.last_stamp_ns = None
        self.velocity = self.create_publisher(Twist, '/cmd_vel_guard_input', 1)
        self.states = self.create_publisher(String, '/checkpoint/state', 1)
        self.distances = self.create_publisher(Float32, '/checkpoint/front_distance', 1)
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(LaserScan, '/scan', self.scan, qos)
        self.create_service(Trigger, '/checkpoint/resume', self.resume)
        self.create_timer(1 / config.publish_rate_hz, self.publish,
                          clock=Clock(clock_type=ClockType.STEADY_TIME))

    def scan(self, msg):
        """Translate the local sensor stamp to an age on the monotonic timeline."""
        now = monotonic()
        stamp = msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec
        age = (self.get_clock().now().nanoseconds - stamp) / 1e9
        distance = front_distance(msg, self.policy.config)
        if stamp <= 0 or (self.last_stamp_ns is not None and stamp <= self.last_stamp_ns):
            distance = None
        elif 0 <= age < self.policy.config.scan_timeout_s:
            self.last_stamp_ns = stamp
        self.policy.observe(distance, now - age, now)
        if self.policy.state.value != self.reported:
            self.publish()

    def resume(self, request, response):
        """Require a fresh clear sector before allowing movement."""
        response.success = self.policy.resume(monotonic())
        response.message = ('Checkpoint resumed' if response.success
                            else 'Resume requires LOCKED and consecutive fresh clear scans')
        self.publish()
        return response

    def publish(self):
        """Apply deadlines and publish the current command and observable state."""
        self.policy.tick(monotonic())
        msg = Twist()
        msg.linear.x, msg.linear.y, msg.angular.z = self.policy.command
        self.velocity.publish(msg)
        state = self.policy.state.value
        self.states.publish(String(data=state))
        if self.policy.distance is not None:
            self.distances.publish(Float32(data=self.policy.distance))
        if state != self.reported:
            self.get_logger().info(f'Checkpoint {state}')
            self.reported = state


def main(args=None):
    """Try to deliver zero commands before closing the ROS context."""
    rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    node = ObstacleCheckpoint()
    try:
        while not stopping and rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0.05)
    finally:
        if rclpy.ok():
            for _ in range(3):
                node.velocity.publish(Twist())
                sleep(0.02)
        node.destroy_node()
        rclpy.try_shutdown()

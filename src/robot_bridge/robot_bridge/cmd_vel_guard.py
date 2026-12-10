"""Publish bounded driver commands using a robot-local monotonic watchdog."""

import signal
from time import monotonic, sleep

from geometry_msgs.msg import Twist
import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rclpy.signals import SignalHandlerOptions

from .motion import CommandGuard, positive


class GuardNode(Node):
    """Translate the guarded velocity policy to ROS topics."""

    def __init__(self):
        """Start at zero and use a steady timer even if ROS time pauses."""
        super().__init__('cmd_vel_guard')
        param = self.declare_parameter
        limits = tuple(param(k, v).value for k, v in (
            ('max_linear_x', 0.15), ('max_linear_y', 0.0), ('max_angular_z', 0.5),
        ))
        self.guard = CommandGuard(
            param('timeout_s', 0.5).value, limits,
            angular_deadband=param('angular_deadband', 0.05).value,
        )
        hz = positive(param('publish_rate_hz', 20.0).value, 'publish_rate_hz')
        self.driver = self.create_publisher(Twist, '/cmd_vel_driver', 1)
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(Twist, '/cmd_vel_guard_input', self.receive, qos)
        self.create_timer(1.0 / hz, self.tick, clock=Clock(clock_type=ClockType.STEADY_TIME))

    def receive(self, msg):
        """Timestamp the latest twist on this machine."""
        self.guard.receive(monotonic(), msg.linear.x, msg.linear.y, msg.angular.z,
                           msg.linear.z, msg.angular.x, msg.angular.y)

    def tick(self):
        """Publish a zero on every expired tick and warn once per timeout."""
        velocity, expired = self.guard.sample(monotonic())
        msg = Twist()
        msg.linear.x, msg.linear.y, msg.angular.z = velocity
        self.driver.publish(msg)
        if expired:
            self.get_logger().warning('Velocity input timed out; publishing zero')


def main(args=None):
    """Stop processing input and send zeros before normal context teardown."""
    rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    stopping = False

    def request_stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    node = GuardNode()
    try:
        while rclpy.ok() and not stopping:
            rclpy.spin_once(node, timeout_sec=0.05)
    finally:
        if rclpy.ok():
            for _ in range(3):
                node.driver.publish(Twist())
                sleep(0.02)
        node.destroy_node()
        rclpy.try_shutdown()

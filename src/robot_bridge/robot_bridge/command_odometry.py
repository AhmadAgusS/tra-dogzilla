"""Publish a planar pose estimate derived only from guarded commands."""

from math import cos, sin
from time import monotonic

from geometry_msgs.msg import TransformStamped, Twist
from nav_msgs.msg import Odometry
import rclpy
from rclpy.node import Node
from tf2_ros import TransformBroadcaster

from .motion import CommandOdometry


class OdometryNode(Node):
    """Publish one consistent odometry message and transform per tick."""

    def __init__(self):
        """Load the frame, topic and calibration parameters."""
        super().__init__('command_odometry')
        param = self.declare_parameter
        scales = tuple(param(k, 1.0).value for k in (
            'linear_x_scale', 'linear_y_scale', 'angular_scale',
        ))
        self.model = CommandOdometry(scales, param('max_dt_s', 0.25).value,
                                     param('timeout_s', 0.5).value)
        self.parent = param('odom_frame', 'odom').value
        self.child = param('base_frame', 'base_link').value
        self.out = self.create_publisher(Odometry, param('odom_topic', '/odom').value, 1)
        self.tf = TransformBroadcaster(self)
        self.create_subscription(Twist, param('input_topic', '/cmd_vel_driver').value,
                                 self.receive, 1)
        self.create_timer(0.05, self.publish_pose)

    def receive(self, msg):
        """Update velocity after integrating the previous command."""
        self.model.receive(monotonic(), (msg.linear.x, msg.linear.y, msg.angular.z))

    def publish_pose(self):
        """Use ROS time for message stamps and monotonic time for integration."""
        model = self.model
        model.advance(monotonic())
        msg = Odometry()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.parent
        msg.child_frame_id = self.child
        pose = msg.pose.pose
        pose.position.x, pose.position.y = model.x, model.y
        pose.orientation.z, pose.orientation.w = sin(model.yaw / 2), cos(model.yaw / 2)
        twist = msg.twist.twist
        twist.linear.x, twist.linear.y, twist.angular.z = model.velocity
        for i, variance in enumerate((4.0, 4.0, 1e6, 1e6, 1e6, 3.0)):
            msg.pose.covariance[7 * i] = variance
            msg.twist.covariance[7 * i] = variance
        tf = TransformStamped()
        tf.header, tf.child_frame_id = msg.header, msg.child_frame_id
        tf.transform.translation.x, tf.transform.translation.y = model.x, model.y
        tf.transform.rotation = pose.orientation
        self.out.publish(msg)
        self.tf.sendTransform(tf)


def main(args=None):
    """Run the odometry adapter."""
    rclpy.init(args=args)
    node = OdometryNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()

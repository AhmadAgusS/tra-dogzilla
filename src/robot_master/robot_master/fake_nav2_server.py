"""Simulate navigation feedback, success, failure and cancellation."""

import time

from nav2_msgs.action import NavigateToPose
import rclpy
from rclpy.action import ActionServer, CancelResponse
from rclpy.action.server import ServerGoalHandle
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node


class FakeNav2Server(Node):
    """Expose a simulated navigation action."""

    def __init__(self) -> None:
        """Configure duration and terminal outcome."""
        super().__init__('fake_nav2_server')
        self.duration = self.declare_parameter('duration_s', 3.0).value
        self.outcome = self.declare_parameter('outcome', 'succeed').value
        if self.duration < 0 or self.outcome not in ('succeed', 'abort'):
            raise ValueError('Invalid duration_s or outcome')
        self.server = ActionServer(
            self, NavigateToPose, '/navigate_to_pose', self.execute,
            cancel_callback=lambda _: CancelResponse.ACCEPT,
            callback_group=ReentrantCallbackGroup(),
        )

    def execute(self, goal: ServerGoalHandle) -> NavigateToPose.Result:
        """Report decreasing distance until cancellation or completion."""
        start = time.monotonic()
        while rclpy.ok():
            if goal.is_cancel_requested:
                goal.canceled()
                return NavigateToPose.Result()
            elapsed = time.monotonic() - start
            fraction = max(0.0, 1.0 - elapsed / self.duration) if self.duration else 0.0
            goal.publish_feedback(NavigateToPose.Feedback(distance_remaining=fraction))
            if fraction == 0.0:
                break
            time.sleep(min(0.1, self.duration - elapsed))
        if self.outcome == 'succeed' and rclpy.ok():
            goal.succeed()
        else:
            goal.abort()
        return NavigateToPose.Result()


def main(args: list[str] | None = None) -> None:
    """Serve concurrent execution and cancellation callbacks."""
    rclpy.init(args=args)
    node = FakeNav2Server()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

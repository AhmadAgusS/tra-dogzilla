"""Connect the tour controller to ROS topics and the navigation action."""

from collections import deque
from dataclasses import fields
from functools import partial
from math import cos, isfinite, sin

from action_msgs.msg import GoalStatus
from nav2_msgs.action import NavigateToPose
import rclpy
from rclpy.action import ActionClient
from rclpy.action.client import ClientGoalHandle
from rclpy.node import Node
from rclpy.task import Future
from std_msgs.msg import String

from .controller import MasterConfig, MasterController, NavResult
from .fsm import Event, State
from .plants_db import load_plants_db, PlantsDbError, Pose2D


class RosNavigation:
    """Track pending and accepted goals independently of controller callbacks."""

    def __init__(self, node: Node, action_name: str) -> None:
        """Create the client and result mailbox."""
        self.node = node
        self.action_name = action_name
        self.client = ActionClient(node, NavigateToPose, action_name)
        self.results: deque[tuple[int, NavResult]] = deque()
        self._sequence = 0
        self._handles: dict[int, ClientGoalHandle | None] = {}
        self._canceled: set[int] = set()

    def is_ready(self) -> bool:
        """Return whether the navigation action server is available."""
        return self.client.server_is_ready()

    def _finish(self, token: int, result: NavResult) -> None:
        self._handles.pop(token, None)
        self._canceled.discard(token)
        self.results.append((token, result))

    def send_goal(self, pose: Pose2D, frame_id: str) -> int:
        """Submit without waiting, including when the server is unavailable."""
        self._sequence += 1
        token = self._sequence
        if not self.is_ready():
            self._finish(token, NavResult.REJECTED)
            return token
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = frame_id
        goal.pose.header.stamp = self.node.get_clock().now().to_msg()
        goal.pose.pose.position.x = pose.x
        goal.pose.pose.position.y = pose.y
        goal.pose.pose.orientation.z = sin(pose.yaw / 2)
        goal.pose.pose.orientation.w = cos(pose.yaw / 2)
        self._handles[token] = None
        try:
            future = self.client.send_goal_async(goal)
            future.add_done_callback(partial(self._accepted, token))
        except Exception as exc:
            self.node.get_logger().error(f'Navigation request failed: {exc}')
            self._finish(token, NavResult.REJECTED)
        return token

    def _accepted(self, token: int, future: Future) -> None:
        try:
            handle = future.result()
            if not handle.accepted:
                self._finish(token, NavResult.REJECTED)
                return
            self._handles[token] = handle
            if token in self._canceled:
                handle.cancel_goal_async()
            handle.get_result_async().add_done_callback(partial(self._result, token))
        except Exception as exc:
            self.node.get_logger().error(f'Navigation acknowledgement failed: {exc}')
            self._finish(token, NavResult.ABORTED)

    def _result(self, token: int, future: Future) -> None:
        try:
            status = future.result().status
            result = {
                GoalStatus.STATUS_SUCCEEDED: NavResult.SUCCEEDED,
                GoalStatus.STATUS_CANCELED: NavResult.CANCELED,
            }.get(status, NavResult.ABORTED)
        except Exception as exc:
            self.node.get_logger().error(f'Navigation result failed: {exc}')
            result = NavResult.ABORTED
        self._finish(token, result)

    def cancel_goal(self, token: int) -> None:
        """Cancel now or upon acceptance of an outstanding request."""
        if token in self._handles:
            handle = self._handles[token]
            if handle is None:
                self._canceled.add(token)
            else:
                handle.cancel_goal_async()


class MasterFsmNode(Node):
    """Drive the controller using the node clock."""

    def __init__(self) -> None:
        """Load parameters and bind the tour controller to ROS."""
        super().__init__('master_fsm_node')
        param = self.declare_parameter
        path = param('plants_db_path', '').value
        try:
            if not path:
                raise PlantsDbError('plants_db_path: wajib diisi')
            db = load_plants_db(path)
        except PlantsDbError as exc:
            self.get_logger().error(str(exc))
            raise
        action = param('navigate_action_name', '/navigate_to_pose').value
        target = param('target_topic', '/target_plant').value
        tts = param('tts_topic', '/robot/tts_feedback').value
        hz = param('tick_hz', 10.0).value
        defaults = MasterConfig()
        values = {}
        for field in fields(defaults):
            value = getattr(defaults, field.name)
            if field.name == 'stop_keywords':
                values[field.name] = tuple(param(field.name, list(value)).value)
            else:
                values[field.name] = param(field.name, value).value
        try:
            config = MasterConfig(**values)
            if not isfinite(hz) or hz <= 0:
                raise ValueError('tick_hz must be finite and positive')
        except ValueError as exc:
            self.get_logger().error(str(exc))
            raise
        self._pub = self.create_publisher(String, tts, 10)
        self._nav = RosNavigation(self, action)
        self._controller = MasterController(
            db, config, self._nav, self, self._transition, logger=self.get_logger(),
        )
        self.create_subscription(String, target, self._target, 10)
        self.create_timer(1.0 / hz, self._tick)

    def _now(self) -> float:
        return self.get_clock().now().nanoseconds * 1e-9

    def _target(self, msg: String) -> None:
        self._controller.on_target_text(msg.data, self._now())

    def _transition(self, old: State, event: Event, new: State) -> None:
        self.get_logger().info(f'{old.name} --{event.name}--> {new.name}')

    def _tick(self) -> None:
        now = self._now()
        for _ in range(len(self._nav.results)):
            self._controller.on_nav_result(*self._nav.results.popleft(), now)
        self._controller.tick(now)
        if not self._controller.started:
            if self._nav.is_ready():
                self.get_logger().info('Navigation server ready')
                self._controller.start(now)
            else:
                self.get_logger().info(
                    f'Waiting for navigation server {self._nav.action_name}', once=True,
                )

    def say(self, text: str) -> None:
        """Publish visitor-facing speech."""
        self._pub.publish(String(data=text))


def main(args: list[str] | None = None) -> None:
    """Run the master with the default executor."""
    rclpy.init(args=args)
    node = None
    try:
        node = MasterFsmNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

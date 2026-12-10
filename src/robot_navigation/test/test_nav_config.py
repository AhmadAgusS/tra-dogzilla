"""Check the laptop navigation contracts without ROS."""

import ast
from pathlib import Path

import pytest
import yaml

SRC = Path(__file__).resolve().parents[2]
CONFIG = SRC / 'robot_navigation' / 'config'
LAUNCH = SRC / 'robot_bringup' / 'launch' / 'nav2_navigation.launch.py'


@pytest.fixture
def nav():
    """Read the parameters installed by robot_navigation."""
    return yaml.safe_load((CONFIG / 'nav2_params.yaml').read_text(encoding='utf-8'))


def _values(tree, key):
    if isinstance(tree, dict):
        for name, value in tree.items():
            if name == key:
                yield value
            yield from _values(value, key)
    elif isinstance(tree, list):
        for item in tree:
            yield from _values(item, key)


def test_costmaps_and_collision_topics(nav):
    """Keep inflation within the proposal and monitor the final command."""
    for name in ('local_costmap', 'global_costmap'):
        params = nav[name][name]['ros__parameters']
        assert 0.25 <= params['inflation_layer']['inflation_radius'] <= 0.30
    monitor = nav['collision_monitor']['ros__parameters']
    assert monitor['cmd_vel_in_topic'] == 'cmd_vel_smoothed'
    assert monitor['cmd_vel_out_topic'] == '/cmd_vel_guard_input'
    assert {monitor[zone]['action_type'] for zone in monitor['polygons']} >= {'stop', 'slowdown'}


def test_frames_and_clocks(nav):
    """Match the localization, costmap and mapping frames to the same robot."""
    slam = yaml.safe_load((CONFIG / 'slam_toolbox_mapping.yaml').read_text(encoding='utf-8'))
    frames = slam['slam_toolbox']['ros__parameters']
    base, odom, world = (frames[key] for key in ('base_frame', 'odom_frame', 'map_frame'))
    assert (base, odom, world) == ('base_link', 'odom', 'map')
    for key, expected in (
        ('robot_base_frame', base), ('base_frame_id', base), ('odom_frame_id', odom),
        ('global_frame_id', world),
    ):
        assert set(_values(nav, key)) == {expected}
    for name, expected in (
        ('local_costmap', odom), ('global_costmap', world),
        ('bt_navigator', world), ('behavior_server', odom),
    ):
        assert list(_values(nav[name], 'global_frame')) == [expected]
    assert set(_values(nav, 'global_frame')) == {odom, world}
    assert list(_values(nav, 'use_sim_time'))
    assert all(clock is False for tree in (nav, slam) for clock in _values(tree, 'use_sim_time'))


def test_launch_velocity_chain():
    """Keep collision monitoring active for navigation and recovery motion."""
    tree = ast.parse(LAUNCH.read_text(encoding='utf-8'))
    nodes = next(
        node.value for node in ast.walk(tree) if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'lifecycle_nodes' for t in node.targets)
    )
    assert 'collision_monitor' in ast.literal_eval(nodes)
    remaps = [
        tuple(item.value for item in node.elts) for node in ast.walk(tree)
        if isinstance(node, ast.Tuple)
        and all(isinstance(item, ast.Constant) for item in node.elts)
    ]
    protected = {'cmd_vel', 'cmd_vel_guard_input', 'cmd_vel_driver'}
    assert all(str(target).lstrip('/') not in protected for _, target in remaps)
    routed = set()
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or getattr(call.func, 'id', None) != 'Node':
            continue
        args = {kw.arg: kw.value for kw in call.keywords}
        sources = ('controller_server', 'behavior_server', 'velocity_smoother')
        if 'remappings' in args and isinstance(args['remappings'], ast.BinOp):
            assert ast.literal_eval(args['remappings'].right) == [('cmd_vel', 'cmd_vel_nav')]
        if args['executable'].value in sources:
            routed.add(args['executable'].value)
            assert ('cmd_vel', 'cmd_vel_nav') in ast.literal_eval(args['remappings'].right)
    assert routed == {'controller_server', 'behavior_server', 'velocity_smoother'}


def test_guarded_driver_and_scan_sources(nav):
    """Keep the vendor receiver behind the robot guard and consume normalized scans."""
    bridge = SRC / 'robot_bridge' / 'launch' / 'robot_bridge.launch.py'
    tree = ast.parse(bridge.read_text(encoding='utf-8'))
    nodes = [{kw.arg: kw.value for kw in call.keywords} for call in ast.walk(tree)
             if isinstance(call, ast.Call) and getattr(call.func, 'id', None) == 'Node']
    driver, = [node for node in nodes if node['package'].value == 'yahboom_base']
    assert driver['executable'].value == 'base'
    assert ast.literal_eval(driver['remappings']) == [('cmd_vel', '/cmd_vel_driver')]
    guard, = [node for node in nodes if node['executable'].value == 'cmd_vel_guard']
    assert guard['respawn'].value is True
    for name in ('local_costmap', 'global_costmap', 'collision_monitor'):
        scans = list(_values(nav[name], 'scan'))
        assert scans and all(scan['topic'] == '/scan_normalized' for scan in scans)
    assert nav['amcl']['ros__parameters']['scan_topic'] == '/scan_normalized'
    slam = yaml.safe_load((CONFIG / 'slam_toolbox_mapping.yaml').read_text(encoding='utf-8'))
    assert slam['slam_toolbox']['ros__parameters']['scan_topic'] == '/scan_normalized'

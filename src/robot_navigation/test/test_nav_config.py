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
    assert monitor['cmd_vel_out_topic'] == 'cmd_vel'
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
    assert ('cmd_vel_smoothed', 'cmd_vel') not in remaps
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call) or getattr(call.func, 'id', None) != 'Node':
            continue
        args = {kw.arg: kw.value for kw in call.keywords}
        sources = ('controller_server', 'behavior_server', 'velocity_smoother')
        if args['executable'].value in sources:
            assert ('cmd_vel', 'cmd_vel_nav') in ast.literal_eval(args['remappings'].right)

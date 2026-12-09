"""Run mapping or localization alongside navigation on the laptop."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _include(package, filename, arguments):
    path = Path(get_package_share_directory(package)) / 'launch' / filename
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(str(path)), launch_arguments=arguments.items(),
    )


def _launch(context):
    mode = LaunchConfiguration('mode').perform(context)
    nav_params = LaunchConfiguration('nav_params')
    if mode == 'mapping':
        provider = Node(
            package='slam_toolbox', executable='async_slam_toolbox_node', name='slam_toolbox',
            output='screen',
            parameters=[LaunchConfiguration('slam_params'), {'use_sim_time': False}],
        )
    elif mode == 'navigation':
        map_path = LaunchConfiguration('map').perform(context).strip()
        if not map_path:
            raise ValueError('mode=navigation requires map:=<path to map YAML>')
        provider = _include('nav2_bringup', 'localization_launch.py', {
            'map': map_path, 'params_file': nav_params, 'use_sim_time': 'false',
            'autostart': 'true', 'use_composition': 'False',
        })
    else:
        raise ValueError(f'Unknown mode {mode!r}; choose mapping or navigation')
    navigation = _include('robot_bringup', 'nav2_navigation.launch.py', {
        'params_file': nav_params, 'autostart': 'true', 'use_sim_time': 'false',
    })
    actions = [provider, navigation]
    if IfCondition(LaunchConfiguration('use_master')).evaluate(context):
        plants_db = LaunchConfiguration('plants_db').perform(context).strip()
        if not plants_db:
            raise ValueError('use_master requires plants_db:=<surveyed plant database>')
        actions.append(_include('robot_bringup', 'full_system.launch.py', {
            'use_fake_nav2': 'false',
            'params_file': LaunchConfiguration('params_file').perform(context),
            'plants_db': plants_db,
        }))
    return actions


def generate_launch_description() -> LaunchDescription:
    """Declare laptop parameters and validate the selected operating mode."""
    nav = Path(get_package_share_directory('robot_navigation')) / 'config'
    master = Path(get_package_share_directory('robot_bringup')) / 'config' / 'master.yaml'
    return LaunchDescription([
        DeclareLaunchArgument('mode', default_value='mapping'),
        DeclareLaunchArgument('map', default_value=''),
        DeclareLaunchArgument('use_master', default_value='false'),
        DeclareLaunchArgument('plants_db', default_value=''),
        DeclareLaunchArgument('params_file', default_value=str(master)),
        DeclareLaunchArgument('nav_params', default_value=str(nav / 'nav2_params.yaml')),
        DeclareLaunchArgument('slam_params', default_value=str(nav / 'slam_toolbox_mapping.yaml')),
        OpaqueFunction(function=_launch),
    ])

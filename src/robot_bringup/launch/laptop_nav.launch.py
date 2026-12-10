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
    normalizer = Node(package='robot_navigation', executable='scan_normalizer', output='screen')
    tf_arguments = []
    for axis in ('x', 'y', 'z', 'roll', 'pitch', 'yaw'):
        tf_arguments.extend(['--' + axis, LaunchConfiguration('lidar_' + axis)])
    lidar_tf = Node(
        package='tf2_ros', executable='static_transform_publisher', name='lidar_static_tf',
        arguments=tf_arguments + ['--frame-id', 'base_link', '--child-frame-id', 'laser_frame'],
    )
    actions = [normalizer, lidar_tf, provider, navigation]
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
        DeclareLaunchArgument('mode', default_value='mapping',
                              description='mapping or navigation'),
        DeclareLaunchArgument('map', default_value='', description='Map YAML for localization'),
        DeclareLaunchArgument('use_master', default_value='false',
                              description='Enable tour goals'),
        DeclareLaunchArgument('plants_db', default_value='',
                              description='Surveyed plant database'),
        DeclareLaunchArgument('params_file', default_value=str(master),
                              description='Master controller parameters'),
        DeclareLaunchArgument('nav_params', default_value=str(nav / 'nav2_params.yaml'),
                              description='Navigation and collision monitor parameters'),
        DeclareLaunchArgument('slam_params', default_value=str(nav / 'slam_toolbox_mapping.yaml'),
                              description='Mapping parameters'),
        *[DeclareLaunchArgument('lidar_' + axis, default_value=value, description=description)
          for axis, value, description in (
              ('x', '0', 'Forward offset in metres; measure on robot'),
              ('y', '0', 'Left offset in metres; measure on robot'),
              ('z', '0.18', 'LiDAR height in metres'),
              ('roll', '0', 'Roll relative to base_link in radians'),
              ('pitch', '0', 'Pitch relative to base_link in radians'),
              ('yaw', '-0.7853981634', 'Provisional yaw in radians; verify front and left'),
          )],
        OpaqueFunction(function=_launch),
    ])

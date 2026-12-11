"""Launch the tour master and an optional simulated navigator."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description() -> LaunchDescription:
    """Select installed configuration files unless overridden."""
    config = Path(get_package_share_directory('robot_bringup')) / 'config'
    return LaunchDescription([
        DeclareLaunchArgument('use_fake_nav2', default_value='true'),
        DeclareLaunchArgument('voice_enabled', default_value='false'),
        DeclareLaunchArgument('params_file', default_value=str(config / 'master.yaml')),
        DeclareLaunchArgument('plants_db', default_value=str(config / 'plants_db.example.json')),
        Node(package='robot_master', executable='fake_nav2_server', output='screen',
             condition=IfCondition(LaunchConfiguration('use_fake_nav2'))),
        Node(package='robot_master', executable='master_fsm_node', output='screen', parameters=[
            LaunchConfiguration('params_file'),
            {'plants_db_path': ParameterValue(LaunchConfiguration('plants_db'), value_type=str)},
        ]),
        Node(package='robot_voice', executable='voice_node', output='screen', parameters=[
            str(Path(get_package_share_directory('robot_voice')) / 'config' / 'voice.yaml'),
            {'plants_db_path': ParameterValue(LaunchConfiguration('plants_db'), value_type=str)},
        ], condition=IfCondition(LaunchConfiguration('voice_enabled'))),
    ])

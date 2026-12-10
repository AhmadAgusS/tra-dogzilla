"""Connect the guarded command path to the installed Yahboom driver."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """Run the robot-side watchdog, driver and estimated odometry."""
    scales = ('linear_x_scale', 'linear_y_scale', 'angular_scale')
    return LaunchDescription([
        DeclareLaunchArgument('checkpoint_enabled', default_value='false',
                              description='Enable standalone local obstacle avoidance'),
        DeclareLaunchArgument('checkpoint_params_file', default_value=PathJoinSubstitution([
            FindPackageShare('robot_bridge'), 'config', 'obstacle_checkpoint.yaml',
        ]), description='Obstacle checkpoint parameters and LiDAR sector calibration'),
        Node(package='robot_bridge', executable='obstacle_checkpoint', output='screen',
             condition=IfCondition(LaunchConfiguration('checkpoint_enabled')),
             parameters=[LaunchConfiguration('checkpoint_params_file')]),
        *[DeclareLaunchArgument(key, default_value='1.0', description='Measured odometry scale')
          for key in scales],
        DeclareLaunchArgument('angular_deadband', default_value='0.05',
                              description='Suppress angular speeds below this magnitude (rad/s)'),
        Node(package='robot_bridge', executable='cmd_vel_guard', output='screen', respawn=True,
             parameters=[{'angular_deadband': ParameterValue(
                 LaunchConfiguration('angular_deadband'), value_type=float)}]),
        Node(package='yahboom_base', executable='base', output='screen',
             remappings=[('cmd_vel', '/cmd_vel_driver')]),
        Node(package='robot_bridge', executable='command_odometry', output='screen',
             parameters=[{key: ParameterValue(LaunchConfiguration(key), value_type=float)
                          for key in scales}]),
    ])

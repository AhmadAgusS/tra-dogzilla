"""Install the robot_bridge package."""

from glob import glob

from setuptools import setup

package_name = 'robot_bridge'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Kelompok 1 TRA UNEJ',
    maintainer_email='kelompok1@example.com',
    description='Bridge gerak robot untuk tur DOGZILLA.',
    license='TODO: License declaration',
    tests_require=['pytest'],
    entry_points={'console_scripts': [
        'cmd_vel_guard = robot_bridge.cmd_vel_guard:main',
        'obstacle_checkpoint = robot_bridge.obstacle_checkpoint:main',
        'command_odometry = robot_bridge.command_odometry:main',
    ]},
)

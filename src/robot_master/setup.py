"""Install the robot_master package."""

from setuptools import setup

package_name = 'robot_master'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Kelompok 1 TRA UNEJ',
    maintainer_email='kelompok1@example.com',
    description='Komponen master untuk tur DOGZILLA.',
    license='TODO: License declaration',
    tests_require=['pytest'],
    entry_points={'console_scripts': [
        'master_fsm_node = robot_master.master_fsm_node:main',
        'fake_nav2_server = robot_master.fake_nav2_server:main',
    ]},
)

"""Install the robot_navigation package."""

from glob import glob

from setuptools import setup

package_name = 'robot_navigation'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Kelompok 1 TRA UNEJ',
    maintainer_email='kelompok1@example.com',
    description='Komponen navigation untuk tur DOGZILLA.',
    license='TODO: License declaration',
    tests_require=['pytest'],
    entry_points={'console_scripts': [
        'scan_normalizer = robot_navigation.scan_normalizer:main',
    ]},
)

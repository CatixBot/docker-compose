"""Run the complete robot control stack using the installed ROS packages."""

from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, RegisterEventHandler, Shutdown
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def include(package, filename, arguments):
    path = Path(get_package_share_directory(package)) / 'launch' / filename
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(str(path)),
                                    launch_arguments=arguments.items())


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('backend', default_value='hardware', choices=['hardware', 'simulation']),
        DeclareLaunchArgument('config', default_value=''),
        DeclareLaunchArgument('calibration_file', default_value='/calibration/servo-calibration.yaml'),
        # Stop the complete stack if any of its control processes exits.
        RegisterEventHandler(OnProcessExit(on_exit=[Shutdown(reason='Robot control process exited')])),
        include('servo_node', 'servo.launch.py', {
            'backend': LaunchConfiguration('backend'),
            'config': LaunchConfiguration('config'),
            'calibration_file': LaunchConfiguration('calibration_file'),
        }),
        include('catix_kinematics', 'locomotion.launch.py', {
            'use_sim_time': 'false',
            'enable_cmd_vel': 'true',
        }),
    ])

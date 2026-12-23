import os
from pathlib import Path

from launch import LaunchDescription
from launch_ros.actions import Node

def generate_launch_description():
    # Get the drone project directory
    drone_project = Path(os.environ["DRONE_PROJECT"])

    # Common configuration file
    param_file = Path.joinpath(drone_project, 'config', 'drone_params.yaml')
    
    return LaunchDescription([
        Node(
            package='drone_gazebo_plugins',
            executable='drone_sensor_node'
        ),
        
        Node(
            package = 'drone_estimator',
            executable = 'estimator_node',
            name = 'drone_estimator',
            parameters = [param_file] 
        ),
        
        # Node(
        #     package = 'drone_command',
        #     executable = 'drone_setpoint',
        #     name = 'drone_command',
        #     parameters = [param_file]
        # ),
        
        Node(
            package = 'drone_control',
            executable = 'attitude_angle_control',
            name = 'attitude_angle_control',
            parameters = [param_file]
        ),

        Node(
            package = 'drone_control',
            executable = 'attitude_rate_control',
            name = 'attitude_rate_control',
            parameters = [param_file]
        ),

        Node(
            package = 'drone_control',
            executable = 'position_control',
            name = 'position_control',
            parameters = [param_file]
        ),

        Node(
            package = 'drone_control',
            executable = 'altitude_velocity_control',
            name = 'altitude_velocity_control',
            parameters = [param_file]
        ),

        # Node(
        #     package = 'drone_control',
        #     executable = 'xy_velocity_control',
        #     name = 'xy_velocity_control',
        #     parameters = [param_file]
        # ),

        Node(
            package = 'drone_control',
            executable = 'wrench_control'
        ),
        
        Node(
            package = 'drone_allocation',
            executable = 'allocation_node'
        ),

        Node(
            package = 'drone_actuator',
            executable = 'actuator_node',
            name = 'actuator_node',
            parameters = [param_file]
        )
    ])

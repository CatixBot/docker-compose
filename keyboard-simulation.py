"""Start a local simulation, stand, and keep locomotion alive until keyboard stop."""

import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import termios
import time

import rclpy
from catix_messages.msg import FootTargets
from catix_messages.srv import SetSpeed
from rclpy.qos import qos_profile_sensor_data
from rclpy.signals import SignalHandlerOptions
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import JointState
from std_srvs.srv import Trigger
from trajectory_msgs.msg import JointTrajectory


class KeyboardSimulation:
    def __init__(self):
        self.node = rclpy.create_node('keyboard_simulation')
        self.clock = 0.0
        self.last_target = None
        self.launches = []
        self.keyboard = None
        self.logs = Path(tempfile.mkdtemp(prefix='keyboard-sim-', dir='/workspace/log'))
        self.node.create_subscription(Clock, '/clock', self.receive_clock, qos_profile_sensor_data)
        self.node.create_subscription(FootTargets, '/kinematics/foot_targets', self.receive_target, 10)
        self.stand = self.node.create_client(Trigger, '/servo_node/stand')
        self.linear = self.node.create_client(SetSpeed, '/locomotion/set_linear_speed')
        self.angular = self.node.create_client(SetSpeed, '/locomotion/set_angular_speed')

    def receive_clock(self, message):
        self.clock = message.clock.sec + message.clock.nanosec * 1e-9

    def receive_target(self, _message):
        self.last_target = self.clock

    def launch(self, name, *command):
        with (self.logs / f'{name}.log').open('w') as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                       start_new_session=True)
        self.launches.append((name, process))

    def wait(self, ready, description, timeout=180):
        deadline = time.monotonic() + timeout
        while not ready():
            for name, process in self.launches:
                if process.poll() is not None:
                    raise RuntimeError(f'{name} exited with code {process.returncode}')
            if time.monotonic() >= deadline:
                raise RuntimeError(f'Timed out waiting for {description}')
            rclpy.spin_once(self.node, timeout_sec=0.05)

    def stand_up(self):
        topic = '/simulation_joint_controller/joint_trajectory'
        target = {}
        end_time = None
        joint_state = None

        def receive_trajectory(message):
            nonlocal target, end_time
            if message.points:
                point = message.points[-1]
                target = dict(zip(message.joint_names, point.positions))
                duration = point.time_from_start
                end_time = self.clock + duration.sec + duration.nanosec * 1e-9

        def receive_joints(message):
            nonlocal joint_state
            joint_state = message

        def reached_stand():
            if end_time is None or self.clock < end_time or joint_state is None or not target:
                return False
            stamp = joint_state.header.stamp
            if stamp.sec + stamp.nanosec * 1e-9 < end_time:
                return False
            positions = dict(zip(joint_state.name, joint_state.position))
            velocities = dict(zip(joint_state.name, joint_state.velocity))
            return all(abs(positions.get(name, float('inf')) - angle) <= 0.02 and
                       abs(velocities.get(name, float('inf'))) <= 0.05
                       for name, angle in target.items())

        trajectory_subscription = self.node.create_subscription(JointTrajectory, topic, receive_trajectory, 10)
        joint_subscription = self.node.create_subscription(JointState, '/joint_states',
                                                          receive_joints, qos_profile_sensor_data)
        try:
            # The model and joint controller must be ready before requesting a pose.
            self.wait(lambda: self.clock > 0 and self.stand.service_is_ready()
                      and joint_state is not None and trajectory_subscription.get_publisher_count() > 0
                      and self.node.count_subscribers(topic) > 1, 'Gazebo and servo node')

            print('Standing on four feet...', flush=True)
            target.clear()
            end_time = None
            response = self.stand.call_async(Trigger.Request())
            self.wait(response.done, 'standing pose response')
            if not response.result().success:
                raise RuntimeError(response.result().message)

            # Wait for the accepted trajectory and the simulated joints to settle.
            self.wait(lambda: end_time is not None, 'standing trajectory')
            self.wait(lambda: self.clock >= end_time, 'standing trajectory execution', timeout=float('inf'))
            self.wait(reached_stand, 'standing pose')
        finally:
            self.node.destroy_subscription(trajectory_subscription)
            self.node.destroy_subscription(joint_subscription)

    def run(self, launch_arguments):
        print('Starting Gazebo...', flush=True)
        self.launch('gazebo', 'ros2', 'launch', 'catixbot_description', 'gazebo.launch.py',
                    *launch_arguments)
        self.stand_up()

        print('Starting locomotion...', flush=True)
        self.launch('locomotion', 'ros2', 'launch', 'catix_kinematics', 'locomotion.launch.py',
                    'enable_cmd_vel:=true')
        self.wait(lambda: self.linear.service_is_ready() and self.angular.service_is_ready()
                  and self.node.count_subscribers('/cmd_vel') > 0, 'locomotion and keyboard adapter')
        self.keyboard = subprocess.Popen([
            'python3', '/usr/local/bin/catixbot-keyboard-control.py'
        ], start_new_session=True)
        try:
            self.wait(lambda: self.keyboard.poll() is not None, 'keyboard exit', timeout=float('inf'))
        except KeyboardInterrupt:
            stop_process(self.keyboard)
        # The adapter requests zero speed on publisher silence; keep both launches
        # alive until the stream of planned foot targets has ended and settled.
        print('Waiting for the robot to stop...', flush=True)
        end = self.clock + 1
        self.wait(lambda: self.clock >= end and
                  (self.last_target is None or self.clock >= self.last_target + 5), 'locomotion stop')
        if self.keyboard.returncode not in (0, -signal.SIGINT, 130):
            raise RuntimeError(f'Keyboard control exited with code {self.keyboard.returncode}')

    def close(self):
        if self.keyboard is not None:
            stop_process(self.keyboard)
        for _, process in reversed(self.launches):
            stop_process(process)
        self.node.destroy_node()


def stop_process(process):
    if process.poll() is not None:
        return
    for sig, timeout in ((signal.SIGINT, 10), (signal.SIGTERM, 5), (signal.SIGKILL, 5)):
        try:
            os.killpg(process.pid, sig)
            process.wait(timeout=timeout)
            return
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            continue


def main():
    terminal = termios.tcgetattr(sys.stdin)
    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    simulation = KeyboardSimulation()
    try:
        simulation.run(sys.argv[1:])
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError) as error:
        print(f'Error: {error}. See {simulation.logs} in the container (local .workspace/log).',
              file=sys.stderr)
        return 1
    finally:
        try:
            simulation.close()
        finally:
            termios.tcsetattr(sys.stdin, termios.TCSADRAIN, terminal)
            rclpy.shutdown()
    return 0


if __name__ == '__main__':
    sys.exit(main())

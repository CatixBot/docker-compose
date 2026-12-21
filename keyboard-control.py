"""Interactive CatixBot velocity commands for a Linux terminal."""

import math
import os
import select
import sys
import termios
import time
import tty


# Command speeds used in the Gazebo walking and turning acceptance tests.
WALK_SPEED = 0.05  # m/s
TURN_SPEED = 0.2  # rad/s
MOVES = {
    'i': ('Walk forward', 1, 0),
    ',': ('Walk backward', -1, 0),
    'j': ('Turn left', 0, 1),
    'l': ('Turn right', 0, -1),
}


class SpeedSettings:
    def __init__(self):
        self.percent = 100

    def adjust(self, step):
        if self.percent < 10 or (self.percent == 10 and step < 0):
            step = max(-1, min(1, step))
        self.percent = max(1, self.percent + step)

    def reset(self):
        self.percent = 100

    def command(self, key):
        _, linear, angular = MOVES.get(key, ('Stop', 0, 0))
        scale = self.percent / 100
        return linear * WALK_SPEED * scale, angular * TURN_SPEED * scale

    def describe(self):
        walk = self.command('i')[0]
        turn = self.command('j')[1]
        return (f'Speed level {self.percent}% | Walk {walk * 1000:.3f} mm/s | '
                f'Turn {math.degrees(turn):.3f} deg/s ({turn:.5f} rad/s)')


def display(message):
    # The terminal is in raw mode, so include the carriage return explicitly.
    print(message, end='\r\n', flush=True)


def main():
    import rclpy
    from geometry_msgs.msg import Twist
    from rcl_interfaces.msg import Log
    from rclpy.signals import SignalHandlerOptions

    fd = sys.stdin.fileno()
    terminal = termios.tcgetattr(fd)
    settings = SpeedSettings()
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = rclpy.create_node('catix_keyboard_control')
    publisher = node.create_publisher(Twist, '/cmd_vel', 10)
    active = (0.0, 0.0)
    last_key_time = 0.0
    last_warning = None
    last_warning_time = 0.0

    def warn(message):
        nonlocal last_warning, last_warning_time
        if message.name == 'cmd_vel_adapter' and message.level >= Log.WARN:
            now = time.monotonic()
            if message.msg != last_warning or now - last_warning_time >= 2:
                display(f'Robot: {message.msg}')
                last_warning = message.msg
                last_warning_time = now

    node.create_subscription(Log, '/rosout', warn, 10)

    def publish(command, name):
        nonlocal active
        message = Twist()
        message.linear.x, message.angular.z = command
        publisher.publish(message)
        if command != active:
            display(f'{name} | requested linear {command[0] * 1000:.3f} mm/s, '
                    f'angular {math.degrees(command[1]):.3f} deg/s')
        active = command

    try:
        print('CatixBot keyboard control\n'
              'Use an English keyboard layout with key repeat enabled.\n'
              'Hold one movement key:\n'
              '  i        Walk forward\n'
              '  ,        Walk backward\n'
              '  j / l    Turn left / right\n'
              '  k        Stop and return to stand (or release the key)\n'
              '  + / -    Speed level, 10 percentage points per step (1 below 10%)\n'
              '  r        Reset speed level to the tested starting speeds\n'
              '100% uses the verified walking and turning command speeds.\n'
              'The gait accelerates over one cycle. Turning uses alternating diagonal pairs.\n'
              'Ctrl+C: quit.\n', flush=True)
        print(settings.describe(), flush=True)
        print('Command: stopped (linear 0 mm/s, angular 0 deg/s)', flush=True)
        tty.setraw(fd)
        connected = None
        previous_key = None
        while rclpy.ok():
            rclpy.spin_once(node, timeout_sec=0)
            available = publisher.get_subscription_count() > 0
            if available != connected:
                display('Velocity adapter connected.' if available else 'Waiting for velocity adapter...')
                connected = available
            now = time.monotonic()
            if active != (0.0, 0.0) and (not connected or now - last_key_time >= 0.5):
                publish((0.0, 0.0), 'Stop requested')
            if not select.select([fd], [], [], 0.05)[0]:
                continue
            data = os.read(fd, 1)
            if data in (b'\x03', b''):
                break
            key = data.decode('ascii', errors='ignore')
            if key in ('+', '=', '-', 'r'):
                publish((0.0, 0.0), 'Stop requested')
                old_level = settings.percent
                if key == 'r':
                    settings.reset()
                else:
                    settings.adjust(-10 if key == '-' else 10)
                if settings.percent != old_level or key != previous_key:
                    display(settings.describe())
            elif key in MOVES and connected:
                publish(settings.command(key), MOVES[key][0])
                last_key_time = time.monotonic()
            else:
                publish((0.0, 0.0), 'Stop requested')
            previous_key = key
    except KeyboardInterrupt:
        pass
    finally:
        try:
            publish((0.0, 0.0), 'Stop requested')
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, terminal)
            node.destroy_node()
            rclpy.shutdown()


if __name__ == '__main__':
    main()

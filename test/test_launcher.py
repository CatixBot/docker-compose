"""Exercise launcher decisions without building images or contacting hardware."""
import json
import os
import pty
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / 'docker-compose'
        self.repo.mkdir()
        for name in ('run.sh', 'Dockerfile', 'container-entrypoint.sh', 'keyboard-simulation.py', 'keyboard-control.py', 'robot.launch.py', 'workspace.repos', '.dockerignore'):
            shutil.copy2(ROOT / name, self.repo / name)
        shutil.copytree(ROOT / 'dependencies', self.repo / 'dependencies')
        for package in ('Messages', 'node-servo-control/servo_node', '3d-printing-model/simulation',
                        'ServoCalibrationTool', 'KinematicsNode/ros2', 'KinematicsNode/msg'):
            path = self.root / package
            path.mkdir(parents=True)
            (path / 'package.xml').write_text('<package/>')
        (self.root / 'node-servo-control/servo_node/config').mkdir()
        (self.root / 'node-servo-control/servo_node/config/servos.yaml').write_text('servo_node: {}')
        (self.root / '3d-printing-model/LICENSE').write_text('fixture')
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        docker = self.bin / 'docker'
        docker.write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with open(os.environ['FAKE_LOG'], 'a') as log: log.write(json.dumps(args)+'\\n')
state = Path(os.environ['FAKE_STATE'])
if args[:2] == ['context', 'show']: print('default')
elif args[:2] == ['context', 'inspect']: print('unix:///var/run/docker.sock')
elif args[0] == 'info':
    if os.environ.get('FAKE_DOWN'): sys.exit(1)
    print('x86_64')
elif args[:2] == ['image', 'inspect']:
    if state.exists(): print(state.read_text())
    else: sys.exit(1)
elif args[:2] == ['buildx', 'build']:
    state.write_text(args[args.index('--label')+1].split('=',1)[1])
''')
        docker.chmod(0o755)
        # The fake daemon never performs privileged operations, so tests also run as root in CI.
        identity = self.bin / 'id'
        identity.write_text('#!/bin/sh\ncase "$1" in -u|-g) echo 1000;; *) exec /usr/bin/id "$@";; esac\n')
        identity.chmod(0o755)
        self.log = self.root / 'calls.jsonl'
        self.env = dict(os.environ, PATH=str(self.bin)+':'+os.environ['PATH'],
                        FAKE_LOG=str(self.log), FAKE_STATE=str(self.root/'image'), DISPLAY='')
        self.env.pop('DOCKER_HOST', None)
        self.env.pop('DOCKER_CONTEXT', None)

    def run_launcher(self, *args, **env):
        return subprocess.run(['bash', str(self.repo/'run.sh'), *args], env=dict(self.env, **env),
                              capture_output=True, text=True)

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def test_headless_sim_reuses_dev_image_and_mounts_only_selected_packages(self):
        result = self.run_launcher('sim', '--headless')
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls()
        self.assertIn('dev', next(c for c in calls if c[:2] == ['buildx', 'build']))
        prepare = next(c for c in calls if '--prepare-workspace' in c)
        self.assertEqual(prepare[-3:], ['Messages', 'node-servo-control', '3d-printing-model'])
        self.assertIn('readonly', ' '.join(prepare))
        runtime = calls[-1]
        self.assertEqual(runtime[-3:], ['catixbot:dev-amd64', '--run', 'gui:=false'])
        self.assertNotIn('--device', runtime)
        self.assertNotIn('--privileged', runtime)
        self.assertNotIn('DISPLAY', ' '.join(runtime))
        self.assertNotIn('/workspace/src/catix_kinematics', ' '.join(runtime))

    def test_keyboard_simulation_uses_local_discovery_and_mounts_kinematics(self):
        master, slave = pty.openpty()
        try:
            result = subprocess.run(['bash', str(self.repo/'run.sh'), 'sim', '--headless', '--keyboard'],
                                    env=self.env, stdin=slave, stdout=slave, stderr=subprocess.PIPE,
                                    text=True, timeout=20)
        finally:
            os.close(slave)
            os.close(master)
        self.assertEqual(result.returncode, 0, result.stderr)
        prepare = next(c for c in self.calls() if '--prepare-workspace' in c)
        self.assertEqual(prepare[-4:], ['Messages', 'node-servo-control', '3d-printing-model', 'KinematicsNode'])
        runtime = self.calls()[-1]
        self.assertIn('ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST', runtime)
        self.assertIn('/workspace/src/catix_kinematics', ' '.join(runtime))
        self.assertEqual(runtime[-4:], ['catixbot:dev-amd64', '--run', '--keyboard', 'gui:=false'])

    def test_keyboard_simulation_requires_terminal(self):
        result = self.run_launcher('sim', '--headless', '--keyboard')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('interactive terminal', result.stderr)
        self.assertEqual(self.calls(), [])

    def test_keyboard_client_uses_lightweight_image(self):
        master, slave = pty.openpty()
        try:
            result = subprocess.run(['bash', str(self.repo/'run.sh'), 'keyboard'], env=self.env,
                                    stdin=slave, stdout=slave, stderr=subprocess.PIPE,
                                    text=True, timeout=20)
        finally:
            os.close(slave)
            os.close(master)
        self.assertEqual(result.returncode, 0, result.stderr)
        prepare = next(c for c in self.calls() if '--prepare-workspace' in c)
        self.assertEqual(prepare[-1:], ['Messages'])
        runtime = self.calls()[-1]
        self.assertEqual(runtime[-4:], ['catixbot:client-amd64', '--run', 'python3',
                                       '/usr/local/bin/catixbot-keyboard-control.py'])
        self.assertNotIn('--device', runtime)

    def test_dev_mounts_ros2_kinematics_and_shared_messages(self):
        result = self.run_launcher('dev', 'colcon', 'list')
        self.assertEqual(result.returncode, 0, result.stderr)
        prepare = next(c for c in self.calls() if '--prepare-workspace' in c)
        self.assertEqual(prepare[prepare.index('--prepare-workspace')+1:],
                         ['Messages', 'node-servo-control', '3d-printing-model',
                          'KinematicsNode', 'ServoCalibrationTool'])
        runtime = self.calls()[-1]
        self.assertIn(f'type=bind,source={self.root}/KinematicsNode/ros2,target=/workspace/src/catix_kinematics', runtime)
        self.assertIn(f'type=bind,source={self.root}/Messages,target=/workspace/src/catix_messages', runtime)
        self.assertNotIn('KinematicsNode/msg', ' '.join(runtime))
        self.assertNotIn(f'source={self.root}/KinematicsNode,target=', ' '.join(runtime))
        self.assertEqual(runtime[-2:], ['colcon', 'list'])

    def test_client_has_messages_without_cloning_model_or_servo_sources(self):
        result = self.run_launcher('client', 'ros2', 'interface', 'show', 'catix_messages/msg/ServoState')
        self.assertEqual(result.returncode, 0, result.stderr)
        prepare = next(c for c in self.calls() if '--prepare-workspace' in c)
        self.assertEqual(prepare[prepare.index('--prepare-workspace')+1:], ['Messages'])
        runtime = self.calls()[-1]
        self.assertIn('catixbot:client-amd64', runtime)
        self.assertIn('/.workspace/client/install', ' '.join(runtime))
        self.assertNotIn('/workspace/src/servo_node', ' '.join(runtime))
        self.assertNotIn('/workspace/src/catix_kinematics', ' '.join(runtime))
        self.assertEqual(runtime[-4:], ['ros2', 'interface', 'show', 'catix_messages/msg/ServoState'])

    def test_manifest_update_does_not_rebuild_image_or_change_checkout(self):
        local = self.root/'Messages/local-edit.txt'
        local.write_text('keep my work')
        self.assertEqual(self.run_launcher('client', 'true').returncode, 0)
        with (self.repo/'workspace.repos').open('a') as manifest:
            manifest.write('\n# source revision changed\n')
        self.assertEqual(self.run_launcher('client', 'true').returncode, 0)
        builds = [c for c in self.calls() if c[:2] == ['buildx', 'build']]
        self.assertEqual(len(builds), 1)
        self.assertEqual(local.read_text(), 'keep my work')

    def test_remote_docker_is_rejected_before_build_or_source_import(self):
        result = self.run_launcher('client', DOCKER_HOST='ssh://catix@robot')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('connect over SSH first', result.stderr)
        self.assertEqual(self.calls(), [])

    def test_missing_display_has_actionable_headless_option(self):
        result = self.run_launcher('sim')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('--headless', result.stderr)
        self.assertFalse(any(c[:2] == ['buildx', 'build'] for c in self.calls()))

    @unittest.skipUnless(Path('/tmp/.X11-unix').is_dir(), 'requires an X11 socket directory')
    def test_servo_calibration_needs_only_tool_and_messages(self):
        result = self.run_launcher('calibrate-servos', DISPLAY=':0')
        self.assertEqual(result.returncode, 0, result.stderr)
        prepare = next(c for c in self.calls() if '--prepare-workspace' in c)
        self.assertEqual(prepare[prepare.index('--prepare-workspace')+1:],
                         ['Messages', 'ServoCalibrationTool'])
        runtime = self.calls()[-1]
        self.assertIn('/workspace/src/servo_calibration_tool', ' '.join(runtime))
        self.assertNotIn('/workspace/src/catixbot_description', ' '.join(runtime))
        self.assertNotIn('/workspace/src/servo_node', ' '.join(runtime))
        self.assertIn('catixbot:dev-amd64', runtime)
        self.assertNotIn('--device', runtime)
        self.assertIn('CATIXBOT_MODE=calibrate-servos', runtime)

    def test_old_preview_command_does_not_open_the_hardware_tool(self):
        result = self.run_launcher('calibrate')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('inspect_range:=true', result.stderr)
        self.assertEqual(self.calls(), [])

    def test_daemon_error_does_not_attempt_a_build(self):
        result = self.run_launcher('client', FAKE_DOWN='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Docker group access', result.stderr)
        self.assertFalse(any(c[:2] == ['buildx', 'build'] for c in self.calls()))

    @unittest.skipUnless(Path('/dev/i2c-1').is_char_device(), 'requires an I2C device or a harmless /dev/null fixture')
    def test_robot_mounts_persistent_calibration_and_readonly_override(self):
        config = self.root/'calibration with spaces.yaml'
        config.write_text('servo_node: {}')
        result = self.run_launcher('robot', '--config', str(config))
        self.assertEqual(result.returncode, 0, result.stderr)
        prepare = next(c for c in self.calls() if '--prepare-workspace' in c)
        self.assertEqual(prepare[prepare.index('--prepare-workspace')+1:], ['Messages', 'node-servo-control'])
        runtime = self.calls()[-1]
        self.assertEqual(runtime[runtime.index('--device')+1], '/dev/i2c-1:/dev/i2c-1')
        self.assertIn('--group-add', runtime)
        self.assertIn('source='+str(config)+',target=/config/servo.yaml,readonly', ' '.join(runtime))
        self.assertIn(f'type=bind,source={self.repo / "calibration"},target=/calibration', runtime)
        self.assertEqual(runtime[-4:], ['catixbot:client-amd64', '--run', '--params-file', '/config/servo.yaml'])
        self.assertNotIn('--privileged', runtime)
        self.assertNotIn('/workspace/src/catixbot_description', ' '.join(runtime))

    @unittest.skipUnless(Path('/dev/i2c-1').is_char_device(), 'requires an I2C device or a harmless /dev/null fixture')
    def test_robot_locomotion_uses_client_image_with_all_control_packages(self):
        config = self.root/'calibration.yaml'
        config.write_text('servo_node: {}')
        result = self.run_launcher('robot', '--config', str(config), '--locomotion')
        self.assertEqual(result.returncode, 0, result.stderr)
        prepare = next(c for c in self.calls() if '--prepare-workspace' in c)
        self.assertEqual(prepare[-4:], ['Messages', 'node-servo-control', '3d-printing-model', 'KinematicsNode'])
        runtime = self.calls()[-1]
        self.assertEqual(runtime[-4:], ['catixbot:client-amd64', '--run', '--locomotion', 'config:=/config/servo.yaml'])
        self.assertIn('/workspace/src/catix_kinematics', ' '.join(runtime))
        self.assertIn('/workspace/src/catixbot_description', ' '.join(runtime))
        self.assertIn('/workspace/src/LICENSE,readonly', ' '.join(runtime))
        self.assertIn('--device', runtime)
        self.assertNotIn('DISPLAY', ' '.join(runtime))
        self.assertNotIn('--privileged', runtime)

    @unittest.skipIf(Path('/dev/i2c-1').is_char_device(), 'requires a host without I2C')
    def test_missing_i2c_is_reported_before_building_or_downloading(self):
        result = self.run_launcher('robot')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Enable I2C', result.stderr)
        self.assertFalse(any(c[:2] == ['buildx', 'build'] for c in self.calls()))

    def test_invalid_options_do_not_contact_docker(self):
        result = self.run_launcher('robot', '--config')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Usage:', result.stderr)
        self.assertEqual(self.calls(), [])


if __name__ == '__main__':
    unittest.main()

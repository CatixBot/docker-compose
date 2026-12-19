#!/bin/bash
set -e

if [[ ${1:-} == --prepare-workspace ]]; then
    shift
    # The manifest is supplied at runtime so source updates do not rebuild images.
    exec python3 - "$@" <<'PY'
from pathlib import Path
import subprocess
import sys
import yaml

root = Path('/sources')
manifest = yaml.safe_load(Path('/config/workspace.repos').read_text())['repositories']
missing = {}
for name in sys.argv[1:]:
    if name not in manifest or Path(name).is_absolute() or '..' in Path(name).parts:
        sys.exit('Unknown workspace repository: ' + name)
    if not (root / name).exists():
        missing[name] = manifest[name]
if missing:
    subprocess.run(['vcs', 'import', str(root), '--skip-existing'],
                   input=yaml.safe_dump({'repositories': missing}).encode(), check=True)

if 'node-servo-control' in sys.argv[1:]:
    servo_repo = root / 'node-servo-control'
    # Messages are imported separately. Only initialize the drivers used by the build.
    drivers = {
        'servo_node/src/lib/i2c': 'src/I2C.cpp',
        'servo_node/src/lib/pca_9685': 'src/PCA9685.cpp',
    }
    missing_drivers = [path for path, source in drivers.items()
                       if not (servo_repo / path / source).is_file()
                       and not (servo_repo / path / '.git').exists()]
    if missing_drivers:
        subprocess.run(['git', 'submodule', 'update', '--init', '--', *missing_drivers],
                       cwd=servo_repo, check=True)
PY
fi

# The launcher supplies a marker even when there is no user command.
[[ ${1:-} != --run ]] || shift

# shellcheck source=/dev/null
source /opt/ros/jazzy/setup.bash
architecture=$(dpkg --print-architecture)
overlay="/workspace/install/${architecture}/setup.bash"
load_workspace() {
    if [[ -f $overlay ]]; then
        # shellcheck source=/dev/null
        source "$overlay"
    fi
}
case "${CATIXBOT_MODE:-dev}" in
    sim)
        if [[ ${1:-} == --keyboard ]]; then
            shift
            colcon build --packages-up-to catix_kinematics >&2
            load_workspace
            exec python3 /usr/local/bin/catixbot-keyboard-simulation.py "$@"
        fi
        colcon build --packages-up-to catixbot_description >&2
        load_workspace
        exec ros2 launch catixbot_description gazebo.launch.py "$@" ;;
    calibrate-servos)
        colcon build --packages-up-to servo_calibration_tool >&2
        load_workspace
        exec ros2 run servo_calibration_tool servo_calibration_tool ;;
    client|robot)
        # A Pi 3B has 1 GB RAM: build only its packages, one compiler at a time.
        export CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1
        package=catix_messages
        if [[ $CATIXBOT_MODE == robot ]]; then
            package=servo_node
            if [[ ${1:-} == --locomotion ]]; then
                shift
                package=catix_kinematics
            fi
        fi
        colcon build --packages-up-to "$package" --cmake-args -DBUILD_TESTING=OFF >&2
        load_workspace
        if [[ $CATIXBOT_MODE == robot ]]; then
            calibration=/calibration/servo-calibration.yaml
            if [[ $package == catix_kinematics ]]; then
                exec ros2 launch /usr/local/share/catixbot/robot.launch.py "$@" \
                    backend:=hardware calibration_file:="$calibration"
            fi
            config="$(ros2 pkg prefix servo_node)/share/servo_node/config/servos.yaml"
            if [[ $# -eq 0 && -f $calibration ]]; then
                set -- --params-file "$calibration"
            fi
            exec ros2 run servo_node ServoNode --ros-args --params-file "$config" "$@" \
                -p backend:=hardware -p use_sim_time:=false -p calibration_file:="$calibration"
        fi ;;
    dev) load_workspace ;;
    *) echo "Unknown CATIXBOT_MODE: $CATIXBOT_MODE" >&2; exit 1 ;;
esac
if [[ $# -eq 0 ]]; then set -- bash; fi
exec "$@"

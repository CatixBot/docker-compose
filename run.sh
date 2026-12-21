#!/bin/bash
set -euo pipefail

fail() { echo "Error: $*" >&2; exit 1; }
usage() {
    cat <<'HELP'
Usage: ./run.sh [dev|client] [COMMAND [ARG...]]
       ./run.sh sim [--headless] [--keyboard]
       ./run.sh keyboard
       ./run.sh calibrate-servos
       ./run.sh robot [--locomotion] [--config FILE]
  dev     Development shell or command, with the full simulation workspace.
  client  ROS command shell or command, with the shared message types.
  sim     Build the workspace and start Gazebo using the dev image.
          --keyboard also starts locomotion and keyboard control.
  keyboard  Send walking and turning commands from the workstation.
  calibrate-servos  Open the calibration window for physical servos.
  robot   Build and start the servo node using the client image and local I2C.
          --locomotion also starts kinematics, locomotion and the velocity adapter.
HELP
}
mode=${1:-dev}
case "$mode" in
    dev|client|sim|robot|calibrate-servos) [[ $# -eq 0 ]] || shift ;;
    keyboard)
        [[ $# -eq 1 ]] || fail 'Usage: ./run.sh keyboard'
        [[ -t 0 && -t 1 ]] || fail 'Keyboard control needs an interactive terminal.'
        mode=client
        set -- python3 /usr/local/bin/catixbot-keyboard-control.py ;;
    calibrate)
        if [[ $# -eq 2 && $2 == mode:=hardware ]]; then
            mode=calibrate-servos
            shift 2
        else
            fail 'Use ./run.sh dev ros2 launch catixbot_description display.launch.py inspect_range:=true for the model, or ./run.sh calibrate-servos for the robot.'
        fi ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; fail "Unknown mode: $mode" ;;
esac

headless=false
keyboard=false
locomotion=false
config=
case "$mode" in
    sim)
        while [[ $# -gt 0 ]]; do
            case "$1" in
                --headless) headless=true ;;
                --keyboard) keyboard=true ;;
                *) fail 'Usage: ./run.sh sim [--headless] [--keyboard]' ;;
            esac
            shift
        done
        if $keyboard; then
            [[ -t 0 && -t 1 ]] || fail 'Keyboard control needs an interactive terminal.'
        fi ;;
    robot)
        while [[ $# -gt 0 ]]; do
            case "$1" in
                --locomotion) locomotion=true; shift ;;
                --config)
                    [[ $# -ge 2 && -n $2 ]] || fail 'Usage: ./run.sh robot [--locomotion] [--config FILE]'
                    config=$2; shift 2 ;;
                *) fail 'Usage: ./run.sh robot [--locomotion] [--config FILE]' ;;
            esac
        done ;;
    calibrate-servos)
        [[ $# -eq 0 ]] || fail 'Usage: ./run.sh calibrate-servos' ;;
esac
[[ $(id -u) -ne 0 ]] || fail 'Run without sudo, after completing the Docker setup.'
command -v docker >/dev/null || fail 'Install Docker using the getting-started-guide first.'

# Bind mounts and devices belong to the machine running this script.
endpoint=${DOCKER_HOST:-}
if [[ -n ${DOCKER_CONTEXT:-} || -z $endpoint ]]; then
    context=${DOCKER_CONTEXT:-$(docker context show)}
    endpoint=$(docker context inspect "$context" --format '{{.Endpoints.docker.Host}}')
fi
[[ $endpoint == unix://* ]] || fail 'The selected Docker endpoint is remote. Select a local Docker context, or connect over SSH first and run on the Pi.'
if ! architecture=$(docker info --format '{{.Architecture}}'); then
    fail 'Cannot reach Docker. Check that it is running and that your login has Docker group access.'
fi
case "$architecture" in
    x86_64|amd64) architecture=amd64 ;;
    aarch64|arm64) architecture=arm64 ;;
    *) fail "Unsupported Docker architecture: $architecture" ;;
esac

if [[ $mode == sim && $headless == false ]]; then
    [[ ${DISPLAY:-} == :* && -d /tmp/.X11-unix ]] || \
        fail 'No local Linux display found. Run ./run.sh sim --headless or use a desktop terminal.'
fi
if [[ $mode == calibrate-servos ]]; then
    [[ ${DISPLAY:-} == :* && -d /tmp/.X11-unix ]] || \
        fail 'ServoCalibrationTool needs a local Linux desktop with X11 or XWayland.'
fi
runtime=()
[[ $mode != sim ]] || runtime+=(--name "catixbot-sim-${ROS_DOMAIN_ID:-62}")
if $keyboard; then
    runtime+=(--env ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST)
fi
if [[ $mode == robot ]]; then
    [[ -c /dev/i2c-1 ]] || fail 'I2C is unavailable. Enable I2C on the Pi and reboot before running the robot.'
    [[ -r /dev/i2c-1 && -w /dev/i2c-1 ]] || \
        fail 'No access to /dev/i2c-1. Add your user to the i2c group and start a new login session.'
    runtime+=(--name catixbot-robot --device /dev/i2c-1:/dev/i2c-1 --group-add "$(stat -c '%g' /dev/i2c-1)")
    if [[ -n $config ]]; then
        [[ -f $config && -r $config ]] || fail "Cannot read servo configuration: $config"
        runtime+=(--mount "type=bind,source=$(realpath -- "$config"),target=/config/servo.yaml,readonly")
        if $locomotion; then
            set -- config:=/config/servo.yaml
        else
            set -- --params-file /config/servo.yaml
        fi
    fi
fi

directory=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repositories=$(dirname -- "$directory")
if [[ $mode == robot ]]; then
    mkdir -p "$directory/calibration"
    runtime+=(--mount "type=bind,source=$directory/calibration,target=/calibration")
fi
variant=client
[[ $mode == dev || $mode == sim || $mode == calibrate-servos ]] && variant=dev
image="catixbot:${variant}-${architecture}"
signature=$(
    cd -- "$directory"
    { sha256sum Dockerfile container-entrypoint.sh keyboard-simulation.py keyboard-control.py robot.launch.py dependencies/package.xml .dockerignore;
      id -u; id -g; } | sha256sum
)
signature=${signature%% *}
installed=$(docker image inspect --format '{{ index .Config.Labels "org.catixbot.inputs" }}' "$image" 2>/dev/null || true)
if [[ $installed != "$signature" ]]; then
    docker buildx version >/dev/null 2>&1 || fail 'Docker Buildx is missing. Run the Docker setup first.'
    docker buildx build --load --platform "linux/${architecture}" --target "$variant" \
        --build-arg "USER_UID=$(id -u)" --build-arg "USER_GID=$(id -g)" \
        --label "org.catixbot.inputs=${signature}" --tag "$image" "$directory"
fi

# Select ROS packages explicitly: whole repositories may contain duplicate packages.
package_sources=(Messages)
package_names=(catix_messages)
if [[ $mode == dev || $mode == sim || $mode == robot ]]; then
    package_sources+=(node-servo-control/servo_node)
    package_names+=(servo_node)
fi
if [[ $mode == dev || $mode == sim ]] || $locomotion; then
    package_sources+=(3d-printing-model/simulation)
    package_names+=(catixbot_description)
fi
if [[ $mode == dev ]] || $keyboard || $locomotion; then
    package_sources+=(KinematicsNode/ros2)
    package_names+=(catix_kinematics)
fi
if [[ $mode == calibrate-servos || ( $mode == dev && -f $repositories/ServoCalibrationTool/package.xml ) ]]; then
    package_sources+=(ServoCalibrationTool)
    package_names+=(servo_calibration_tool)
fi
wanted=()
for source in "${package_sources[@]}"; do wanted+=("${source%%/*}"); done
docker run --rm --init \
    --mount "type=bind,source=${repositories},target=/sources" \
    --mount "type=bind,source=${directory}/workspace.repos,target=/config/workspace.repos,readonly" \
    "$image" --prepare-workspace "${wanted[@]}" >&2

mounts=()
for i in "${!package_sources[@]}"; do
    source=${repositories}/${package_sources[i]}
    [[ -f $source/package.xml ]] || fail "ROS package not found: $source"
    if [[ ${package_names[i]} == servo_node && ! -f $source/config/servos.yaml ]]; then
        fail 'node-servo-control needs the ROS 2 migration; use the updated checkout.'
    fi
    mounts+=(--mount "type=bind,source=${source},target=/workspace/src/${package_names[i]}")
done
if [[ $mode == dev || $mode == sim ]] || $locomotion; then
    mounts+=(--mount "type=bind,source=${repositories}/3d-printing-model/LICENSE,target=/workspace/src/LICENSE,readonly")
fi
# Keep the lightweight build separate from the dev build, including CMake options.
workspace=$directory/.workspace
[[ $variant == client ]] && workspace+=/client
for path in build install log; do
    mkdir -p "$workspace/$path/$architecture"
    mounts+=(--mount "type=bind,source=${workspace}/${path},target=/workspace/${path}")
done
if [[ $variant == dev && $headless == false && ${DISPLAY:-} == :* && -d /tmp/.X11-unix ]]; then
    mounts+=(--env "DISPLAY=$DISPLAY"
        --mount type=bind,source=/tmp/.X11-unix,target=/tmp/.X11-unix,readonly)
    authority=${XAUTHORITY:-$HOME/.Xauthority}
    if [[ -f $authority && -r $authority ]]; then
        mounts+=(--env XAUTHORITY=/tmp/catixbot.xauthority
            --mount "type=bind,source=${authority},target=/tmp/catixbot.xauthority,readonly")
    fi
fi
if [[ $mode == sim ]]; then
    if $headless; then set -- gui:=false; else set -- gui:=true; fi
    if $keyboard; then set -- --keyboard "$@"; fi
fi
if $locomotion; then set -- --locomotion "$@"; fi
terminal=(-i)
if [[ -t 0 && -t 1 ]]; then terminal+=(-t); fi
exec docker run --rm --init "${terminal[@]}" --network host \
    --env "CATIXBOT_MODE=$mode" --env "ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-62}" \
    --env "GZ_PARTITION=${GZ_PARTITION:-catixbot-${ROS_DOMAIN_ID:-62}}" \
    "${mounts[@]}" "${runtime[@]}" "$image" --run "$@"

#!/bin/bash
set -euo pipefail

fail() { echo "Error: $*" >&2; exit 1; }
mode=${1:-dev}
case "$mode" in
    dev|client) [[ $# -eq 0 ]] || shift ;;
    -h|--help)
        echo 'Usage: ./run.sh [dev|client] [COMMAND [ARG...]]'
        echo 'Builds the image and opens a ROS 2 shell, or runs COMMAND.'
        exit 0 ;;
    *) fail 'Choose dev or client. See ./run.sh --help.' ;;
esac
[[ $(id -u) -ne 0 ]] || fail 'Run without sudo, after completing the Docker setup.'
command -v docker >/dev/null || fail 'Install Docker using the getting-started-guide first.'

directory=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
repositories=$(dirname -- "$directory")
architecture=$(docker info --format '{{.Architecture}}')
case "$architecture" in
    x86_64|amd64) architecture=amd64 ;;
    aarch64|arm64) architecture=arm64 ;;
    *) fail "Unsupported Docker architecture: $architecture" ;;
esac
image="catixbot:${mode}-${architecture}"
signature=$(
    cd -- "$directory"
    { sha256sum Dockerfile container-entrypoint.sh dependencies/package.xml workspace.repos .dockerignore;
      id -u; id -g; } | sha256sum
)
signature=${signature%% *}
installed=$(docker image inspect --format '{{ index .Config.Labels "org.catixbot.inputs" }}' "$image" 2>/dev/null || true)
if [[ $installed != "$signature" ]]; then
    docker buildx build --load --platform "linux/${architecture}" --target "$mode" \
        --build-arg "USER_UID=$(id -u)" --build-arg "USER_GID=$(id -g)" \
        --label "org.catixbot.inputs=${signature}" --tag "$image" "$directory"
fi

mounts=()
if [[ $mode == dev ]]; then
    # Reuse the developer's checkout without resetting its branch or edits.
    if [[ ! -e $repositories/3d-printing-model ]]; then
        docker run --rm --init --mount "type=bind,source=${repositories},target=/sources" \
            "$image" vcs import /sources --input /opt/catixbot/workspace.repos --skip-existing
    fi
    [[ -d $repositories/3d-printing-model/simulation ]] || \
        fail "Expected model sources at $repositories/3d-printing-model/simulation."
    mounts+=(--mount "type=bind,source=${repositories}/3d-printing-model/simulation,target=/workspace/src")
    mounts+=(--mount "type=bind,source=${repositories}/3d-printing-model/LICENSE,target=/workspace/LICENSE,readonly")
    for path in build install log; do
        mkdir -p "$directory/.workspace/$path/$architecture"
        mounts+=(--mount "type=bind,source=${directory}/.workspace/${path},target=/workspace/${path}")
    done
    # Share the local Linux X11/XWayland display for RViz and joint sliders.
    if [[ ${DISPLAY:-} == :* && -d /tmp/.X11-unix ]]; then
        mounts+=(--env "DISPLAY=$DISPLAY"
            --mount type=bind,source=/tmp/.X11-unix,target=/tmp/.X11-unix,readonly)
        authority=${XAUTHORITY:-$HOME/.Xauthority}
        if [[ -f $authority && -r $authority ]]; then
            mounts+=(--env XAUTHORITY=/tmp/catixbot.xauthority
                --mount "type=bind,source=${authority},target=/tmp/catixbot.xauthority,readonly")
        fi
    fi
fi

terminal=(-i)
if [[ -t 0 && -t 1 ]]; then terminal+=(-t); fi
[[ $# -gt 0 ]] || set -- bash
exec docker run --rm --init "${terminal[@]}" --network host \
    --env "ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-62}" "${mounts[@]}" "$image" "$@"

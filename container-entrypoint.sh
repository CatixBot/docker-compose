#!/bin/bash
set -e

# ROS setup scripts must also work in a new workspace without an overlay.
# shellcheck source=/dev/null
source /opt/ros/jazzy/setup.bash
architecture=$(dpkg --print-architecture)
overlay="/workspace/install/${architecture}/setup.bash"
if [[ -f $overlay ]]; then
    # shellcheck source=/dev/null
    source "$overlay"
fi

if [[ $# -eq 0 ]]; then set -- bash; fi
exec "$@"

# CatixBot environment

[Install Docker](https://github.com/CatixBot/getting-started-guide#install-docker)
on each machine first. Commands below run in the workstation terminal or the
Pi's SSH terminal, outside containers.

For the first run, download this repository:

```bash
mkdir -p ~/CatixBot
cd ~/CatixBot
git clone https://github.com/CatixBot/docker-compose.git
cd docker-compose
```

For later sessions, open the existing `docker-compose` directory.

## On your workstation

Start the simulation with keyboard control:

```bash
./run.sh sim --keyboard
```

The script prepares the development image, downloads missing project sources,
builds the packages, opens Gazebo and waits for the robot to stand. The first
run takes longer because it prepares the environment.
Follow the [keyboard instructions](https://github.com/CatixBot/getting-started-guide#run-the-simulation)
for the keys. Press `Ctrl+C` to close the simulation. Add `--headless` to run
physics without a window.

For individual joint commands, run `./run.sh sim` and follow the
[servo instructions](https://github.com/CatixBot/node-servo-control#usage).
For the RViz viewer with joint sliders, follow the
[model preview instructions](https://github.com/CatixBot/3d-printing-model#ros-2-model-preview).

### Locomotion

For manual speed commands, follow the [locomotion instructions](https://github.com/CatixBot/KinematicsNode#run-locomotion).
To control an already running locomotion stack with its velocity adapter
enabled, start `./run.sh keyboard` in a separate terminal. For physical
locomotion, use the Raspberry Pi's [robot mode](#on-the-robot).

## On the robot

[Connect to the Pi over SSH](https://github.com/CatixBot/getting-started-guide#connect-to-the-robot),
download this repository as shown above, then start the servo node in its SSH terminal:

```bash
./run.sh robot
```

This builds the servo software and gives it access to the I2C bus on the Pi.
Follow the [calibration instructions](https://github.com/CatixBot/ServoCalibrationTool#servocalibrationtool)
from your workstation. The **Save on robot** button writes the calibration to
`calibration/servo-calibration.yaml` in the Pi's `docker-compose` directory.
The robot loads this file when started again.

After calibration, stop the servo node with `Ctrl+C` and start the complete
robot control stack on the Pi.

```bash
./run.sh robot --locomotion
```

This starts the servo node, kinematics, locomotion and velocity adapter on the
Pi without installing the simulator. The workstation sends velocity commands.

Follow the [hardware workflow](https://github.com/CatixBot/getting-started-guide#start-locomotion)
for checking the calibration, standing and keyboard control. Stop locomotion
and support the body before pressing `Ctrl+C` in the Pi's terminal to stop the stack.

If workstation commands cannot reach the robot, run `./run.sh client ros2 node list`
in the workstation's `docker-compose` directory. If `/servo_node` is missing,
check that the robot control stack is running on the Pi and both machines are on the
same local network and ROS domain.

<details>
<summary>Calibration files and network testing</summary>

After all eight servos have been calibrated, the **Save on robot** button calls
the following service. You can also call it from a second terminal on the Pi:

```bash
./run.sh client ros2 service call /servo_node/save_calibration std_srvs/srv/Trigger '{}'
```

Use `./run.sh robot --config servo-calibration.yaml` or
`./run.sh robot --locomotion --config servo-calibration.yaml` to load a different
calibration file. Saving through the service still writes to
`calibration/servo-calibration.yaml`.

To check communication with the Pi using the simulation, stop the physical
robot and start `./run.sh sim` on the workstation. Run this from the Pi's
`docker-compose` directory, using the same ROS domain on both machines:

```bash
./run.sh client ros2 topic pub --once --keep-alive 3 /Catix/Servo \
  catix_messages/msg/ServoState "{servo_index: 0, rotate_angle: 0.03}"
```

This moves one simulated joint by 0.03 radians. Run the same command with `0.0`
to return it to zero.

</details>

## Docker setup and troubleshooting

<details>
<summary>If Docker does not start</summary>

On the machine where Docker failed to start, check the `docker` service.

```bash
systemctl status docker
```

If `docker` has failed, view its logs.

```bash
journalctl -fu docker
```

</details>

<details>
<summary>Installation options</summary>

From the `getting-started-guide` directory, run `sudo ./setup.sh --check` to verify
an existing installation without changing it. The check reports the Docker,
Compose and Buildx versions and checks that TCP port 2375 is closed.
If you run `setup.sh` from a root shell on the Raspberry Pi, specify the
robot account with `./setup.sh --user catix`.

On the Raspberry Pi, you can also refresh Docker group permissions with
`sudo reboot`. Reconnect over SSH when the Raspberry Pi is ready.

</details>

<details>
<summary>Manage Docker from your workstation</summary>

Use a Docker SSH context to inspect the Pi's containers from your workstation.
After installing Docker on the workstation and the Raspberry Pi, run the
commands below in the workstation terminal. Replace `01` with your robot's
serial number in the hostname and Docker context name.

If you do not have an SSH key yet, create one with `ssh-keygen -t ed25519`
before the following commands. The key lets Docker connect over SSH without
asking for a password each time.

```bash
ssh-copy-id catix@catix-01.local
docker context create catix-01 --docker host=ssh://catix@catix-01.local
docker --context catix-01 info --format '{{.Name}}'
docker --context catix-01 ps
```

Password login remains available. No Docker TCP port is needed.

</details>

### Set up VS Code (optional)

Use VS Code to edit project files and manage containers. You can open local
checkouts on your workstation or connect to the Pi to work with its files.

1. Install the latest version of [VS Code](https://code.visualstudio.com/)
2. To edit files on the Pi over SSH, add the [Remote Development](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.vscode-remote-extensionpack) extension set
3. To manage containers in VS Code, add the [Docker](https://marketplace.visualstudio.com/items?itemName=ms-azuretools.vscode-docker) extension
4. When working on the Pi, connect using [Remote-SSH](https://code.visualstudio.com/docs/remote/ssh).
   Use the Remote-SSH terminal to run Docker commands on the Raspberry Pi.
   Install the Docker extension in the Remote-SSH workspace.
5. Open the Docker view to manage images and containers on the Raspberry Pi.

## Development and command shells

| Command | Purpose |
| --- | --- |
| `./run.sh dev` | Development shell with model, servo and locomotion sources and ROS tools |
| `./run.sh calibrate-servos` | Calibrate the physical servos from the workstation |
| `./run.sh client` | Command shell with shared message types, without Gazebo |
| `./run.sh dev COMMAND ...` | Run a development command, such as `colcon build` |
| `./run.sh client COMMAND ...` | Run a ROS command and exit |

Type `exit` to leave a shell. `sim` uses the same image as `dev`; `robot` uses
the same image as `client`.

<details>
<summary>Sources, builds and networking</summary>

Missing repositories are downloaded from [workspace.repos](workspace.repos).
Existing checkouts keep their branches and edits. The workspace includes only
the packages needed for each command. `calibrate-servos` includes the
calibration tool and shared messages.
Edit these sources on the host; they are mounted under `/workspace/src`.

Build results stay in `.workspace/`, separated by architecture and environment.
The lightweight environment builds one compiler job at a time to limit memory use.
Source revision changes do not rebuild the environment image.

Both machines use ROS domain `62` by default. To change it, set `ROS_DOMAIN_ID`
to the same value when running the launcher on each machine.
`sim --keyboard` keeps ROS discovery local to the workstation, allowing the
automatic standing command to reach only local simulation nodes. Gazebo and
locomotion logs are stored in `.workspace/log/keyboard-sim-*`.
The script uses the local Docker daemon; run it over SSH on the Pi when needed.
Docker SSH contexts can still be used to inspect its containers remotely.

</details>

<details>
<summary>Launcher tests</summary>

[The tests](test/) check which sources, files and devices `run.sh` passes to
Docker and the keyboard command presets. They run on the host with Python 3 and
use a stand-in for Docker.

```bash
python3 -m unittest discover -s test
```

Tests that rely on a particular display or I2C device state skip when that
condition is absent.

</details>

<details>
<summary>ROS 2 package tests</summary>

For example, build and test `catix_kinematics` in the development container:

```bash
./run.sh dev colcon build --packages-up-to catix_kinematics --cmake-args -DBUILD_TESTING=ON
./run.sh dev bash -c 'ctest --test-dir build/$(dpkg --print-architecture)/catix_kinematics --output-on-failure'
```

Build results are separated by architecture, so the test command uses the
directory for the current machine. Stop any running simulation before running
package tests.

</details>

<details>
<summary>Camera streaming and calibration (ROS 2 Foxy)</summary>

The camera Compose files require ROS 2 Foxy and a camera source providing
`raspicam2`. The current `node-monocular-camera` repository provides the ROS 1
package `raspicam_node`.

### Run the camera node

This starts the camera node on the Pi to publish images for other ROS nodes.

1. Connect to Raspberry Pi via SSH (user: catix, password: catix)
2. Clone this repository if needed, then enter its directory in the Pi's SSH terminal:
    ```bash
    git clone https://github.com/CatixBot/docker-compose.git
    cd docker-compose
    ```
3. Build and run dockerized nodes
    ```bash
    docker compose -f docker-compose.deployable-nodes.yml up -d
    ```
4. Stop the nodes
    ```bash
    docker compose -f docker-compose.deployable-nodes.yml down
    ```

### Calibrate the camera

Calibration uses images of a flat checkerboard to estimate the camera parameters.
Run these Compose commands from the `docker-compose` directory on the Pi.

1. Print [checkerboard_297x210_8x6_25.pdf](checkerboard_297x210_8x6_25.pdf) on an A4 sheet
2. Attach the pattern to a hard backing (e.g. thick cardboard) to avoid its distortions
3. [Setup X11 forwarding](#running-gui-applications-over-ssh-windows-10)
4. Build and run dockerized nodes
    ```bash
    docker compose -f docker-compose.calibration-camera.yml up -d
    ```
5. Stop the nodes
    ```bash
    docker compose -f docker-compose.calibration-camera.yml down
    ```

### Running GUI applications over SSH (Windows 10)

X11 forwarding displays the calibration application's window on your Windows
workstation while the application runs on the Pi.

1. Install [VcXsrv Windows X Server](https://sourceforge.net/projects/vcxsrv/files/vcxsrv/1.20.9.0/vcxsrv-64.1.20.9.0.installer.exe/download?use_mirror=jztkft&download=&failedmirror=kumisystems.dl.sourceforge.net)
2. Start the X server using [XLaunch](https://sourceforge.net/p/vcxsrv/wiki/Using%20VcXsrv%20Windows%20X%20Server/) with default settings
3. On Windows, edit `C:\Users\%YOUR_USER_NAME%\.ssh\config` to enable forwarding
   for your Pi. Replace `%YOUR_USER_NAME%` with your Windows username and
   `%YOUR_RASPBERRYPI_HOSTNAME%` below with the Pi's hostname, such as `catix-01.local`:
    ```
    Host %YOUR_RASPBERRYPI_HOSTNAME%
    HostName %YOUR_RASPBERRYPI_HOSTNAME%
    User catix
    ForwardAgent yes
    ForwardX11 yes
    ForwardX11Trusted yes
    ```
4. On Windows, add the `DISPLAY` system environment variable with value
   `localhost:0.0` to point SSH at the local X server, then reboot
5. Connect to the Pi using the [Remote Development](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.vscode-remote-extensionpack)
   extensions for VS Code. X11 forwarding lets the remote GUI application display
   its window on your workstation.

</details>

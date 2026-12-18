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

Start the simulation:

```bash
./run.sh sim
```

The script prepares the development image, downloads missing project sources,
builds the packages and opens Gazebo. The robot settles onto the ground.
On the first run, downloading the image dependencies and building takes longer.
Press `Ctrl+C` in this terminal to stop it.

In a second workstation terminal, open the same directory and move servo 0
(the upper joint of the front left leg) to 0.03 radians:

```bash
./run.sh client ros2 topic pub --once /Catix/Servo catix_messages/msg/ServoState \
  "{servo_index: 0, rotate_angle: 0.03}"
```

The node calculates the movement time from the requested angle and configured
speed. Replace `0.03` with `0.0` to return the joint to zero.
See the [servo instructions](https://github.com/CatixBot/node-servo-control#usage)
for joint order, limits and commands for several joints.

To run physics without opening a window, use `./run.sh sim --headless`.
The graphical mode needs a local Linux desktop with X11/XWayland.
The [model instructions](https://github.com/CatixBot/3d-printing-model#ros-2-model-preview)
also explain the RViz preview and CAD files.

### Locomotion

Build the locomotion package from `docker-compose` before starting Gazebo.

```bash
./run.sh dev colcon build --packages-up-to catix_kinematics
```

Start `./run.sh sim` (or `./run.sh sim --headless`).
Use the [standing pose service](https://github.com/CatixBot/node-servo-control#standing-pose)
through `./run.sh client` and wait for the robot to stand.
In another terminal, launch the kinematics and locomotion nodes using the
same ROS domain.

```bash
./run.sh dev ros2 launch catix_kinematics locomotion.launch.py
```

For standing, walking and turning commands, follow the
[locomotion instructions](https://github.com/CatixBot/KinematicsNode#run-locomotion).
Run the ROS service commands through `./run.sh client`. The optional
`enable_cmd_vel:=true` launch argument enables Twist control.

## On the robot

[Connect to the Pi over SSH](https://github.com/CatixBot/getting-started-guide#connect-to-the-robot),
download this repository as shown above, then start the servo node in its SSH terminal:

```bash
./run.sh robot
```

This uses the lightweight `client` image without Gazebo. It builds the servo
package and messages on first use and grants the container access to `/dev/i2c-1`.
I2C must be enabled on the Pi; the guide's first-boot configuration enables it.

Movement commands are accepted after all eight servos are calibrated. Follow the
[calibration instructions](https://github.com/CatixBot/node-servo-control#calibration).
After calibrating, save the values from a second terminal on the Pi:

```bash
./run.sh client ros2 service call /servo_node/save_calibration std_srvs/srv/Trigger "{}"
```

`./run.sh robot` loads `calibration/servo-calibration.yaml` on its next start.
To start with a different calibration file, pass it explicitly:

```bash
./run.sh robot --config servo-calibration.yaml
```

Press `Ctrl+C` in the launching terminal to stop the node. Physical hardware and
the Pi 3B runtime have not yet been validated on a robot.

To send commands from the Pi to a simulation on the workstation, use `client`
with the same ROS domain on both machines. Run this from the `docker-compose`
directory on the Pi.

```bash
./run.sh client ros2 topic pub --once --keep-alive 3 /Catix/Servo \
  catix_messages/msg/ServoState "{servo_index: 0, rotate_angle: 0.03}"
```

`--keep-alive 3` keeps the publisher alive for three seconds after sending the
single command, giving ROS 2 more time to deliver it over Wi-Fi. Run the same
command with `0.0` in place of `0.03` to return the joint to zero.

## Development and command shells

| Command | Purpose |
| --- | --- |
| `./run.sh dev` | Development shell with model, servo and locomotion sources and ROS tools |
| `./run.sh calibrate-servos` | Calibrate the physical servos from the workstation |
| `./run.sh client` | Command shell with shared message types, without Gazebo |
| `./run.sh dev COMMAND ...` | Run a development command, such as `colcon test` |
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
The script uses the local Docker daemon; run it over SSH on the Pi when needed.
Docker SSH contexts can still be used to inspect its containers remotely.

</details>

<details>
<summary>Launcher tests</summary>

[The tests](test/test_launcher.py) check which sources, files and devices
`run.sh` passes to Docker. They use a stand-in for Docker and run on the host
with Python 3.

```bash
python3 -m unittest discover -s test -p test_launcher.py
```

Tests that rely on a particular display or I2C device state skip when that
condition is absent.

</details>

<details>
<summary>Camera streaming and calibration (ROS 2 Foxy)</summary>

The existing camera configurations below use ROS 2 Foxy and are separate from
the Jazzy environment launched by `run.sh`. They have not been validated with
the selected Raspberry Pi OS.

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

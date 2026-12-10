# 🎬 Docker compose

_Complete the [Docker setup](https://github.com/CatixBot/getting-started-guide#install-docker) on each machine you will use._

This repository provides ROS 2 Jazzy environments for development on your
workstation and ROS 2 commands on the robot.

The first-run examples keep project repositories together in `~/CatixBot`.
If you already have this repository, open its directory and run the appropriate
`./run.sh` command below.

## On your workstation

Use `dev` to develop and build ROS 2 packages. It includes Gazebo Harmonic for
simulation work. For the first run, download the container setup and start it
from your workstation's terminal:

```bash
mkdir -p ~/CatixBot
cd ~/CatixBot
git clone https://github.com/CatixBot/docker-compose.git
cd docker-compose
./run.sh dev
```

The script builds the image when needed and opens a ROS 2 shell. Edit model
sources in `../3d-printing-model/simulation` on your workstation. The same files
are available in the container at `/workspace/src`. Type `exit` to stop the
container and return to your workstation's terminal.

For later sessions, run `./run.sh dev` from the `docker-compose` directory.

To build and view the model, follow the
[model instructions](https://github.com/CatixBot/3d-printing-model#ros-2-model-preview).
On a Linux desktop, the launcher forwards the local X11/XWayland display and its
authorization file so that RViz and joint sliders can open on your workstation.

## On the robot

Use `client` to publish commands and read ROS 2 messages from the Pi. It provides
the ROS 2 command-line tools without Gazebo.
[Connect to the Pi over SSH](https://github.com/CatixBot/getting-started-guide#connect-to-the-robot),
then run this first-time setup in its SSH terminal:

```bash
mkdir -p ~/CatixBot
cd ~/CatixBot
git clone https://github.com/CatixBot/docker-compose.git
cd docker-compose
./run.sh client
```

This opens a ROS 2 shell on the Pi. Type `exit` to stop the container and return
to the Pi's SSH terminal. For later sessions, run `./run.sh client` from the
`docker-compose` directory.

<details>
<summary>Working with sources and running commands</summary>

The launcher uses `../3d-printing-model` if it already exists, preserving its
checkout and edits. Otherwise it downloads the exact revision in
[workspace.repos](workspace.repos), so a fresh checkout starts from a known version.
Only its `simulation/` directory is included in the workspace.

Build results stay in `.workspace/`, separately for amd64 and arm64, to keep
artifacts from different architectures apart.

To run a command without opening a shell, pass it after `dev` or `client`.
For example, list the model packages visible in the development workspace:

```bash
./run.sh dev colcon list
```

Both environments use ROS domain `62` by default. To use a different domain,
set `ROS_DOMAIN_ID` to the same value on both machines when running the launcher.
Matching domains allow their ROS 2 nodes to discover each other on the network.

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

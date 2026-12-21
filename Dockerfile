FROM ros:jazzy-ros-base@sha256:c7f97b40c5f31c00622bad14535a1fda6cc4d650f3c4c1b21e898cb68e68f75c AS base

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

ENV CATIXBOT_VARIANT=client \
    RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
    FASTDDS_BUILTIN_TRANSPORTS=UDPv4 \
    ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET \
    ROS_DOMAIN_ID=62 \
    COLCON_DEFAULTS_FILE=/opt/catixbot/colcon-defaults.yaml

COPY dependencies/package.xml /opt/catixbot/dependencies/package.xml
RUN apt-get update \
    && rosdep update --rosdistro jazzy \
    && rosdep install --from-paths /opt/catixbot/dependencies --ignore-src \
        --rosdistro jazzy --dependency-types exec -y \
    && rm -rf /var/lib/apt/lists/*

ARG USER_UID=1000
ARG USER_GID=1000
RUN if id ubuntu &>/dev/null; then userdel ubuntu; fi \
    && if ! getent group "${USER_GID}" >/dev/null; then groupadd --gid "${USER_GID}" catix; fi \
    && useradd --uid "${USER_UID}" --gid "${USER_GID}" --create-home --shell /bin/bash catix \
    && mkdir -p /workspace/{src,build,install,log} \
    && cp -a /root/.ros /home/catix/.ros \
    && chown -R "${USER_UID}:${USER_GID}" /workspace /home/catix \
    && architecture=$(dpkg --print-architecture) \
    && printf '"":\n  log-base: /workspace/log/%s\nbuild:\n  build-base: /workspace/build/%s\n  install-base: /workspace/install/%s\n  symlink-install: true\n  executor: sequential\n' \
        "${architecture}" "${architecture}" "${architecture}" > "${COLCON_DEFAULTS_FILE}"

WORKDIR /workspace
ENTRYPOINT ["/usr/local/bin/catixbot-entrypoint"]
CMD ["bash"]

FROM base AS client
COPY --chmod=755 container-entrypoint.sh /usr/local/bin/catixbot-entrypoint
COPY robot.launch.py /usr/local/share/catixbot/robot.launch.py
COPY keyboard-control.py /usr/local/bin/catixbot-keyboard-control.py
USER catix

FROM base AS dev
ENV CATIXBOT_VARIANT=dev
RUN apt-get update \
    && rosdep install --from-paths /opt/catixbot/dependencies --ignore-src \
        --rosdistro jazzy --dependency-types exec -y \
    && apt-get install -y --no-install-recommends sudo \
    && printf 'catix ALL=(ALL) NOPASSWD:ALL\n' > /etc/sudoers.d/catix \
    && chmod 440 /etc/sudoers.d/catix \
    && rm -rf /var/lib/apt/lists/*
COPY --chmod=755 container-entrypoint.sh /usr/local/bin/catixbot-entrypoint
COPY keyboard-simulation.py /usr/local/bin/catixbot-keyboard-simulation.py
COPY keyboard-control.py /usr/local/bin/catixbot-keyboard-control.py
USER catix

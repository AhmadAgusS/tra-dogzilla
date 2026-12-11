FROM ros:humble-ros-base
SHELL ["/bin/bash", "-c"]
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential python3-colcon-common-extensions python3-dev python3-pip python3-pyaudio \
    python3-pytest ros-humble-nav2-msgs ros-humble-launch-ros \
    && python3 -m pip install --no-cache-dir faster-whisper webrtcvad \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /ws
COPY src/robot_bringup/package.xml /ws/src/robot_bringup/package.xml
COPY src/robot_bridge/package.xml /ws/src/robot_bridge/package.xml
COPY src/robot_master/package.xml /ws/src/robot_master/package.xml
COPY src/robot_navigation/package.xml /ws/src/robot_navigation/package.xml
COPY src/robot_perception/package.xml /ws/src/robot_perception/package.xml
COPY src/robot_voice/package.xml /ws/src/robot_voice/package.xml
RUN apt-get update && rosdep update && rosdep install --from-paths src --ignore-src -y \
    && rm -rf /var/lib/apt/lists/*
COPY src/ /ws/src/
RUN source /opt/ros/humble/setup.bash \
    && command -v ros2 >/dev/null \
    && colcon build
COPY docker/entrypoint.sh /ws/docker/entrypoint.sh
RUN chmod +x /ws/docker/entrypoint.sh
ENTRYPOINT ["/ws/docker/entrypoint.sh"]
CMD ["ros2", "launch", "robot_bringup", "full_system.launch.py"]

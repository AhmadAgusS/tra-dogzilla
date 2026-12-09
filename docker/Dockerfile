FROM ros:humble-ros-base
SHELL ["/bin/bash", "-c"]
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-colcon-common-extensions python3-pytest ros-humble-nav2-msgs ros-humble-launch-ros \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /ws
COPY src/ /ws/src/
RUN apt-get update && rosdep update && rosdep install --from-paths src --ignore-src -y \
    && rm -rf /var/lib/apt/lists/* \
    && source /opt/ros/humble/setup.bash && colcon build
COPY docker/entrypoint.sh /ws/docker/entrypoint.sh
RUN chmod +x /ws/docker/entrypoint.sh
ENTRYPOINT ["/ws/docker/entrypoint.sh"]
CMD ["ros2", "launch", "robot_bringup", "full_system.launch.py"]

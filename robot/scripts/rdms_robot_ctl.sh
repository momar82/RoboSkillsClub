#!/usr/bin/env bash
# ==============================================================================
# RDMS Robot Stack Controller (Overlay on ~/RDMS_Workspace)
# Uses preserved official ~/studica_ws, ~/ydlidar_ros2_ws, ~/orbbec_ws builds
# with RDMS-generated parameter files under ~/RDMS_Workspace/config/generated/.
# Enforces mutual exclusion between 2D SLAM and 3D VSLAM on 3.7 GiB Pi 4.
# ==============================================================================
set -euo pipefail

WS="${HOME}/RDMS_Workspace"
LOG_DIR="${WS}/logs"
GEN_DIR="${WS}/config/generated"
mkdir -p "$LOG_DIR" "$GEN_DIR"

set +u
source /opt/ros/humble/setup.bash
[ -f "${HOME}/studica_ws/install/setup.bash" ] && source "${HOME}/studica_ws/install/setup.bash"
[ -f "${HOME}/ydlidar_ros2_ws/install/setup.bash" ] && source "${HOME}/ydlidar_ros2_ws/install/setup.bash"
[ -f "${HOME}/orbbec_ws/install/setup.bash" ] && source "${HOME}/orbbec_ws/install/setup.bash"
set -u

export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-0}"
if [ -f "${GEN_DIR}/cyclonedds.xml" ]; then
    export CYCLONEDDS_URI="file://${GEN_DIR}/cyclonedds.xml"
elif [ -f "${HOME}/cyclonedds.xml" ]; then
    export CYCLONEDDS_URI="file://${HOME}/cyclonedds.xml"
fi

RDMS_PY="${WS}/bin/rdms-python"
[ -x "$RDMS_PY" ] || RDMS_PY="python3"

generate_configs() {
    "$RDMS_PY" - "$WS" << 'PY'
import sys
from pathlib import Path
from application.core.config_loader import load_yaml
from application.core.config_generator import generate_all_ros_configs

ws = Path(sys.argv[1])
mech = load_yaml(ws / "config/user/mechanical.yaml")
sens = load_yaml(ws / "config/user/sensors.yaml")
hwio = load_yaml(ws / "config/user/hardware_io.yaml")
res = generate_all_ros_configs(mech, sens, hwio, ws / "config/generated")
if not res.get("ok"):
    raise SystemExit(f"Config generation failed: {res}")
PY
}

cmd_start_core() {
    generate_configs
    sudo pkill -9 -f manual_composition || true
    pkill -9 -f rdms_drive_bridge || true
    pkill -9 -f rdms_tf_publisher || true
    sleep 0.5
    nohup ros2 launch studica_control studica_launch.py params_file:="${GEN_DIR}/studica_params.yaml" </dev/null > "${LOG_DIR}/studica_control.log" 2>&1 &
    sleep 2.0
    nohup "$RDMS_PY" "${WS}/app/robot/ros2/rdms_tf_publisher.py" </dev/null > "${LOG_DIR}/rdms_tf.log" 2>&1 &
    nohup "$RDMS_PY" "${WS}/app/robot/ros2/rdms_drive_bridge.py" </dev/null > "${LOG_DIR}/rdms_drive_bridge.log" 2>&1 &
    echo "RDMS_CORE_STARTED"
}

cmd_stop_core() {
    pkill -9 -f rdms_drive_bridge || true
    pkill -9 -f rdms_tf_publisher || true
    sudo pkill -9 -f manual_composition || true
    echo "RDMS_CORE_STOPPED"
}

cmd_start_lidar() {
    generate_configs
    pkill -9 -f ydlidar_ros2_driver_node || true
    nohup ros2 run ydlidar_ros2_driver ydlidar_ros2_driver_node --ros-args --params-file "${GEN_DIR}/ydlidar_params.yaml" </dev/null > "${LOG_DIR}/ydlidar.log" 2>&1 &
    echo "RDMS_LIDAR_STARTED"
}

cmd_stop_lidar() {
    pkill -9 -f ydlidar_ros2_driver_node || true
    echo "RDMS_LIDAR_STOPPED"
}

cmd_start_camera() {
    if pgrep -f "slam_toolbox" >/dev/null 2>&1; then
        echo "ERROR: Stop 2D SLAM before starting Orbbec 3D Camera for VSLAM (Pi 4 RAM budget)" >&2
        exit 2
    fi
    pkill -9 -f orbbec_camera || true
    nohup ros2 launch orbbec_camera gemini_e.launch.py </dev/null > "${LOG_DIR}/orbbec_camera.log" 2>&1 &
    echo "RDMS_CAMERA_STARTED"
}

cmd_stop_camera() {
    pkill -9 -f orbbec_camera || true
    pkill -9 -f component_container || true
    echo "RDMS_CAMERA_STOPPED"
}

cmd_start_slam() {
    if pgrep -f "orbbec_camera" >/dev/null 2>&1; then
        echo "ERROR: Stop Orbbec 3D Camera/VSLAM before starting 2D SLAM (mutual exclusion)" >&2
        exit 2
    fi
    generate_configs
    pkill -9 -f slam_toolbox || true
    nohup ros2 launch slam_toolbox online_async_launch.py slam_params_file:="${GEN_DIR}/slam_toolbox.yaml" use_sim_time:=false </dev/null > "${LOG_DIR}/slam_toolbox.log" 2>&1 &
    echo "RDMS_SLAM_STARTED"
}

cmd_stop_slam() {
    pkill -9 -f slam_toolbox || true
    echo "RDMS_SLAM_STOPPED"
}

cmd_start_nav2() {
    generate_configs
    pkill -9 -f nav2 || true
    nohup ros2 launch nav2_bringup navigation_launch.py params_file:="${GEN_DIR}/nav2_params.yaml" use_sim_time:=false </dev/null > "${LOG_DIR}/nav2.log" 2>&1 &
    echo "RDMS_NAV2_STARTED"
}

cmd_stop_nav2() {
    pkill -9 -f "nav2_" || true
    echo "RDMS_NAV2_STOPPED"
}

cmd_estop() {
    ros2 topic pub --once /rdms/software_estop std_msgs/msg/Bool "{data: true}" >/dev/null 2>&1 || true
    ros2 topic pub --once /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.0, y: 0.0, z: 0.0}, angular: {x: 0.0, y: 0.0, z: 0.0}}" >/dev/null 2>&1 || true
    ros2 service call /titan0/titan_cmd studica_control/srv/SetData "{params: 'disable'}" >/dev/null 2>&1 || true
    echo "RDMS_ESTOP_ENGAGED"
}

cmd_stop_all() {
    cmd_estop
    cmd_stop_nav2
    cmd_stop_slam
    cmd_stop_camera
    cmd_stop_lidar
    cmd_stop_core
    echo "RDMS_ALL_STOPPED"
}

cmd_status() {
    echo "=== RUNNING RDMS/ROS PROCESSES ==="
    pgrep -af "manual_composition|rdms_drive_bridge|rdms_tf_publisher|ydlidar_ros2_driver|orbbec_camera|slam_toolbox|nav2" || echo "(none)"
    echo "=== ROS2 NODES ==="
    timeout 4 ros2 node list 2>/dev/null || echo "(ros2 node list unavailable)"
}

case "${1:-status}" in
    start-core)   cmd_start_core ;;
    stop-core)    cmd_stop_core ;;
    start-lidar)  cmd_start_lidar ;;
    stop-lidar)   cmd_stop_lidar ;;
    start-camera) cmd_start_camera ;;
    stop-camera)  cmd_stop_camera ;;
    start-slam)   cmd_start_slam ;;
    stop-slam)    cmd_stop_slam ;;
    start-nav2)   cmd_start_nav2 ;;
    stop-nav2)    cmd_stop_nav2 ;;
    estop)        cmd_estop ;;
    stop-all)     cmd_stop_all ;;
    status)       cmd_status ;;
    *) echo "Usage: $0 {start-core|stop-core|start-lidar|stop-lidar|start-camera|stop-camera|start-slam|stop-slam|start-nav2|stop-nav2|estop|stop-all|status}"; exit 1 ;;
esac

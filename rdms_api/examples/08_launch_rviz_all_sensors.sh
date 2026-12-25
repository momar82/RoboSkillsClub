#!/usr/bin/env bash
# ==============================================================================
# Example 08: Launch RViz2 Showing EVERY Studica AMR Sensor
#   (TF Tree, RobotModel, YDLidar /scan, Wheel /odom, NavX /imu,
#    Orbbec Gemini E RGB + Depth + PointCloud2, 2D /map & Nav2 /plan)
#
# Usage (on Student Ubuntu Laptop):
#   bash ~/RDMS_Workspace/app/rdms_api/examples/08_launch_rviz_all_sensors.sh [--start-robot] [--mode slam|camera]
#
# Options:
#   --start-robot     Automatically SSH to robot (vmx@172.22.11.2) and start
#                     studica_control + TF + YDLidar (+ Orbbec or 2D SLAM).
#   --mode camera     Start Core + YDLidar + Orbbec Gemini E RGB-D (default).
#   --mode slam       Start Core + YDLidar + 2D slam_toolbox (mutually exclusive with Orbbec).
#   --robot-ip IP     Override robot IP (Dev: 172.22.11.2, Hotspot: 10.12.34.2).
# ==============================================================================
set -euo pipefail

WS="${HOME}/RDMS_Workspace"
ROBOT_IP="172.22.11.2"
ROBOT_USER="vmx"
START_ROBOT="false"
MODE="camera"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --start-robot) START_ROBOT="true"; shift ;;
        --mode) MODE="$2"; shift 2 ;;
        --robot-ip) ROBOT_IP="$2"; shift 2 ;;
        --robot-user) ROBOT_USER="$2"; shift 2 ;;
        -h|--help)
            echo "Usage: $0 [--start-robot] [--mode camera|slam] [--robot-ip IP] [--robot-user USER]"
            exit 0
            ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
done

# 1. Optionally start the Robot ROS 2 stack over SSH (zero robot internet required)
if [ "$START_ROBOT" = "true" ]; then
    echo "[ROBOT] Starting Studica Core (Titan + IMU + DIO + TF) and YDLidar on ${ROBOT_USER}@${ROBOT_IP}..."
    ssh -n -o BatchMode=yes "${ROBOT_USER}@${ROBOT_IP}" \
        "bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-core && bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-lidar"
    if [ "$MODE" = "slam" ]; then
        echo "[ROBOT] Starting 2D slam_toolbox (stopping Orbbec first for Pi 4 RAM safety)..."
        ssh -n -o BatchMode=yes "${ROBOT_USER}@${ROBOT_IP}" \
            "bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh stop-camera && bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-slam"
    else
        echo "[ROBOT] Starting Orbbec Gemini E 3D Depth Camera (stopping 2D SLAM first for Pi 4 RAM safety)..."
        ssh -n -o BatchMode=yes "${ROBOT_USER}@${ROBOT_IP}" \
            "bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh stop-slam && bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-camera"
    fi
fi

# 2. Configure Student Laptop ROS 2 Humble + CycloneDDS environment
set +u
source /opt/ros/humble/setup.bash
[ -f "${HOME}/Documents/ROS2_setup/ros2_ws/install/setup.bash" ] && source "${HOME}/Documents/ROS2_setup/ros2_ws/install/setup.bash"
set -u

export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-0}"
if [ -f "${WS}/config/generated/cyclonedds.xml" ]; then
    export CYCLONEDDS_URI="file://${WS}/config/generated/cyclonedds.xml"
elif [ -f "${HOME}/cyclonedds.xml" ]; then
    export CYCLONEDDS_URI="file://${HOME}/cyclonedds.xml"
fi

RVIZ_CFG="${WS}/app/robot/configuration/rdms_all_sensors.rviz"
echo "[LAPTOP] Launching RViz2 with all-sensors preset: ${RVIZ_CFG}"
echo "[LAPTOP] CycloneDDS: ${CYCLONEDDS_URI:-default} | ROS_DOMAIN_ID=${ROS_DOMAIN_ID}"
exec rviz2 -d "$RVIZ_CFG"

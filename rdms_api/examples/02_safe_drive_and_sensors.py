#!/usr/bin/env python3
"""Example 02: Read live telemetry (Battery, IMU, LiDAR, DIO) and run safe supervised motion."""
from __future__ import annotations

from rdms_api import StudicaRobot

# Safety flag: ONLY set True when robot has clear floor space and operator supervises E-Stop
ALLOW_PHYSICAL_MOTION = False

with StudicaRobot(host="172.22.11.2") as robot:
    health = robot.health()
    print(f"RDMS v{health.version} | Transport: {health.mode} | ROS 2 running: {health.ros2_running}")
    print(f"Battery: {robot.battery.voltage} V ({robot.battery.percentage}%)")
    print(f"IMU yaw: {robot.imu.yaw_deg} deg")
    print(f"E-Stop triggered: {robot.io.estop_triggered} | Push button: {robot.io.push_button_pressed}")
    print(f"Front LiDAR min distance (-30..+30 deg): {robot.lidar.min_distance(-30, 30)} m")

    if ALLOW_PHYSICAL_MOTION and robot.lidar.is_path_clear(min_clearance_m=0.60):
        print("Path clear — driving 0.40 m forward and rotating +90 deg...")
        robot.drive.move_distance(0.40, speed=0.20, confirmed=True)
        robot.drive.turn_angle(90.0, angular_speed=0.45, confirmed=True)
    else:
        print("Physical motion skipped (set ALLOW_PHYSICAL_MOTION = True under supervision).")

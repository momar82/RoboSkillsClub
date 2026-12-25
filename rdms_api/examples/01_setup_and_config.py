#!/usr/bin/env python3
"""Example 01: Full programmatic robot setup & configuration (Mechanical + Sensors + Push to Robot).

Works 100% offline for editing/validating/generating ROS 2 files.
Set PUSH_TO_ROBOT = True when connected to the robot over Ethernet (172.22.11.2) or Hotspot (10.12.34.2).
"""
from __future__ import annotations

from rdms_api import StudicaRobot

PUSH_TO_ROBOT = False  # Set True when connected to VMX robot over SSH

with StudicaRobot(host="172.22.11.2") as robot:
    # 1. Configure mechanical geometry (strictly separated from sensor mounting)
    robot.config.set_drive_type(
        "2wd_diff",
        wheel_diameter_mm=100.0,
        track_width_mm=235.0,
        gear_ratio=60.0,
        dist_per_tick_m=0.0006830601,
    ).set_chassis(length_mm=340.0, width_mm=280.0, height_mm=220.0)

    # 2. Configure sensor mounting extrinsics relative to base_link (REP-103: +X fwd, +Y left, +Z up)
    robot.config.set_sensor_mount("lidar_main", x_m=0.08, y_m=0.0, z_m=0.18, yaw_deg=0.0)
    robot.config.set_sensor_mount("depth_camera_front", x_m=0.14, y_m=0.0, z_m=0.14, pitch_deg=0.0)

    # 3. Validate schemas and generate all derived ROS 2 configs (studica_params, ydlidar, slam, nav2, URDF)
    result = robot.config.save_and_generate()
    print("Generated ROS 2 files:")
    for key, path in result["generated_files"].items():
        print(f"  - {key}: {path}")

    # 4. Optionally push configs to the robot and sync its UTC clock
    if PUSH_TO_ROBOT:
        push_res = robot.apply_and_sync_config(sync_clock=True, restart_core=False)
        print("Pushed to robot:", push_res["uploaded_files"])

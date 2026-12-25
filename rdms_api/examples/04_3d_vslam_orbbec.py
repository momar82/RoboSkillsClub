#!/usr/bin/env python3
"""Example 04: 3D Visual SLAM (Orbbec Gemini E on Robot -> Offloaded RTAB-Map on Student Laptop)."""
from __future__ import annotations

from rdms_api import StudicaRobot

START_VSLAM = False  # Set True when connected to robot with Orbbec Gemini E connected

with StudicaRobot(host="172.22.11.2") as robot:
    print("Camera status:", robot.camera.status())
    print("VSLAM status:", robot.vslam.status())

    if START_VSLAM:
        # Automatically stops 2D SLAM conflict check and offloads RTAB-Map to i7 Student Laptop
        # (protects the Raspberry Pi 4's 3.7 GiB RAM budget)
        robot.slam.stop()
        res = robot.vslam.start(offload_on_laptop=True, start_camera=True)
        print("3D VSLAM started:", res)

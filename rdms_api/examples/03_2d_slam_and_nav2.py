#!/usr/bin/env python3
"""Example 03: 2D LiDAR SLAM mapping & Nav2 autonomous waypoint mission."""
from __future__ import annotations

from rdms_api import StudicaRobot

RUN_LIVE_STACK = False       # Set True when connected to robot with YDLidar plugged in
ALLOW_AUTONOMOUS_NAV = False  # Set True ONLY with supervised clear arena & E-Stop ready

with StudicaRobot(host="172.22.11.2") as robot:
    slam_status = robot.slam.status()
    print("Available SLAM packages:", slam_status.available_packages)
    print("Saved maps on laptop:", [m["name"] for m in slam_status.saved_maps])

    if RUN_LIVE_STACK:
        # 1. Start core hardware + YDLidar + 2D slam_toolbox (automatically enforces VSLAM mutual exclusion)
        robot.start_core()
        robot.start_lidar()
        robot.slam.start_mapping()
        print("2D SLAM mapping started. Drive via RC Controller, then call robot.slam.save_map('arena_map').")

    if ALLOW_AUTONOMOUS_NAV:
        robot.nav.start()
        waypoints = [
            (1.0, 0.0, 0.0),
            (1.0, 1.0, 90.0),
            (0.0, 0.0, 0.0),
        ]
        robot.nav.follow_waypoints(waypoints, confirmed=True, dwell_sec=2.0)

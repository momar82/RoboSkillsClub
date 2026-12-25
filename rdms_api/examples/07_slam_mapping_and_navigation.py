#!/usr/bin/env python3
"""Example 07: Complete 2D SLAM Mapping & Nav2 Autonomous Navigation Workflow.

================================================================================
HOW TO RUN — BOTH ROBOT (ROS 2) AND STUDENT LAPTOP
================================================================================
PHASE 1 — MAPPING (Build & Save a 2D Occupancy Grid Map)
  Robot (started automatically by `--phase map`, OR manually via SSH):
      bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-core
      bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-lidar
      bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-slam
  Laptop:
      source /opt/ros/humble/setup.bash
      export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
      export CYCLONEDDS_URI=file://$HOME/RDMS_Workspace/config/generated/cyclonedds.xml
      ~/RDMS_Workspace/bin/rdms-python ~/RDMS_Workspace/missions/examples/07_slam_mapping_and_navigation.py --phase map --map-name arena_map
      # Drive slowly around the arena using Tab 4 RC Controller while watching Tab 7 or RViz2!
      # When finished mapping, press Enter to save ~/RDMS_Workspace/maps/arena_map.yaml + .pgm.

PHASE 2 — AUTONOMOUS NAVIGATION (Nav2 Waypoint Mission)
  Robot (started automatically by `--phase navigate`, OR manually via SSH):
      bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh stop-slam
      bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-nav2
  Laptop:
      ~/RDMS_Workspace/bin/rdms-python ~/RDMS_Workspace/missions/examples/07_slam_mapping_and_navigation.py --phase navigate --execute
================================================================================
"""
from __future__ import annotations

import argparse
import time

from rdms_api import StudicaRobot


def main() -> int:
    parser = argparse.ArgumentParser(description="End-to-end 2D SLAM Mapping & Nav2 Navigation workflow.")
    parser.add_argument("--host", default="172.22.11.2", help="Robot IP (Dev: 172.22.11.2, Hotspot: 10.12.34.2)")
    parser.add_argument("--phase", choices=["status", "map", "navigate"], default="status")
    parser.add_argument("--map-name", default="worldskills_arena", help="Map filename (no extension)")
    parser.add_argument("--execute", action="store_true", help="Confirm physical autonomous Nav2 motion")
    args = parser.parse_args()

    with StudicaRobot(host=args.host) as robot:
        if args.phase == "status":
            s = robot.slam.status()
            print("Installed SLAM/Nav2 packages:", s.available_packages)
            print("Live /map available:", s.map_available, f"({s.width}x{s.height} @ {s.resolution_m} m/px)")
            print("Saved maps in ~/RDMS_Workspace/maps:", [m["name"] for m in s.saved_maps])
            return 0

        if args.phase == "map":
            print("[STEP 1/4] Syncing validated configs & UTC clock to robot...")
            robot.apply_and_sync_config(sync_clock=True, restart_core=False)
            print("[STEP 2/4] Starting Robot ROS 2 Core + YDLidar + 2D slam_toolbox (stopping VSLAM if active)...")
            robot.vslam.stop(stop_camera=True)
            robot.start_core()
            time.sleep(2.0)
            robot.start_lidar()
            time.sleep(1.5)
            robot.slam.start_mapping()

            print("[STEP 3/4] 2D SLAM Mapping is LIVE! Drive slowly via RC Controller and watch Tab 7 or RViz2.")
            input(f"Press ENTER when finished mapping to save '{args.map_name}' -> ~/RDMS_Workspace/maps/ ...")

            print(f"[STEP 4/4] Saving map '{args.map_name}'...")
            save_res = robot.slam.save_map(args.map_name)
            print("Map save result:", save_res)
            return 0

        if args.phase == "navigate":
            print("[STEP 1/3] Stopping 2D slam_toolbox and starting Nav2 on robot...")
            robot.slam.stop()
            robot.nav.start()
            time.sleep(2.0)

            waypoints = [
                (1.00, 0.00, 0.0),
                (1.00, 0.80, 90.0),
                (0.00, 0.80, 180.0),
                (0.00, 0.00, 0.0),
            ]
            if not args.execute:
                print("[DRY-RUN] Nav2 stack started. Pass --execute under supervision to send waypoints:")
                for i, wp in enumerate(waypoints, 1):
                    print(f"  Waypoint {i}: x={wp[0]:.2f} m, y={wp[1]:.2f} m, yaw={wp[2]:.1f} deg")
                return 0

            print("[STEP 2/3] Sending supervised autonomous waypoints to Nav2 (/goal_pose)...")
            results = robot.nav.follow_waypoints(waypoints, confirmed=True, dwell_sec=3.0)
            print("[STEP 3/3] Dispatched waypoints:", results)
            return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Example 05: Drive the AMR Platform (Kit 70211 Compatible) in a Closed-Loop Square.

================================================================================
HOW TO RUN — BOTH ROBOT (ROS 2) AND STUDENT LAPTOP
================================================================================
STEP A — ON THE ROBOT (SSH: ssh vmx@172.22.11.2, OR click "Start Core" in Dashboard/VS Code):
    source /opt/ros/humble/setup.bash
    bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-core
    bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-lidar   # Optional safety check

STEP B — ON THE STUDENT LAPTOP (Terminal or VS Code "Run Active Python Script"):
    source /opt/ros/humble/setup.bash
    export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
    export ROS_DOMAIN_ID=0
    export CYCLONEDDS_URI=file://$HOME/RDMS_Workspace/config/generated/cyclonedds.xml

    # 1. Dry-run telemetry check first (no wheel motion):
    ~/RDMS_Workspace/bin/rdms-python ~/RDMS_Workspace/missions/examples/05_move_in_square.py

    # 2. Supervised physical square run (clear 1.5 m x 1.5 m floor area, E-Stop ready!):
    ~/RDMS_Workspace/bin/rdms-python ~/RDMS_Workspace/missions/examples/05_move_in_square.py --execute --side 0.60
================================================================================
"""
from __future__ import annotations

import argparse
import time

from rdms_api import EStopEngagedError, StudicaRobot


def run_square_mission(
    *,
    host: str,
    side_m: float,
    linear_speed: float,
    angular_speed: float,
    execute: bool,
    use_lidar_guard: bool,
) -> None:
    print("============================================================")
    print("  RDMS v1.6 — Closed-Loop Square Mission")
    print(f"  Robot: {host} | Side: {side_m:.2f} m | Execute: {execute}")
    print("============================================================")

    with StudicaRobot(host=host) as robot:
        health = robot.health()
        print(f"[INFO] Transport: {health.mode} | ROS 2 running: {health.ros2_running}")
        print(f"[INFO] Battery: {robot.battery.voltage} V | E-Stop engaged: {health.estop_engaged}")

        if health.estop_engaged:
            raise EStopEngagedError("E-Stop is engaged. Release Ch 8 button and reset E-Stop before running.")

        if not execute:
            print("[DRY-RUN] Previewing 4-leg square trajectory (pass --execute to move wheels):")
            for leg in range(1, 5):
                print(f"  Leg {leg}/4: move_distance({side_m:.2f} m, speed={linear_speed:.2f} m/s) -> turn_angle(+90.0 deg)")
            print("[DRY-RUN] Current pose:", robot.drive.get_odometry())
            print("[DRY-RUN] Current IMU yaw:", robot.imu.yaw_deg, "deg")
            return

        for leg in range(1, 5):
            if use_lidar_guard and robot.lidar.snapshot().available:
                front_dist = robot.lidar.min_distance(-30.0, 30.0)
                if front_dist is not None and front_dist < side_m + 0.25:
                    print(f"[SAFETY] Obstacle at {front_dist:.2f} m ahead before Leg {leg}. Halting square cleanly.")
                    robot.drive.stop()
                    return

            print(f"[LEG {leg}/4] Driving straight {side_m:.2f} m at {linear_speed:.2f} m/s...")
            move_res = robot.drive.move_distance(side_m, speed=linear_speed, timeout_sec=15.0, confirmed=True)
            print(f"          Moved {move_res['traveled_m']:.3f} m in {move_res['elapsed_sec']:.1f} s | Pose: {robot.drive.get_odometry()}")
            time.sleep(0.35)

            print(f"[LEG {leg}/4] Turning +90.0 deg left at {angular_speed:.2f} rad/s...")
            turn_res = robot.drive.turn_angle(90.0, angular_speed=angular_speed, timeout_sec=10.0, confirmed=True)
            print(f"          Turned {turn_res['turned_deg']:.1f} deg in {turn_res['elapsed_sec']:.1f} s | IMU yaw: {robot.imu.yaw_deg} deg")
            time.sleep(0.35)

        robot.drive.stop()
        print("[DONE] Square completed! Final odometry:", robot.drive.get_odometry())


def main() -> int:
    parser = argparse.ArgumentParser(description="Drive AMR Platform (Kit 70211 Compatible) in a closed-loop square.")
    parser.add_argument("--host", default="172.22.11.2", help="Robot IP (Dev: 172.22.11.2, Hotspot: 10.12.34.2)")
    parser.add_argument("--side", type=float, default=0.60, help="Square side length in meters (default: 0.60)")
    parser.add_argument("--speed", type=float, default=0.20, help="Linear speed in m/s (default: 0.20)")
    parser.add_argument("--turn-speed", type=float, default=0.45, help="Angular speed in rad/s (default: 0.45)")
    parser.add_argument("--execute", action="store_true", help="Enable physical wheel motion (supervised floor area!)")
    parser.add_argument("--no-lidar-guard", action="store_true", help="Disable pre-leg LiDAR obstacle check")
    args = parser.parse_args()

    run_square_mission(
        host=args.host,
        side_m=args.side,
        linear_speed=args.speed,
        angular_speed=args.turn_speed,
        execute=args.execute,
        use_lidar_guard=not args.no_lidar_guard,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

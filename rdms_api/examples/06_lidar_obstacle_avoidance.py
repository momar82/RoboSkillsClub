#!/usr/bin/env python3
"""Example 06: Real-Time Obstacle Avoidance Using Studica YDLidar 360-Degree Scanner.

================================================================================
HOW TO RUN — BOTH ROBOT (ROS 2) AND STUDENT LAPTOP
================================================================================
STEP A — ON THE ROBOT (SSH: ssh vmx@172.22.11.2, OR Dashboard/VS Code Robot Controls):
    source /opt/ros/humble/setup.bash
    bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-core
    bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-lidar
    # Verify /scan is publishing:
    ros2 topic hz /scan

STEP B — ON THE STUDENT LAPTOP (Terminal or VS Code "Run Active Python Script"):
    source /opt/ros/humble/setup.bash
    export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
    export ROS_DOMAIN_ID=0
    export CYCLONEDDS_URI=file://$HOME/RDMS_Workspace/config/generated/cyclonedds.xml

    # 1. Monitor LiDAR sectors safely (no wheel motion):
    ~/RDMS_Workspace/bin/rdms-python ~/RDMS_Workspace/missions/examples/06_lidar_obstacle_avoidance.py

    # 2. Supervised live obstacle avoidance (Ctrl+C or Ch 8 E-Stop halts immediately):
    ~/RDMS_Workspace/bin/rdms-python ~/RDMS_Workspace/missions/examples/06_lidar_obstacle_avoidance.py --execute --duration 30
================================================================================
"""
from __future__ import annotations

import argparse
import time

from rdms_api import EStopEngagedError, StudicaRobot


def compute_avoidance_command(
    front_m: float | None,
    left_m: float | None,
    right_m: float | None,
    *,
    forward_speed: float = 0.22,
    turn_speed: float = 0.55,
    clear_threshold_m: float = 0.55,
    critical_stop_m: float = 0.28,
) -> tuple[float, float, str]:
    """Pure decision function: returns (vx_mps, wz_radps, state_label)."""
    if front_m is None:
        return 0.0, 0.0, "WAITING_FOR_LIDAR"

    if front_m < critical_stop_m:
        # Too close in front — stop forward motion and pivot away from closer side
        l_val = left_m if left_m is not None else 0.0
        r_val = right_m if right_m is not None else 0.0
        if l_val < critical_stop_m and r_val < critical_stop_m:
            return 0.0, 0.0, "BOXED_IN_STOP"
        wz = turn_speed if l_val >= r_val else -turn_speed
        return 0.0, wz, f"CRITICAL_TURN_{'LEFT' if wz > 0 else 'RIGHT'}"

    if front_m < clear_threshold_m:
        # Obstacle approaching — turn smoothly toward the side with greater free clearance
        l_val = left_m if left_m is not None else 0.0
        r_val = right_m if right_m is not None else 0.0
        wz = turn_speed if l_val >= r_val else -turn_speed
        return 0.0, wz, f"AVOID_TURN_{'LEFT' if wz > 0 else 'RIGHT'}"

    # Path ahead is clear — cruise forward
    return forward_speed, 0.0, "CRUISE_FORWARD"


def run_obstacle_avoidance(
    *,
    host: str,
    duration_sec: float,
    forward_speed: float,
    turn_speed: float,
    clear_dist: float,
    execute: bool,
) -> None:
    print("============================================================")
    print("  RDMS v1.6 — YDLidar 360° Obstacle Avoidance")
    print(f"  Robot: {host} | Clearance: {clear_dist:.2f} m | Execute: {execute}")
    print("  Press Ctrl+C or Physical Ch 8 E-Stop at any time to halt.")
    print("============================================================")

    with StudicaRobot(host=host) as robot:
        t0 = time.monotonic()
        try:
            while (time.monotonic() - t0) < duration_sec:
                if robot.health().estop_engaged:
                    robot.drive.stop()
                    raise EStopEngagedError("E-Stop engaged — halting obstacle avoidance.")

                front = robot.lidar.min_distance(-35.0, 35.0)
                left = robot.lidar.min_distance(35.0, 105.0)
                right = robot.lidar.min_distance(-105.0, -35.0)

                vx, wz, state = compute_avoidance_command(
                    front,
                    left,
                    right,
                    forward_speed=forward_speed,
                    turn_speed=turn_speed,
                    clear_threshold_m=clear_dist,
                )

                f_s = f"{front:.2f}m" if front is not None else "--"
                l_s = f"{left:.2f}m" if left is not None else "--"
                r_s = f"{right:.2f}m" if right is not None else "--"
                print(f"[{state:18s}] Front={f_s:>6s} | Left={l_s:>6s} | Right={r_s:>6s} -> cmd(vx={vx:+.2f}, wz={wz:+.2f})")

                if execute:
                    robot.drive.set_velocity(vx=vx, vy=0.0, wz=wz)

                time.sleep(0.10)  # 10 Hz reactive control loop
        except KeyboardInterrupt:
            print("\n[INFO] Interrupted by operator — stopping robot cleanly.")
        finally:
            robot.drive.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="YDLidar reactive obstacle avoidance for Studica AMR.")
    parser.add_argument("--host", default="172.22.11.2", help="Robot IP (Dev: 172.22.11.2, Hotspot: 10.12.34.2)")
    parser.add_argument("--duration", type=float, default=20.0, help="Run duration in seconds (default: 20)")
    parser.add_argument("--speed", type=float, default=0.22, help="Cruise forward speed m/s (default: 0.22)")
    parser.add_argument("--turn-speed", type=float, default=0.55, help="Avoidance turn speed rad/s (default: 0.55)")
    parser.add_argument("--clearance", type=float, default=0.55, help="Obstacle threshold in meters (default: 0.55)")
    parser.add_argument("--execute", action="store_true", help="Enable live wheel commands (supervised area!)")
    args = parser.parse_args()

    run_obstacle_avoidance(
        host=args.host,
        duration_sec=args.duration,
        forward_speed=args.speed,
        turn_speed=args.turn_speed,
        clear_dist=args.clearance,
        execute=args.execute,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

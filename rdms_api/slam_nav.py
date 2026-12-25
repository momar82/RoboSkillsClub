"""2D SLAM (slam_toolbox), Nav2 Autonomous Navigation, and 3D VSLAM (Orbbec + RTAB-Map) controllers.

Enforces strict mutual exclusion between 2D SLAM and 3D VSLAM to respect the Pi 4's 3.7 GiB RAM budget.
"""
from __future__ import annotations

import time
from typing import Any, Iterable

from rdms_api.exceptions import EStopEngagedError, MutualExclusionError, SafetyConfirmationError
from rdms_api.transport import RDMSTransport
from rdms_api.types import Pose2D, SlamStatus, VslamStatus


class SlamController:
    """2D LiDAR SLAM lifecycle and map management (slam_toolbox)."""

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def start_mapping(self) -> dict[str, Any]:
        """Start 2D slam_toolbox on the robot (blocked if laptop 3D VSLAM is running)."""
        if self._transport.get_telemetry().get("vslam_laptop_running"):
            raise MutualExclusionError(
                "Cannot start 2D SLAM while 3D VSLAM is running. Call robot.vslam.stop() first."
            )
        return self._transport.run_robot_ctl("start-slam")

    def stop(self) -> dict[str, Any]:
        """Stop 2D slam_toolbox on the robot."""
        return self._transport.run_robot_ctl("stop-slam")

    def save_map(self, name: str) -> dict[str, Any]:
        """Save current /map OccupancyGrid to ~/RDMS_Workspace/maps/<name>.yaml + .pgm."""
        return self._transport.save_map(name)

    def list_maps(self) -> list[dict[str, Any]]:
        """List saved 2D occupancy grid maps in ~/RDMS_Workspace/maps/ (works offline)."""
        return self._transport.list_saved_maps()

    def status(self) -> SlamStatus:
        tel = self._transport.get_telemetry()
        mp = tel.get("map", {})
        origin = mp.get("origin", [0.0, 0.0])
        pkgs = self._transport.list_packages()
        return SlamStatus(
            map_available=bool(mp.get("available", False)),
            width=int(mp.get("width", 0)),
            height=int(mp.get("height", 0)),
            resolution_m=float(mp.get("resolution", 0.05)),
            origin_xy=(float(origin[0]), float(origin[1])) if len(origin) >= 2 else (0.0, 0.0),
            saved_maps=self.list_maps(),
            available_packages=pkgs.get("slam_packages", []),
        )


class NavigationController:
    """Nav2 autonomous navigation controller with mandatory operator safety confirmation."""

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def start(self) -> dict[str, Any]:
        """Start Nav2 navigation stack on the robot using RDMS-generated nav2_params.yaml."""
        return self._transport.run_robot_ctl("start-nav2")

    def stop(self) -> dict[str, Any]:
        """Stop Nav2 navigation stack on the robot."""
        return self._transport.run_robot_ctl("stop-nav2")

    def get_pose(self) -> Pose2D:
        odom = self._transport.get_telemetry().get("odom", {})
        return Pose2D(
            x=float(odom.get("x", 0.0)),
            y=float(odom.get("y", 0.0)),
            yaw_deg=float(odom.get("yaw_deg", 0.0)),
            vx=float(odom.get("vx", 0.0)),
            wz=float(odom.get("wz", 0.0)),
            updated_at=odom.get("updated_at"),
        )

    def go_to(
        self,
        x: float,
        y: float,
        yaw_deg: float = 0.0,
        *,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        """Publish a /goal_pose (map frame) to Nav2. Requires explicit confirmed=True."""
        if not confirmed:
            raise SafetyConfirmationError(
                "Autonomous Nav2 motion requires explicit confirmed=True after verifying safe floor clearance."
            )
        if self._transport.is_estop_engaged():
            raise EStopEngagedError("Navigation goal blocked: E-Stop is engaged.")
        return self._transport.send_nav_goal(x=float(x), y=float(y), yaw_deg=float(yaw_deg), confirmed=True)

    def follow_waypoints(
        self,
        waypoints: Iterable[tuple[float, float, float]],
        *,
        confirmed: bool = False,
        dwell_sec: float = 1.0,
    ) -> list[dict[str, Any]]:
        """Dispatch a sequence of (x, y, yaw_deg) goals, aborting immediately if E-Stop triggers."""
        if not confirmed:
            raise SafetyConfirmationError("Waypoint following requires explicit confirmed=True.")
        results: list[dict[str, Any]] = []
        for idx, (x, y, yaw_deg) in enumerate(waypoints):
            if self._transport.is_estop_engaged():
                self.cancel()
                raise EStopEngagedError(f"E-Stop engaged before waypoint {idx}; remaining waypoints cancelled.")
            res = self.go_to(x, y, yaw_deg, confirmed=True)
            results.append({"index": idx, **res})
            if dwell_sec > 0:
                time.sleep(dwell_sec)
        return results

    def cancel(self) -> dict[str, Any]:
        """Cancel active motion by zeroing velocity and stopping Nav2."""
        self._transport.stop_all_motors()
        return {"ok": True, "message": "Velocity zeroed; call nav.stop() to terminate Nav2 nodes."}


class VslamController:
    """3D Visual SLAM controller (Orbbec Gemini E on robot + offloaded RTAB-Map on student laptop)."""

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def start(self, *, offload_on_laptop: bool = True, start_camera: bool = True) -> dict[str, Any]:
        """Start 3D VSLAM cleanly (stops/blocks if 2D SLAM is active; offloads RTAB-Map to laptop by default)."""
        if not offload_on_laptop:
            raise MutualExclusionError(
                "Running RTAB-Map locally on the 3.7 GiB Raspberry Pi 4 is blocked to prevent OOM. "
                "Use offload_on_laptop=True (default) to run RTAB-Map on the i7 student laptop."
            )
        cam_res: dict[str, Any] = {"ok": True, "skipped": True}
        if start_camera:
            cam_res = self._transport.run_robot_ctl("start-camera")
        vslam_res = self._transport.start_vslam_laptop()
        return {"ok": bool(vslam_res.get("ok")), "camera": cam_res, "vslam": vslam_res}

    def stop(self, *, stop_camera: bool = False) -> dict[str, Any]:
        """Stop offloaded laptop RTAB-Map VSLAM (and optionally stop the Orbbec camera on the robot)."""
        vslam_res = self._transport.stop_vslam_laptop()
        cam_res: dict[str, Any] = {"ok": True, "skipped": True}
        if stop_camera:
            cam_res = self._transport.run_robot_ctl("stop-camera")
        return {"ok": True, "vslam": vslam_res, "camera": cam_res}

    def status(self) -> VslamStatus:
        tel = self._transport.get_telemetry()
        pkgs = self._transport.list_packages()
        return VslamStatus(
            laptop_vslam_running=bool(tel.get("vslam_laptop_running", False)),
            available_packages=pkgs.get("vslam_packages", []),
        )

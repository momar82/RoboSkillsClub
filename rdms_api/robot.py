"""Top-level StudicaRobot entry point for the RDMS v1.6 Python SDK."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from application import __version__ as RDMS_VERSION
from deployment.discovery.robot_discovery import discover_robots
from rdms_api.config import NetworkProfileName, RobotConfigManager
from rdms_api.motion import DriveController, MotorController
from rdms_api.sensors import BatteryMonitor, CameraSensor, DigitalIO, IMUSensor, LidarSensor
from rdms_api.slam_nav import NavigationController, SlamController, VslamController
from rdms_api.transport import RDMSTransport, TransportMode
from rdms_api.types import RobotHealth


class StudicaRobot:
    """Unified, Copilot-friendly Python API for the AMR Platform (Kit 70211 Compatible).

    Runs identically on the Student Ubuntu Laptop (via VS Code / CycloneDDS / local RDMS backend)
    and directly on the Studica VMX Raspberry Pi 4 (autonomous competition mode).

    Example:
        >>> from rdms_api import StudicaRobot
        >>> with StudicaRobot(host="172.22.11.2") as robot:
        ...     print("Battery:", robot.battery.voltage, "V")
        ...     robot.config.set_drive_type("2wd_diff", wheel_diameter_mm=100, track_width_mm=235)
        ...     robot.config.save_and_generate()
    """

    def __init__(
        self,
        host: Optional[str] = None,
        *,
        username: str = "vmx",
        port: int = 22,
        password: Optional[str] = None,
        profile: Optional[NetworkProfileName] = None,
        workspace_dir: Optional[str | Path] = None,
        dashboard_url: str = "http://127.0.0.1:8765",
        mode: TransportMode = "auto",
    ) -> None:
        ws = Path(workspace_dir or os.environ.get("RDMS_WORKSPACE_DIR", os.path.expanduser("~/RDMS_Workspace")))
        self.workspace_dir = ws.expanduser().resolve()
        self.config = RobotConfigManager(self.workspace_dir)

        if profile is not None:
            self.config.set_network_profile(profile)

        resolved_host = host
        if not resolved_host:
            active = self.config.network_profiles.get("active_profile", "development")
            resolved_host = (
                self.config.network_profiles.get("profiles", {})
                .get(active, {})
                .get("robot_ip_default", "172.22.11.2")
            )

        self.host = str(resolved_host)
        self.username = username
        self.port = port

        self._transport = RDMSTransport(
            host=self.host,
            username=username,
            port=port,
            password=password,
            workspace_dir=self.workspace_dir,
            dashboard_url=dashboard_url,
            mode=mode,
        )

        # Public sub-controllers
        self.drive = DriveController(self._transport, self.config)
        self.motors = MotorController(self._transport)
        self.lidar = LidarSensor(self._transport)
        self.imu = IMUSensor(self._transport)
        self.camera = CameraSensor(self._transport)
        self.battery = BatteryMonitor(self._transport)
        self.io = DigitalIO(self._transport)
        self.slam = SlamController(self._transport)
        self.nav = NavigationController(self._transport)
        self.vslam = VslamController(self._transport)

    def __enter__(self) -> "StudicaRobot":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        # Safety guarantee: always stop motors cleanly on context exit or exception/Ctrl+C
        try:
            self.drive.stop()
        except Exception:
            pass
        self.close()

    def close(self) -> None:
        """Shut down local ROS 2 bridge cleanly."""
        self._transport.close()

    @property
    def transport_mode(self) -> str:
        """Active transport mode: 'local_robot', 'hybrid', 'ros2', 'http', or 'offline'."""
        return self._transport.active_mode

    def health(self) -> RobotHealth:
        """Return a structured summary of robot connection, ROS 2 status, and safety state."""
        tel = self._transport.get_telemetry()
        return RobotHealth(
            version=RDMS_VERSION,
            mode=self._transport.active_mode,
            ros2_running=bool(tel.get("ros2_running", False)),
            robot_connected=self._transport.active_mode != "offline",
            robot_host=self.host,
            estop_engaged=self._transport.is_estop_engaged(),
            active_errors=list(tel.get("active_errors", [])),
        )

    def estop(self, reason: str = "Python API E-Stop") -> dict[str, Any]:
        """Engage software-interlocked E-Stop (stops cmd_vel, zeroes Titan, disables Titan)."""
        return self._transport.trigger_estop(reason=reason)

    def reset_estop(self) -> dict[str, Any]:
        """Clear software-interlocked E-Stop (blocked if physical DIO Ch 8 button is still pressed)."""
        return self._transport.reset_estop()

    # --- Robot ROS 2 Stack Lifecycle ---
    def start_core(self) -> dict[str, Any]:
        """Start official studica_control + rdms_tf_publisher + rdms_drive_bridge on robot."""
        return self._transport.run_robot_ctl("start-core")

    def stop_core(self) -> dict[str, Any]:
        """Stop studica_control and RDMS drive/TF nodes on robot."""
        return self._transport.run_robot_ctl("stop-core")

    def start_lidar(self) -> dict[str, Any]:
        """Start YDLidar 360-degree ROS 2 driver on robot."""
        return self._transport.run_robot_ctl("start-lidar")

    def stop_lidar(self) -> dict[str, Any]:
        """Stop YDLidar driver on robot."""
        return self._transport.run_robot_ctl("stop-lidar")

    def stop_all(self) -> dict[str, Any]:
        """Engage E-Stop and cleanly stop all RDMS/ROS 2 stacks on robot."""
        return self._transport.run_robot_ctl("stop-all")

    def apply_and_sync_config(self, *, sync_clock: bool = False, restart_core: bool = False) -> dict[str, Any]:
        """Validate, generate ROS 2 files, and push them to the robot over SSH."""
        return self.config.push_to_robot(
            host=self.host,
            username=self.username,
            port=self.port,
            sync_clock=sync_clock,
            restart_core=restart_core,
        )

    @staticmethod
    def discover(scan_subnet: bool = False, verify_identity: bool = True) -> list[dict[str, Any]]:
        """Auto-discover Studica VMX robots on local interfaces (never commands motors)."""
        return [c.__dict__ for c in discover_robots(scan_subnet=scan_subnet, verify_identity=verify_identity)]

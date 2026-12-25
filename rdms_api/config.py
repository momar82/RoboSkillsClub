"""Programmatic configuration management for mechanical geometry, sensor extrinsics, I/O, and networking.

Strictly separates mechanical geometry (mechanical.yaml) from sensor mounting extrinsics (sensors.yaml).
Works 100% offline on the student laptop or robot, and can push generated ROS 2 files to the robot over SSH.
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Literal, Optional

from application.core.config_generator import generate_all_ros_configs, generate_cyclonedds_xml
from application.core.config_loader import (
    PROJECT_ROOT,
    load_yaml,
    save_yaml,
    validate_mechanical_config,
    validate_sensor_config,
)
from application.networking.network_manager import sync_robot_clock
from deployment.ssh.ssh_client import RobotSSHClient
from rdms_api.exceptions import ConfigValidationError, RobotOfflineError

DriveType = Literal["2wd_diff", "4wd_diff", "4wd_mecanum", "3wd_omni"]
NetworkProfileName = Literal["development", "competition"]


class RobotConfigManager:
    """Read, edit, validate, generate, and deploy RDMS robot configurations."""

    def __init__(self, workspace_dir: Path, app_root: Optional[Path] = None) -> None:
        self.workspace_dir = Path(workspace_dir).expanduser().resolve()
        self.app_root = Path(app_root).resolve() if app_root else PROJECT_ROOT
        self.user_dir = self.workspace_dir / "config/user"
        self.generated_dir = self.workspace_dir / "config/generated"
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self.generated_dir.mkdir(parents=True, exist_ok=True)

        self._mechanical = self._load_with_fallback("mechanical.yaml", "robot/configuration/mechanical.yaml")
        self._sensors = self._load_with_fallback("sensors.yaml", "robot/configuration/sensors.yaml")
        self._hardware_io = self._load_with_fallback("hardware_io.yaml", "robot/configuration/hardware_io.yaml")
        self._network = self._load_with_fallback(
            "network_profiles.yaml", "application/configuration/network_profiles.yaml"
        )

    def _load_with_fallback(self, user_filename: str, fallback_rel: str) -> dict[str, Any]:
        user_path = self.user_dir / user_filename
        if user_path.is_file():
            return load_yaml(user_path)
        fallback = self.app_root / fallback_rel
        if fallback.is_file():
            return load_yaml(fallback)
        return {}

    @property
    def mechanical(self) -> dict[str, Any]:
        """Current mechanical geometry configuration (mutable copy via get/set or direct dict)."""
        return copy.deepcopy(self._mechanical)

    @property
    def sensors(self) -> dict[str, Any]:
        """Current sensor extrinsics & driver configuration (separated from mechanical geometry)."""
        return copy.deepcopy(self._sensors)

    @property
    def hardware_io(self) -> dict[str, Any]:
        """Current VMX/Titan hardware I/O mapping."""
        return copy.deepcopy(self._hardware_io)

    @property
    def network_profiles(self) -> dict[str, Any]:
        """Current Development/Competition network profile configuration."""
        return copy.deepcopy(self._network)

    def reload(self) -> None:
        """Reload all YAML configurations from disk."""
        self._mechanical = self._load_with_fallback("mechanical.yaml", "robot/configuration/mechanical.yaml")
        self._sensors = self._load_with_fallback("sensors.yaml", "robot/configuration/sensors.yaml")
        self._hardware_io = self._load_with_fallback("hardware_io.yaml", "robot/configuration/hardware_io.yaml")
        self._network = self._load_with_fallback(
            "network_profiles.yaml", "application/configuration/network_profiles.yaml"
        )

    def set_drive_type(
        self,
        drive_type: DriveType,
        *,
        wheel_diameter_mm: Optional[float] = None,
        track_width_mm: Optional[float] = None,
        wheelbase_mm: Optional[float] = None,
        wheel_radius_from_center_mm: Optional[float] = None,
        gear_ratio: Optional[float] = None,
        dist_per_tick_m: Optional[float] = None,
        max_linear_speed_mps: Optional[float] = None,
        max_angular_speed_radps: Optional[float] = None,
    ) -> "RobotConfigManager":
        """Configure the robot drive kinematics and drivetrain parameters."""
        valid_drives = {"2wd_diff", "4wd_diff", "4wd_mecanum", "3wd_omni"}
        if drive_type not in valid_drives:
            raise ConfigValidationError(f"Unsupported drive_type '{drive_type}'. Expected one of {sorted(valid_drives)}.")

        self._mechanical["drive_type"] = drive_type
        drivetrain = self._mechanical.setdefault("drivetrain", {})
        if wheel_diameter_mm is not None:
            if wheel_diameter_mm <= 0:
                raise ConfigValidationError("wheel_diameter_mm must be > 0.")
            d_m = round(float(wheel_diameter_mm) / 1000.0, 6)
            drivetrain["wheel_diameter_m"] = d_m
            drivetrain["wheel_radius_m"] = round(d_m / 2.0, 6)
        if gear_ratio is not None:
            if gear_ratio <= 0:
                raise ConfigValidationError("gear_ratio must be > 0.")
            drivetrain["gear_ratio"] = float(gear_ratio)
        if dist_per_tick_m is not None:
            if dist_per_tick_m <= 0:
                raise ConfigValidationError("dist_per_tick_m must be > 0.")
            drivetrain.setdefault("encoder", {})["dist_per_tick_m"] = float(dist_per_tick_m)

        limits = drivetrain.setdefault("limits", {})
        if max_linear_speed_mps is not None:
            limits["max_linear_speed_mps"] = float(max_linear_speed_mps)
        if max_angular_speed_radps is not None:
            limits["max_angular_speed_radps"] = float(max_angular_speed_radps)

        geom = self._mechanical.setdefault("drive_geometry", {}).setdefault(drive_type, {})
        if track_width_mm is not None:
            geom["track_width_m"] = round(float(track_width_mm) / 1000.0, 6)
        if wheelbase_mm is not None:
            geom["wheelbase_m"] = round(float(wheelbase_mm) / 1000.0, 6)
        if wheel_radius_from_center_mm is not None:
            geom["wheel_radius_from_center_m"] = round(float(wheel_radius_from_center_mm) / 1000.0, 6)
        return self

    def set_chassis(
        self,
        *,
        length_mm: float,
        width_mm: float,
        height_mm: float,
    ) -> "RobotConfigManager":
        """Set overall physical chassis bounding box (in millimetres)."""
        if min(length_mm, width_mm, height_mm) <= 0:
            raise ConfigValidationError("Chassis dimensions must all be > 0.")
        chassis = self._mechanical.setdefault("chassis", {})
        chassis["length_m"] = round(float(length_mm) / 1000.0, 6)
        chassis["width_m"] = round(float(width_mm) / 1000.0, 6)
        chassis["height_m"] = round(float(height_mm) / 1000.0, 6)
        return self

    def set_sensor_mount(
        self,
        sensor_key: str,
        *,
        x_m: float,
        y_m: float,
        z_m: float,
        roll_deg: float = 0.0,
        pitch_deg: float = 0.0,
        yaw_deg: float = 0.0,
        frame_id: Optional[str] = None,
        installed: Optional[bool] = None,
        enabled: Optional[bool] = None,
    ) -> "RobotConfigManager":
        """Update a sensor's physical mounting extrinsics relative to base_link (REP-103)."""
        sensors_map = self._sensors.setdefault("sensors", {})
        if sensor_key not in sensors_map:
            sensors_map[sensor_key] = {
                "name": sensor_key,
                "frame_id": frame_id or f"{sensor_key}_link",
                "parent_frame": "base_link",
                "installed": True if installed is None else installed,
                "enabled": True if enabled is None else enabled,
                "extrinsics": {},
            }
        entry = sensors_map[sensor_key]
        if frame_id is not None:
            entry["frame_id"] = frame_id
        if installed is not None:
            entry["installed"] = bool(installed)
        if enabled is not None:
            entry["enabled"] = bool(enabled)
        entry["extrinsics"] = {
            "x_m": round(float(x_m), 5),
            "y_m": round(float(y_m), 5),
            "z_m": round(float(z_m), 5),
            "roll_deg": round(float(roll_deg), 3),
            "pitch_deg": round(float(pitch_deg), 3),
            "yaw_deg": round(float(yaw_deg), 3),
        }
        return self

    def set_network_profile(self, profile_name: NetworkProfileName) -> "RobotConfigManager":
        """Select active network profile ('development' or 'competition')."""
        profiles = self._network.get("profiles", {})
        if profile_name not in profiles:
            raise ConfigValidationError(f"Unknown network profile '{profile_name}'. Available: {sorted(profiles)}")
        self._network["active_profile"] = profile_name
        return self

    def validate(self) -> dict[str, list[str]]:
        """Validate mechanical and sensor configurations against RDMS schema rules."""
        mech_errs = validate_mechanical_config(self._mechanical)
        sens_errs = validate_sensor_config(self._sensors)
        return {"mechanical_errors": mech_errs, "sensor_errors": sens_errs}

    def save_and_generate(self) -> dict[str, Any]:
        """Validate, save user YAMLs, and regenerate all derived ROS 2 configs + CycloneDDS XML."""
        errs = self.validate()
        if errs["mechanical_errors"] or errs["sensor_errors"]:
            raise ConfigValidationError(f"Configuration validation failed: {errs}")

        save_yaml(self.user_dir / "mechanical.yaml", self._mechanical)
        save_yaml(self.user_dir / "sensors.yaml", self._sensors)
        save_yaml(self.user_dir / "hardware_io.yaml", self._hardware_io)
        save_yaml(self.user_dir / "network_profiles.yaml", self._network)

        res = generate_all_ros_configs(self._mechanical, self._sensors, self._hardware_io, self.generated_dir)
        if not res.get("ok"):
            raise ConfigValidationError(f"Failed generating ROS 2 configs: {res}")

        active = self._network.get("active_profile", "development")
        profile_cfg = self._network.get("profiles", {}).get(active, {})
        lap_iface = profile_cfg.get("cyclonedds", {}).get("laptop_interface", "enp0s31f6")
        robot_iface = profile_cfg.get("cyclonedds", {}).get("robot_interface", "eth0")

        lap_xml = self.generated_dir / "cyclonedds.xml"
        lap_xml.write_text(generate_cyclonedds_xml(lap_iface, True), encoding="utf-8")
        robot_xml = self.generated_dir / "cyclonedds_robot.xml"
        robot_xml.write_text(generate_cyclonedds_xml(robot_iface, True), encoding="utf-8")

        res["generated_files"]["cyclonedds_laptop"] = str(lap_xml)
        res["generated_files"]["cyclonedds_robot"] = str(robot_xml)
        return res

    def push_to_robot(
        self,
        *,
        host: str = "172.22.11.2",
        username: str = "vmx",
        port: int = 22,
        password: Optional[str] = None,
        sync_clock: bool = False,
        restart_core: bool = False,
    ) -> dict[str, Any]:
        """Push validated user & generated ROS 2 configs to ~/RDMS_Workspace/config/ on the robot."""
        gen_result = self.save_and_generate()
        ssh = RobotSSHClient(host=host, username=username, port=port, password=password)
        test = ssh.test_connection()
        if not test.get("ok"):
            raise RobotOfflineError(f"Cannot reach robot {username}@{host}:{port}: {test.get('error')}")

        ssh.run("mkdir -p ~/RDMS_Workspace/config/user ~/RDMS_Workspace/config/generated")
        uploaded: list[str] = []
        for fname in ("mechanical.yaml", "sensors.yaml", "hardware_io.yaml", "network_profiles.yaml"):
            local = self.user_dir / fname
            if local.is_file():
                ssh.upload_file(local, f"/home/{username}/RDMS_Workspace/config/user/{fname}")
                uploaded.append(f"user/{fname}")
        for fname in ("studica_params.yaml", "ydlidar_params.yaml", "slam_toolbox.yaml", "nav2_params.yaml", "robot.urdf"):
            local = self.generated_dir / fname
            if local.is_file():
                ssh.upload_file(local, f"/home/{username}/RDMS_Workspace/config/generated/{fname}")
                uploaded.append(f"generated/{fname}")

        robot_xml = self.generated_dir / "cyclonedds_robot.xml"
        if robot_xml.is_file():
            ssh.upload_file(robot_xml, f"/home/{username}/RDMS_Workspace/config/generated/cyclonedds.xml")
            uploaded.append("generated/cyclonedds.xml")

        clock_res: Optional[dict[str, Any]] = None
        if sync_clock:
            clock_res = sync_robot_clock(ssh, confirm=True)

        restart_res: Optional[dict[str, Any]] = None
        if restart_core:
            r = ssh.run("bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh start-core", timeout=15.0)
            restart_res = {"ok": r.exit_code == 0, "stdout": r.stdout, "stderr": r.stderr}

        return {
            "ok": True,
            "host": host,
            "uploaded_files": uploaded,
            "generated_files": gen_result["generated_files"],
            "clock_sync": clock_res,
            "core_restarted": restart_res,
        }

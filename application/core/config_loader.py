"""Versioned YAML configuration loader and validator for RDMS."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REQUIRED_DRIVE_TYPES = {"2wd_diff", "4wd_diff", "4wd_mecanum", "4wd_xdrive", "3wd_omni"}
ALLOWED_UNITS = {"mm", "cm", "m"}


def load_yaml(path: Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping in {path}")
    return data


def save_yaml(path: Path, data: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(data, fh, sort_keys=False, allow_unicode=True)


def validate_mechanical_config(cfg: dict[str, Any]) -> list[str]:
    """Validate mechanical geometry config; returns list of error strings (empty = valid)."""
    errors: list[str] = []
    if cfg.get("config_type") != "mechanical_geometry":
        errors.append("config_type must be 'mechanical_geometry'")
    drive_type = cfg.get("drive_type")
    if drive_type not in REQUIRED_DRIVE_TYPES:
        errors.append(f"drive_type '{drive_type}' must be one of {sorted(REQUIRED_DRIVE_TYPES)}")
    if cfg.get("display_unit", "mm") not in ALLOWED_UNITS:
        errors.append(f"display_unit must be one of {sorted(ALLOWED_UNITS)}")

    chassis = cfg.get("chassis", {})
    for field in ("length_m", "width_m", "height_m"):
        val = chassis.get(field)
        if not isinstance(val, (int, float)) or val <= 0:
            errors.append(f"chassis.{field} must be a positive number")

    drivetrain = cfg.get("drivetrain", {})
    wd = drivetrain.get("wheel_diameter_m")
    if not isinstance(wd, (int, float)) or wd <= 0:
        errors.append("drivetrain.wheel_diameter_m must be positive")

    drive_geom = cfg.get("drive_geometry", {}).get(drive_type, {}) if drive_type else {}
    if not drive_geom:
        errors.append(f"Missing drive_geometry block for '{drive_type}'")
    elif drive_type in {"2wd_diff", "4wd_diff", "4wd_mecanum", "4wd_xdrive"}:
        tw = drive_geom.get("track_width_m")
        if not isinstance(tw, (int, float)) or tw <= 0:
            errors.append(f"drive_geometry.{drive_type}.track_width_m must be positive")
    elif drive_type == "3wd_omni":
        r = drive_geom.get("wheel_radius_from_center_m")
        if not isinstance(r, (int, float)) or r <= 0:
            errors.append("drive_geometry.3wd_omni.wheel_radius_from_center_m must be positive")

    return errors


def validate_sensor_config(cfg: dict[str, Any]) -> list[str]:
    """Validate sensor positioning/extrinsics config; returns list of error strings."""
    errors: list[str] = []
    if cfg.get("config_type") != "sensor_extrinsics":
        errors.append("config_type must be 'sensor_extrinsics'")
    sensors = cfg.get("sensors")
    if not isinstance(sensors, dict) or not sensors:
        errors.append("sensors mapping must be non-empty")
        return errors

    seen_frames: set[str] = set()
    for key, sensor in sensors.items():
        frame = sensor.get("frame_id")
        if not frame or not isinstance(frame, str):
            errors.append(f"sensors.{key}.frame_id must be a non-empty string")
        elif frame in seen_frames:
            errors.append(f"Duplicate TF frame_id '{frame}' in sensors.{key}")
        else:
            seen_frames.add(frame)

        ext = sensor.get("extrinsics", {})
        for axis in ("x_m", "y_m", "z_m", "roll_deg", "pitch_deg", "yaw_deg"):
            if not isinstance(ext.get(axis), (int, float)):
                errors.append(f"sensors.{key}.extrinsics.{axis} must be numeric")
    return errors


def get_project_version() -> str:
    version_file = PROJECT_ROOT / "VERSION"
    if version_file.is_file():
        return version_file.read_text(encoding="utf-8").strip()
    return "0.0.0"

"""Strongly typed data models for the RDMS Studica WorldSkills Python SDK."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class Pose2D:
    """2D robot pose and body-frame velocity in REP-103 coordinates."""

    x: float = 0.0
    y: float = 0.0
    yaw_deg: float = 0.0
    vx: float = 0.0
    wz: float = 0.0
    updated_at: Optional[str] = None


@dataclass(frozen=True)
class IMUReading:
    """Onboard VMX NavX 9-axis IMU orientation in degrees."""

    roll_deg: Optional[float] = None
    pitch_deg: Optional[float] = None
    yaw_deg: Optional[float] = None
    updated_at: Optional[str] = None


@dataclass(frozen=True)
class BatteryReading:
    """VMX onboard power monitor reading."""

    voltage: Optional[float] = None
    percentage: Optional[float] = None
    present: bool = False
    updated_at: Optional[str] = None


@dataclass(frozen=True)
class MotorStatus:
    """Titan Quad motor channel telemetry."""

    channel: int
    encoder: Optional[float] = None
    rpm: Optional[float] = None
    last_cmd: float = 0.0


@dataclass(frozen=True)
class DIOStatus:
    """Studica VMX DIO panel state (Ch 8 E-Stop is signal-only)."""

    estop_signal_normal: Optional[bool] = None
    estop_latched: bool = False
    push_button_pressed: Optional[bool] = None
    red_led: Optional[bool] = None
    green_led: Optional[bool] = None


@dataclass(frozen=True)
class LidarSnapshot:
    """Latest YDLidar 360-degree scan summary."""

    available: bool = False
    points_count: int = 0
    min_range_m: Optional[float] = None
    scan_points_xy: list[list[float]] = field(default_factory=list)
    updated_at: Optional[str] = None


@dataclass(frozen=True)
class SlamStatus:
    """2D SLAM (slam_toolbox) and map state."""

    map_available: bool = False
    width: int = 0
    height: int = 0
    resolution_m: float = 0.05
    origin_xy: tuple[float, float] = (0.0, 0.0)
    saved_maps: list[dict[str, Any]] = field(default_factory=list)
    available_packages: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class VslamStatus:
    """3D VSLAM (Orbbec Gemini E + offloaded RTAB-Map) state."""

    laptop_vslam_running: bool = False
    available_packages: list[str] = field(default_factory=list)
    camera_model: str = "Orbbec Gemini E (USB 2bc5:055c / 2bc5:065c)"
    recommended_host: str = "student_laptop"


@dataclass(frozen=True)
class RobotHealth:
    """High-level RDMS platform health snapshot."""

    version: str
    mode: str
    ros2_running: bool
    robot_connected: bool
    robot_host: str
    estop_engaged: bool
    active_errors: list[dict[str, Any]] = field(default_factory=list)

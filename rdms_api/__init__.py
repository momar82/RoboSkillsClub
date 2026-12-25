"""RDMS Studica WorldSkills Python SDK (v1.6.0).

Provides full programmatic robot setup, mechanical & sensor configuration,
safe motion control, VMX DIO/sensor telemetry, 2D SLAM/Nav2, and 3D VSLAM.
"""
from __future__ import annotations

from application import __version__
from rdms_api.config import RobotConfigManager
from rdms_api.exceptions import (
    ConfigValidationError,
    EStopEngagedError,
    HardwareUnavailableError,
    MutualExclusionError,
    RDMSError,
    RobotOfflineError,
    SafetyConfirmationError,
)
from rdms_api.robot import StudicaRobot
from rdms_api.types import (
    BatteryReading,
    DIOStatus,
    IMUReading,
    LidarSnapshot,
    MotorStatus,
    Pose2D,
    RobotHealth,
    SlamStatus,
    VslamStatus,
)

__all__ = [
    "__version__",
    "StudicaRobot",
    "RobotConfigManager",
    "Pose2D",
    "IMUReading",
    "BatteryReading",
    "MotorStatus",
    "DIOStatus",
    "LidarSnapshot",
    "SlamStatus",
    "VslamStatus",
    "RobotHealth",
    "RDMSError",
    "EStopEngagedError",
    "SafetyConfirmationError",
    "ConfigValidationError",
    "RobotOfflineError",
    "MutualExclusionError",
    "HardwareUnavailableError",
]

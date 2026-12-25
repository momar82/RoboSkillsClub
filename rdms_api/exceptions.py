"""Typed exceptions for the RDMS Studica WorldSkills Python SDK."""
from __future__ import annotations


class RDMSError(Exception):
    """Base exception for all RDMS Python API errors."""


class EStopEngagedError(RDMSError):
    """Raised when a motion or actuator command is blocked by the E-Stop interlock."""


class SafetyConfirmationError(RDMSError):
    """Raised when a potentially hazardous command lacks explicit operator confirmation."""


class ConfigValidationError(RDMSError):
    """Raised when mechanical, sensor, or I/O configuration fails schema validation."""


class RobotOfflineError(RDMSError):
    """Raised when an online robot/ROS 2 operation is attempted while offline."""


class MutualExclusionError(RDMSError):
    """Raised when starting 2D SLAM and 3D VSLAM simultaneously on the 3.7 GiB Pi 4."""


class HardwareUnavailableError(RDMSError):
    """Raised when accessing an unmounted or pending-integration hardware peripheral."""

"""Sensor and VMX Digital I/O interfaces for the AMR Platform (Kit 70211 Compatible)."""
from __future__ import annotations

import math
from typing import Any, Optional

from rdms_api.exceptions import HardwareUnavailableError
from rdms_api.transport import RDMSTransport
from rdms_api.types import BatteryReading, DIOStatus, IMUReading, LidarSnapshot


class LidarSensor:
    """Studica YDLidar 360-degree laser scanner interface (/scan)."""

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def snapshot(self) -> LidarSnapshot:
        lid = self._transport.get_telemetry().get("lidar", {})
        return LidarSnapshot(
            available=bool(lid.get("available", False)),
            points_count=int(lid.get("points_count", 0)),
            min_range_m=lid.get("min_range"),
            scan_points_xy=list(lid.get("scan_points", [])),
            updated_at=lid.get("updated_at"),
        )

    def min_distance(self, angle_min_deg: float = -30.0, angle_max_deg: float = 30.0) -> Optional[float]:
        """Compute minimum obstacle distance (meters) within an angular sector in base_link/laser frame."""
        snap = self.snapshot()
        if not snap.available or not snap.scan_points_xy:
            return None
        best: Optional[float] = None
        for pt in snap.scan_points_xy:
            if len(pt) < 2:
                continue
            x, y = float(pt[0]), float(pt[1])
            ang = math.degrees(math.atan2(y, x))
            if angle_min_deg <= ang <= angle_max_deg:
                dist = math.hypot(x, y)
                if best is None or dist < best:
                    best = dist
        return round(best, 4) if best is not None else None

    def is_path_clear(self, min_clearance_m: float = 0.45, half_angle_deg: float = 30.0) -> bool:
        """Return True only when scan data is available and no obstacle is closer than min_clearance_m."""
        d = self.min_distance(-abs(half_angle_deg), abs(half_angle_deg))
        if d is None:
            return False
        return d >= float(min_clearance_m)


class IMUSensor:
    """Onboard VMX NavX 9-axis IMU interface (/imu)."""

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def reading(self) -> IMUReading:
        imu = self._transport.get_telemetry().get("imu", {})
        return IMUReading(
            roll_deg=imu.get("roll_deg"),
            pitch_deg=imu.get("pitch_deg"),
            yaw_deg=imu.get("yaw_deg"),
            updated_at=imu.get("updated_at"),
        )

    @property
    def roll_deg(self) -> Optional[float]:
        return self.reading().roll_deg

    @property
    def pitch_deg(self) -> Optional[float]:
        return self.reading().pitch_deg

    @property
    def yaw_deg(self) -> Optional[float]:
        return self.reading().yaw_deg


class CameraSensor:
    """Orbbec Gemini E USB 3D depth camera interface (2bc5:055c RGB + 2bc5:065c Depth)."""

    RGB_TOPIC = "/camera/color/image_raw"
    DEPTH_TOPIC = "/camera/depth/image_raw"
    CAMERA_INFO_TOPIC = "/camera/color/camera_info"

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def start(self) -> dict[str, Any]:
        """Start Orbbec Gemini E ROS 2 driver on the robot (enforces mutual exclusion with 2D SLAM)."""
        return self._transport.run_robot_ctl("start-camera")

    def stop(self) -> dict[str, Any]:
        """Stop Orbbec Gemini E ROS 2 driver on the robot."""
        return self._transport.run_robot_ctl("stop-camera")

    def status(self) -> dict[str, Any]:
        pkgs = self._transport.list_packages()
        return {
            "model": "Orbbec Gemini E",
            "rgb_topic": self.RGB_TOPIC,
            "depth_topic": self.DEPTH_TOPIC,
            "camera_info_topic": self.CAMERA_INFO_TOPIC,
            "driver_installed": "orbbec_camera" in pkgs.get("driver_packages", []),
            "vslam_laptop_running": bool(self._transport.get_telemetry().get("vslam_laptop_running", False)),
        }


class BatteryMonitor:
    """VMX onboard power telemetry (/battery_state)."""

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def reading(self) -> BatteryReading:
        bat = self._transport.get_telemetry().get("battery", {})
        return BatteryReading(
            voltage=bat.get("voltage"),
            percentage=bat.get("percentage"),
            present=bool(bat.get("present", False)),
            updated_at=bat.get("updated_at"),
        )

    @property
    def voltage(self) -> Optional[float]:
        return self.reading().voltage

    @property
    def percentage(self) -> Optional[float]:
        return self.reading().percentage

    def is_low(self, threshold_v: float = 11.0) -> bool:
        v = self.voltage
        return v is not None and v < float(threshold_v)


class DigitalIO:
    """Confirmed Studica VMX DIO panel interface.

    Wired channels (verified on robot):
    - Red LED: HiCurrDIO Ch 21 (output)
    - Green LED: HiCurrDIO Ch 20 (output)
    - Push Button: FlexDIO Ch 11 (input, active-low)
    - E-Stop: FlexDIO Ch 8 (input, active-low, SIGNAL-ONLY)
    """

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def status(self) -> DIOStatus:
        dio = self._transport.get_telemetry().get("dio", {})
        return DIOStatus(
            estop_signal_normal=dio.get("estop_signal_normal"),
            estop_latched=bool(dio.get("estop_latched", False) or self._transport.local_estop_latched),
            push_button_pressed=dio.get("push_button_pressed"),
            red_led=dio.get("red_led"),
            green_led=dio.get("green_led"),
        )

    def set_red_led(self, on: bool) -> dict[str, Any]:
        return self._transport.set_dio_output("red_led", bool(on))

    def set_green_led(self, on: bool) -> dict[str, Any]:
        return self._transport.set_dio_output("green_led", bool(on))

    def set_output(self, name: str, value: bool) -> dict[str, Any]:
        if name not in {"red_led", "green_led"}:
            raise HardwareUnavailableError(
                f"DIO output '{name}' is not installed on this robot (pending hardware integration)."
            )
        return self._transport.set_dio_output(name, bool(value))

    @property
    def push_button_pressed(self) -> Optional[bool]:
        return self.status().push_button_pressed

    @property
    def estop_triggered(self) -> bool:
        s = self.status()
        return bool(s.estop_latched or (s.estop_signal_normal is False))

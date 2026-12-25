"""Safe drive and motor control primitives for AMR Platform (Kit 70211 Compatible).

Supports all 4 RDMS drive types (2wd_diff, 4wd_diff, 4wd_mecanum, 3wd_omni),
enforces velocity limits from mechanical.yaml, and blocks motion on E-Stop.
"""
from __future__ import annotations

import math
import time
from typing import Any

from rdms_api.config import RobotConfigManager
from rdms_api.exceptions import EStopEngagedError, SafetyConfirmationError
from rdms_api.transport import RDMSTransport
from rdms_api.types import MotorStatus, Pose2D


def _wrap_angle_deg(angle: float) -> float:
    return (angle + 180.0) % 360.0 - 180.0


class DriveController:
    """High-level safe chassis velocity and closed-loop displacement controller."""

    def __init__(self, transport: RDMSTransport, config: RobotConfigManager) -> None:
        self._transport = transport
        self._config = config

    def _limits(self) -> tuple[float, float, bool]:
        mech = self._config.mechanical
        limits = mech.get("drivetrain", {}).get("limits", {})
        max_v = float(limits.get("max_linear_speed_mps", 0.55))
        max_w = float(limits.get("max_angular_speed_radps", 2.0))
        is_holonomic = mech.get("drive_type", "2wd_diff") in {"4wd_mecanum", "3wd_omni"}
        return max_v, max_w, is_holonomic

    def set_velocity(self, vx: float = 0.0, vy: float = 0.0, wz: float = 0.0) -> dict[str, Any]:
        """Publish clamped body-frame velocity (m/s, m/s, rad/s) to /cmd_vel."""
        if self._transport.is_estop_engaged():
            raise EStopEngagedError("Motion blocked: Software-Interlocked E-Stop is engaged.")

        max_v, max_w, is_holonomic = self._limits()
        cvx = max(-max_v, min(max_v, float(vx)))
        cvy = max(-max_v, min(max_v, float(vy))) if is_holonomic else 0.0
        cwz = max(-max_w, min(max_w, float(wz)))
        return self._transport.publish_cmd_vel(cvx, cvy, cwz)

    def stop(self) -> dict[str, Any]:
        """Immediately zero /cmd_vel and all Titan motor channels."""
        return self._transport.stop_all_motors()

    def get_odometry(self) -> Pose2D:
        """Return latest fused/wheel odometry pose."""
        odom = self._transport.get_telemetry().get("odom", {})
        return Pose2D(
            x=float(odom.get("x", 0.0)),
            y=float(odom.get("y", 0.0)),
            yaw_deg=float(odom.get("yaw_deg", 0.0)),
            vx=float(odom.get("vx", 0.0)),
            wz=float(odom.get("wz", 0.0)),
            updated_at=odom.get("updated_at"),
        )

    def move_distance(
        self,
        meters: float,
        speed: float = 0.20,
        *,
        timeout_sec: float = 20.0,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        """Closed-loop straight-line motion using /odom feedback.

        Requires explicit `confirmed=True` to prevent accidental robot motion.
        Always stops motors cleanly in `finally` or immediately if E-Stop triggers.
        """
        if not confirmed:
            raise SafetyConfirmationError(
                "Closed-loop robot motion requires explicit confirmed=True after verifying safe clearance."
            )
        if self._transport.is_estop_engaged():
            raise EStopEngagedError("Motion blocked: E-Stop is engaged.")

        target_dist = abs(float(meters))
        direction = 1.0 if meters >= 0 else -1.0
        cmd_speed = direction * abs(float(speed))

        start = self.get_odometry()
        t0 = time.monotonic()
        traveled = 0.0
        try:
            while traveled < target_dist and (time.monotonic() - t0) < timeout_sec:
                if self._transport.is_estop_engaged():
                    self.stop()
                    raise EStopEngagedError("E-Stop triggered during move_distance(); robot halted.")
                self.set_velocity(vx=cmd_speed, vy=0.0, wz=0.0)
                time.sleep(0.05)
                cur = self.get_odometry()
                traveled = math.hypot(cur.x - start.x, cur.y - start.y)
        finally:
            self.stop()

        return {
            "ok": traveled >= target_dist * 0.95,
            "requested_m": meters,
            "traveled_m": round(traveled, 4),
            "elapsed_sec": round(time.monotonic() - t0, 2),
        }

    def turn_angle(
        self,
        degrees: float,
        angular_speed: float = 0.45,
        *,
        timeout_sec: float = 15.0,
        confirmed: bool = False,
    ) -> dict[str, Any]:
        """Closed-loop in-place rotation using onboard IMU yaw (with /odom fallback)."""
        if not confirmed:
            raise SafetyConfirmationError(
                "Closed-loop robot rotation requires explicit confirmed=True after verifying safe clearance."
            )
        if self._transport.is_estop_engaged():
            raise EStopEngagedError("Rotation blocked: E-Stop is engaged.")

        def _current_yaw() -> float:
            tel = self._transport.get_telemetry()
            imu_yaw = tel.get("imu", {}).get("yaw_deg")
            if imu_yaw is not None:
                return float(imu_yaw)
            return float(tel.get("odom", {}).get("yaw_deg", 0.0))

        start_yaw = _current_yaw()
        target_delta = float(degrees)
        direction = 1.0 if target_delta >= 0 else -1.0
        cmd_wz = direction * abs(float(angular_speed))

        t0 = time.monotonic()
        turned = 0.0
        prev_yaw = start_yaw
        try:
            while abs(turned) < abs(target_delta) and (time.monotonic() - t0) < timeout_sec:
                if self._transport.is_estop_engaged():
                    self.stop()
                    raise EStopEngagedError("E-Stop triggered during turn_angle(); robot halted.")
                self.set_velocity(vx=0.0, vy=0.0, wz=cmd_wz)
                time.sleep(0.05)
                cur_yaw = _current_yaw()
                turned += _wrap_angle_deg(cur_yaw - prev_yaw)
                prev_yaw = cur_yaw
        finally:
            self.stop()

        return {
            "ok": abs(turned) >= abs(target_delta) * 0.92,
            "requested_deg": degrees,
            "turned_deg": round(turned, 2),
            "elapsed_sec": round(time.monotonic() - t0, 2),
        }


class MotorController:
    """Safe bounded bench-test access to Studica Titan Quad motor channels (M0..M3)."""

    def __init__(self, transport: RDMSTransport) -> None:
        self._transport = transport

    def test_channel(
        self,
        channel: int,
        speed: float,
        duration_sec: float = 0.8,
        *,
        confirm_wheels_elevated: bool = False,
    ) -> dict[str, Any]:
        """Pulse a single Titan motor channel safely (clamped to +/-0.6 duty, max 3.0s)."""
        if not confirm_wheels_elevated:
            raise SafetyConfirmationError(
                "Motor bench test requires confirm_wheels_elevated=True before commanding Titan."
            )
        if self._transport.is_estop_engaged():
            raise EStopEngagedError("Motor bench test blocked by active E-Stop interlock.")
        if channel not in {0, 1, 2, 3}:
            raise ValueError(f"Titan channel must be 0..3, got {channel}.")
        return self._transport.test_motor_channel(
            channel=channel,
            speed=max(-0.6, min(0.6, float(speed))),
            duration_sec=max(0.1, min(3.0, float(duration_sec))),
            confirm_wheels_elevated=True,
        )

    def get_status(self, channel: int) -> MotorStatus:
        if channel not in {0, 1, 2, 3}:
            raise ValueError(f"Titan channel must be 0..3, got {channel}.")
        m = self._transport.get_telemetry().get("motors", {}).get(f"m_{channel}", {})
        return MotorStatus(
            channel=channel,
            encoder=m.get("encoder"),
            rpm=m.get("rpm"),
            last_cmd=float(m.get("last_cmd", 0.0)),
        )

    def all_status(self) -> list[MotorStatus]:
        return [self.get_status(ch) for ch in range(4)]

    def stop_all(self) -> dict[str, Any]:
        return self._transport.stop_all_motors()

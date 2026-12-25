"""Unified transport layer for rdms_api: native ROS 2 (rclpy), local Dashboard HTTP, and SSH control.

Automatically selects the best available transport so student scripts run identically:
- On the Student Laptop inside VS Code (HTTP to local Dashboard backend and/or direct ROS 2 + SSH)
- Directly on the Studica VMX Robot in autonomous competition mode (native ROS 2 + local rdms_robot_ctl.sh)
- Offline without a robot connected (graceful errors for live hardware, full access to configs & saved maps)
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Literal, Optional

from application.core.ros2_bridge import ROS2_NATIVE_AVAILABLE, ROS2Bridge
from deployment.ssh.ssh_client import RobotSSHClient
from rdms_api.exceptions import MutualExclusionError, RobotOfflineError

TransportMode = Literal["auto", "ros2", "http", "local_robot"]


class RDMSTransport:
    """Internal transport adapter backing StudicaRobot sub-controllers."""

    def __init__(
        self,
        *,
        host: str = "172.22.11.2",
        username: str = "vmx",
        port: int = 22,
        password: Optional[str] = None,
        workspace_dir: Path,
        dashboard_url: str = "http://127.0.0.1:8765",
        mode: TransportMode = "auto",
    ) -> None:
        self.host = host
        self.username = username
        self.port = port
        self._password = password
        self.workspace_dir = Path(workspace_dir).expanduser().resolve()
        self.dashboard_url = dashboard_url.rstrip("/")
        self.requested_mode: TransportMode = mode

        self._ros2: Optional[ROS2Bridge] = None
        self._ssh: Optional[RobotSSHClient] = None
        self._http_available = False
        self._is_on_robot = self._detect_running_on_robot()
        self.active_mode: str = "offline"

        # Local software E-Stop mirror (enforced even in offline/HTTP mode)
        self.local_estop_latched: bool = False
        self._init_transport()

    @staticmethod
    def _detect_running_on_robot() -> bool:
        return Path("/usr/local/lib/vmxpi/libvmxpi_hal_cpp.so").is_file()

    def _check_http_health(self, timeout: float = 1.0) -> bool:
        try:
            req = urllib.request.Request(f"{self.dashboard_url}/api/v1/health", method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status == 200
        except Exception:
            return False

    def _init_transport(self) -> None:
        if self.requested_mode == "http":
            self._http_available = self._check_http_health()
            self.active_mode = "http" if self._http_available else "offline"
            return

        if self.requested_mode in {"ros2", "local_robot"}:
            if ROS2_NATIVE_AVAILABLE:
                self._ros2 = ROS2Bridge(self.workspace_dir)
                self._ros2.start()
                self.active_mode = "local_robot" if self._is_on_robot else "ros2"
            else:
                self.active_mode = "offline"
            return

        # Auto mode: prefer native ROS 2 on robot; on laptop prefer HTTP dashboard if up, plus ROS 2 if available
        if self._is_on_robot:
            if ROS2_NATIVE_AVAILABLE:
                self._ros2 = ROS2Bridge(self.workspace_dir)
                self._ros2.start()
                self.active_mode = "local_robot"
            else:
                self.active_mode = "offline"
            return

        self._http_available = self._check_http_health()
        if ROS2_NATIVE_AVAILABLE:
            self._ros2 = ROS2Bridge(self.workspace_dir)
            self._ros2.start()

        if self._ros2 is not None and self._http_available:
            self.active_mode = "hybrid"
        elif self._http_available:
            self.active_mode = "http"
        elif self._ros2 is not None:
            self.active_mode = "ros2"
        else:
            self.active_mode = "offline"

    def close(self) -> None:
        if self._ros2 is not None:
            try:
                self._ros2.stop()
            except Exception:
                pass
            self._ros2 = None

    def get_ssh(self) -> RobotSSHClient:
        if self._ssh is None:
            self._ssh = RobotSSHClient(
                host=self.host,
                username=self.username,
                port=self.port,
                password=self._password,
            )
        return self._ssh

    def http_request(
        self,
        method: str,
        path: str,
        payload: Optional[dict[str, Any]] = None,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        url = f"{self.dashboard_url}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {"ok": True}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                err_json = json.loads(body)
                detail = err_json.get("detail", body)
            except Exception:
                detail = body
            return {"ok": False, "status_code": exc.code, "error": str(detail)}
        except Exception as exc:
            return {"ok": False, "error": f"Dashboard HTTP unavailable ({self.dashboard_url}): {exc}"}

    def get_telemetry(self) -> dict[str, Any]:
        if self._ros2 is not None and self._ros2.telemetry.get("ros2_running"):
            snap = self._ros2.get_snapshot()
            if self.local_estop_latched:
                snap["software_estop_engaged"] = True
            return snap
        if self._http_available or self._check_http_health(timeout=0.5):
            self._http_available = True
            res = self.http_request("GET", "/api/v1/status/live", timeout=3.0)
            snap_raw = res.get("ros2_telemetry") or res.get("telemetry")
            if isinstance(snap_raw, dict):
                snap = dict(snap_raw)
                if self.local_estop_latched:
                    snap["software_estop_engaged"] = True
                return snap
        return {
            "ros2_native_available": ROS2_NATIVE_AVAILABLE,
            "ros2_running": False,
            "software_estop_engaged": self.local_estop_latched,
            "battery": {"voltage": None, "percentage": None, "present": False, "updated_at": None},
            "imu": {"roll_deg": None, "pitch_deg": None, "yaw_deg": None, "updated_at": None},
            "odom": {"x": 0.0, "y": 0.0, "yaw_deg": 0.0, "vx": 0.0, "wz": 0.0, "updated_at": None},
            "dio": {
                "estop_signal_normal": None,
                "estop_latched": self.local_estop_latched,
                "push_button_pressed": None,
                "red_led": None,
                "green_led": None,
            },
            "motors": {f"m_{i}": {"encoder": None, "rpm": None, "last_cmd": 0.0} for i in range(4)},
            "lidar": {"available": False, "points_count": 0, "min_range": None, "scan_points": [], "updated_at": None},
            "map": {"available": False, "width": 0, "height": 0, "resolution": 0.05, "origin": [0.0, 0.0]},
            "vslam_laptop_running": False,
            "active_errors": [],
        }

    def is_estop_engaged(self) -> bool:
        if self.local_estop_latched:
            return True
        tel = self.get_telemetry()
        return bool(
            tel.get("software_estop_engaged")
            or tel.get("dio", {}).get("estop_latched")
            or (tel.get("dio", {}).get("estop_signal_normal") is False)
        )

    def publish_cmd_vel(self, vx: float, vy: float, wz: float) -> dict[str, Any]:
        if self._ros2 is not None and self._ros2.telemetry.get("ros2_running"):
            return self._ros2.publish_cmd_vel(vx, vy, wz)
        if self._http_available or self._check_http_health(timeout=0.5):
            self._http_available = True
            return self.http_request("POST", "/api/v1/drive/cmd_vel", {"vx": vx, "vy": vy, "wz": wz})
        raise RobotOfflineError("Neither native ROS 2 nor local RDMS Dashboard HTTP backend is reachable.")

    def test_motor_channel(
        self,
        channel: int,
        speed: float,
        duration_sec: float,
        confirm_wheels_elevated: bool,
    ) -> dict[str, Any]:
        if self._ros2 is not None and self._ros2.telemetry.get("ros2_running"):
            return self._ros2.test_motor_channel(channel, speed, duration_sec, confirm_wheels_elevated)
        if self._http_available or self._check_http_health(timeout=0.5):
            self._http_available = True
            return self.http_request(
                "POST",
                "/api/v1/motors/test",
                {
                    "channel": channel,
                    "speed": speed,
                    "duration_sec": duration_sec,
                    "confirm_wheels_elevated": confirm_wheels_elevated,
                },
            )
        raise RobotOfflineError("Cannot test motor channel while offline (no ROS 2 or Dashboard backend).")

    def stop_all_motors(self) -> dict[str, Any]:
        if self._ros2 is not None and self._ros2.telemetry.get("ros2_running"):
            return self._ros2.stop_all_motors()
        if self._http_available or self._check_http_health(timeout=0.5):
            return self.http_request("POST", "/api/v1/motors/stop")
        return {"ok": True, "offline_noop": True}

    def set_dio_output(self, name: str, value: bool) -> dict[str, Any]:
        if self._ros2 is not None and self._ros2.telemetry.get("ros2_running"):
            return self._ros2.set_dio_output(name, value)
        if self._http_available or self._check_http_health(timeout=0.5):
            return self.http_request("POST", "/api/v1/gpio/output", {"name": name, "value": value})
        raise RobotOfflineError("Cannot command VMX DIO while offline.")

    def send_nav_goal(self, x: float, y: float, yaw_deg: float, confirmed: bool) -> dict[str, Any]:
        if self._ros2 is not None and self._ros2.telemetry.get("ros2_running"):
            return self._ros2.send_nav_goal(x, y, yaw_deg, confirmed)
        if self._http_available or self._check_http_health(timeout=0.5):
            return self.http_request(
                "POST",
                "/api/v1/slam/nav/goal",
                {"x": x, "y": y, "yaw_deg": yaw_deg, "confirmed": confirmed},
            )
        raise RobotOfflineError("Cannot send Nav2 goal while offline.")

    def trigger_estop(self, reason: str = "Python API E-Stop") -> dict[str, Any]:
        self.local_estop_latched = True
        if self._ros2 is not None and self._ros2.telemetry.get("ros2_running"):
            ssh = None if self._is_on_robot else self.get_ssh()
            return self._ros2.trigger_estop(reason=reason, ssh_client=ssh)
        if self._http_available or self._check_http_health(timeout=0.5):
            return self.http_request("POST", "/api/v1/estop/engage")
        if self._is_on_robot:
            return self.run_robot_ctl("estop")
        return {
            "ok": True,
            "estop_engaged": True,
            "reason": reason,
            "offline_latched": True,
            "safety_notice": "Software-interlocked stop latched locally (Ch 8 is signal-only).",
        }

    def reset_estop(self) -> dict[str, Any]:
        tel = self.get_telemetry()
        if tel.get("dio", {}).get("estop_signal_normal") is False:
            return {"ok": False, "error": "Cannot reset: VMX DIO Ch 8 physical E-Stop button is still pressed."}
        self.local_estop_latched = False
        if self._ros2 is not None and self._ros2.telemetry.get("ros2_running"):
            return self._ros2.reset_estop()
        if self._http_available or self._check_http_health(timeout=0.5):
            return self.http_request("POST", "/api/v1/estop/reset")
        return {"ok": True, "estop_engaged": False}

    def run_robot_ctl(self, action: str) -> dict[str, Any]:
        """Run a lifecycle action via rdms_robot_ctl.sh (locally on robot, via HTTP backend, or via SSH)."""
        ctl_script = self.workspace_dir / "app/robot/scripts/rdms_robot_ctl.sh"
        if self._is_on_robot and ctl_script.is_file():
            proc = subprocess.run(["bash", str(ctl_script), action], capture_output=True, text=True, timeout=20)
            if proc.returncode == 2:
                raise MutualExclusionError(proc.stderr.strip() or proc.stdout.strip())
            return {
                "ok": proc.returncode == 0,
                "action": action,
                "stdout": proc.stdout.strip(),
                "stderr": proc.stderr.strip(),
            }

        if self._http_available or self._check_http_health(timeout=0.5):
            res = self.http_request("POST", "/api/v1/robot/control", {"action": action}, timeout=20.0)
            if not res.get("ok") and "mutual exclusion" in str(res.get("stderr", "") + res.get("error", "")).lower():
                raise MutualExclusionError(str(res.get("stderr") or res.get("error")))
            if res.get("ok") or res.get("status_code") not in (None, 503):
                return res

        # Direct SSH fallback from student laptop
        ssh = self.get_ssh()
        r = ssh.run(f"bash ~/RDMS_Workspace/app/robot/scripts/rdms_robot_ctl.sh {action}", timeout=20.0)
        if r.exit_code == 2:
            raise MutualExclusionError(r.stderr.strip() or r.stdout.strip())
        if r.exit_code != 0 and ("Permission denied" in r.stderr or "unreachable" in r.stderr or "timed out" in r.stderr):
            raise RobotOfflineError(f"Robot SSH failed ({self.username}@{self.host}): {r.stderr}")
        return {"ok": r.exit_code == 0, "action": action, "stdout": r.stdout, "stderr": r.stderr}

    def list_saved_maps(self) -> list[dict[str, Any]]:
        if self._ros2 is not None:
            return self._ros2.list_saved_maps()
        maps_dir = self.workspace_dir / "maps"
        if not maps_dir.is_dir():
            return []
        maps: list[dict[str, Any]] = []
        for yml in sorted(maps_dir.glob("*.yaml")):
            pgm = yml.with_suffix(".pgm")
            maps.append(
                {
                    "name": yml.stem,
                    "yaml_path": str(yml),
                    "pgm_exists": pgm.is_file(),
                }
            )
        return maps

    def save_map(self, name: str) -> dict[str, Any]:
        if self._ros2 is not None:
            return self._ros2.save_map(name)
        if self._http_available or self._check_http_health(timeout=0.5):
            return self.http_request("POST", "/api/v1/slam/maps/save", {"name": name}, timeout=15.0)
        raise RobotOfflineError("Cannot save ROS 2 map while offline.")

    def start_vslam_laptop(self) -> dict[str, Any]:
        if self._ros2 is not None and not self._is_on_robot:
            return self._ros2.start_vslam_laptop()
        if self._http_available or self._check_http_health(timeout=0.5):
            return self.http_request("POST", "/api/v1/vslam/start", timeout=15.0)
        raise RobotOfflineError("Offloaded RTAB-Map VSLAM requires the student laptop ROS 2 environment.")

    def stop_vslam_laptop(self) -> dict[str, Any]:
        if self._ros2 is not None and not self._is_on_robot:
            return self._ros2.stop_vslam_laptop()
        if self._http_available or self._check_http_health(timeout=0.5):
            return self.http_request("POST", "/api/v1/vslam/stop", timeout=10.0)
        return {"ok": True, "offline_noop": True}

    def list_packages(self) -> dict[str, list[str]]:
        if self._ros2 is not None:
            return self._ros2.list_slam_vslam_packages()
        if self._http_available or self._check_http_health(timeout=0.5):
            res = self.http_request("GET", "/api/v1/slam/overview", timeout=5.0)
            if "packages" in res:
                return res["packages"]
        return {"slam_packages": [], "vslam_packages": [], "driver_packages": []}

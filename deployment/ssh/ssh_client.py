"""SSH & SFTP execution wrapper with key-first auth, zero secret leakage, and robot inspection."""
from __future__ import annotations

import json
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from application.logging.logger import TargetLogger, redact_secrets


@dataclass
class SSHResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_sec: float


class RobotSSHClient:
    """Connects to the Studica robot using SSH keys first, or runtime Paramiko password auth.

    Never passes passwords on the command line (avoiding ps exposure) and never logs secrets.
    """

    def __init__(
        self,
        host: str,
        username: str = "vmx",
        port: int = 22,
        password: Optional[str] = None,
        key_filename: Optional[str] = None,
        timeout_sec: float = 8.0,
        logger: Optional[TargetLogger] = None,
    ) -> None:
        self.host = host
        self.username = username
        self.port = port
        self._password = password
        self.key_filename = key_filename
        self.timeout_sec = timeout_sec
        self.logger = logger or TargetLogger("rdms.ssh")
        if password:
            self.logger.register_secret(password)

    def _has_paramiko(self) -> bool:
        try:
            import paramiko  # noqa: F401
            return True
        except ImportError:
            return False

    def run(
        self,
        command: str,
        timeout: float = 60.0,
        line_callback: Optional[Callable[[str], None]] = None,
    ) -> SSHResult:
        """Execute a remote command on the robot."""
        t0 = time.monotonic()
        if self._has_paramiko():
            return self._run_paramiko(command, timeout=timeout, line_callback=line_callback)
        if self._password:
            raise RuntimeError(
                "Password SSH authentication requires 'paramiko' (never passed via CLI). "
                "Install paramiko in the RDMS venv or configure SSH key authentication."
            )
        return self._run_openssh_key(command, timeout=timeout, line_callback=line_callback, t0=t0)

    def _run_openssh_key(
        self,
        command: str,
        timeout: float,
        line_callback: Optional[Callable[[str], None]],
        t0: float,
    ) -> SSHResult:
        cmd = [
            "ssh",
            "-o", "BatchMode=yes",
            "-o", f"ConnectTimeout={int(self.timeout_sec)}",
            "-o", "StrictHostKeyChecking=accept-new",
            "-p", str(self.port),
        ]
        if self.key_filename:
            cmd.extend(["-i", self.key_filename])
        cmd.append(f"{self.username}@{self.host}")
        cmd.append(command)

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        stdout_lines: list[str] = []
        assert proc.stdout is not None
        for line in proc.stdout:
            clean = redact_secrets(line.rstrip("\n"), [self._password] if self._password else None)
            stdout_lines.append(clean)
            if line_callback:
                line_callback(clean)
        _, stderr = proc.communicate(timeout=timeout)
        return SSHResult(
            exit_code=proc.returncode,
            stdout="\n".join(stdout_lines),
            stderr=redact_secrets(stderr.strip(), [self._password] if self._password else None),
            duration_sec=round(time.monotonic() - t0, 3),
        )

    def _run_paramiko(
        self,
        command: str,
        timeout: float,
        line_callback: Optional[Callable[[str], None]],
    ) -> SSHResult:
        import paramiko  # type: ignore

        t0 = time.monotonic()
        client = paramiko.SSHClient()
        client.load_system_host_keys()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.connect(
                hostname=self.host,
                port=self.port,
                username=self.username,
                password=self._password,
                key_filename=self.key_filename,
                timeout=self.timeout_sec,
                look_for_keys=True,
                allow_agent=True,
            )
            _, stdout, stderr = client.exec_command(command, timeout=timeout)
            out_lines: list[str] = []
            for raw in iter(stdout.readline, ""):
                clean = redact_secrets(raw.rstrip("\n"), [self._password] if self._password else None)
                out_lines.append(clean)
                if line_callback:
                    line_callback(clean)
            err_text = redact_secrets(
                stderr.read().decode("utf-8", errors="replace").strip(),
                [self._password] if self._password else None,
            )
            exit_code = stdout.channel.recv_exit_status()
            return SSHResult(
                exit_code=exit_code,
                stdout="\n".join(out_lines),
                stderr=err_text,
                duration_sec=round(time.monotonic() - t0, 3),
            )
        finally:
            client.close()

    def test_connection(self) -> dict[str, Any]:
        """Verify SSH reachability and return basic remote identity (no motor commands)."""
        try:
            res = self.run("echo RDMS_SSH_OK && hostname && uname -m && date -u +%s", timeout=10.0)
            if res.exit_code != 0 or "RDMS_SSH_OK" not in res.stdout:
                return {"connected": False, "host": self.host, "error": res.stderr or "SSH check failed"}
            lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
            robot_epoch = int(lines[3]) if len(lines) > 3 and lines[3].isdigit() else None
            local_epoch = int(time.time())
            drift_sec = abs(local_epoch - robot_epoch) if robot_epoch is not None else None
            return {
                "connected": True,
                "host": self.host,
                "username": self.username,
                "hostname": lines[1] if len(lines) > 1 else "",
                "architecture": lines[2] if len(lines) > 2 else "",
                "latency_sec": res.duration_sec,
                "clock_drift_sec": drift_sec,
                "clock_drift_warning": (drift_sec is not None and drift_sec > 2),
            }
        except Exception as exc:
            return {"connected": False, "host": self.host, "error": redact_secrets(str(exc))}

    def inspect_robot(self) -> dict[str, Any]:
        """Collect read-only robot OS, hardware, VMX HAL, ROS 2, USB, and workspace status."""
        probe_script = r"""python3 - << 'PY'
import json, os, platform, shutil, subprocess, time
def cmd(c):
    try:
        r = subprocess.run(c, shell=True, capture_output=True, text=True, timeout=6)
        return r.stdout.strip()
    except Exception:
        return ""
os_name = ""
if os.path.isfile("/etc/os-release"):
    for ln in open("/etc/os-release"):
        if ln.startswith("PRETTY_NAME="):
            os_name = ln.split("=", 1)[1].strip().strip('"')
model = ""
if os.path.isfile("/proc/device-tree/model"):
    model = open("/proc/device-tree/model", "rb").read().replace(b"\x00", b"").decode(errors="ignore").strip()
du = shutil.disk_usage("/")
ros_nodes = cmd("bash -c 'source /opt/ros/humble/setup.bash 2>/dev/null; export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp; [ -f ~/cyclonedds.xml ] && export CYCLONEDDS_URI=file://$HOME/cyclonedds.xml; timeout 3 ros2 node list 2>/dev/null'").splitlines()
data = {
    "hostname": platform.node(),
    "hardware_model": model,
    "os": os_name,
    "kernel": platform.release(),
    "architecture": platform.machine(),
    "python_version": platform.python_version(),
    "ros2_distros": sorted(os.listdir("/opt/ros")) if os.path.isdir("/opt/ros") else [],
    "vmx_hal_present": os.path.isfile("/usr/local/lib/vmxpi/libvmxpi_hal_cpp.so"),
    "studica_ws_present": os.path.isdir(os.path.expanduser("~/studica_ws/install/studica_control")),
    "ydlidar_ws_present": os.path.isdir(os.path.expanduser("~/ydlidar_ros2_ws/install/ydlidar_ros2_driver")),
    "orbbec_ws_present": os.path.isdir(os.path.expanduser("~/orbbec_ws/install/orbbec_camera")),
    "rdms_workspace_present": os.path.isdir(os.path.expanduser("~/RDMS_Workspace")),
    "disk_total_gb": round(du.total / (1024**3), 2),
    "disk_free_gb": round(du.free / (1024**3), 2),
    "usb_devices": [ln for ln in cmd("lsusb").splitlines() if ln.strip()],
    "lidar_device": os.path.exists("/dev/ydlidar") or os.path.exists("/dev/ttyUSB0"),
    "running_nodes": [n for n in ros_nodes if n.strip()],
    "robot_utc_epoch": int(time.time()),
}
print(json.dumps(data))
PY"""
        res = self.run(probe_script, timeout=20.0)
        if res.exit_code != 0:
            return {"ok": False, "error": res.stderr or "Inspection failed"}
        try:
            payload = json.loads(res.stdout.splitlines()[-1])
            payload["ok"] = True
            payload["clock_drift_sec"] = abs(int(time.time()) - int(payload["robot_utc_epoch"]))
            return payload
        except Exception as exc:
            return {"ok": False, "error": f"Failed to parse robot probe JSON: {exc}", "raw": res.stdout}

    def upload_file(self, local_path: Path, remote_path: str) -> None:
        """Transfer a file to the robot over SFTP (Paramiko) or scp (key auth)."""
        local = Path(local_path)
        if not local.is_file():
            raise FileNotFoundError(f"Local file not found: {local}")
        if self._has_paramiko():
            import paramiko  # type: ignore

            client = paramiko.SSHClient()
            client.load_system_host_keys()
            client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            try:
                client.connect(
                    hostname=self.host,
                    port=self.port,
                    username=self.username,
                    password=self._password,
                    key_filename=self.key_filename,
                    timeout=self.timeout_sec,
                    look_for_keys=True,
                    allow_agent=True,
                )
                sftp = client.open_sftp()
                try:
                    sftp.put(str(local), remote_path)
                finally:
                    sftp.close()
            finally:
                client.close()
            return

        cmd = [
            "scp",
            "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=accept-new",
            "-P", str(self.port),
            str(local),
            f"{self.username}@{self.host}:{shlex.quote(remote_path)}",
        ]
        subprocess.run(cmd, check=True, timeout=120)

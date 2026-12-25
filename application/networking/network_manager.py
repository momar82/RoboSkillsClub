"""Laptop system inspection, dual network profile management, CycloneDDS switching, and clock sync."""
from __future__ import annotations

import grp
import os
import platform
import pwd
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

import psutil

from application.core.config_generator import generate_cyclonedds_xml
from application.core.config_loader import load_yaml, save_yaml
from deployment.discovery.robot_discovery import inspect_local_interfaces
from deployment.ssh.ssh_client import RobotSSHClient


def _cmd(args: list[str], timeout: float = 5.0) -> tuple[int, str]:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout.strip() or r.stderr.strip())
    except Exception as exc:
        return 1, str(exc)


def get_laptop_system_info(workspace_dir: Path) -> dict[str, Any]:
    """Collect real student laptop OS, network, ROS 2, storage, and hardware status."""
    os_name = platform.platform()
    if Path("/etc/os-release").is_file():
        for ln in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if ln.startswith("PRETTY_NAME="):
                os_name = ln.split("=", 1)[1].strip().strip('"')

    du = shutil.disk_usage("/")
    vm = psutil.virtual_memory()
    ifaces = inspect_local_interfaces()

    wifi_status = "unknown"
    eth_status = "unknown"
    rc, nm_out = _cmd(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"])
    if rc == 0:
        for line in nm_out.splitlines():
            parts = line.split(":")
            if len(parts) >= 4:
                dev, typ, state, conn = parts[0], parts[1], parts[2], parts[3]
                if typ == "wifi":
                    wifi_status = f"{state} ({conn or dev})"
                elif typ == "ethernet":
                    eth_status = f"{state} ({conn or dev})"

    ros_distros = sorted(os.listdir("/opt/ros")) if os.path.isdir("/opt/ros") else []
    in_input_group = False
    current_user = os.environ.get("USER", "")
    try:
        current_user = pwd.getpwuid(os.getuid()).pw_name
        in_input_group = any(
            g.gr_name == "input" and current_user in g.gr_mem for g in grp.getgrall()
        )
    except Exception:
        pass

    return {
        "hostname": platform.node(),
        "user": current_user,
        "os": os_name,
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "cpu_count": os.cpu_count() or 1,
        "cpu_percent": psutil.cpu_percent(interval=None),
        "ram_total_gb": round(vm.total / (1024**3), 2),
        "ram_used_percent": vm.percent,
        "disk_total_gb": round(du.total / (1024**3), 2),
        "disk_free_gb": round(du.free / (1024**3), 2),
        "python_version": platform.python_version(),
        "ros2_distros": ros_distros,
        "ros_domain_id": os.environ.get("ROS_DOMAIN_ID", "0"),
        "rmw_implementation": os.environ.get("RMW_IMPLEMENTATION", "rmw_cyclonedds_cpp"),
        "cyclonedds_uri": os.environ.get("CYCLONEDDS_URI", ""),
        "wifi_status": wifi_status,
        "ethernet_status": eth_status,
        "interfaces": ifaces,
        "in_input_group": in_input_group,
        "workspace_dir": str(workspace_dir),
        "workspace_exists": Path(workspace_dir).is_dir(),
    }


def ping_host(ip: str, count: int = 2) -> dict[str, Any]:
    flag = "-W"
    timeout_val = "2" if platform.system() == "Linux" else "2000"
    rc, out = _cmd(["ping", "-c", str(count), flag, timeout_val, ip], timeout=8.0)
    return {"ip": ip, "reachable": rc == 0, "output": out}


def preview_network_profile(config_path: Path, profile_name: str) -> dict[str, Any]:
    """Return proposed CycloneDDS XML and interface changes BEFORE modifying anything."""
    cfg = load_yaml(config_path)
    profiles = cfg.get("profiles", {})
    if profile_name not in profiles:
        return {"ok": False, "error": f"Unknown network profile '{profile_name}'"}
    prof = profiles[profile_name]
    mc = bool(prof.get("cyclonedds", {}).get("allow_multicast", True))
    lap_iface = prof["cyclonedds"]["laptop_interface"]
    rob_iface = prof["cyclonedds"]["robot_interface"]
    return {
        "ok": True,
        "profile_name": profile_name,
        "profile": prof,
        "proposed_laptop_cyclonedds_xml": generate_cyclonedds_xml(lap_iface, mc),
        "proposed_robot_cyclonedds_xml": generate_cyclonedds_xml(rob_iface, mc),
        "requires_confirmation": True,
    }


def apply_network_profile(
    config_path: Path,
    workspace_dir: Path,
    profile_name: str,
    confirm: bool = False,
    ssh_client: Optional[RobotSSHClient] = None,
) -> dict[str, Any]:
    """Apply selected network profile ONLY after explicit user confirmation."""
    preview = preview_network_profile(config_path, profile_name)
    if not preview.get("ok"):
        return preview
    if not confirm:
        return {
            **preview,
            "applied": False,
            "message": "Confirmation required before changing network/CycloneDDS configuration.",
        }

    cfg = load_yaml(config_path)
    cfg["active_profile"] = profile_name
    save_yaml(config_path, cfg)

    gen_dir = Path(workspace_dir) / "config/generated"
    gen_dir.mkdir(parents=True, exist_ok=True)
    laptop_xml_path = gen_dir / "cyclonedds.xml"
    laptop_xml_path.write_text(preview["proposed_laptop_cyclonedds_xml"], encoding="utf-8")

    # Update runtime env for newly spawned ROS 2 subprocesses
    os.environ["CYCLONEDDS_URI"] = f"file://{laptop_xml_path}"
    os.environ["RMW_IMPLEMENTATION"] = cfg.get("ros2_middleware", {}).get("rmw_implementation", "rmw_cyclonedds_cpp")
    os.environ["ROS_DOMAIN_ID"] = str(cfg.get("ros2_middleware", {}).get("ros_domain_id", 0))

    robot_updated = False
    robot_note = "Robot not connected; robot cyclonedds.xml will be pushed on next connection."
    if ssh_client is not None:
        robot_xml = preview["proposed_robot_cyclonedds_xml"]
        res = ssh_client.run(
            f"mkdir -p ~/RDMS_Workspace/config/generated && cat > ~/RDMS_Workspace/config/generated/cyclonedds.xml << 'EOF'\n{robot_xml}EOF",
            timeout=10.0,
        )
        if res.exit_code == 0:
            robot_updated = True
            robot_note = "Updated ~/RDMS_Workspace/config/generated/cyclonedds.xml on robot."
        else:
            robot_note = f"Failed to update robot CycloneDDS XML: {res.stderr}"

    return {
        "ok": True,
        "applied": True,
        "active_profile": profile_name,
        "laptop_cyclonedds_path": str(laptop_xml_path),
        "robot_updated": robot_updated,
        "robot_note": robot_note,
    }


def sync_robot_clock(ssh_client: RobotSSHClient, confirm: bool = False) -> dict[str, Any]:
    """Synchronize robot UTC system clock from student laptop UTC (fixes offline TF2 drift)."""
    if not confirm:
        return {"ok": False, "requires_confirmation": True, "message": "Confirmation required to update robot clock."}
    epoch = int(time.time())
    res = ssh_client.run(f"sudo date -u -s '@{epoch}' && date -u +%s", timeout=10.0)
    if res.exit_code != 0:
        return {"ok": False, "error": res.stderr or "Failed to set robot clock"}
    return {"ok": True, "synced_utc_epoch": epoch, "robot_output": res.stdout}

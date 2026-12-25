"""Post-installation verifier for Student Laptop (x86_64) and Robot (aarch64)."""
from __future__ import annotations

import argparse
import grp
import importlib
import json
import os
import platform
import pwd
import subprocess
import sys
from pathlib import Path
from typing import Any


def _check_cmd(cmd: str) -> tuple[bool, str]:
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=8)
        return r.returncode == 0, (r.stdout.strip() or r.stderr.strip())
    except Exception as exc:
        return False, str(exc)


def verify_environment(target: str, workspace_dir: Path) -> dict[str, Any]:
    ws = Path(workspace_dir).expanduser().resolve()
    checks: list[dict[str, Any]] = []

    def add(name: str, passed: bool, detail: str, severity: str = "error") -> None:
        checks.append({"check": name, "passed": passed, "severity": severity, "detail": detail})

    # 1. Architecture & OS
    arch = platform.machine()
    expected_arch = "x86_64" if target == "laptop" else "aarch64"
    add(
        "architecture",
        arch == expected_arch,
        f"Detected {arch} (expected {expected_arch} for {target})",
        severity="warning" if arch != expected_arch else "info",
    )

    os_pretty = platform.platform()
    if Path("/etc/os-release").is_file():
        for ln in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if ln.startswith("PRETTY_NAME="):
                os_pretty = ln.split("=", 1)[1].strip().strip('"')
    add("ubuntu_22_04", "22.04" in os_pretty, f"OS: {os_pretty}", severity="warning")

    # 2. ROS 2 Humble
    ros_ok = Path("/opt/ros/humble/setup.bash").is_file()
    add("ros2_humble_installed", ros_ok, "/opt/ros/humble/setup.bash present" if ros_ok else "ROS 2 Humble missing")

    # 3. Workspace & install manifest
    manifest_file = ws / "install_manifest.json"
    add("workspace_exists", ws.is_dir(), str(ws))
    add("install_manifest_present", manifest_file.is_file(), str(manifest_file))

    # 4. Required Python modules
    required_mods = (
        ["fastapi", "uvicorn", "websockets", "pydantic", "paramiko", "yaml", "psutil", "zeroconf", "evdev", "keyring"]
        if target == "laptop"
        else ["yaml", "psutil", "numpy"]
    )
    for mod in required_mods:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", "installed")
            add(f"python_module:{mod}", True, f"{mod}=={ver}")
        except Exception as exc:
            add(f"python_module:{mod}", False, f"Import failed: {exc}")

    # 5. NumPy < 2.0 ABI check for ROS 2 Humble cv_bridge
    try:
        import numpy as np  # type: ignore

        major = int(np.__version__.split(".")[0])
        add(
            "numpy_humble_abi",
            major < 2,
            f"numpy=={np.__version__} ({'compatible <2.0' if major < 2 else 'INCOMPATIBLE >=2.0 with ROS 2 Humble cv_bridge!'})",
            severity="warning" if major >= 2 else "info",
        )
    except Exception:
        add("numpy_humble_abi", True, "numpy not installed in current interpreter", severity="info")

    # 6. Target-specific hardware & preservation checks
    if target == "laptop":
        try:
            user = pwd.getpwuid(os.getuid()).pw_name
            user_groups = [g.gr_name for g in grp.getgrall() if user in g.gr_mem]
            in_input = "input" in user_groups
            add(
                "laptop_input_group",
                in_input,
                f"User '{user}' {'is' if in_input else 'is NOT'} in 'input' group (needed for evdev gamepads)",
                severity="warning",
            )
        except Exception as exc:
            add("laptop_input_group", False, str(exc), severity="warning")
    else:
        vmx_hal = Path("/usr/local/lib/vmxpi/libvmxpi_hal_cpp.so").is_file()
        studica_ws = Path("~/studica_ws/install/studica_control").expanduser().is_dir()
        add("robot_vmx_hal_preserved", vmx_hal, "VMX HAL intact at /usr/local/lib/vmxpi/libvmxpi_hal_cpp.so")
        add("robot_studica_ws_preserved", studica_ws, "Official ~/studica_ws preserved")
        lidar_ok = Path("/dev/ydlidar").exists() or Path("/dev/ttyUSB0").exists()
        add("robot_lidar_device", lidar_ok, "LiDAR serial device detected" if lidar_ok else "No LiDAR serial device", severity="warning")

    ok_all = all(c["passed"] for c in checks if c["severity"] == "error")
    return {
        "target": target,
        "workspace": str(ws),
        "overall_passed": ok_all,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify RDMS installation")
    parser.add_argument("--target", choices=["laptop", "robot"], required=True)
    parser.add_argument("--workspace", default="~/RDMS_Workspace")
    args = parser.parse_args()
    report = verify_environment(args.target, Path(args.workspace))
    print(json.dumps(report, indent=2))
    return 0 if report["overall_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

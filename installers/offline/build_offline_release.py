#!/usr/bin/env python3
"""Build RDMS_Offline.zip with architecture-separated x86_64 & aarch64 bundles + SHA256SUMS.

Never mixes x86_64 and aarch64 binary packages.
Marks `offline_install_verified` accurately — never claims verified until isolated tests pass.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from installers.online.build_online_release import (  # noqa: E402
    RELEASE_DIR,
    copy_clean_source,
    parse_manifest_lines,
    sha256_file,
    write_checksums,
    zip_directory,
)


def download_wheels_for_arch(
    req_file: Path,
    dest_dir: Path,
    platforms: list[str],
    python_version: str = "310",
    extra_wheel_dir: Path | None = None,
) -> list[str]:
    """Download cp310 binary wheels strictly for the specified target architecture."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    if extra_wheel_dir and extra_wheel_dir.is_dir():
        for whl in extra_wheel_dir.glob("*.whl"):
            shutil.copy2(whl, dest_dir / whl.name)

    cmd = [
        sys.executable, "-m", "pip", "download",
        "--dest", str(dest_dir),
        "--python-version", python_version,
        "--implementation", "cp",
        "--abi", f"cp{python_version}",
        "--only-binary=:all:",
    ]
    for plat in platforms:
        cmd.extend(["--platform", plat])
    cmd.extend(["-r", str(req_file)])

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(
            f"Wheel download failed for {platforms} ({req_file.name}):\n{res.stderr}\n{res.stdout}"
        )
    return sorted(p.name for p in dest_dir.glob("*.whl"))


def build_offline_release(
    laptop_wheels_cache: Path | None = None,
    robot_wheels_cache: Path | None = None,
    laptop_debs_cache: Path | None = None,
    robot_debs_cache: Path | None = None,
    skip_download: bool = False,
) -> dict[str, object]:
    version = (PROJECT_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    build_date = datetime.now(timezone.utc).isoformat()
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    staging = RELEASE_DIR / "_staging_offline"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)

    copy_clean_source(staging / "src")
    (staging / "installers/common").mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        PROJECT_ROOT / "installers/common/install_rdms.sh",
        staging / "installers/common/install_rdms.sh",
    )
    shutil.copy2(
        PROJECT_ROOT / "installers/common/deploy_student_laptop.sh",
        staging / "installers/common/deploy_student_laptop.sh",
    )
    shutil.copy2(
        PROJECT_ROOT / "installers/common/install_vscode_suite.sh",
        staging / "installers/common/install_vscode_suite.sh",
    )
    vsix_src = RELEASE_DIR / f"rdms-amr-platform-{version}.vsix"
    if vsix_src.is_file():
        (staging / "packages/vscode").mkdir(parents=True, exist_ok=True)
        shutil.copy2(vsix_src, staging / "packages/vscode" / vsix_src.name)

    laptop_wheels_dir = staging / "packages/laptop_x86_64/wheels"
    robot_wheels_dir = staging / "packages/robot_aarch64/wheels"
    laptop_debs_dir = staging / "packages/laptop_x86_64/debs"
    robot_debs_dir = staging / "packages/robot_aarch64/debs"
    for d in (laptop_wheels_dir, robot_wheels_dir, laptop_debs_dir, robot_debs_dir):
        d.mkdir(parents=True, exist_ok=True)

    if skip_download:
        if laptop_wheels_cache and laptop_wheels_cache.is_dir():
            for whl in laptop_wheels_cache.glob("*.whl"):
                shutil.copy2(whl, laptop_wheels_dir / whl.name)
        if robot_wheels_cache and robot_wheels_cache.is_dir():
            for whl in robot_wheels_cache.glob("*.whl"):
                shutil.copy2(whl, robot_wheels_dir / whl.name)
        laptop_wheels = sorted(p.name for p in laptop_wheels_dir.glob("*.whl"))
        robot_wheels = sorted(p.name for p in robot_wheels_dir.glob("*.whl"))
    else:
        laptop_wheels = download_wheels_for_arch(
            PROJECT_ROOT / "dependencies/laptop/requirements.txt",
            laptop_wheels_dir,
            platforms=["manylinux2014_x86_64", "manylinux_2_17_x86_64", "manylinux_2_28_x86_64", "linux_x86_64"],
            extra_wheel_dir=laptop_wheels_cache,
        )
        robot_wheels = download_wheels_for_arch(
            PROJECT_ROOT / "dependencies/robot/requirements.txt",
            robot_wheels_dir,
            platforms=["manylinux2014_aarch64", "manylinux_2_17_aarch64", "manylinux_2_28_aarch64", "linux_aarch64"],
            extra_wheel_dir=robot_wheels_cache,
        )

    # Architecture-purity guard: never allow cross-arch wheels in the wrong directory
    bad_laptop = [w for w in laptop_wheels if "aarch64" in w or "arm64" in w]
    bad_robot = [w for w in robot_wheels if "x86_64" in w or "amd64" in w]
    if bad_laptop or bad_robot:
        raise RuntimeError(f"Cross-architecture wheel contamination detected! laptop={bad_laptop}, robot={bad_robot}")

    # Copy optional architecture-specific .deb caches
    laptop_debs: list[str] = []
    robot_debs: list[str] = []
    if laptop_debs_cache and laptop_debs_cache.is_dir():
        for deb in sorted(laptop_debs_cache.glob("*.deb")):
            if "_arm64." in deb.name:
                continue
            shutil.copy2(deb, laptop_debs_dir / deb.name)
            laptop_debs.append(deb.name)
    if robot_debs_cache and robot_debs_cache.is_dir():
        for deb in sorted(robot_debs_cache.glob("*.deb")):
            if "_amd64." in deb.name:
                continue
            shutil.copy2(deb, robot_debs_dir / deb.name)
            robot_debs.append(deb.name)

    dep_manifest = {
        "version": version,
        "build_date_utc": build_date,
        "mode": "offline",
        "laptop_x86_64": {
            "requirements": parse_manifest_lines(PROJECT_ROOT / "dependencies/laptop/requirements.txt"),
            "bundled_wheels": laptop_wheels,
            "bundled_debs_count": len(laptop_debs),
            "apt_declared": parse_manifest_lines(PROJECT_ROOT / "dependencies/laptop/apt_packages.txt"),
            "ros2_declared": parse_manifest_lines(PROJECT_ROOT / "dependencies/laptop/ros_packages.txt"),
        },
        "robot_aarch64": {
            "requirements": parse_manifest_lines(PROJECT_ROOT / "dependencies/robot/requirements.txt"),
            "bundled_wheels": robot_wheels,
            "bundled_debs_count": len(robot_debs),
            "apt_declared": parse_manifest_lines(PROJECT_ROOT / "dependencies/robot/apt_packages.txt"),
            "ros2_declared": parse_manifest_lines(PROJECT_ROOT / "dependencies/robot/ros_packages.txt"),
        },
    }
    (staging / "DEPENDENCY_MANIFEST.json").write_text(
        json.dumps(dep_manifest, indent=2) + "\n", encoding="utf-8"
    )

    metadata = {
        "package_name": "RDMS_Offline",
        "version": version,
        "build_date_utc": build_date,
        "supported_ubuntu_versions": ["22.04 LTS"],
        "supported_architectures": {"laptop": "x86_64", "robot": "aarch64"},
        "ros2_version": "humble",
        "robot_requires_internet": False,
        "laptop_wheels_count": len(laptop_wheels),
        "robot_wheels_count": len(robot_wheels),
        "laptop_debs_count": len(laptop_debs),
        "robot_debs_count": len(robot_debs),
        "offline_install_verified": False,  # Updated only after isolated offline verification passes
        "known_limitations": [
            "Preserves existing Ubuntu 22.04 ROS 2 Humble, VMX HAL, and Studica workspaces.",
            "Full base ROS 2 Humble / CUDA apt mirrors remain in ~/Documents/ROS2_TRANSFER_PACKAGE (amd64) on laptop if provisioning a blank laptop from scratch.",
            "VMX DIO Ch 8 E-Stop is signal-only; software interlock disables Titan on trigger.",
        ],
    }
    (staging / "RELEASE_METADATA.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )

    write_checksums(staging)
    zip_path = RELEASE_DIR / "RDMS_Offline.zip"
    zip_directory(staging, zip_path)
    shutil.rmtree(staging)

    zip_sha = sha256_file(zip_path)
    (RELEASE_DIR / "RDMS_Offline.zip.sha256").write_text(
        f"{zip_sha}  RDMS_Offline.zip\n", encoding="utf-8"
    )
    return {
        "zip_path": str(zip_path),
        "size_bytes": zip_path.stat().st_size,
        "sha256": zip_sha,
        "laptop_wheels_count": len(laptop_wheels),
        "robot_wheels_count": len(robot_wheels),
        "laptop_debs_count": len(laptop_debs),
        "robot_debs_count": len(robot_debs),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build RDMS_Offline.zip")
    parser.add_argument("--laptop-wheels-cache", type=Path, default=None)
    parser.add_argument("--robot-wheels-cache", type=Path, default=None)
    parser.add_argument("--laptop-debs-cache", type=Path, default=None)
    parser.add_argument("--robot-debs-cache", type=Path, default=None)
    parser.add_argument("--skip-download", action="store_true")
    args = parser.parse_args()
    res = build_offline_release(
        laptop_wheels_cache=args.laptop_wheels_cache,
        robot_wheels_cache=args.robot_wheels_cache,
        laptop_debs_cache=args.laptop_debs_cache,
        robot_debs_cache=args.robot_debs_cache,
        skip_download=args.skip_download,
    )
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

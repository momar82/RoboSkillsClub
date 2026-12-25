#!/usr/bin/env python3
"""Build RDMS_Online.zip + staged RDMS_Student_Laptop and RDMS_Robot deployment bundles."""
from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RELEASE_DIR = PROJECT_ROOT / "release"

INCLUDE_DIRS = [
    "application",
    "dashboard",
    "rdms_api",
    "robot",
    "dependencies",
    "installers",
    "deployment",
    "docs",
    "tests",
    "LICENSES",
]
INCLUDE_FILES = [
    "README.md",
    "CHANGELOG.md",
    "DISCOVERY_REPORT.md",
    "INSTALLATION_GUIDE.md",
    "OFFLINE_INSTALLATION_GUIDE.md",
    "ROBOT_DEPLOYMENT_GUIDE.md",
    "DASHBOARD_USER_GUIDE.md",
    "TUTORIAL_STANDALONE_DASHBOARD.md",
    "TUTORIAL_VSCODE_AND_PYTHON_API.md",
    "NETWORK_CONFIGURATION.md",
    "HARDWARE_CONFIGURATION.md",
    "SLAM_GUIDE.md",
    "VSLAM_GUIDE.md",
    "TROUBLESHOOTING.md",
    "TEST_REPORT.md",
    "VERSION",
    ".gitignore",
]
EXCLUDE_PARTS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache", "node_modules", ".DS_Store"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_clean_source(dst_root: Path) -> None:
    dst_root.mkdir(parents=True, exist_ok=True)
    for fname in INCLUDE_FILES:
        src = PROJECT_ROOT / fname
        if src.is_file():
            shutil.copy2(src, dst_root / fname)
    for dname in INCLUDE_DIRS:
        src_dir = PROJECT_ROOT / dname
        if not src_dir.is_dir():
            continue
        for item in src_dir.rglob("*"):
            if any(part in EXCLUDE_PARTS for part in item.parts):
                continue
            rel = item.relative_to(PROJECT_ROOT)
            target = dst_root / rel
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)


def parse_manifest_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [
        ln.strip()
        for ln in path.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]


def write_checksums(root: Path) -> Path:
    lines: list[str] = []
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.name != "SHA256SUMS":
            rel = f.relative_to(root).as_posix()
            lines.append(f"{sha256_file(f)}  {rel}")
    out = root / "SHA256SUMS"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def zip_directory(src_dir: Path, zip_path: Path) -> None:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(src_dir.rglob("*")):
            if f.is_file():
                zf.write(f, arcname=f.relative_to(src_dir).as_posix())


def build_online_release() -> dict[str, object]:
    version = (PROJECT_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    build_date = datetime.now(timezone.utc).isoformat()
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    staging = RELEASE_DIR / "_staging_online"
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

    dep_manifest = {
        "version": version,
        "build_date_utc": build_date,
        "mode": "online",
        "laptop_x86_64": {
            "python": parse_manifest_lines(PROJECT_ROOT / "dependencies/laptop/requirements.txt"),
            "apt": parse_manifest_lines(PROJECT_ROOT / "dependencies/laptop/apt_packages.txt"),
            "ros2": parse_manifest_lines(PROJECT_ROOT / "dependencies/laptop/ros_packages.txt"),
        },
        "robot_aarch64": {
            "python": parse_manifest_lines(PROJECT_ROOT / "dependencies/robot/requirements.txt"),
            "apt": parse_manifest_lines(PROJECT_ROOT / "dependencies/robot/apt_packages.txt"),
            "ros2": parse_manifest_lines(PROJECT_ROOT / "dependencies/robot/ros_packages.txt"),
        },
    }
    (staging / "DEPENDENCY_MANIFEST.json").write_text(
        json.dumps(dep_manifest, indent=2) + "\n", encoding="utf-8"
    )

    metadata = {
        "package_name": "RDMS_Online",
        "version": version,
        "build_date_utc": build_date,
        "supported_ubuntu_versions": ["22.04 LTS"],
        "supported_architectures": {"laptop": "x86_64", "robot": "aarch64"},
        "ros2_version": "humble",
        "robot_requires_internet": False,
        "known_limitations": [
            "Online laptop install requires internet access to download missing PyPI/APT packages.",
            "Robot install transfers ARM64 wheels from laptop over SSH (zero robot internet required).",
            "VMX DIO Ch 8 E-Stop is signal-only; software interlock disables Titan on trigger.",
        ],
    }
    (staging / "RELEASE_METADATA.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )

    write_checksums(staging)
    zip_path = RELEASE_DIR / "RDMS_Online.zip"
    zip_directory(staging, zip_path)

    # Also emit staged RDMS_Student_Laptop and RDMS_Robot deployment folders
    for folder_name, target_role in [
        ("RDMS_Student_Laptop", "laptop"),
        ("RDMS_Robot", "robot"),
    ]:
        out_dir = RELEASE_DIR / folder_name
        if out_dir.exists():
            shutil.rmtree(out_dir)
        shutil.copytree(staging, out_dir)
        (out_dir / "TARGET_ROLE").write_text(target_role + "\n", encoding="utf-8")

    shutil.rmtree(staging)
    zip_sha = sha256_file(zip_path)
    (RELEASE_DIR / "RDMS_Online.zip.sha256").write_text(
        f"{zip_sha}  RDMS_Online.zip\n", encoding="utf-8"
    )
    return {
        "zip_path": str(zip_path),
        "size_bytes": zip_path.stat().st_size,
        "sha256": zip_sha,
        "version": version,
    }


if __name__ == "__main__":
    result = build_online_release()
    print(json.dumps(result, indent=2))

#!/usr/bin/env python3
"""Unified Dual-Version Release Builder for RDMS-AMR-Platform.

Builds BOTH release editions from the exact same up-to-date codebase so every
hardware fix, UI improvement, motor/GPIO/sensor monitor, and tutorial ships in:

  1. v1.1.0 (Standalone Dashboard Edition — Beginner Cockpit + Advanced Pro without VS Code .vsix)
     - release/v1.1/RDMS_v1.1_Online.zip (+ .sha256)
     - release/v1.1/RDMS_v1.1_Offline.zip (+ .sha256)
     - (and Ubuntu .deb: rdms-amr-dashboard_1.1.0_amd64.deb built via build_deb_package.sh)

  2. v1.7.0 (VS Code Robotics Studio + Python SDK Edition — includes .vsix & rdms_api)
     - release/v1.7/RDMS_v1.7_Online.zip (+ .sha256)
     - release/v1.7/RDMS_v1.7_Offline.zip (+ .sha256)
     - release/v1.7/rdms-amr-platform-1.7.0.vsix
     - (and Ubuntu .deb: rdms-amr-dashboard_1.7.0_amd64.deb built via build_deb_package.sh)
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from installers.online.build_online_release import (  # noqa: E402
    RELEASE_DIR,
    copy_clean_source,
    parse_manifest_lines,
    sha256_file,
    write_checksums,
    zip_directory,
)


def _build_edition(
    *,
    edition_version: str,
    edition_label: str,
    out_subdir: Path,
    include_vscode: bool,
    laptop_wheels_cache: Path,
    robot_wheels_cache: Path,
) -> dict[str, object]:
    build_date = datetime.now(timezone.utc).isoformat()
    out_subdir.mkdir(parents=True, exist_ok=True)
    short_tag = "v" + ".".join(edition_version.split(".")[:2])

    results: dict[str, object] = {"version": edition_version, "edition": edition_label, "artifacts": {}}

    for mode in ("online", "offline"):
        staging = RELEASE_DIR / f"_staging_{short_tag}_{mode}"
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)

        copy_clean_source(staging / "src")
        # Stamp the edition version cleanly into the staged bundle's VERSION & application/__init__.py
        (staging / "src/VERSION").write_text(edition_version + "\n", encoding="utf-8")
        init_py = staging / "src/application/__init__.py"
        if init_py.is_file():
            init_py.write_text(
                f'"""RDMS-AMR-Platform core application package."""\n__version__ = "{edition_version}"\n',
                encoding="utf-8",
            )

        (staging / "installers/common").mkdir(parents=True, exist_ok=True)
        shutil.copy2(PROJECT_ROOT / "installers/common/install_rdms.sh", staging / "installers/common/install_rdms.sh")
        shutil.copy2(
            PROJECT_ROOT / "installers/common/deploy_student_laptop.sh",
            staging / "installers/common/deploy_student_laptop.sh",
        )
        if include_vscode:
            shutil.copy2(
                PROJECT_ROOT / "installers/common/install_vscode_suite.sh",
                staging / "installers/common/install_vscode_suite.sh",
            )
            vsix_src = RELEASE_DIR / f"rdms-amr-platform-{edition_version}.vsix"
            if vsix_src.is_file():
                (staging / "packages/vscode").mkdir(parents=True, exist_ok=True)
                shutil.copy2(vsix_src, staging / "packages/vscode" / vsix_src.name)
                shutil.copy2(vsix_src, out_subdir / vsix_src.name)
        else:
            # For v1.0 Standalone Edition, exclude install_vscode_suite.sh so deploy runs pure Standalone
            vs_in_src = staging / "src/installers/common/install_vscode_suite.sh"
            if vs_in_src.is_file():
                vs_in_src.unlink()

        laptop_wheels: list[str] = []
        robot_wheels: list[str] = []
        if mode == "offline":
            lw_dir = staging / "packages/laptop_x86_64/wheels"
            rw_dir = staging / "packages/robot_aarch64/wheels"
            (staging / "packages/laptop_x86_64/debs").mkdir(parents=True, exist_ok=True)
            (staging / "packages/robot_aarch64/debs").mkdir(parents=True, exist_ok=True)
            lw_dir.mkdir(parents=True, exist_ok=True)
            rw_dir.mkdir(parents=True, exist_ok=True)
            for whl in sorted(laptop_wheels_cache.glob("*.whl")):
                shutil.copy2(whl, lw_dir / whl.name)
                laptop_wheels.append(whl.name)
            for whl in sorted(robot_wheels_cache.glob("*.whl")):
                shutil.copy2(whl, rw_dir / whl.name)
                robot_wheels.append(whl.name)

        dep_manifest = {
            "version": edition_version,
            "edition": edition_label,
            "build_date_utc": build_date,
            "mode": mode,
            "includes_vscode_extension": include_vscode,
            "laptop_x86_64": {
                "requirements": parse_manifest_lines(PROJECT_ROOT / "dependencies/laptop/requirements.txt"),
                "bundled_wheels_count": len(laptop_wheels),
            },
            "robot_aarch64": {
                "requirements": parse_manifest_lines(PROJECT_ROOT / "dependencies/robot/requirements.txt"),
                "bundled_wheels_count": len(robot_wheels),
            },
        }
        (staging / "DEPENDENCY_MANIFEST.json").write_text(json.dumps(dep_manifest, indent=2) + "\n", encoding="utf-8")

        metadata = {
            "package_name": f"RDMS_{short_tag}_{mode.capitalize()}",
            "version": edition_version,
            "edition": edition_label,
            "build_date_utc": build_date,
            "supported_ubuntu_versions": ["22.04 LTS"],
            "supported_architectures": {"laptop": "x86_64", "robot": "aarch64"},
            "ros2_version": "humble",
            "robot_requires_internet": False,
            "includes_vscode_extension": include_vscode,
        }
        (staging / "RELEASE_METADATA.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

        write_checksums(staging)
        zip_name = f"RDMS_{short_tag}_{mode.capitalize()}.zip"
        zip_path = out_subdir / zip_name
        zip_directory(staging, zip_path)
        shutil.rmtree(staging)

        z_sha = sha256_file(zip_path)
        (out_subdir / f"{zip_name}.sha256").write_text(f"{z_sha}  {zip_name}\n", encoding="utf-8")
        results["artifacts"][mode] = {
            "zip": str(zip_path),
            "size_bytes": zip_path.stat().st_size,
            "sha256": z_sha,
        }

    return results


def main() -> int:
    lw = PROJECT_ROOT / "packages/python_wheels/laptop_x86_64"
    rw = PROJECT_ROOT / "packages/python_wheels/robot_aarch64"

    r_v11 = _build_edition(
        edition_version="1.1.0",
        edition_label="Standalone Desktop Dashboard Edition (Beginner Cockpit + Advanced Pro)",
        out_subdir=RELEASE_DIR / "v1.1",
        include_vscode=False,
        laptop_wheels_cache=lw,
        robot_wheels_cache=rw,
    )
    r_v17 = _build_edition(
        edition_version="1.7.0",
        edition_label="VS Code Robotics Studio + Python SDK Edition (Beginner Cockpit + Advanced Pro)",
        out_subdir=RELEASE_DIR / "v1.7",
        include_vscode=True,
        laptop_wheels_cache=lw,
        robot_wheels_cache=rw,
    )

    # Keep top-level convenience copies of latest v1.7 zips in release/
    for mode in ("Online", "Offline"):
        src = RELEASE_DIR / "v1.7" / f"RDMS_v1.7_{mode}.zip"
        dst = RELEASE_DIR / f"RDMS_{mode}.zip"
        shutil.copy2(src, dst)
        shutil.copy2(RELEASE_DIR / "v1.7" / f"RDMS_v1.7_{mode}.zip.sha256", RELEASE_DIR / f"RDMS_{mode}.zip.sha256")

    print(json.dumps({"v1.1": r_v11, "v1.7": r_v17}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

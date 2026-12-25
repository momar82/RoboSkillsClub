#!/usr/bin/env python3
"""RoboSkills Studio V0.2 — Single-Project Unified Release & VSIX Builder.

Replaces the legacy dual-version (Standalone v1.1 + VS Code v1.7) release pipeline
with one unified VS Code Studio release containing:
  - RoboSkills VS Code Extension (.vsix)
  - FastAPI Backend + Beginner Cockpit + 10-Tab Pro Console
  - Interactive 3D Robot Building Instructions & Kit 70211 Catalog
  - Zero-Internet Student Laptop & ARM64 Robot Installers
  - Python Robotics SDK (roboskills_api / rdms_api)
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = PROJECT_ROOT / "vscode-extension"
RELEASE_DIR = PROJECT_ROOT / "release"

INCLUDE_DIRS = [
    "application",
    "building_instructions",
    "dashboard",
    "dependencies",
    "deployment",
    "installers",
    "LICENSES",
    "rdms_api",
    "robot",
    "roboskills_api",
    "vscode-extension",
]
INCLUDE_FILES = [
    "VERSION",
    "README.md",
    "CHANGELOG.md",
    "RoboSkills.code-workspace",
]
EXCLUDE_PARTS = {"__pycache__", ".DS_Store", "node_modules", ".pytest_cache", ".venv"}


def get_version() -> str:
    return (PROJECT_ROOT / "VERSION").read_text(encoding="utf-8").strip()


def compile_extension() -> None:
    print("[RoboSkills Build] Compiling VS Code extension TypeScript...")
    subprocess.run(["npm", "run", "compile"], cwd=EXT_DIR, check=True)


def package_vsix(version: str) -> Path | None:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    out_vsix = RELEASE_DIR / f"roboskills-studio-{version}.vsix"
    vsce = shutil.which("vsce")
    cmd = (
        [vsce, "package", "--no-dependencies", "--allow-missing-repository", "-o", str(out_vsix)]
        if vsce
        else [
            "npx",
            "--yes",
            "@vscode/vsce",
            "package",
            "--no-dependencies",
            "--allow-missing-repository",
            "-o",
            str(out_vsix),
        ]
    )
    print(f"[RoboSkills Build] Packaging VSIX -> {out_vsix.name} ...")
    res = subprocess.run(cmd, cwd=EXT_DIR, check=False)
    if res.returncode == 0 and out_vsix.is_file():
        return out_vsix
    print("[RoboSkills Build] WARNING: Could not package .vsix (offline or vsce unavailable).")
    return None


def build_zip(version: str, vsix_path: Path | None) -> Path:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = RELEASE_DIR / f"RoboSkills_Studio_v{version}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fname in INCLUDE_FILES:
            fp = PROJECT_ROOT / fname
            if fp.is_file():
                zf.write(fp, arcname=f"RoboSkills_V{version}/{fname}")
        for dname in INCLUDE_DIRS:
            dp = PROJECT_ROOT / dname
            if not dp.is_dir():
                continue
            for fp in sorted(dp.rglob("*")):
                if not fp.is_file():
                    continue
                if any(part in EXCLUDE_PARTS for part in fp.parts):
                    continue
                if fp.suffix == ".pyc":
                    continue
                rel = fp.relative_to(PROJECT_ROOT)
                zf.write(fp, arcname=f"RoboSkills_V{version}/{rel}")
        if vsix_path and vsix_path.is_file():
            zf.write(vsix_path, arcname=f"RoboSkills_V{version}/packages/vscode/{vsix_path.name}")

    sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    (RELEASE_DIR / f"{zip_path.name}.sha256").write_text(f"{sha}  {zip_path.name}\n", encoding="utf-8")
    print(f"[RoboSkills Build] Created {zip_path} ({zip_path.stat().st_size / (1024*1024):.1f} MB)")
    return zip_path


def main() -> int:
    version = get_version()
    compile_extension()
    vsix = package_vsix(version)
    if "--zip" in sys.argv:
        build_zip(version, vsix)
    print(f"[RoboSkills Build] Done (v{version}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

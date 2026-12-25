#!/usr/bin/env python3
"""RoboSkills Studio — Local Bring-Your-Own-CAD (BYO-CAD) Importer.

This open-source repository intentionally ships with 100% original procedural
3D schematic models (zero third-party CAD/STEP meshes redistributed).

If you have legally downloaded official vendor STEP (.step / .stp) assemblies
for personal or classroom use, this utility lets you inspect and bind your
LOCAL STEP folder privately on your own workstation without uploading or
redistributing third-party CAD files to GitHub.

Usage:
    python3 tools/import_local_step.py --step-dir /path/to/your/local/step_files --check
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

EXPECTED_ASSEMBLIES = {
    "WS_Base_Robot_Mecanum": ["WS Base Robot Mecanum.STEP", "WS_Base_Robot_Mecanum.step"],
    "WS_Base_Robot_Diff_Drive_All_Terrain": ["WS Base Robot Diff Drive All Terrain.STEP"],
    "WS_Base_Robot_Diff_Drive_Reg_Wheel": ["WS Base Robot Diff Drive Reg Wheel.STEP"],
    "WS_Base_Robot_X_Drive": ["WS Base Robot X-Drive.STEP"],
    "Bordeaux_Training_Robot": ["Bordeaux_Training_Robot.stp", "Bordeaux_Training_Robot.STEP"],
    "Building_A_Basic_AMR": ["Building-a-basic-AMR.stp", "Building_A_Basic_AMR.STEP"],
    "Drive_Train_Frame_1": ["Drive_Train_Frame_1.stp"],
    "Drive_Train_Frame_2": ["Drive_Train_Frame_2.stp"],
    "Drive_Train_Frame_3": ["Drive_Train_Frame_3.stp"],
}


def scan_local_steps(step_dir: Path) -> dict[str, str | None]:
    found_files = {p.name.lower(): p for p in step_dir.rglob("*") if p.suffix.lower() in {".step", ".stp"}}
    matched: dict[str, str | None] = {}
    for folder, candidates in EXPECTED_ASSEMBLIES.items():
        hit = None
        for c in candidates:
            if c.lower() in found_files:
                hit = str(found_files[c.lower()])
                break
        matched[folder] = hit
    return matched


def main() -> int:
    parser = argparse.ArgumentParser(description="RoboSkills Studio Local BYO-CAD STEP Scanner & Privacy Guard")
    parser.add_argument("--step-dir", type=Path, required=True, help="Local directory containing your downloaded .STEP/.stp files")
    parser.add_argument("--check", action="store_true", help="Verify which local STEP files are present (read-only)")
    parser.add_argument("--write-local-config", action="store_true", help="Save local-only .local_cad_paths.json (gitignored)")
    args = parser.parse_args()

    if not args.step_dir.is_dir():
        print(f"[ERROR] Directory not found: {args.step_dir}")
        return 1

    matched = scan_local_steps(args.step_dir)
    present = sum(1 for v in matched.values() if v)
    print(f"[RoboSkills BYO-CAD] Scanned {args.step_dir}: matched {present}/{len(matched)} assemblies.")
    for k, v in matched.items():
        status = f"FOUND -> {v}" if v else "NOT FOUND (using built-in open-source procedural 3D schematic)"
        print(f"  - {k}: {status}")

    if args.write_local_config:
        cfg_path = Path(__file__).resolve().parents[1] / ".local_cad_paths.json"
        cfg_path.write_text(json.dumps({"step_dir": str(args.step_dir), "assemblies": matched}, indent=2), encoding="utf-8")
        print(f"[RoboSkills BYO-CAD] Saved local-only config to {cfg_path} (ignored by .gitignore).")
        print("[REMINDER] Never commit or redistribute vendor STEP files or derived meshes to public repositories.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

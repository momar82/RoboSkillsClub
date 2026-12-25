#!/usr/bin/env python3
"""RoboSkills Studio V0.2 — Unified Main Backend Server Entry Point."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SCRIPT_DIR = str(Path(__file__).resolve().parent)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
# Prevent application/logging/ from shadowing Python stdlib 'logging' when run as a script
sys.path = [p for p in sys.path if os.path.abspath(p or ".") != SCRIPT_DIR]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _default_workspace() -> str:
    sf_ws = Path("~/RoboSkills_Workspace").expanduser()
    rdms_ws = Path("~/RDMS_Workspace").expanduser()
    if sf_ws.exists() or not rdms_ws.exists():
        return str(sf_ws)
    return str(rdms_ws)


def main() -> int:
    parser = argparse.ArgumentParser(description="RoboSkills Studio V0.2 — Unified Robotics Backend Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default 8765)")
    parser.add_argument("--workspace", default=_default_workspace(), help="RoboSkills workspace directory")
    args = parser.parse_args()

    resolved_ws = str(Path(args.workspace).expanduser().resolve())
    os.environ["ROBOSKILLS_WORKSPACE_DIR"] = resolved_ws
    os.environ["RDMS_WORKSPACE_DIR"] = resolved_ws
    os.environ["ROBOSKILLS_APP_ROOT"] = str(PROJECT_ROOT)
    os.environ["RDMS_APP_ROOT"] = str(PROJECT_ROOT)

    import uvicorn

    uvicorn.run("dashboard.backend.app:app", host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

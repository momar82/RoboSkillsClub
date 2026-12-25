"""Workspace Guard — Section 6 safe installation, backup, preservation, and manifest tracking."""
from __future__ import annotations

import hashlib
import json
import platform
import shutil
import tarfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

PRESERVED_SUBPATHS = [
    "config/user",
    "maps",
    "custom_projects",
]


@dataclass
class WorkspacePlan:
    workspace_path: str
    exists: bool
    existing_items: list[str]
    preserved_user_files: list[str]
    items_to_overwrite: list[str]
    recommended_backup_path: str


@dataclass
class WorkspaceActionResult:
    action: str
    status: str  # "completed" | "cancelled" | "confirmation_required" | "error"
    workspace_path: str
    backup_path: Optional[str] = None
    preserved_files: list[str] = field(default_factory=list)
    conflicts: list[dict[str, str]] = field(default_factory=list)
    message: str = ""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_workspace(workspace_dir: Path, backup_root: Optional[Path] = None) -> WorkspacePlan:
    """Inspect target workspace before any write/delete and report what would be affected."""
    ws = Path(workspace_dir).expanduser().resolve()
    bk_root = Path(backup_root).expanduser().resolve() if backup_root else ws.parent / "RDMS_Backups"
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    recommended_bk = str(bk_root / f"rdms_backup_{ts}.tar.gz")

    if not ws.exists():
        return WorkspacePlan(
            workspace_path=str(ws),
            exists=False,
            existing_items=[],
            preserved_user_files=[],
            items_to_overwrite=[],
            recommended_backup_path=recommended_bk,
        )

    existing = sorted(p.name for p in ws.iterdir())
    preserved: list[str] = []
    for rel in PRESERVED_SUBPATHS:
        sub = ws / rel
        if sub.exists():
            for f in sorted(sub.rglob("*")):
                if f.is_file():
                    preserved.append(str(f.relative_to(ws)))

    overwrite_candidates = [
        item for item in existing if item not in {"maps", "custom_projects", "backups"}
    ]
    return WorkspacePlan(
        workspace_path=str(ws),
        exists=True,
        existing_items=existing,
        preserved_user_files=preserved,
        items_to_overwrite=overwrite_candidates,
        recommended_backup_path=recommended_bk,
    )


def create_workspace_backup(workspace_dir: Path, backup_root: Optional[Path] = None) -> Path:
    """Create a timestamped tar.gz backup of an existing workspace before destructive changes."""
    ws = Path(workspace_dir).expanduser().resolve()
    if not ws.exists():
        raise FileNotFoundError(f"Cannot back up nonexistent workspace: {ws}")
    bk_root = Path(backup_root).expanduser().resolve() if backup_root else ws.parent / "RDMS_Backups"
    bk_root.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    backup_file = bk_root / f"rdms_backup_{ts}.tar.gz"
    with tarfile.open(backup_file, "w:gz") as tar:
        tar.add(ws, arcname=ws.name)
    return backup_file


def execute_workspace_guard(
    workspace_dir: Path,
    action: str,
    confirm_clean: bool = False,
    backup_root: Optional[Path] = None,
    incoming_user_configs: Optional[dict[str, Path]] = None,
) -> WorkspaceActionResult:
    """Enforce Option A (clean), Option B (preserve), or Option C (cancel) safely.

    Never deletes an existing workspace without BOTH creating a backup AND confirm_clean=True.
    Never silently overwrites student files under Option B; reports conflicts instead.
    """
    ws = Path(workspace_dir).expanduser().resolve()
    act = action.strip().lower()

    if act == "cancel":
        return WorkspaceActionResult(
            action="cancel",
            status="cancelled",
            workspace_path=str(ws),
            message="Installation cancelled by user. No files were modified.",
        )

    if act not in {"clean", "preserve"}:
        return WorkspaceActionResult(
            action=act,
            status="error",
            workspace_path=str(ws),
            message=f"Unsupported workspace action '{action}'. Use 'clean', 'preserve', or 'cancel'.",
        )

    # Fresh target directory (no conflict)
    if not ws.exists():
        _ensure_workspace_layout(ws)
        _install_default_user_configs(ws, incoming_user_configs or {}, preserve_existing=False)
        return WorkspaceActionResult(
            action=act,
            status="completed",
            workspace_path=str(ws),
            message=f"Created fresh RDMS workspace at {ws}.",
        )

    # Option A: CLEAN INSTALLATION
    if act == "clean":
        if not confirm_clean:
            return WorkspaceActionResult(
                action="clean",
                status="confirmation_required",
                workspace_path=str(ws),
                message=(
                    f"Explicit confirmation required before cleaning existing workspace {ws}. "
                    "Pass confirm_clean=True after reviewing the affected paths."
                ),
            )
        backup_path = create_workspace_backup(ws, backup_root=backup_root)
        shutil.rmtree(ws)
        _ensure_workspace_layout(ws)
        _install_default_user_configs(ws, incoming_user_configs or {}, preserve_existing=False)
        return WorkspaceActionResult(
            action="clean",
            status="completed",
            workspace_path=str(ws),
            backup_path=str(backup_path),
            message=f"Backed up existing workspace to {backup_path} and installed clean workspace.",
        )

    # Option B: PRESERVE WORKSPACE
    backup_path = create_workspace_backup(ws, backup_root=backup_root)
    _ensure_workspace_layout(ws)
    preserved, conflicts = _install_default_user_configs(
        ws, incoming_user_configs or {}, preserve_existing=True
    )
    return WorkspaceActionResult(
        action="preserve",
        status="completed",
        workspace_path=str(ws),
        backup_path=str(backup_path),
        preserved_files=preserved,
        conflicts=conflicts,
        message=(
            f"Preserved student workspace at {ws} (safety backup at {backup_path}). "
            f"{len(conflicts)} configuration conflict(s) detected and left untouched for review."
        ),
    )


def _ensure_workspace_layout(ws: Path) -> None:
    for rel in (
        "config/user",
        "config/generated",
        "maps",
        "logs",
        "backups",
        "custom_projects",
    ):
        (ws / rel).mkdir(parents=True, exist_ok=True)


def _install_default_user_configs(
    ws: Path,
    incoming_user_configs: dict[str, Path],
    preserve_existing: bool,
) -> tuple[list[str], list[dict[str, str]]]:
    """Copy default user configs; when preserve_existing=True, never silently overwrite diffs."""
    preserved: list[str] = []
    conflicts: list[dict[str, str]] = []
    user_cfg_dir = ws / "config/user"
    user_cfg_dir.mkdir(parents=True, exist_ok=True)

    for rel_name, src_path in incoming_user_configs.items():
        src = Path(src_path)
        if not src.is_file():
            continue
        dst = user_cfg_dir / rel_name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and preserve_existing:
            preserved.append(str(dst.relative_to(ws)))
            if _sha256_file(dst) != _sha256_file(src):
                proposed = user_cfg_dir / f"{rel_name}.rdms_new"
                shutil.copy2(src, proposed)
                conflicts.append(
                    {
                        "file": str(dst.relative_to(ws)),
                        "proposed_update": str(proposed.relative_to(ws)),
                        "resolution": "preserved_student_file",
                    }
                )
        else:
            shutil.copy2(src, dst)
    return preserved, conflicts


def write_install_manifest(
    workspace_dir: Path,
    *,
    version: str,
    install_mode: str,
    target: str,
    ros_distro: str,
    components: list[str],
    package_versions: dict[str, str],
    status: str = "verified",
    backup_path: Optional[str] = None,
) -> Path:
    """Write ~/RDMS_Workspace/install_manifest.json per Section 6."""
    ws = Path(workspace_dir).expanduser().resolve()
    ws.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "installed_version": version,
        "installed_at_utc": datetime.now(timezone.utc).isoformat(),
        "install_mode": install_mode,
        "target": target,
        "os": platform.platform(),
        "architecture": platform.machine(),
        "ros2_version": ros_distro,
        "workspace_path": str(ws),
        "installed_components": components,
        "package_versions": package_versions,
        "installation_status": status,
        "last_backup_path": backup_path,
    }
    manifest_path = ws / "install_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def read_install_manifest(workspace_dir: Path) -> Optional[dict[str, Any]]:
    manifest_path = Path(workspace_dir).expanduser().resolve() / "install_manifest.json"
    if not manifest_path.is_file():
        return None
    return json.loads(manifest_path.read_text(encoding="utf-8"))

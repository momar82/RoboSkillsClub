"""MacBook <-> Student Laptop Git synchronization with offline resilience & conflict safety."""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def _run_git(repo_dir: Path, args: list[str], timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_dir), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def get_sync_status(repo_dir: Path, remote: str = "origin", branch: str = "main") -> dict[str, Any]:
    """Inspect local Git state and remote reachability without mutating the repository."""
    repo = Path(repo_dir).expanduser().resolve()
    if not (repo / ".git").exists():
        return {"ok": False, "state": "not_a_git_repo", "repo_dir": str(repo)}

    status_res = _run_git(repo, ["status", "--porcelain"])
    dirty_files = [ln for ln in status_res.stdout.splitlines() if ln.strip()]
    head_res = _run_git(repo, ["rev-parse", "--short", "HEAD"])
    branch_res = _run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])

    remote_url_res = _run_git(repo, ["remote", "get-url", remote])
    has_remote = remote_url_res.returncode == 0
    remote_reachable = False
    ahead = 0
    behind = 0

    if has_remote:
        probe = _run_git(repo, ["ls-remote", "--exit-code", remote, f"refs/heads/{branch}"], timeout=8.0)
        remote_reachable = probe.returncode == 0
        if remote_reachable:
            _run_git(repo, ["fetch", remote, branch], timeout=20.0)
            counts = _run_git(repo, ["rev-list", "--left-right", "--count", f"HEAD...{remote}/{branch}"])
            if counts.returncode == 0 and counts.stdout.strip():
                parts = counts.stdout.strip().split()
                if len(parts) == 2:
                    ahead, behind = int(parts[0]), int(parts[1])

    if not has_remote:
        state = "local_only"
    elif not remote_reachable:
        state = "offline_mac_unreachable"
    elif dirty_files:
        state = "dirty_local_changes"
    elif ahead > 0 and behind > 0:
        state = "diverged_conflict_risk"
    elif behind > 0:
        state = "behind_remote"
    elif ahead > 0:
        state = "ahead_of_remote"
    else:
        state = "synced"

    return {
        "ok": True,
        "repo_dir": str(repo),
        "branch": branch_res.stdout.strip(),
        "head": head_res.stdout.strip(),
        "remote": remote,
        "remote_configured": has_remote,
        "remote_reachable": remote_reachable,
        "dirty_files": dirty_files,
        "ahead": ahead,
        "behind": behind,
        "state": state,
    }


def backup_dirty_files(repo_dir: Path, backup_root: Path, dirty_lines: list[str]) -> Optional[Path]:
    """Copy modified/untracked files into a timestamped backup directory before sync."""
    if not dirty_lines:
        return None
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = Path(backup_root) / f"pre_sync_backup_{ts}"
    dest.mkdir(parents=True, exist_ok=True)
    for line in dirty_lines:
        rel = line[3:].strip()
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1]
        src = Path(repo_dir) / rel
        if src.is_file():
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
    return dest


def safe_sync_pull(
    repo_dir: Path,
    backup_root: Optional[Path] = None,
    remote: str = "origin",
    branch: str = "main",
) -> dict[str, Any]:
    """Pull updates safely without EVER overwriting uncommitted student changes."""
    repo = Path(repo_dir).expanduser().resolve()
    bk_root = Path(backup_root) if backup_root else repo.parent / "backups"
    info = get_sync_status(repo, remote=remote, branch=branch)
    if not info.get("ok"):
        return info

    if not info["remote_reachable"]:
        return {
            **info,
            "synced": False,
            "message": "MacBook/remote unreachable (offline mode). Local commits and configs preserved.",
        }

    if info["dirty_files"]:
        bk = backup_dirty_files(repo, bk_root, info["dirty_files"])
        return {
            **info,
            "synced": False,
            "backup_path": str(bk) if bk else None,
            "message": (
                "Sync paused: uncommitted student changes detected. "
                "A safety backup was created; commit or review changes before pulling."
            ),
        }

    if info["ahead"] > 0 and info["behind"] > 0:
        return {
            **info,
            "synced": False,
            "conflict": True,
            "message": (
                f"Branch has diverged ({info['ahead']} local commit(s) ahead, "
                f"{info['behind']} behind). Manual merge review required."
            ),
        }

    if info["behind"] == 0:
        return {**info, "synced": True, "message": "Repository is already up to date."}

    pull = _run_git(repo, ["merge", "--ff-only", f"{remote}/{branch}"])
    if pull.returncode != 0:
        return {
            **info,
            "synced": False,
            "conflict": True,
            "error": pull.stderr.strip(),
            "message": "Fast-forward merge failed; conflict detected. No student work overwritten.",
        }

    return {
        **get_sync_status(repo, remote=remote, branch=branch),
        "synced": True,
        "message": f"Successfully fast-forwarded {info['behind']} commit(s) from {remote}/{branch}.",
    }

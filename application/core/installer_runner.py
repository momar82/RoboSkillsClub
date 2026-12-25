"""Async Installer & Verification Job Runner with live target-tagged log streaming."""
from __future__ import annotations

import subprocess
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from application.logging.logger import redact_secrets


@dataclass
class InstallJob:
    job_id: str
    mode: str
    target: str
    workspace_action: str
    status: str = "queued"  # queued | running | completed | failed
    progress_percent: int = 0
    current_task: str = "Initializing..."
    started_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    finished_at: Optional[str] = None
    exit_code: Optional[int] = None
    logs: list[dict[str, str]] = field(default_factory=list)
    summary: str = ""


class InstallerRunner:
    """Runs install_rdms.sh or verify_install.py asynchronously and streams logs to UI."""

    def __init__(
        self,
        app_root: Path,
        workspace_dir: Path,
        on_log: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        self.app_root = Path(app_root)
        self.workspace_dir = Path(workspace_dir)
        self.on_log = on_log
        self._lock = threading.Lock()
        self.current_job: Optional[InstallJob] = None
        self.history: list[dict[str, Any]] = []

    def _emit_line(self, job: InstallJob, raw_line: str) -> None:
        clean = redact_secrets(raw_line.rstrip("\n"))
        if not clean:
            return
        target_tag = "ROBOT" if "[ROBOT]" in clean else ("LAPTOP" if "[LAPTOP]" in clean else "SYSTEM")
        level = "ERROR" if ("[ERROR]" in clean or "FAILED" in clean) else (
            "WARNING" if "[WARNING]" in clean else ("SUCCESS" if "[SUCCESS]" in clean else "INFO")
        )
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "target": target_tag,
            "level": level,
            "message": clean,
        }
        with self._lock:
            job.logs.append(entry)
            if len(job.logs) > 800:
                job.logs = job.logs[-800:]
            # Heuristic progress progression from real installer milestones
            low = clean.lower()
            if "checksum" in low:
                job.progress_percent = max(job.progress_percent, 15)
                job.current_task = "Verifying package checksums"
            elif "deploying rdms runtime" in low:
                job.progress_percent = max(job.progress_percent, 30)
                job.current_task = "Deploying RDMS runtime files"
            elif "installing python dependencies" in low:
                job.progress_percent = max(job.progress_percent, 55)
                job.current_task = f"Installing Python dependencies ({target_tag})"
            elif "transferring staged arm64" in low:
                job.progress_percent = max(job.progress_percent, 65)
                job.current_task = "Transferring ARM64 bundle to robot over SSH"
            elif "writing installation manifest" in low:
                job.progress_percent = max(job.progress_percent, 80)
                job.current_task = f"Writing installation manifest ({target_tag})"
            elif "post-installation verification" in low:
                job.progress_percent = max(job.progress_percent, 90)
                job.current_task = f"Verifying installation ({target_tag})"
            elif "completed" in low or "finished cleanly" in low:
                job.progress_percent = max(job.progress_percent, 95)
        if self.on_log:
            self.on_log({"type": "install_log", "job_id": job.job_id, "entry": entry, "progress": job.progress_percent, "current_task": job.current_task})

    def start_install(
        self,
        *,
        mode: str,
        target: str,
        workspace_action: str,
        confirm_clean: bool = False,
        robot_ip: str = "172.22.11.2",
        robot_user: str = "vmx",
        skip_apt: bool = True,
    ) -> dict[str, Any]:
        with self._lock:
            if self.current_job and self.current_job.status == "running":
                return {"ok": False, "error": "An installation job is already running."}
            if workspace_action == "clean" and not confirm_clean:
                return {"ok": False, "requires_confirmation": True, "error": "Clean installation requires explicit confirmation."}

            script = self.app_root / "installers/common/install_rdms.sh"
            if not script.is_file():
                return {"ok": False, "error": f"Installer script not found: {script}"}

            job = InstallJob(
                job_id=str(uuid.uuid4())[:8],
                mode=mode,
                target=target,
                workspace_action=workspace_action,
                status="running",
                progress_percent=5,
                current_task=f"Starting {mode} installation ({target})",
            )
            self.current_job = job

        cmd = [
            "bash",
            str(script),
            "--mode", mode,
            "--target", target,
            "--workspace-dir", str(self.workspace_dir),
            "--workspace-action", workspace_action,
            "--robot-ip", robot_ip,
            "--robot-user", robot_user,
        ]
        if confirm_clean:
            cmd.append("--confirm-clean")
        if skip_apt:
            cmd.append("--skip-apt")

        def _worker() -> None:
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                assert proc.stdout is not None
                for line in proc.stdout:
                    self._emit_line(job, line)
                rc = proc.wait()
                with self._lock:
                    job.exit_code = rc
                    job.finished_at = datetime.now(timezone.utc).isoformat()
                    if rc == 0:
                        job.status = "completed"
                        job.progress_percent = 100
                        job.current_task = "Installation completed and verified"
                        job.summary = f"{mode.upper()} install ({target}) succeeded."
                    else:
                        job.status = "failed"
                        job.current_task = f"Installation failed (exit code {rc})"
                        job.summary = f"{mode.upper()} install ({target}) failed with exit code {rc}."
                    self.history.append(self._serialize(job))
            except Exception as exc:
                self._emit_line(job, f"[SYSTEM] [ERROR] {exc}")
                with self._lock:
                    job.status = "failed"
                    job.exit_code = 1
                    job.finished_at = datetime.now(timezone.utc).isoformat()
                    job.summary = str(exc)

        threading.Thread(target=_worker, daemon=True, name=f"rdms-install-{job.job_id}").start()
        return {"ok": True, "job": self._serialize(job)}

    @staticmethod
    def _serialize(job: InstallJob) -> dict[str, Any]:
        return {
            "job_id": job.job_id,
            "mode": job.mode,
            "target": job.target,
            "workspace_action": job.workspace_action,
            "status": job.status,
            "progress_percent": job.progress_percent,
            "current_task": job.current_task,
            "started_at": job.started_at,
            "finished_at": job.finished_at,
            "exit_code": job.exit_code,
            "summary": job.summary,
            "logs": job.logs[-200:],
        }

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "current_job": self._serialize(self.current_job) if self.current_job else None,
                "history_count": len(self.history),
            }

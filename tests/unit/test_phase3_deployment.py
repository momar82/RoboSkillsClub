"""Unit tests for Phase 3 deployment, workspace guard, logging redaction, credentials, and Git sync."""
from __future__ import annotations

import json
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

from application.logging.logger import TargetLogger, redact_secrets
from application.security.credentials import CredentialManager
from deployment.rollback.workspace_guard import (
    execute_workspace_guard,
    inspect_workspace,
    read_install_manifest,
    write_install_manifest,
)
from deployment.transfer.git_sync import get_sync_status, safe_sync_pull

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class TestLoggingAndSecurity(unittest.TestCase):
    def test_redact_secrets_strips_passwords_and_keys(self) -> None:
        raw = "sshpass -p SuperSecret123 ssh vmx@172.22.11.2 password=MyPass99"
        cleaned = redact_secrets(raw, extra_secrets=["SuperSecret123"])
        self.assertNotIn("SuperSecret123", cleaned)
        self.assertNotIn("MyPass99", cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_target_logger_tags_and_redacts_file_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "test.jsonl"
            logger = TargetLogger("rdms.test.redact", log_file=log_path)
            logger.register_secret("TopSecretRobotPass")
            entry = logger.info("ROBOT", "Connecting with TopSecretRobotPass")
            self.assertEqual(entry["target"], "ROBOT")
            self.assertNotIn("TopSecretRobotPass", entry["message"])
            disk_text = log_path.read_text(encoding="utf-8")
            self.assertNotIn("TopSecretRobotPass", disk_text)

    def test_credential_manager_ephemeral_and_forget(self) -> None:
        cm = CredentialManager(service_name="RDMS_UnitTest_NoPersist")
        res = cm.save_password("172.22.11.2", "vmx", "ephemeral_pw", persist=False)
        self.assertEqual(res["stored_in"], "memory_only")
        self.assertEqual(cm.get_password("172.22.11.2", "vmx"), "ephemeral_pw")
        forgot = cm.forget_credentials("172.22.11.2", "vmx")
        self.assertTrue(forgot["removed_memory"])
        self.assertIsNone(cm.get_password("172.22.11.2", "vmx"))


class TestWorkspaceGuard(unittest.TestCase):
    def test_cancel_makes_no_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "RDMS_Workspace"
            ws.mkdir()
            marker = ws / "student_note.txt"
            marker.write_text("keep me", encoding="utf-8")

            res = execute_workspace_guard(ws, action="cancel")
            self.assertEqual(res.status, "cancelled")
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep me")

    def test_clean_requires_confirmation_and_creates_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "RDMS_Workspace"
            bk = Path(tmp) / "RDMS_Backups"
            (ws / "maps").mkdir(parents=True)
            (ws / "maps/arena.yaml").write_text("map: arena", encoding="utf-8")

            # Must refuse without confirmation
            blocked = execute_workspace_guard(ws, action="clean", confirm_clean=False, backup_root=bk)
            self.assertEqual(blocked.status, "confirmation_required")
            self.assertTrue((ws / "maps/arena.yaml").exists())

            # With explicit confirmation: backs up first, then installs clean
            done = execute_workspace_guard(ws, action="clean", confirm_clean=True, backup_root=bk)
            self.assertEqual(done.status, "completed")
            self.assertIsNotNone(done.backup_path)
            self.assertTrue(Path(done.backup_path).is_file())
            with tarfile.open(done.backup_path, "r:gz") as tar:
                names = tar.getnames()
            self.assertTrue(any("arena.yaml" in n for n in names))
            self.assertFalse((ws / "maps/arena.yaml").exists())

    def test_preserve_keeps_student_config_and_reports_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "RDMS_Workspace"
            bk = Path(tmp) / "RDMS_Backups"
            (ws / "config/user").mkdir(parents=True)
            student_cfg = ws / "config/user/mechanical.yaml"
            student_cfg.write_text("custom_student_edit: true\n", encoding="utf-8")

            incoming = {"mechanical.yaml": PROJECT_ROOT / "robot/configuration/mechanical.yaml"}
            plan = inspect_workspace(ws, backup_root=bk)
            self.assertTrue(plan.exists)
            self.assertIn("config/user/mechanical.yaml", plan.preserved_user_files)

            res = execute_workspace_guard(
                ws, action="preserve", backup_root=bk, incoming_user_configs=incoming
            )
            self.assertEqual(res.status, "completed")
            self.assertEqual(student_cfg.read_text(encoding="utf-8"), "custom_student_edit: true\n")
            self.assertEqual(len(res.conflicts), 1)
            self.assertTrue((ws / "config/user/mechanical.yaml.rdms_new").is_file())

    def test_install_manifest_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "RDMS_Workspace"
            mpath = write_install_manifest(
                ws,
                version="0.1.0",
                install_mode="offline",
                target="robot",
                ros_distro="humble",
                components=["rdms_robot_overlay"],
                package_versions={"PyYAML": "6.0.2"},
            )
            self.assertTrue(mpath.is_file())
            loaded = read_install_manifest(ws)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["installed_version"], "0.1.0")
            self.assertEqual(loaded["target"], "robot")


class TestGitSyncSafety(unittest.TestCase):
    def _git(self, cwd: Path, *args: str) -> None:
        subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True)

    def test_dirty_student_changes_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remote_bare = root / "mac_master.git"
            mac_work = root / "mac_work"
            laptop_work = root / "laptop_work"
            backups = root / "backups"

            remote_bare.mkdir()
            self._git(remote_bare, "init", "--bare", "-b", "main")
            self._git(root, "clone", str(remote_bare), str(mac_work))
            self._git(mac_work, "config", "user.email", "test@rdms.local")
            self._git(mac_work, "config", "user.name", "RDMS Test")
            (mac_work / "README.md").write_text("v1\n", encoding="utf-8")
            self._git(mac_work, "add", "README.md")
            self._git(mac_work, "commit", "-m", "v1")
            self._git(mac_work, "push", "-u", "origin", "main")

            self._git(root, "clone", str(remote_bare), str(laptop_work))
            self._git(laptop_work, "config", "user.email", "student@rdms.local")
            self._git(laptop_work, "config", "user.name", "Student")

            # Push v2 from Mac
            (mac_work / "README.md").write_text("v2\n", encoding="utf-8")
            self._git(mac_work, "commit", "-am", "v2")
            self._git(mac_work, "push")

            # Student makes uncommitted edit on laptop
            (laptop_work / "README.md").write_text("student_local_work\n", encoding="utf-8")
            res = safe_sync_pull(laptop_work, backup_root=backups)
            self.assertFalse(res["synced"])
            self.assertEqual(res["state"], "dirty_local_changes")
            self.assertIsNotNone(res.get("backup_path"))
            self.assertEqual((laptop_work / "README.md").read_text(encoding="utf-8"), "student_local_work\n")

            # Clean tree fast-forwards cleanly
            self._git(laptop_work, "checkout", "--", "README.md")
            ok = safe_sync_pull(laptop_work, backup_root=backups)
            self.assertTrue(ok["synced"])
            self.assertEqual((laptop_work / "README.md").read_text(encoding="utf-8"), "v2\n")

    def test_offline_remote_reports_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "offline_repo"
            repo.mkdir()
            self._git(repo, "init", "-b", "main")
            self._git(repo, "config", "user.email", "student@rdms.local")
            self._git(repo, "config", "user.name", "Student")
            (repo / "a.txt").write_text("ok\n", encoding="utf-8")
            self._git(repo, "add", "a.txt")
            self._git(repo, "commit", "-m", "init")
            self._git(repo, "remote", "add", "origin", "/nonexistent/unreachable/mac.git")

            st = get_sync_status(repo)
            self.assertEqual(st["state"], "offline_mac_unreachable")
            pull = safe_sync_pull(repo)
            self.assertFalse(pull["synced"])
            self.assertIn("offline", pull["message"].lower())


if __name__ == "__main__":
    unittest.main()

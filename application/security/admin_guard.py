"""Supervisor / Setup password verification for RDMS.

Protects robot setup, installation, and configuration overwrite operations
across all dashboard tabs using salted PBKDF2-HMAC-SHA256 verification.
Never stores or logs the plaintext password.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, Request

ADMIN_PASSWORD_HEADER = "X-RDMS-Admin-Password"

# Default salted PBKDF2-HMAC-SHA256 verifier (never stored in plaintext).
# Can be overridden at runtime via RDMS_ADMIN_PASSWORD_HASH env var or
# ~/RDMS_Workspace/config/user/admin_guard.json ({"password_hash": "pbkdf2_sha256$..."}).
DEFAULT_ADMIN_PASSWORD_HASH = (
    "pbkdf2_sha256$200000$b94d34052e2369306917bac82c7720a7$"
    "1f7c059d810d8179434d6fb922ee0138ed79c5f6aa7fbbc844e76b84b0f9fb80"
)


def _load_active_hash(workspace_dir: Optional[Path] = None) -> str:
    env_hash = os.environ.get("RDMS_ADMIN_PASSWORD_HASH", "").strip()
    if env_hash.startswith("pbkdf2_sha256$"):
        return env_hash
    ws = workspace_dir or Path(
        os.environ.get("RDMS_WORKSPACE_DIR")
        or os.environ.get("RDMS_WORKSPACE")
        or str(Path.home() / "RDMS_Workspace")
    )
    cfg_file = ws / "config" / "user" / "admin_guard.json"
    if cfg_file.is_file():
        try:
            data = json.loads(cfg_file.read_text(encoding="utf-8"))
            file_hash = str(data.get("password_hash") or "").strip()
            if file_hash.startswith("pbkdf2_sha256$"):
                return file_hash
        except Exception:
            pass
    return DEFAULT_ADMIN_PASSWORD_HASH


def verify_admin_password(candidate: Optional[str], workspace_dir: Optional[Path] = None) -> bool:
    """Verify candidate password against active salted PBKDF2-SHA256 hash in constant time."""
    if not candidate or not isinstance(candidate, str):
        return False
    encoded = _load_active_hash(workspace_dir)
    try:
        algo, iters_s, salt_hex, expected_hex = encoded.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except Exception:
        return False
    derived = hashlib.pbkdf2_hmac("sha256", candidate.encode("utf-8"), salt, iters)
    return hmac.compare_digest(derived, expected)


def require_admin_password(request: Request) -> None:
    """FastAPI dependency enforcing supervisor password on setup & config overwrites."""
    candidate = request.headers.get(ADMIN_PASSWORD_HEADER)
    if not candidate:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "ADMIN_PASSWORD_REQUIRED",
                "error": "Supervisor password is required to perform robot setup or overwrite configuration.",
            },
        )
    if not verify_admin_password(candidate):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "ADMIN_PASSWORD_INVALID",
                "error": "Incorrect supervisor password. Setup / configuration overwrite blocked.",
            },
        )

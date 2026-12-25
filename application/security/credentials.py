"""Secure OS credential storage & SSH key discovery (zero plaintext password files)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

SERVICE_NAME = "RDMS-AMR-Platform"


class CredentialManager:
    """Stores SSH credentials exclusively via OS keyring or ephemeral in-memory cache.

    Never writes passwords to disk, YAML/JSON config files, or logs.
    """

    def __init__(self, service_name: str = SERVICE_NAME) -> None:
        self.service_name = service_name
        self._ephemeral_store: dict[str, str] = {}
        self._keyring = self._load_keyring()

    @staticmethod
    def _load_keyring():
        # Never block on a locked GNOME Keyring / SecretService D-Bus prompt in headless/SSH sessions
        if os.name == "posix" and os.uname().sysname == "Linux":
            if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
                return None
            if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
                return None
        try:
            import keyring  # type: ignore

            backend = keyring.get_keyring()
            bname = backend.__class__.__name__.lower()
            if bname in {"failkeyring", "nullkeyring"}:
                return None
            # For SecretService on Linux, verify the default collection is unlocked without blocking
            if "secretservice" in bname:
                try:
                    import secretstorage  # type: ignore

                    bus = secretstorage.dbus_init()
                    coll = secretstorage.get_default_collection(bus)
                    if coll.is_locked():
                        return None
                except Exception:
                    return None
            return keyring
        except Exception:
            return None

    @property
    def os_keyring_available(self) -> bool:
        return self._keyring is not None

    @staticmethod
    def _account_key(host: str, username: str) -> str:
        return f"ssh://{username}@{host}"

    def save_password(self, host: str, username: str, password: str, persist: bool = True) -> dict[str, object]:
        """Store password in OS keyring when available and persist=True, else in memory only."""
        key = self._account_key(host, username)
        self._ephemeral_store[key] = password
        if persist and self._keyring is not None:
            try:
                self._keyring.set_password(self.service_name, key, password)
                return {"stored_in": "os_keyring", "persistent": True}
            except Exception as exc:
                return {
                    "stored_in": "memory_only",
                    "persistent": False,
                    "warning": f"OS keyring unavailable ({exc}); password kept in memory for this session only.",
                }
        return {"stored_in": "memory_only", "persistent": False}

    def get_password(self, host: str, username: str) -> Optional[str]:
        """Retrieve password from session memory or OS keyring."""
        key = self._account_key(host, username)
        if key in self._ephemeral_store:
            return self._ephemeral_store[key]
        if self._keyring is not None:
            try:
                val = self._keyring.get_password(self.service_name, key)
                if val:
                    self._ephemeral_store[key] = val
                return val
            except Exception:
                return None
        return None

    def forget_credentials(self, host: str, username: str) -> dict[str, object]:
        """Delete stored credentials from both session memory and OS keyring."""
        key = self._account_key(host, username)
        removed_memory = self._ephemeral_store.pop(key, None) is not None
        removed_keyring = False
        if self._keyring is not None:
            try:
                if self._keyring.get_password(self.service_name, key) is not None:
                    self._keyring.delete_password(self.service_name, key)
                    removed_keyring = True
            except Exception:
                pass
        return {
            "host": host,
            "username": username,
            "removed_memory": removed_memory,
            "removed_keyring": removed_keyring,
        }

    @staticmethod
    def discover_ssh_keys(ssh_dir: Optional[Path] = None) -> list[str]:
        """Return paths to existing local SSH private key files (never reads contents)."""
        base = ssh_dir or Path(os.path.expanduser("~/.ssh"))
        candidates = ["id_ed25519", "id_rsa", "id_ecdsa"]
        found: list[str] = []
        for name in candidates:
            p = base / name
            if p.is_file():
                found.append(str(p))
        return found

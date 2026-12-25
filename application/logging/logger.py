"""Target-tagged structured logging with automatic credential redaction."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

_SECRET_PATTERNS = [
    re.compile(r"(?i)(password|passwd|pwd|secret|token|api[_-]?key)\s*[:=]\s*['\"]?([^\s'\",;]+)"),
    re.compile(r"(?i)(sshpass\s+-p\s+)(\S+)"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
]


def redact_secrets(text: str, extra_secrets: Optional[list[str]] = None) -> str:
    """Remove passwords, tokens, and private keys from any log string."""
    if not text:
        return text
    sanitized = text
    if extra_secrets:
        for secret in extra_secrets:
            if secret and len(secret) >= 2:
                sanitized = sanitized.replace(secret, "[REDACTED]")
    sanitized = _SECRET_PATTERNS[0].sub(r"\1=[REDACTED]", sanitized)
    sanitized = _SECRET_PATTERNS[1].sub(r"\1[REDACTED]", sanitized)
    sanitized = _SECRET_PATTERNS[2].sub("[REDACTED PRIVATE KEY]", sanitized)
    return sanitized


class SecretRedactingFilter(logging.Filter):
    """Logging filter that strips sensitive tokens before emission."""

    def __init__(self, extra_secrets: Optional[list[str]] = None) -> None:
        super().__init__()
        self._extra_secrets = extra_secrets if extra_secrets is not None else []

    def add_secret(self, secret: str) -> None:
        if secret and secret not in self._extra_secrets:
            self._extra_secrets.append(secret)

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg, self._extra_secrets)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a, self._extra_secrets) if isinstance(a, str) else a
                    for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v, self._extra_secrets) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


class TargetLogger:
    """Structured logger tagging every event with its target computer ([MAC]/[LAPTOP]/[ROBOT])."""

    VALID_TARGETS = {"MAC", "LAPTOP", "ROBOT", "SYSTEM"}

    def __init__(
        self,
        name: str = "rdms",
        log_file: Optional[Path] = None,
        stream_callback: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        self.name = name
        self.log_file = Path(log_file) if log_file else None
        self.stream_callback = stream_callback
        self._secrets: list[str] = []

        self._logger = logging.getLogger(name)
        self._logger.setLevel(logging.DEBUG)
        self._redactor = SecretRedactingFilter(self._secrets)
        if not self._logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            handler.addFilter(self._redactor)
            self._logger.addHandler(handler)

        if self.log_file:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)

    def register_secret(self, secret: str) -> None:
        """Register a runtime secret so it is guaranteed redacted from all logs."""
        if secret:
            self._redactor.add_secret(secret)

    def emit(
        self,
        level: str,
        target: str,
        message: str,
        component: str = "core",
        extra: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        tgt = target.upper() if target.upper() in self.VALID_TARGETS else "SYSTEM"
        lvl = level.upper()
        safe_msg = redact_secrets(message, self._secrets)
        entry: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": lvl,
            "target": tgt,
            "component": component,
            "message": safe_msg,
        }
        if extra:
            entry["extra"] = {
                k: redact_secrets(str(v), self._secrets) if isinstance(v, str) else v
                for k, v in extra.items()
            }

        formatted = f"[{entry['timestamp']}] [{tgt}] [{lvl}] [{component}] {safe_msg}"
        log_fn = getattr(self._logger, lvl.lower(), self._logger.info)
        log_fn(formatted)

        if self.log_file:
            with self.log_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

        if self.stream_callback:
            self.stream_callback(entry)

        return entry

    def info(self, target: str, message: str, component: str = "core", **extra: Any) -> dict[str, Any]:
        return self.emit("INFO", target, message, component, extra or None)

    def warning(self, target: str, message: str, component: str = "core", **extra: Any) -> dict[str, Any]:
        return self.emit("WARNING", target, message, component, extra or None)

    def error(self, target: str, message: str, component: str = "core", **extra: Any) -> dict[str, Any]:
        return self.emit("ERROR", target, message, component, extra or None)

    def success(self, target: str, message: str, component: str = "core", **extra: Any) -> dict[str, Any]:
        return self.emit("SUCCESS", target, message, component, extra or None)

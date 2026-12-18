"""Execution audit logging and secret redaction for sandboxed tool runs."""

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_logger = logging.getLogger("sandbox.audit")

_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"), "[REDACTED]"),
    (re.compile(r"\bghp_[A-Za-z0-9]{10,}"), "[REDACTED]"),
    (re.compile(r"\bhf_[A-Za-z0-9]{10,}"), "[REDACTED]"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"(\b[A-Z0-9_]*API_KEY\s*=\s*)(['\"]?)[^\s'\"]+\2"), r"\1\2[REDACTED]\2"),
)


def redact_secrets(text: str) -> str:
    """Redact common secret patterns from logs and captured command outputs."""
    if not text:
        return text
    redacted = text
    for pattern, replacement in _SECRET_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


class AuditLogger:
    """Records sandboxed command/script executions with secret redaction."""

    def __init__(self, log_path: Path | None = None) -> None:
        self.log_path = log_path

    def record(
        self,
        *,
        tool: str,
        command: list[str],
        mode: str,
        exit_code: int | None,
        duration_ms: int,
        stdout: str = "",
        stderr: str = "",
        error: str | None = None,
    ) -> dict[str, Any]:
        """Log an execution event to the audit log file and Python logger."""
        entry: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tool": tool,
            "mode": mode,
            "command": [redact_secrets(arg) for arg in command],
            "exit_code": exit_code,
            "duration_ms": duration_ms,
            "stdout_preview": redact_secrets(stdout)[:500],
            "stderr_preview": redact_secrets(stderr)[:500],
        }
        if error is not None:
            entry["error"] = redact_secrets(error)

        _logger.info("sandbox_exec %s", json.dumps(entry))

        if self.log_path is not None:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")

        return entry

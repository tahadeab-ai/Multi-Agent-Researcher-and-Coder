"""Unit tests for Wave 3B sandbox isolation, resource limits, and audit redaction."""

import json
import platform
import sys
from pathlib import Path
from unittest.mock import patch

from src.config import settings
from src.tools.audit import AuditLogger, redact_secrets
from src.tools.shell_tools import (
    _build_docker_cmd,
    _make_posix_preexec_fn,
    execute_python,
    run_pytest,
)


def test_redact_secrets_patterns() -> None:
    sample = (
        "openai=sk-test-DUMMY-0000000000 "
        "gh=ghp_1234567890abcdef123456 "
        "hf=hf_abcdef1234567890 "
        "auth='Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig' "
        "OPENAI_API_KEY=supersecretvalue123"
    )
    redacted = redact_secrets(sample)
    assert "sk-test-DUMMY-0000000000" not in redacted
    assert "ghp_1234567890abcdef123456" not in redacted
    assert "hf_abcdef1234567890" not in redacted
    assert "eyJhbGciOiJIUzI1NiJ9.payload.sig" not in redacted
    assert "supersecretvalue123" not in redacted
    assert "[REDACTED]" in redacted


def test_audit_logger_redacts_and_writes_jsonl(tmp_path: Path) -> None:
    log_file = tmp_path / ".audit.jsonl"
    audit = AuditLogger(log_file)
    entry = audit.record(
        tool="execute_python",
        command=["python", "run.py", "--token=sk-1234567890abcdef"],
        mode="docker",
        exit_code=0,
        duration_ms=42,
        stdout="Bearer my-secret-token-value",
        stderr="API_KEY=secret123",
    )
    assert "sk-1234567890abcdef" not in json.dumps(entry)
    assert "my-secret-token-value" not in entry["stdout_preview"]
    assert "secret123" not in entry["stderr_preview"]
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert parsed["tool"] == "execute_python"
    assert parsed["mode"] == "docker"


def test_build_docker_cmd_hardening_flags(tmp_path: Path) -> None:
    script = tmp_path / "script.py"
    cmd = _build_docker_cmd([sys.executable, str(script)], tmp_path)
    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "--network=none" in cmd
    assert "--read-only" in cmd
    assert "--tmpfs" in cmd
    assert "/tmp:rw,noexec,nosuid,size=64m" in cmd
    assert f"--memory={settings.sandbox_memory_limit_mb}m" in cmd
    assert f"--pids-limit={settings.sandbox_pids_limit}" in cmd
    assert f"--cpus={settings.sandbox_cpu_limit}" in cmd
    assert "--user" in cmd
    assert "65534:65534" in cmd
    assert "/workspace/script.py" in cmd


def test_make_posix_preexec_fn_cross_platform() -> None:
    fn = _make_posix_preexec_fn()
    if platform.system() == "Windows":
        assert fn is None
    else:
        assert callable(fn)


def test_shell_tools_block_path_traversal(tmp_path: Path) -> None:
    with patch.object(settings, "workspace_dir", tmp_path), patch.object(
        settings, "isolate_runs", False
    ):
        res_pytest = json.loads(run_pytest("../../etc/passwd"))
        assert res_pytest["passed"] is False
        assert "Access denied" in res_pytest["error"]

        res_exec = json.loads(execute_python("../../../etc/passwd"))
        assert "Access denied" in res_exec["error"]

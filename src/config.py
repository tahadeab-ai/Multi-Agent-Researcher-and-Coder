"""Configuration management for Multi-Agent Coder using Pydantic Settings."""

import contextlib
import uuid
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings validated from environment variables or .env file."""

    llm_provider: Literal["openai", "ollama", "anthropic"] = Field(
        default="openai", description="LLM provider backend"
    )
    llm_model: str = Field(
        default="gpt-4o-mini", description="Model name to use for agent reasoning"
    )

    openai_api_key: str | None = Field(
        default=None, description="OpenAI API key (required if provider is openai)"
    )
    anthropic_api_key: str | None = Field(default=None, description="Anthropic API key (optional)")
    ollama_base_url: str = Field(
        default="http://localhost:11434/v1",
        description="Base URL for local Ollama OpenAI-compatible endpoint",
    )

    max_agent_steps: int = Field(
        default=6, ge=1, le=20, description="Max tool execution turns per agent"
    )
    max_healing_cycles: int = Field(
        default=3, ge=1, le=10, description="Max test-driven self-healing debug cycles"
    )

    workspace_dir: Path = Field(
        default=Path("./sandbox"),
        description="Isolated directory where agents create and test code",
    )
    isolate_runs: bool = Field(
        default=True,
        description="Whether to isolate runs in sandbox/runs/<uuid>/ by default",
    )
    subprocess_timeout: int = Field(
        default=30,
        ge=1,
        le=300,
        description="Timeout in seconds for sandboxed subprocess execution",
    )
    sandbox_mode: Literal["local", "docker"] = Field(
        default="local",
        description=(
            "Code execution sandbox mode: 'docker' for true container isolation, "
            "or 'local' for host subprocess with path/env guards (not an OS-level sandbox)"
        ),
    )
    docker_image: str = Field(
        default="python:3.11-slim",
        description="Docker image used when sandbox_mode='docker'",
    )
    sandbox_memory_limit_mb: int = Field(
        default=512,
        ge=64,
        description="Memory limit in MB for sandboxed execution",
    )
    sandbox_cpu_limit: float = Field(
        default=1.0,
        ge=0.1,
        description="CPU core limit for Docker sandbox execution",
    )
    sandbox_cpu_seconds: int = Field(
        default=30,
        ge=1,
        description="CPU time limit in seconds for POSIX rlimit",
    )
    sandbox_file_size_limit_mb: int = Field(
        default=50,
        ge=1,
        description="Max file size in MB for POSIX rlimit",
    )
    sandbox_pids_limit: int = Field(
        default=64,
        ge=8,
        description="Max PIDs/processes for sandboxed execution",
    )
    llm_timeout_seconds: float = Field(
        default=60.0,
        ge=1.0,
        le=600.0,
        description="Timeout in seconds for LLM provider API requests",
    )
    max_tokens_per_run: int | None = Field(
        default=None,
        ge=1,
        description="Maximum total tokens allowed per run before BudgetExceededError",
    )
    max_cost_per_run_usd: float | None = Field(
        default=None,
        ge=0.0,
        description="Maximum estimated USD cost allowed per run before BudgetExceededError",
    )
    tool_output_max_chars: int = Field(
        default=8000,
        ge=500,
        description="Maximum character length of tool outputs before head+tail truncation",
    )
    run_id: str = Field(
        default_factory=lambda: uuid.uuid4().hex[:12],
        description="Unique run identifier for workspace isolation",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def get_run_workspace(self) -> Path:
        """Returns the isolated workspace for the current run and updates LATEST pointer."""
        base = self.workspace_dir.resolve()
        run_dir = base / "runs" / self.run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        latest_file = base / "LATEST"
        with contextlib.suppress(OSError):
            latest_file.write_text(str(run_dir.resolve()), encoding="utf-8")
        return run_dir

    def get_resolved_workspace(self) -> Path:
        """Returns the absolute, resolved path to the active workspace directory."""
        if self.isolate_runs:
            return self.get_run_workspace()
        path = self.workspace_dir.resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    def validate_provider(self) -> None:
        """Validate that the configured provider has all required credentials.

        Raises:
            ConfigError: If the provider is misconfigured.
        """
        from src.errors import ConfigError

        if self.llm_provider == "openai" and not self.openai_api_key:
            raise ConfigError(
                "LLM_PROVIDER is 'openai' but OPENAI_API_KEY is not set. "
                "Set it in your .env file or as an environment variable."
            )
        if self.llm_provider == "anthropic" and not self.anthropic_api_key:
            raise ConfigError(
                "LLM_PROVIDER is 'anthropic' but ANTHROPIC_API_KEY is not set. "
                "Set it in your .env file or as an environment variable."
            )


# Singleton configuration instance
settings = Settings()

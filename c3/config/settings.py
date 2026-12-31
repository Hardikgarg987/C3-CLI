"""
Typed settings dataclass for C3.

All configuration flows through this single object. It is immutable
after construction — no runtime mutation of config.

Precedence chain (later overrides earlier):
  defaults → config file → env vars → CLI args
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from c3.config.defaults import (
    DEFAULT_COMPACTION_PRESERVE_RECENT,
    DEFAULT_COMPACTION_THRESHOLD,
    DEFAULT_CONFIG_DIR,
    DEFAULT_LOG_DIR,
    DEFAULT_MAX_CONTEXT_TOKENS,
    DEFAULT_MAX_LLM_ROUNDS_PER_TURN,
    DEFAULT_MAX_TOOL_CALLS_PER_TURN,
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_PERMISSION_MODE,
    DEFAULT_PROJECT_MEMORY_FILE,
    DEFAULT_PROVIDER,
    DEFAULT_PROVIDER_BASE_DELAY,
    DEFAULT_PROVIDER_MAX_RETRIES,
    DEFAULT_TOOL_OUTPUT_MAX_CHARS,
    DEFAULT_TOOL_TIMEOUT_SECONDS,
)


class C3Settings(BaseSettings):
    """
    Central configuration for the entire C3 application.

    Values are loaded from environment variables prefixed with C3_
    (e.g., C3_PROVIDER=ollama) and can be overridden by CLI arguments.
    """

    model_config = SettingsConfigDict(
        env_prefix="C3_",
        env_file=None,
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    # ── Provider ─────────────────────────────────────────────

    debug_logging: bool = False
    thinking: bool | None = None
    max_output_tokens: int | None = Field(default=None, ge=1)
    provider: str = Field(
        default=DEFAULT_PROVIDER,
        description="Active LLM provider (ollama | anthropic | openai_compat)",
    )
    model: str = Field(
        default=DEFAULT_MODEL,
        description="Model name to use with the provider",
    )
    ollama_host: str = Field(
        default=DEFAULT_OLLAMA_HOST,
        description="Ollama API host URL",
    )
    ollama_api_key: str | None = Field(
        default=None,
        description="Ollama API key (optional for cloud endpoints)",
    )

    # ── API Keys (optional, for non-Ollama providers) ────────

    anthropic_api_key: str | None = Field(
        default=None,
        description="Anthropic API key",
    )
    openai_api_key: str | None = Field(
        default=None,
        description="OpenAI-compatible API key",
    )
    openai_base_url: str | None = Field(
        default=None,
        description="OpenAI-compatible API base URL",
    )

    # ── Context Window ───────────────────────────────────────

    max_context_tokens: int = Field(
        default=DEFAULT_MAX_CONTEXT_TOKENS,
        description="Maximum context window size in tokens",
        ge=1024,
    )
    compaction_threshold: float = Field(
        default=DEFAULT_COMPACTION_THRESHOLD,
        description="Trigger compaction when context usage exceeds this ratio (0.0-1.0)",
        ge=0.5,
        le=0.99,
    )
    compaction_preserve_recent: int = Field(
        default=DEFAULT_COMPACTION_PRESERVE_RECENT,
        description="Number of recent messages to preserve verbatim during compaction",
        ge=2,
    )

    # ── Turn Budgets ─────────────────────────────────────────

    max_tool_calls_per_turn: int = Field(
        default=DEFAULT_MAX_TOOL_CALLS_PER_TURN,
        description="Maximum tool calls allowed per user turn",
        ge=1,
    )
    max_llm_rounds_per_turn: int = Field(
        default=DEFAULT_MAX_LLM_ROUNDS_PER_TURN,
        description="Maximum LLM round-trips per user turn",
        ge=1,
    )

    # ── Tools ────────────────────────────────────────────────

    tool_timeout_seconds: float = Field(
        default=DEFAULT_TOOL_TIMEOUT_SECONDS,
        description="Default timeout for tool execution in seconds",
        ge=1.0,
    )
    tool_output_max_chars: int = Field(
        default=DEFAULT_TOOL_OUTPUT_MAX_CHARS,
        description="Maximum characters in a single tool output",
        ge=1000,
    )

    # ── Permissions ──────────────────────────────────────────

    read_allow_list: str = Field(
        default="", description="Comma-separated read tools approved in allow_list mode"
    )
    permission_mode: str = Field(
        default=DEFAULT_PERMISSION_MODE,
        description="Permission mode (ask_always | tiered | allow_list)",
    )

    # ── File Paths ───────────────────────────────────────────

    project_memory_file: str = Field(
        default=DEFAULT_PROJECT_MEMORY_FILE,
        description="Project memory file name (loaded from project root)",
    )
    config_dir: Path = Field(
        default=Path(DEFAULT_CONFIG_DIR).expanduser(),
        description="C3 config directory",
    )
    log_dir: Path = Field(
        default=Path(DEFAULT_LOG_DIR).expanduser(),
        description="C3 log directory",
    )

    # ── Retry ────────────────────────────────────────────────

    provider_max_retries: int = Field(
        default=DEFAULT_PROVIDER_MAX_RETRIES,
        description="Maximum retries for transient provider errors",
        ge=0,
    )
    provider_base_delay: float = Field(
        default=DEFAULT_PROVIDER_BASE_DELAY,
        description="Base delay for exponential backoff (seconds)",
        ge=0.1,
    )

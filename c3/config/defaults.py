"""
Default configuration values for C3.

These are the fallback values when no config file, env var, or CLI arg
overrides them. Every default is documented with its purpose.
"""

from __future__ import annotations

# ── Provider Defaults ────────────────────────────────────────────

DEFAULT_PROVIDER = "ollama"
DEFAULT_MODEL = "qwen2.5-coder"
DEFAULT_OLLAMA_HOST = "http://localhost:11434"

# ── Context Window Defaults ──────────────────────────────────────

DEFAULT_MAX_CONTEXT_TOKENS = 8192
DEFAULT_COMPACTION_THRESHOLD = 0.80  # Trigger compaction at 80% usage
DEFAULT_COMPACTION_PRESERVE_RECENT = 6  # Keep last N messages verbatim

# ── Turn Budget Defaults ─────────────────────────────────────────

DEFAULT_MAX_TOOL_CALLS_PER_TURN = 25
DEFAULT_MAX_LLM_ROUNDS_PER_TURN = 15

# ── Tool Defaults ────────────────────────────────────────────────

DEFAULT_TOOL_TIMEOUT_SECONDS = 30.0
DEFAULT_TOOL_OUTPUT_MAX_CHARS = 50_000

# ── Permission Defaults ──────────────────────────────────────────

DEFAULT_PERMISSION_MODE = "ask_always"

# ── File Paths ───────────────────────────────────────────────────

DEFAULT_PROJECT_MEMORY_FILE = "C3.md"
DEFAULT_CONFIG_DIR = "~/.c3"
DEFAULT_LOG_DIR = "~/.c3/logs"

# ── Retry Defaults ───────────────────────────────────────────────

DEFAULT_PROVIDER_MAX_RETRIES = 3
DEFAULT_PROVIDER_BASE_DELAY = 1.0  # seconds, exponential backoff base

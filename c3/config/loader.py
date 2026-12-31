"""
Configuration loader for C3.

Handles the precedence chain:
  defaults → config file (~/.c3/config.toml) → env vars → CLI overrides

This module is the single entry point for constructing a C3Settings object.
"""

from __future__ import annotations

import logging
import os
import tomllib
from pathlib import Path
from typing import Any

from c3.config.settings import C3Settings
from c3.core.errors import SecurityError
from c3.tools.paths import checked_path

logger = logging.getLogger(__name__)


def load_settings(
    *,
    cli_overrides: dict[str, Any] | None = None,
    project_root: Path | None = None,
) -> C3Settings:
    """
    Load and merge settings from all sources.

    Args:
        cli_overrides: Key-value pairs from CLI arguments (highest priority).
        project_root: Project root directory for loading project-level config.

    Returns:
        Fully resolved C3Settings instance.
    """
    env = {
        key[3:].lower(): value
        for key, value in os.environ.items()
        if key.upper().startswith("C3_") and key[3:].lower() in C3Settings.model_fields
    }
    config_dir = Path(env.get("config_dir", "~/.c3")).expanduser()
    user = _load_toml_config(config_dir / "config.toml")
    values: dict[str, Any] = {}
    if project_root:
        try:
            # Projects may suggest when to compact context, never where to send it.
            path = checked_path(project_root, ".c3.toml", project_config=True)
            project = _load_toml_config(path)
            threshold = project.get("compaction_threshold")
            if isinstance(threshold, (float, int)) and 0.5 <= threshold <= 0.95:
                values["compaction_threshold"] = threshold
        except SecurityError:
            pass
    for layer in (user, env, cli_overrides or {}):
        # Never forward credentials across independently configured endpoints.
        if layer.get("ollama_host") is not None or layer.get("ollama_api_key") is not None:
            values.pop("ollama_api_key", None)
            if layer.get("ollama_api_key") and not layer.get("ollama_host"):
                raise ValueError("Set Ollama host and API key together in the same source.")
        values.update(
            {k: v for k, v in layer.items() if v is not None and k in C3Settings.model_fields}
        )
    values.setdefault("ollama_api_key", None)
    return C3Settings(**values)


def _load_toml_config(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        logger.warning("Ignoring unreadable configuration.")
        return {}

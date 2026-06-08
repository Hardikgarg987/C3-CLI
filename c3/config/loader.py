"""
Configuration loader for C3.

Handles the precedence chain:
  defaults → config file (~/.c3/config.toml) → env vars → CLI overrides

This module is the single entry point for constructing a C3Settings object.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from c3.config.settings import C3Settings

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
    # Step 1: Load base settings (picks up env vars and .env file automatically)
    settings = C3Settings()

    # Step 2: Load global config file (~/.c3/config.toml) if it exists
    global_config = _load_toml_config(settings.config_dir / "config.toml")
    if global_config:
        settings = _merge_config(settings, global_config)
        logger.debug("Loaded global config from %s", settings.config_dir / "config.toml")

    # Step 3: Load project-level config (.c3.toml) if it exists
    if project_root:
        project_config = _load_toml_config(project_root / ".c3.toml")
        if project_config:
            settings = _merge_config(settings, project_config)
            logger.debug("Loaded project config from %s", project_root / ".c3.toml")

    # Step 4: Apply CLI overrides (highest priority)
    if cli_overrides:
        # Filter out None values — only override explicitly set CLI args
        overrides = {k: v for k, v in cli_overrides.items() if v is not None}
        if overrides:
            settings = _merge_config(settings, overrides)
            logger.debug("Applied CLI overrides: %s", list(overrides.keys()))

    # Step 5: Ensure directories exist
    settings.config_dir.mkdir(parents=True, exist_ok=True)
    settings.log_dir.mkdir(parents=True, exist_ok=True)

    return settings


def _load_toml_config(path: Path) -> dict[str, Any] | None:
    """Load a TOML config file if it exists. Returns None if not found."""
    if not path.exists():
        return None

    try:
        # Python 3.11+ has tomllib in stdlib
        import tomllib

        with open(path, "rb") as f:
            return tomllib.load(f)
    except ImportError:
        # Fallback for older Python — shouldn't happen since we require 3.11+
        logger.warning("tomllib not available, skipping config file %s", path)
        return None
    except Exception as e:
        logger.warning("Failed to parse config file %s: %s", path, e)
        return None


def _merge_config(settings: C3Settings, overrides: dict[str, Any]) -> C3Settings:
    """
    Create a new C3Settings instance with overrides applied.

    Only overrides fields that exist in C3Settings — ignores unknown keys.
    """
    current = settings.model_dump()

    for key, value in overrides.items():
        if key in current:
            current[key] = value
        else:
            logger.debug("Ignoring unknown config key: %s", key)

    return C3Settings(**current)

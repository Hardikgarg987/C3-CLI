"""
Project memory — loads C3.md from the project root.

C3.md is the equivalent of Claude Code's CLAUDE.md:
- Persistent project-specific instructions
- Architecture decisions, patterns, constraints
- Survives conversation compaction (always in context)
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from c3.core.errors import SecurityError
from c3.tools.paths import checked_path

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)


def load_project_memory(
    project_root: Path,
    filename: str = "C3.md",
) -> str | None:
    """
    Load the project memory file if it exists.

    Args:
        project_root: The root directory of the project.
        filename: The name of the memory file (default: C3.md).

    Returns:
        The file contents as a string, or None if not found.
    """
    try:
        memory_path = checked_path(project_root, filename)
    except SecurityError:
        return None

    if not memory_path.exists():
        logger.debug("No project memory file found at %s", memory_path)
        return None

    try:
        content = memory_path.read_text(encoding="utf-8")
        logger.info(
            "Loaded project memory from %s (%d chars)",
            memory_path,
            len(content),
        )
        return content
    except Exception as e:
        logger.warning("Failed to read project memory file %s: %s", memory_path, e)
        return None


def build_system_prompt(
    project_memory: str | None = None,
    project_root: Path | None = None,
) -> str:
    """
    Build the full system prompt for C3.

    The system prompt includes:
    1. Core agent instructions
    2. Project memory (C3.md) if available
    3. Project context (root directory, etc.)
    """
    parts: list[str] = []

    # Core instructions
    parts.append(
        "You are C3, an AI coding assistant running in the user's terminal. "
        "You help with coding tasks by reading files, writing code, and making edits.\n\n"
        "## Guidelines\n"
        "- Be precise and concise in your responses.\n"
        "- When you need to see a file's contents, use the file_read tool.\n"
        "- When you need to create a new file, use the file_write tool.\n"
        "- When you need to edit an existing file, prefer file_edit (surgical replacement) "
        "over file_write (full overwrite).\n"
        "- For file_edit supply all three strings: file_path, target_content (original text), "
        "and replacement_content (new text). Never guess or omit the original text.\n"
        "- Always explain what you're about to do before calling a tool.\n"
        "- If you're unsure about something, ask the user for clarification.\n"
        "- After making changes, briefly summarize what you did.\n"
    )

    # Project context
    if project_root:
        parts.append(
            f"\n## Project Context\n"
            f"Working directory: {project_root}\n"
        )

    # Project memory (C3.md)
    if project_memory:
        parts.append(
            f"\n## Project Memory (C3.md)\n"
            f"The following are project-specific instructions provided by the user:\n\n"
            f"{project_memory}\n"
        )

    return "\n".join(parts)

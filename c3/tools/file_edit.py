"""
File edit tool — surgical find-and-replace within files.

This is the precision tool: instead of rewriting an entire file,
it finds a specific string and replaces it. This minimizes the
risk of accidentally destroying content.

Design:
- Target content must exist in the file (exact match)
- Returns a unified diff showing what changed
- Supports multi-line find/replace
"""

from __future__ import annotations

import difflib
import logging
from pathlib import Path
from typing import Any

from c3.permissions.types import PermissionLevel
from c3.tools.base import BaseTool
from c3.tools.result import ToolResult

logger = logging.getLogger(__name__)


class FileEditTool(BaseTool):
    """
    Edit a file by finding a specific string and replacing it.

    This is safer than file_write because it only changes the
    specific portion you target, leaving everything else intact.
    """

    @property
    def name(self) -> str:
        return "file_edit"

    @property
    def description(self) -> str:
        return (
            "Edit a file by replacing a specific string with new content. "
            "The target_content must exactly match text in the file (including whitespace and indentation). "
            "The replacement_content will replace it. "
            "Use this for surgical edits instead of rewriting entire files."
        )

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.REQUIRES_APPROVAL

    def get_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to the file to edit.",
                        },
                        "target_content": {
                            "type": "string",
                            "description": (
                                "The exact string to find and replace. "
                                "Must match exactly, including whitespace."
                            ),
                        },
                        "replacement_content": {
                            "type": "string",
                            "description": "The new content to replace the target with.",
                        },
                    },
                    "required": ["file_path", "target_content", "replacement_content"],
                },
            },
        }

    def describe_action(self, params: dict[str, Any]) -> str:
        path = params.get("file_path", "?")
        target = params.get("target_content", "")
        replacement = params.get("replacement_content", "")

        # Show a preview of what's changing
        target_preview = target[:60].replace("\n", "\\n")
        replacement_preview = replacement[:60].replace("\n", "\\n")

        if len(target) > 60:
            target_preview += "..."
        if len(replacement) > 60:
            replacement_preview += "..."

        return (
            f"Edit file '{path}':\n"
            f"  Find:    \"{target_preview}\"\n"
            f"  Replace: \"{replacement_preview}\""
        )

    async def execute(self, **params: Any) -> ToolResult:
        file_path_str: str = params["file_path"]
        target_content: str = params["target_content"]
        replacement_content: str = params["replacement_content"]

        file_path = Path(file_path_str).resolve()

        # ── Validation ───────────────────────────────────────

        if not file_path.exists():
            return ToolResult.fail(
                error=f"File not found: {file_path}",
                tool_name=self.name,
            )

        if not file_path.is_file():
            return ToolResult.fail(
                error=f"Not a file: {file_path}",
                tool_name=self.name,
            )

        # ── Read current content ─────────────────────────────

        try:
            original_content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                original_content = file_path.read_text(encoding="latin-1")
            except Exception as e:
                return ToolResult.fail(
                    error=f"Cannot read file: {e}",
                    tool_name=self.name,
                )

        # ── Find the target ──────────────────────────────────

        occurrence_count = original_content.count(target_content)

        if occurrence_count == 0:
            return ToolResult.fail(
                error=(
                    f"Target content not found in '{file_path}'.\n"
                    f"Make sure the target matches exactly, including whitespace and indentation.\n"
                    f"Target (first 200 chars): {target_content[:200]!r}"
                ),
                tool_name=self.name,
            )

        if occurrence_count > 1:
            return ToolResult.fail(
                error=(
                    f"Target content found {occurrence_count} times in '{file_path}'. "
                    f"Please use a more specific target that matches exactly once."
                ),
                tool_name=self.name,
            )

        # ── Perform the replacement ──────────────────────────

        new_content = original_content.replace(target_content, replacement_content, 1)

        # ── Generate diff ────────────────────────────────────

        diff = difflib.unified_diff(
            original_content.splitlines(keepends=True),
            new_content.splitlines(keepends=True),
            fromfile=f"a/{file_path.name}",
            tofile=f"b/{file_path.name}",
            n=3,  # Context lines
        )
        diff_text = "".join(diff)

        # ── Write the file ───────────────────────────────────

        try:
            file_path.write_text(new_content, encoding="utf-8")
        except PermissionError:
            return ToolResult.fail(
                error=f"Permission denied: cannot write to '{file_path}'",
                tool_name=self.name,
            )
        except OSError as e:
            return ToolResult.fail(
                error=f"Cannot write to '{file_path}': {e}",
                tool_name=self.name,
            )

        # ── Report result ────────────────────────────────────

        output_parts = [
            f"Edited file: {file_path}",
            f"Replaced 1 occurrence",
            "",
            "Diff:",
            diff_text if diff_text else "(no visible diff — replacement may be identical)",
        ]

        logger.info("Edited file: %s (1 replacement)", file_path)
        return ToolResult.ok(output="\n".join(output_parts), tool_name=self.name)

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

import logging
from pathlib import Path
from typing import Any

from c3.core.errors import SecurityError
from c3.permissions.types import PermissionLevel
from c3.tools.base import BaseTool
from c3.tools.changes import prepare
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
        try:
            change = params.get("_change") or prepare(
                Path(params["file_path"]), params, edit=True
            )
            change.apply()
        except (ValueError, OSError, SecurityError) as exc:
            return ToolResult.fail(error=str(exc), tool_name=self.name)
        output = f"Edited file: {change.path}\nReplaced 1 occurrence\nDiff:\n{change.diff}"
        return ToolResult.ok(output=output, tool_name=self.name)

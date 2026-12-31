"""
File write tool — creates or overwrites files.

Security:
- Creates parent directories if needed
- Reports file size and path in the result
- Validates write permissions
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


class FileWriteTool(BaseTool):
    """Create a new file or overwrite an existing file with the given content."""

    @property
    def name(self) -> str:
        return "file_write"

    @property
    def description(self) -> str:
        return (
            "Write content to a file. Creates the file if it doesn't exist, "
            "or overwrites it if it does. Parent directories are created automatically. "
            "Use this for creating new files or completely replacing file contents."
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
                            "description": "Path to the file to write.",
                        },
                        "content": {
                            "type": "string",
                            "description": "The content to write to the file.",
                        },
                    },
                    "required": ["file_path", "content"],
                },
            },
        }

    def describe_action(self, params: dict[str, Any]) -> str:
        path = params.get("file_path", "?")
        content = params.get("content", "")
        size = len(content.encode("utf-8"))
        resolved = Path(path).resolve()

        if resolved.exists():
            return f"Overwrite file '{path}' ({size:,} bytes)"
        return f"Create new file '{path}' ({size:,} bytes)"

    async def execute(self, **params: Any) -> ToolResult:
        try:
            change = params.get("_change") or prepare(
                Path(params["file_path"]), params, edit=False
            )
            change.apply()
        except (ValueError, OSError, SecurityError) as exc:
            return ToolResult.fail(error=str(exc), tool_name=self.name)
        action = "Created" if change.before is None else "Overwrote"
        lines = len(params["content"].splitlines())
        output = f"{action} file: {change.path}\nSize: {len(change.after):,} bytes\nLines: {lines}"
        return ToolResult.ok(output=output, tool_name=self.name)

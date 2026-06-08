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

from c3.permissions.types import PermissionLevel
from c3.tools.base import BaseTool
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
        file_path_str: str = params["file_path"]
        content: str = params["content"]

        file_path = Path(file_path_str).resolve()

        # ── Create parent directories ────────────────────────

        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            return ToolResult.fail(
                error=f"Permission denied: cannot create directory '{file_path.parent}'",
                tool_name=self.name,
            )
        except OSError as e:
            return ToolResult.fail(
                error=f"Cannot create directory '{file_path.parent}': {e}",
                tool_name=self.name,
            )

        # ── Determine if creating or overwriting ─────────────

        is_new = not file_path.exists()
        action = "Created" if is_new else "Overwrote"

        # ── Write the file ───────────────────────────────────

        try:
            file_path.write_text(content, encoding="utf-8")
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

        file_size = file_path.stat().st_size
        line_count = content.count("\n") + (1 if content and not content.endswith("\n") else 0)

        output = (
            f"{action} file: {file_path}\n"
            f"Size: {file_size:,} bytes\n"
            f"Lines: {line_count}"
        )

        logger.info("%s file: %s (%d bytes)", action, file_path, file_size)
        return ToolResult.ok(output=output, tool_name=self.name)

"""
File read tool — reads file contents with optional line range.

Security:
- Validates the file exists and is a text file
- Resolves symlinks to prevent path traversal
- Returns content with line numbers for easy reference
"""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Any

from c3.permissions.types import PermissionLevel
from c3.tools.base import BaseTool
from c3.tools.result import ToolResult

logger = logging.getLogger(__name__)

# Maximum file size we'll read (10MB)
_MAX_FILE_SIZE = 10 * 1024 * 1024


class FileReadTool(BaseTool):
    """Read the contents of a file, optionally specifying a line range."""

    @property
    def name(self) -> str:
        return "file_read"

    @property
    def description(self) -> str:
        return (
            "Read the contents of a file. Returns the file content with line numbers. "
            "Optionally specify start_line and end_line to read a specific range. "
            "Line numbers are 1-indexed."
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
                            "description": "Absolute or relative path to the file to read.",
                        },
                        "start_line": {
                            "type": "integer",
                            "description": "Starting line number (1-indexed, inclusive). Optional.",
                        },
                        "end_line": {
                            "type": "integer",
                            "description": "Ending line number (1-indexed, inclusive). Optional.",
                        },
                    },
                    "required": ["file_path"],
                },
            },
        }

    def describe_action(self, params: dict[str, Any]) -> str:
        path = params.get("file_path", "?")
        start = params.get("start_line")
        end = params.get("end_line")
        if start and end:
            return f"Read file '{path}' (lines {start}-{end})"
        elif start:
            return f"Read file '{path}' (from line {start})"
        return f"Read file '{path}'"

    async def execute(self, **params: Any) -> ToolResult:
        file_path_str: str = params["file_path"]
        start_line: int | None = params.get("start_line")
        end_line: int | None = params.get("end_line")

        # Resolve the path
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

        # Check file size
        file_size = file_path.stat().st_size
        if file_size > _MAX_FILE_SIZE:
            return ToolResult.fail(
                error=f"File too large: {file_size:,} bytes (max: {_MAX_FILE_SIZE:,})",
                tool_name=self.name,
            )

        # Check if it's a text file
        mime_type, _ = mimetypes.guess_type(str(file_path))
        if mime_type and not mime_type.startswith("text") and mime_type != "application/json":
            # Try to detect binary files
            try:
                with open(file_path, "rb") as f:
                    chunk = f.read(1024)
                    if b"\x00" in chunk:
                        return ToolResult.fail(
                            error=f"Binary file detected: {file_path} (mime: {mime_type})",
                            tool_name=self.name,
                        )
            except Exception:
                pass  # If we can't check, try reading anyway

        # ── Read the file ────────────────────────────────────

        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                content = file_path.read_text(encoding="latin-1")
            except Exception as e:
                return ToolResult.fail(
                    error=f"Cannot read file (encoding error): {e}",
                    tool_name=self.name,
                )

        lines = content.splitlines()
        total_lines = len(lines)

        # ── Apply line range ─────────────────────────────────

        if start_line is not None or end_line is not None:
            start = max(1, start_line or 1)
            end = min(total_lines, end_line or total_lines)

            if start > total_lines:
                return ToolResult.fail(
                    error=f"start_line ({start}) exceeds file length ({total_lines} lines)",
                    tool_name=self.name,
                )

            if start > end:
                return ToolResult.fail(
                    error=f"start_line ({start}) > end_line ({end})",
                    tool_name=self.name,
                )

            lines = lines[start - 1 : end]
            line_offset = start
        else:
            line_offset = 1

        # ── Format output with line numbers ──────────────────

        numbered_lines = []
        for i, line in enumerate(lines, start=line_offset):
            numbered_lines.append(f"{i:>4}: {line}")

        output_parts = [
            f"File: {file_path}",
            f"Total lines: {total_lines}",
            f"Showing lines {line_offset}-{line_offset + len(lines) - 1}",
            "",
            *numbered_lines,
        ]

        return ToolResult.ok(
            output="\n".join(output_parts),
            tool_name=self.name,
        )

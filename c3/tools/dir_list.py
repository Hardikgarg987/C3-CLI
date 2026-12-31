"""
Directory listing tool — the LLM's file browser.

Shows directory contents in a tree format with file metadata
(size, language). Respects ignore patterns and depth limits
to prevent context blowup on large codebases.

Design:
- Tree-style output (compact, readable, token-efficient).
- Skips default ignored directories (.git, node_modules, etc.).
- Caps output at MAX_ENTRIES to prevent context explosion.
- Uses shared file_utils for language detection and ignore lists.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from c3.permissions.types import PermissionLevel
from c3.tools.base import BaseTool
from c3.tools.file_utils import (
    detect_language,
    human_readable_size,
    should_ignore_dir,
)
from c3.tools.paths import excluded
from c3.tools.result import ToolResult

logger = logging.getLogger(__name__)

# Safety limit — prevent context blowup on huge directories
_MAX_ENTRIES = 500


class DirectoryListTool(BaseTool):
    """List the contents of a directory with file metadata."""

    @property
    def name(self) -> str:
        return "directory_list"

    @property
    def description(self) -> str:
        return (
            "List the contents of a directory. Shows files and subdirectories "
            "with size and language metadata. Supports recursive listing with "
            "depth limits. Automatically skips common non-essential directories "
            "(.git, node_modules, __pycache__, etc.)."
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
                        "path": {
                            "type": "string",
                            "description": (
                                "Directory path to list. "
                                "Use '.' for the current working directory."
                            ),
                        },
                        "recursive": {
                            "type": "boolean",
                            "description": (
                                "If true, list contents recursively. "
                                "Default: false."
                            ),
                        },
                        "max_depth": {
                            "type": "integer",
                            "description": (
                                "Maximum recursion depth (only used when recursive=true). "
                                "Default: 3."
                            ),
                        },
                        "include_hidden": {
                            "type": "boolean",
                            "description": (
                                "If true, include hidden files and directories "
                                "(names starting with '.'). Default: false."
                            ),
                        },
                    },
                    "required": ["path"],
                },
            },
        }

    def describe_action(self, params: dict[str, Any]) -> str:
        path = params.get("path", "?")
        recursive = params.get("recursive", False)
        if recursive:
            depth = params.get("max_depth", 3)
            return f"List directory '{path}' (recursive, depth={depth})"
        return f"List directory '{path}'"

    async def execute(self, **params: Any) -> ToolResult:
        path_str: str = params["path"]
        recursive: bool = params.get("recursive", False)
        max_depth: int = params.get("max_depth", 3)
        include_hidden: bool = params.get("include_hidden", False)

        dir_path = Path(path_str).resolve()

        # ── Validation ───────────────────────────────────────

        if not dir_path.exists():
            return ToolResult.fail(
                error=f"Directory not found: {dir_path}",
                tool_name=self.name,
            )

        if not dir_path.is_dir():
            return ToolResult.fail(
                error=f"Not a directory: {dir_path}",
                tool_name=self.name,
            )

        # ── Collect entries ──────────────────────────────────

        entries: list[_DirEntry] = []
        entry_count = 0

        self._collect_entries(
            dir_path=dir_path,
            relative_base=dir_path,
            entries=entries,
            entry_count_ref=[0],
            recursive=recursive,
            max_depth=max_depth,
            current_depth=0,
            include_hidden=include_hidden,
        )

        entry_count = len(entries)

        # ── Build tree output ────────────────────────────────

        # Separate dirs and files, sort each alphabetically
        dir_entries = sorted(
            [e for e in entries if e.is_dir], key=lambda e: e.rel_path.lower()
        )
        file_entries = sorted(
            [e for e in entries if not e.is_dir], key=lambda e: e.rel_path.lower()
        )

        file_count = len(file_entries)
        dir_count = len(dir_entries)

        # Header
        output_lines = [
            f"Directory: {dir_path}",
            f"Contents: {file_count} file(s), {dir_count} dir(s)",
        ]

        if entry_count >= _MAX_ENTRIES:
            output_lines.append(
                f"⚠ Output capped at {_MAX_ENTRIES} entries. Use a narrower path or filter."
            )

        output_lines.append("")

        # Tree lines
        all_sorted = sorted(entries, key=lambda e: e.rel_path.lower())
        tree_lines = self._build_tree(all_sorted, dir_path)
        output_lines.extend(tree_lines)

        return ToolResult.ok(
            output="\n".join(output_lines),
            tool_name=self.name,
        )

    # ── Internal helpers ─────────────────────────────────────

    def _collect_entries(
        self,
        dir_path: Path,
        relative_base: Path,
        entries: list[_DirEntry],
        entry_count_ref: list[int],
        recursive: bool,
        max_depth: int,
        current_depth: int,
        include_hidden: bool,
    ) -> None:
        """Recursively collect directory entries."""
        if entry_count_ref[0] >= _MAX_ENTRIES:
            return

        try:
            children = sorted((p for p in dir_path.iterdir() if not excluded(p)), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            logger.warning("Permission denied listing: %s", dir_path)
            return
        except OSError as e:
            logger.warning("Cannot list directory %s: %s", dir_path, e)
            return

        for child in children:
            if entry_count_ref[0] >= _MAX_ENTRIES:
                return

            name = child.name

            # Skip hidden files/dirs unless requested
            if not include_hidden and name.startswith("."):
                continue

            # Skip ignored directories
            if child.is_dir() and should_ignore_dir(name):
                continue

            rel_path = str(child.relative_to(relative_base))

            if child.is_dir():
                entries.append(_DirEntry(
                    rel_path=rel_path + "/",
                    is_dir=True,
                    size=0,
                    language="",
                ))
                entry_count_ref[0] += 1

                # Recurse if requested and within depth limit
                if recursive and current_depth < max_depth:
                    self._collect_entries(
                        dir_path=child,
                        relative_base=relative_base,
                        entries=entries,
                        entry_count_ref=entry_count_ref,
                        recursive=recursive,
                        max_depth=max_depth,
                        current_depth=current_depth + 1,
                        include_hidden=include_hidden,
                    )

            elif child.is_file():
                try:
                    size = child.stat().st_size
                except OSError:
                    size = 0

                language = detect_language(child)

                entries.append(_DirEntry(
                    rel_path=rel_path,
                    is_dir=False,
                    size=size,
                    language=language,
                ))
                entry_count_ref[0] += 1

    def _build_tree(
        self, entries: list[_DirEntry], base_path: Path
    ) -> list[str]:
        """Build tree-style output lines from collected entries."""
        lines = []
        for entry in entries:
            if entry.is_dir:
                lines.append(f"  {entry.rel_path}")
            else:
                size_str = human_readable_size(entry.size)
                lang_str = f", {entry.language}" if entry.language != "Unknown" else ""
                lines.append(f"  {entry.rel_path}  ({size_str}{lang_str})")
        return lines


class _DirEntry:
    """Internal data holder for a directory entry."""

    __slots__ = ("rel_path", "is_dir", "size", "language")

    def __init__(
        self, rel_path: str, is_dir: bool, size: int, language: str
    ) -> None:
        self.rel_path = rel_path
        self.is_dir = is_dir
        self.size = size
        self.language = language

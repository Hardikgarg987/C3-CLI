"""
Grep/search tool — searches text patterns across files.

The LLM's grep. Searches for a pattern (literal or regex) across files
in a directory, with glob filtering, context lines, and result capping.

Design:
- Pure Python implementation (pathlib + re). No external tools needed.
- Skips binary files using the shared text-extension whitelist.
- Skips ignored directories (.git, node_modules, etc.).
- Caps results to prevent context explosion.
- Shows context lines around each match for readability.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from c3.permissions.types import PermissionLevel
from c3.tools.base import BaseTool
from c3.tools.file_utils import is_text_file, should_ignore_dir
from c3.tools.paths import excluded
from c3.tools.result import ToolResult

if TYPE_CHECKING:
    from collections.abc import Iterator

logger = logging.getLogger(__name__)

# Safety limits
_MAX_RESULTS = 100  # Absolute ceiling on matches returned
_MAX_FILE_SIZE = 1 * 1024 * 1024  # 1MB — skip files larger than this
_MAX_FILES_SCANNED = 5000  # Stop scanning after this many files


class GrepSearchTool(BaseTool):
    """Search for a text pattern across files in a directory."""

    @property
    def name(self) -> str:
        return "grep_search"

    @property
    def description(self) -> str:
        return (
            "Search for a text pattern across files in a directory. "
            "Supports literal text and regex patterns. "
            "Returns matching lines with file paths and line numbers. "
            "Optionally filter by file glob pattern (e.g., '*.py'). "
            "Automatically skips binary files and common non-essential directories."
        )

    @property
    def permission_level(self) -> PermissionLevel:
        return PermissionLevel.READ_ONLY

    @property
    def timeout_seconds(self) -> float:
        return 60.0  # Large codebases may take longer

    def get_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        "pattern": {
                            "type": "string",
                            "description": "Text or regex pattern to search for.",
                        },
                        "path": {
                            "type": "string",
                            "description": (
                                "Directory or file to search in. "
                                "Default: '.' (current directory)."
                            ),
                        },
                        "include_glob": {
                            "type": "string",
                            "description": (
                                "File pattern filter, e.g., '*.py' to only search Python files. "
                                "Optional."
                            ),
                        },
                        "case_sensitive": {
                            "type": "boolean",
                            "description": "Case-sensitive search. Default: true.",
                        },
                        "max_results": {
                            "type": "integer",
                            "description": (
                                f"Maximum number of matches to return. Default: 50. Max: {_MAX_RESULTS}."
                            ),
                        },
                        "context_lines": {
                            "type": "integer",
                            "description": (
                                "Number of lines of context to show around each match. "
                                "Default: 2."
                            ),
                        },
                    },
                    "required": ["pattern"],
                },
            },
        }

    def describe_action(self, params: dict[str, Any]) -> str:
        pattern = params.get("pattern", "?")
        path = params.get("path", ".")
        glob = params.get("include_glob", "")
        pattern_preview = pattern[:50]
        if len(pattern) > 50:
            pattern_preview += "..."
        desc = f"Search for '{pattern_preview}' in '{path}'"
        if glob:
            desc += f" (files: {glob})"
        return desc

    async def execute(self, **params: Any) -> ToolResult:
        pattern_str: str = params["pattern"]
        path_str: str = params.get("path", ".")
        include_glob: str | None = params.get("include_glob")
        case_sensitive: bool = params.get("case_sensitive", True)
        max_results: int = min(params.get("max_results", 50), _MAX_RESULTS)
        context_lines: int = params.get("context_lines", 2)

        search_path = Path(path_str).resolve()

        # ── Validation ───────────────────────────────────────

        if not search_path.exists():
            return ToolResult.fail(
                error=f"Path not found: {search_path}",
                tool_name=self.name,
            )

        # Compile the regex pattern
        try:
            flags = 0 if case_sensitive else re.IGNORECASE
            compiled = re.compile(pattern_str, flags)
        except re.error as e:
            # Treat as a literal string if regex compilation fails
            escaped = re.escape(pattern_str)
            flags = 0 if case_sensitive else re.IGNORECASE
            compiled = re.compile(escaped, flags)
            logger.debug(
                "Pattern '%s' is not valid regex (%s), treating as literal",
                pattern_str, e,
            )

        # ── Collect files to search ──────────────────────────

        if search_path.is_file():
            files_to_search = [search_path]
        else:
            files_to_search = self._collect_files(
                search_path, include_glob
            )

        # ── Search ───────────────────────────────────────────

        all_matches: list[_FileMatches] = []
        total_match_count = 0
        files_searched = 0
        files_with_matches = 0

        for file_path in files_to_search:
            if total_match_count >= max_results:
                break

            file_matches = self._search_file(
                file_path=file_path,
                pattern=compiled,
                context_lines=context_lines,
                remaining=max_results - total_match_count,
            )

            files_searched += 1

            if file_matches:
                all_matches.append(file_matches)
                total_match_count += file_matches.match_count
                files_with_matches += 1

        # ── Format output ────────────────────────────────────

        if total_match_count == 0:
            glob_note = f" (filter: {include_glob})" if include_glob else ""
            return ToolResult.ok(
                output=(
                    f"No matches found for '{pattern_str}' in {search_path}{glob_note}\n"
                    f"Searched {files_searched} file(s)."
                ),
                tool_name=self.name,
            )

        output_lines = self._format_output(
            pattern_str=pattern_str,
            search_path=search_path,
            include_glob=include_glob,
            all_matches=all_matches,
            total_match_count=total_match_count,
            files_with_matches=files_with_matches,
            files_searched=files_searched,
            max_results=max_results,
        )

        return ToolResult.ok(
            output="\n".join(output_lines),
            tool_name=self.name,
        )

    # ── Internal helpers ─────────────────────────────────────

    def _collect_files(
        self, dir_path: Path, include_glob: str | None
    ) -> list[Path]:
        """
        Walk the directory tree and collect files to search.

        Respects ignore patterns and glob filters.
        """
        files: list[Path] = []
        count = 0

        for item in self._walk_dir(dir_path):
            if count >= _MAX_FILES_SCANNED:
                logger.warning(
                    "File scan limit reached (%d files), stopping",
                    _MAX_FILES_SCANNED,
                )
                break

            if not item.is_file():
                continue

            # Glob filter
            if include_glob and not item.match(include_glob):
                continue

            # Size filter
            try:
                if item.stat().st_size > _MAX_FILE_SIZE:
                    continue
            except OSError:
                continue

            # Text file filter
            if not is_text_file(item):
                continue

            files.append(item)
            count += 1

        return files

    def _walk_dir(self, dir_path: Path) -> Iterator[Path]:
        """
        Walk directory tree, skipping ignored directories.

        Yields Path objects for all non-ignored entries.
        """
        try:
            children = sorted((p for p in dir_path.iterdir() if not excluded(p)), key=lambda p: p.name.lower())
        except (PermissionError, OSError):
            return

        for child in children:
            if child.is_dir():
                if not should_ignore_dir(child.name) and not child.name.startswith("."):
                    yield from self._walk_dir(child)
            else:
                yield child

    def _search_file(
        self,
        file_path: Path,
        pattern: re.Pattern[str],
        context_lines: int,
        remaining: int,
    ) -> _FileMatches | None:
        """
        Search a single file for the pattern.

        Returns a _FileMatches object with all matches, or None if no matches.
        """
        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                content = file_path.read_text(encoding="latin-1")
            except Exception:
                return None
        except (OSError, PermissionError):
            return None

        lines = content.splitlines()
        matches: list[_Match] = []

        for line_num, line in enumerate(lines, start=1):
            if len(matches) >= remaining:
                break

            if pattern.search(line):
                # Gather context
                ctx_start = max(0, line_num - 1 - context_lines)
                ctx_end = min(len(lines), line_num + context_lines)
                context = []
                for ctx_i in range(ctx_start, ctx_end):
                    is_match_line = (ctx_i == line_num - 1)
                    context.append(_ContextLine(
                        line_num=ctx_i + 1,
                        content=lines[ctx_i],
                        is_match=is_match_line,
                    ))

                matches.append(_Match(
                    line_num=line_num,
                    content=line,
                    context=context,
                ))

        if not matches:
            return None

        return _FileMatches(
            file_path=file_path,
            matches=matches,
            match_count=len(matches),
        )

    def _format_output(
        self,
        pattern_str: str,
        search_path: Path,
        include_glob: str | None,
        all_matches: list[_FileMatches],
        total_match_count: int,
        files_with_matches: int,
        files_searched: int,
        max_results: int,
    ) -> list[str]:
        """Format the search results into output lines."""
        # Header
        glob_note = f" | Filter: {include_glob}" if include_glob else ""
        lines = [
            f"Pattern: \"{pattern_str}\" | Path: {search_path}{glob_note}",
            f"Found {total_match_count} match(es) in {files_with_matches} file(s) (searched {files_searched})",
            "",
        ]

        if total_match_count >= max_results:
            lines.append(
                f"⚠ Results capped at {max_results}. Use a narrower path or pattern."
            )
            lines.append("")

        # File-by-file results
        for file_matches in all_matches:
            lines.append(str(file_matches.file_path))

            for match in file_matches.matches:
                for ctx_line in match.context:
                    marker = ">" if ctx_line.is_match else " "
                    lines.append(f"  {marker} {ctx_line.line_num}|{ctx_line.content}")
                lines.append("")  # Blank line between matches in same file

        return lines


# ── Internal Data Types ──────────────────────────────────────


class _ContextLine:
    """A single line of context around a match."""
    __slots__ = ("content", "is_match", "line_num")

    def __init__(self, line_num: int, content: str, is_match: bool) -> None:
        self.line_num = line_num
        self.content = content
        self.is_match = is_match


class _Match:
    """A single pattern match within a file."""
    __slots__ = ("content", "context", "line_num")

    def __init__(
        self, line_num: int, content: str, context: list[_ContextLine]
    ) -> None:
        self.line_num = line_num
        self.content = content
        self.context = context


class _FileMatches:
    """All matches within a single file."""
    __slots__ = ("file_path", "match_count", "matches")

    def __init__(
        self, file_path: Path, matches: list[_Match], match_count: int
    ) -> None:
        self.file_path = file_path
        self.matches = matches
        self.match_count = match_count

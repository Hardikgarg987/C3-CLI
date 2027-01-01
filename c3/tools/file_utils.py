"""
Shared file utilities for C3 tools.

Centralizes file-type detection, language mapping, and ignore patterns
so that file_read, directory_list, and grep_search all share the same
logic. No external dependencies — pure stdlib.

Design:
- KNOWN_TEXT_EXTENSIONS is the authoritative whitelist. If an extension
  is in this set, we treat the file as text without probing.
- For unknown extensions, we probe the first 8KB for null bytes.
- The default is "assume binary" — the burden of proof is on text.
"""

from __future__ import annotations

import datetime
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)


# ── Known Text Extensions ───────────────────────────────────────
# If a file has one of these extensions, we skip binary probing.
# Maintained as a flat set for O(1) lookup.

KNOWN_TEXT_EXTENSIONS: frozenset[str] = frozenset({
    # Python
    ".py", ".pyi", ".pyx", ".pxd",
    # JavaScript / TypeScript
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    # Web
    ".html", ".htm", ".css", ".scss", ".sass", ".less",
    ".vue", ".svelte", ".astro",
    # Data / Config
    ".json", ".jsonl", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".env", ".properties",
    # Markup / Docs
    ".md", ".mdx", ".rst", ".txt", ".tex", ".adoc",
    # Shell / Scripts
    ".sh", ".bash", ".zsh", ".fish", ".bat", ".cmd", ".ps1", ".psm1",
    # Systems
    ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".hxx",
    ".cs", ".java", ".kt", ".kts", ".scala",
    ".go", ".rs", ".zig", ".nim", ".d",
    # Ruby / Perl / PHP
    ".rb", ".pl", ".pm", ".php",
    # Other languages
    ".lua", ".r", ".R", ".jl", ".ex", ".exs", ".erl", ".hrl",
    ".hs", ".lhs", ".ml", ".mli", ".fs", ".fsx", ".fsi",
    ".swift", ".m", ".mm",
    ".dart", ".v", ".vhdl", ".vhd",
    # Database / Query
    ".sql", ".graphql", ".gql",
    # DevOps / IaC
    ".tf", ".hcl", ".dockerfile",
    ".xml", ".xsl", ".xsd", ".svg",
    ".csv", ".tsv",
    # Build / Project
    ".makefile", ".cmake", ".gradle", ".sbt",
    ".lock", ".editorconfig",
    # Git
    ".gitignore", ".gitattributes", ".gitmodules",
    # Docker
    ".dockerignore",
    # Misc
    ".log", ".diff", ".patch",
})


# ── Language Map ────────────────────────────────────────────────
# Extension → human-readable language name.
# Used in file_read metadata headers and dir_list output.

LANGUAGE_MAP: dict[str, str] = {
    ".py": "Python", ".pyi": "Python (stub)", ".pyx": "Cython", ".pxd": "Cython",
    ".js": "JavaScript", ".jsx": "JSX", ".mjs": "JavaScript (ESM)", ".cjs": "JavaScript (CJS)",
    ".ts": "TypeScript", ".tsx": "TSX",
    ".html": "HTML", ".htm": "HTML",
    ".css": "CSS", ".scss": "SCSS", ".sass": "Sass", ".less": "Less",
    ".vue": "Vue", ".svelte": "Svelte", ".astro": "Astro",
    ".json": "JSON", ".jsonl": "JSON Lines",
    ".yaml": "YAML", ".yml": "YAML",
    ".toml": "TOML", ".ini": "INI", ".cfg": "Config",
    ".env": "Environment", ".properties": "Properties",
    ".md": "Markdown", ".mdx": "MDX", ".rst": "reStructuredText", ".txt": "Plain Text",
    ".tex": "LaTeX", ".adoc": "AsciiDoc",
    ".sh": "Shell", ".bash": "Bash", ".zsh": "Zsh", ".fish": "Fish",
    ".bat": "Batch", ".cmd": "Batch", ".ps1": "PowerShell", ".psm1": "PowerShell",
    ".c": "C", ".h": "C/C++ Header",
    ".cpp": "C++", ".cc": "C++", ".cxx": "C++",
    ".hpp": "C++ Header", ".hxx": "C++ Header",
    ".cs": "C#", ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin Script",
    ".scala": "Scala",
    ".go": "Go", ".rs": "Rust", ".zig": "Zig", ".nim": "Nim",
    ".rb": "Ruby", ".pl": "Perl", ".pm": "Perl", ".php": "PHP",
    ".lua": "Lua", ".r": "R", ".R": "R", ".jl": "Julia",
    ".ex": "Elixir", ".exs": "Elixir", ".erl": "Erlang", ".hrl": "Erlang",
    ".hs": "Haskell", ".lhs": "Haskell",
    ".ml": "OCaml", ".mli": "OCaml",
    ".fs": "F#", ".fsx": "F#", ".fsi": "F#",
    ".swift": "Swift", ".m": "Objective-C", ".mm": "Objective-C++",
    ".dart": "Dart",
    ".sql": "SQL", ".graphql": "GraphQL", ".gql": "GraphQL",
    ".tf": "Terraform", ".hcl": "HCL",
    ".xml": "XML", ".xsl": "XSLT", ".xsd": "XML Schema", ".svg": "SVG",
    ".csv": "CSV", ".tsv": "TSV",
    ".makefile": "Makefile", ".cmake": "CMake",
    ".dockerfile": "Dockerfile",
    ".gradle": "Gradle", ".sbt": "SBT",
    ".diff": "Diff", ".patch": "Patch",
    ".log": "Log", ".lock": "Lock",
    ".gitignore": "Gitignore", ".dockerignore": "Dockerignore",
    ".editorconfig": "EditorConfig",
}

# Files matched by name (no extension), e.g. "Makefile", "Dockerfile"
KNOWN_FILENAMES: dict[str, str] = {
    "Makefile": "Makefile",
    "Dockerfile": "Dockerfile",
    "Vagrantfile": "Ruby",
    "Gemfile": "Ruby",
    "Rakefile": "Ruby",
    "Procfile": "Procfile",
    "Jenkinsfile": "Groovy",
    "CMakeLists.txt": "CMake",
    ".gitignore": "Gitignore",
    ".dockerignore": "Dockerignore",
    ".editorconfig": "EditorConfig",
    ".env": "Environment",
}


# ── Default Ignore Directories ──────────────────────────────────
# Directories that tools should skip by default during listing/search.

DEFAULT_IGNORE_DIRS: frozenset[str] = frozenset({
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    ".env",
    ".next",
    ".nuxt",
    "dist",
    "build",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "egg-info",
    ".eggs",
    ".cache",
    "coverage",
    ".coverage",
    ".idea",
    ".vscode",
    "target",         # Rust/Java
    "vendor",         # Go/PHP
})


# ── Binary Detection ────────────────────────────────────────────

_BINARY_PROBE_SIZE = 8192  # Read first 8KB to check for binary content


def is_text_file(path: Path) -> bool:
    """
    Determine if a file is a text file.

    Strategy (inverted — assume binary unless proven text):
    1. Check extension against the known-text whitelist → text.
    2. Check filename against known filenames → text.
    3. Probe first 8KB for null bytes → no nulls = text.
    4. Default → binary.

    Returns:
        True if the file appears to be a text file.
    """
    # Check extension
    suffix = path.suffix.lower()
    if suffix in KNOWN_TEXT_EXTENSIONS:
        return True

    # Check full filename
    if path.name in KNOWN_FILENAMES:
        return True

    # Probe for binary content
    try:
        with open(path, "rb") as f:
            chunk = f.read(_BINARY_PROBE_SIZE)
            if not chunk:
                return True  # Empty file is text
            if b"\x00" in chunk:
                logger.debug("Binary detected (null bytes): %s", path)
                return False
            return True  # No null bytes → treat as text
    except (OSError, PermissionError):
        logger.warning("Cannot probe file for binary content: %s", path)
        return False  # Can't read → assume binary (safe default)


# ── Language Detection ──────────────────────────────────────────

def detect_language(path: Path) -> str:
    """
    Detect the programming language of a file by extension or name.

    Returns:
        Human-readable language name, or "Unknown" if unrecognized.
    """
    # Check by filename first (handles Makefile, Dockerfile, etc.)
    if path.name in KNOWN_FILENAMES:
        return KNOWN_FILENAMES[path.name]

    # Check by extension
    suffix = path.suffix.lower()
    return LANGUAGE_MAP.get(suffix, "Unknown")


# ── Size Formatting ─────────────────────────────────────────────

def human_readable_size(size_bytes: int) -> str:
    """
    Format a byte count into a human-readable string.

    Examples: "142 B", "4.2 KB", "1.8 MB"
    """
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"


# ── Directory Ignore Check ──────────────────────────────────────

def should_ignore_dir(name: str) -> bool:
    """Check if a directory name should be skipped during traversal."""
    return name in DEFAULT_IGNORE_DIRS or name.endswith(".egg-info")


# ── Timestamp Formatting ────────────────────────────────────────

def format_mtime(path: Path) -> str:
    """Format a file's modification time as a human-readable string."""
    try:
        mtime = path.stat().st_mtime
        dt = datetime.datetime.fromtimestamp(mtime)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except OSError:
        return "unknown"

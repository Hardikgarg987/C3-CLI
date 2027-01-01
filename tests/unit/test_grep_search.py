"""Tests for c3.tools.grep_search — grep/search tool."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from c3.tools.grep_search import GrepSearchTool

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def sample_project(tmp_path: Path) -> Path:
    """Create a small sample project for search tests."""
    src = tmp_path / "src"
    src.mkdir()

    (src / "main.py").write_text(
        "def main():\n"
        "    print('hello world')\n"
        "\n"
        "def helper():\n"
        "    return 42\n",
        encoding="utf-8",
    )

    (src / "utils.py").write_text(
        "import os\n"
        "\n"
        "def helper():\n"
        "    return os.getcwd()\n",
        encoding="utf-8",
    )

    (tmp_path / "config.json").write_text(
        '{"name": "test", "version": "1.0"}',
        encoding="utf-8",
    )

    # Binary file to be skipped
    (tmp_path / "data.bin").write_bytes(b"\x00\x01\x02binary")

    return tmp_path


@pytest.mark.asyncio
async def test_basic_search(sample_project: Path) -> None:
    """Find a literal pattern across files."""
    tool = GrepSearchTool()
    result = await tool.execute(
        pattern="def helper",
        path=str(sample_project),
    )

    assert result.success
    assert "2 match" in result.output
    assert "main.py" in result.output
    assert "utils.py" in result.output


@pytest.mark.asyncio
async def test_glob_filter(sample_project: Path) -> None:
    """include_glob restricts search to matching files."""
    tool = GrepSearchTool()
    result = await tool.execute(
        pattern="def helper",
        path=str(sample_project),
        include_glob="*.py",
    )

    assert result.success
    assert "def helper" in result.output


@pytest.mark.asyncio
async def test_case_insensitive(sample_project: Path) -> None:
    """Case-insensitive search matches regardless of case."""
    tool = GrepSearchTool()

    # Case-sensitive: should NOT match "hello world"
    result_cs = await tool.execute(
        pattern="Hello World",
        path=str(sample_project),
        case_sensitive=True,
    )
    assert "No matches" in result_cs.output

    # Case-insensitive: SHOULD match
    result_ci = await tool.execute(
        pattern="Hello World",
        path=str(sample_project),
        case_sensitive=False,
    )
    assert result_ci.success
    assert "hello world" in result_ci.output


@pytest.mark.asyncio
async def test_regex_pattern(sample_project: Path) -> None:
    """Regex patterns are supported."""
    tool = GrepSearchTool()
    result = await tool.execute(
        pattern=r"def \w+\(\)",
        path=str(sample_project),
    )

    assert result.success
    assert "def main()" in result.output or "def helper()" in result.output


@pytest.mark.asyncio
async def test_no_matches(sample_project: Path) -> None:
    """Returns a clear message when no matches found."""
    tool = GrepSearchTool()
    result = await tool.execute(
        pattern="nonexistent_function_xyz",
        path=str(sample_project),
    )

    assert result.success
    assert "No matches" in result.output


@pytest.mark.asyncio
async def test_skips_binary_files(sample_project: Path) -> None:
    """Binary files are not searched."""
    tool = GrepSearchTool()
    result = await tool.execute(
        pattern="binary",
        path=str(sample_project),
    )

    assert result.success
    assert "data.bin" not in result.output


@pytest.mark.asyncio
async def test_max_results_cap(sample_project: Path) -> None:
    """Results are capped at max_results."""
    tool = GrepSearchTool()
    result = await tool.execute(
        pattern="def",
        path=str(sample_project),
        max_results=1,
    )

    assert result.success
    assert "1 match" in result.output


@pytest.mark.asyncio
async def test_nonexistent_path() -> None:
    """Non-existent path returns an error."""
    tool = GrepSearchTool()
    result = await tool.execute(
        pattern="anything",
        path="/nonexistent/path/xyz",
    )

    assert not result.success
    assert "not found" in result.error.lower()


@pytest.mark.asyncio
async def test_context_lines(sample_project: Path) -> None:
    """Context lines are shown around matches."""
    tool = GrepSearchTool()
    result = await tool.execute(
        pattern="return 42",
        path=str(sample_project),
        context_lines=1,
    )

    assert result.success
    # The match line and at least one context line
    assert "return 42" in result.output
    assert "def helper" in result.output  # Line above

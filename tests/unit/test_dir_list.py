"""Tests for c3.tools.dir_list — directory listing tool."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from c3.tools.dir_list import DirectoryListTool

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.asyncio
async def test_list_simple_directory(tmp_path: Path) -> None:
    """List a flat directory with files."""
    (tmp_path / "main.py").write_text("print('hello')", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Readme", encoding="utf-8")
    (tmp_path / "config.toml").write_text("[default]", encoding="utf-8")
    (tmp_path / "subdir").mkdir()

    tool = DirectoryListTool()
    result = await tool.execute(path=str(tmp_path))

    assert result.success
    assert "3 file(s)" in result.output
    assert "1 dir(s)" in result.output
    assert "main.py" in result.output
    assert "README.md" in result.output
    assert "subdir/" in result.output


@pytest.mark.asyncio
async def test_list_recursive(tmp_path: Path) -> None:
    """Recursive listing shows nested files."""
    sub = tmp_path / "src"
    sub.mkdir()
    (sub / "app.py").write_text("pass", encoding="utf-8")
    (tmp_path / "top.py").write_text("pass", encoding="utf-8")

    tool = DirectoryListTool()
    result = await tool.execute(path=str(tmp_path), recursive=True, max_depth=2)

    assert result.success
    assert "app.py" in result.output
    assert "top.py" in result.output


@pytest.mark.asyncio
async def test_skips_ignored_dirs(tmp_path: Path) -> None:
    """Ignored directories like node_modules are excluded."""
    nm = tmp_path / "node_modules"
    nm.mkdir()
    (nm / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "index.js").write_text("", encoding="utf-8")

    tool = DirectoryListTool()
    result = await tool.execute(path=str(tmp_path), recursive=True)

    assert result.success
    assert "index.js" in result.output
    assert "node_modules" not in result.output


@pytest.mark.asyncio
async def test_hidden_files_excluded_by_default(tmp_path: Path) -> None:
    """Hidden files/dirs are excluded unless include_hidden=True."""
    (tmp_path / ".secret").write_text("password", encoding="utf-8")
    (tmp_path / "visible.txt").write_text("hello", encoding="utf-8")

    tool = DirectoryListTool()

    # Default — hidden excluded
    result = await tool.execute(path=str(tmp_path))
    assert ".secret" not in result.output
    assert "visible.txt" in result.output

    # With include_hidden
    result_h = await tool.execute(path=str(tmp_path), include_hidden=True)
    assert ".secret" in result_h.output


@pytest.mark.asyncio
async def test_nonexistent_directory() -> None:
    """Non-existent path returns an error."""
    tool = DirectoryListTool()
    result = await tool.execute(path="/nonexistent/path/xyz")

    assert not result.success
    assert "not found" in result.error.lower()


@pytest.mark.asyncio
async def test_file_metadata_shown(tmp_path: Path) -> None:
    """File entries include size and language."""
    (tmp_path / "app.py").write_text("x = 1\n" * 100, encoding="utf-8")

    tool = DirectoryListTool()
    result = await tool.execute(path=str(tmp_path))

    assert result.success
    assert "Python" in result.output

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from c3.tools.file_edit import FileEditTool
from c3.tools.file_read import FileReadTool
from c3.tools.file_write import FileWriteTool

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.asyncio
async def test_file_write_and_read(tmp_path: Path) -> None:
    file_path = tmp_path / "test.txt"
    content = "Hello, world!\nLine two\nLine three."

    write_tool = FileWriteTool()
    read_tool = FileReadTool()

    # 1. Write file
    write_res = await write_tool.execute(file_path=str(file_path), content=content)
    assert write_res.success
    assert "Created file" in write_res.output

    # 2. Read file
    read_res = await read_tool.execute(file_path=str(file_path))
    assert read_res.success
    assert "Lines: 3" in read_res.output
    assert "1|Hello, world!" in read_res.output
    assert "Hello, world!" in read_res.output
    assert "Line three." in read_res.output

    # 3. Read specific line range
    read_range_res = await read_tool.execute(file_path=str(file_path), start_line=2, end_line=2)
    assert read_range_res.success
    assert "Line two" in read_range_res.output
    assert "Hello, world!" not in read_range_res.output


@pytest.mark.asyncio
async def test_file_edit(tmp_path: Path) -> None:
    file_path = tmp_path / "edit_test.py"
    original_content = (
        "def main():\n"
        "    print('Hello World')\n"
        "    return 42\n"
    )
    file_path.write_text(original_content, encoding="utf-8")

    edit_tool = FileEditTool()

    # 1. Success edit
    edit_res = await edit_tool.execute(
        file_path=str(file_path),
        target_content="    print('Hello World')",
        replacement_content="    print('Hello C3')",
    )
    assert edit_res.success
    assert "Replaced 1 occurrence" in edit_res.output
    assert "-    print('Hello World')" in edit_res.output
    assert "+    print('Hello C3')" in edit_res.output

    updated_content = file_path.read_text(encoding="utf-8")
    assert "Hello C3" in updated_content
    assert "Hello World" not in updated_content

    # 2. Failure: target not found
    fail_res = await edit_tool.execute(
        file_path=str(file_path),
        target_content="does not exist",
        replacement_content="whatever",
    )
    assert not fail_res.success
    assert "Target content not found" in fail_res.error

    # 3. Failure: multiple occurrences
    file_path.write_text("duplicate\nduplicate\n", encoding="utf-8")
    duplicate_res = await edit_tool.execute(
        file_path=str(file_path),
        target_content="duplicate",
        replacement_content="single",
    )
    assert not duplicate_res.success
    assert "found 2 times" in duplicate_res.error

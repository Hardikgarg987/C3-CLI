"""Tests for c3.tools.file_utils — shared file utilities."""

from __future__ import annotations

from pathlib import Path

from c3.tools.file_utils import (
    detect_language,
    human_readable_size,
    is_text_file,
    should_ignore_dir,
)


def test_is_text_file_by_extension(tmp_path: Path) -> None:
    """Files with known text extensions are identified as text."""
    py_file = tmp_path / "main.py"
    py_file.write_text("print('hello')", encoding="utf-8")
    assert is_text_file(py_file) is True

    ts_file = tmp_path / "app.tsx"
    ts_file.write_text("export default App;", encoding="utf-8")
    assert is_text_file(ts_file) is True

    vue_file = tmp_path / "component.vue"
    vue_file.write_text("<template></template>", encoding="utf-8")
    assert is_text_file(vue_file) is True


def test_is_text_file_binary_detected(tmp_path: Path) -> None:
    """Files with null bytes are detected as binary."""
    bin_file = tmp_path / "data.bin"
    bin_file.write_bytes(b"hello\x00world")
    assert is_text_file(bin_file) is False


def test_is_text_file_unknown_extension_text(tmp_path: Path) -> None:
    """Files with unknown extensions but no null bytes are treated as text."""
    weird_file = tmp_path / "data.xyz"
    weird_file.write_text("just plain text", encoding="utf-8")
    assert is_text_file(weird_file) is True


def test_is_text_file_empty(tmp_path: Path) -> None:
    """Empty files are treated as text."""
    empty = tmp_path / "empty.dat"
    empty.write_bytes(b"")
    assert is_text_file(empty) is True


def test_detect_language() -> None:
    """Language detection returns correct names for known extensions."""
    assert detect_language(Path("main.py")) == "Python"
    assert detect_language(Path("app.tsx")) == "TSX"
    assert detect_language(Path("styles.css")) == "CSS"
    assert detect_language(Path("config.toml")) == "TOML"
    assert detect_language(Path("Makefile")) == "Makefile"
    assert detect_language(Path("Dockerfile")) == "Dockerfile"
    assert detect_language(Path("random.xyz")) == "Unknown"


def test_human_readable_size() -> None:
    """Size formatting produces correct strings."""
    assert human_readable_size(0) == "0 B"
    assert human_readable_size(512) == "512 B"
    assert human_readable_size(1024) == "1.0 KB"
    assert human_readable_size(4300) == "4.2 KB"
    assert human_readable_size(1_500_000) == "1.4 MB"
    assert human_readable_size(2_500_000_000) == "2.3 GB"


def test_should_ignore_dir() -> None:
    """Ignore list catches common directories."""
    assert should_ignore_dir(".git") is True
    assert should_ignore_dir("node_modules") is True
    assert should_ignore_dir("__pycache__") is True
    assert should_ignore_dir(".venv") is True
    assert should_ignore_dir("src") is False
    assert should_ignore_dir("tests") is False
    # egg-info suffix match
    assert should_ignore_dir("my_package.egg-info") is True

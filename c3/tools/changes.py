"""Prepare once, review locally, then apply the reviewed bytes."""

from __future__ import annotations

import difflib
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from c3.tools.paths import checked_path


def snapshot(path: Path) -> bytes | None:
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > 2_000_000:
        raise ValueError("Only text files up to 2 MB can be modified.")
    data = path.read_bytes()
    if b"\x00" in data:
        raise ValueError("Cannot edit binary data.")
    return data


@dataclass(frozen=True)
class Change:
    path: Path
    before: bytes | None
    after: bytes
    diff: str
    root: Path | None

    def check(self) -> None:
        if self.root is not None:
            checked_path(self.root, str(self.path))
        if snapshot(self.path) != self.before:
            raise ValueError("File changed since preview. Review again.")

    def apply(self) -> None:
        self.check()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as out:
                temp = Path(out.name)
                out.write(self.after)
                out.flush()
                os.fsync(out.fileno())
            if self.before is not None:
                temp.chmod(stat.S_IMODE(self.path.stat().st_mode) & 0o777)
            self.check()
            if self.before is None:
                os.link(temp, self.path)
            else:
                os.replace(temp, self.path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


def prepare(path: Path, params: dict[str, Any], *, edit: bool, root: Path | None = None) -> Change:
    before = snapshot(path)
    data = before or b""
    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    try:
        old = data.decode(encoding)
    except UnicodeDecodeError:
        encoding = "latin-1"
        old = data.decode(encoding)
    endings = {
        line[len(line.rstrip("\r\n")) :]
        for line in old.splitlines(True)
        if line.endswith(("\n", "\r"))
    }
    if len(endings) > 1:
        raise ValueError("Mixed line endings. Normalize the file before editing.")
    newline = next(iter(endings), "\n")

    def normalize(text: str) -> str:
        return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", newline)

    if edit:
        if before is None:
            raise ValueError("File not found.")
        target = normalize(params["target_content"])
        count = old.count(target)
        if not target or not count:
            raise ValueError("Target content not found. Check whitespace and indentation.")
        if count != 1:
            raise ValueError(f"Target content found {count} times. Use a unique match.")
        new = old.replace(target, normalize(params["replacement_content"]), 1)
    else:
        new = normalize(params["content"]) if data else params["content"]
    after = new.encode(encoding)
    if b"\x00" in after or len(after) > 2_000_000:
        raise ValueError("Only text files up to 2 MB can be written.")
    lines = difflib.unified_diff(
        old.splitlines(True), new.splitlines(True), fromfile="before", tofile="after"
    )
    diff = "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n" for line in lines
    )
    if len(diff) > 50_000:
        raise ValueError("Preview too large. Request smaller edits.")
    return Change(path, before, after, diff or "(no text changes)", root)

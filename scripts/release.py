"""Prepare the exact packages verified by the local checks. No remote writes."""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import tarfile
import tempfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path

from scripts.check import ROOT, check

PYTHONS = ("3.11", "3.12", "3.13")


def release_notes(version: str) -> str:
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = log.split("\n## ", 2)[1:2]
    if not section or section[0].splitlines()[0].strip() != version:
        raise ValueError("The newest changelog section must match the package version.")
    notes = section[0].partition("\n")[2].strip()
    if not notes or f"c3-{version}-py3-none-any.whl" not in notes:
        raise ValueError("Add release notes and the current wheel installation command.")
    return notes + "\n"


def validate_metadata(data: bytes, version: str) -> None:
    metadata = BytesParser().parsebytes(data, headersonly=True)
    if metadata["Name"] != "c3" or metadata["Version"] != version:
        raise ValueError("Package identity mismatch")


def verify(directory: Path, version: str) -> None:
    package = f"c3-{version}"
    info = package + ".dist-info"
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "c3"], cwd=ROOT, text=True)
    modules = {name for name in tracked.split("\0") if name.endswith(".py")}
    with zipfile.ZipFile(directory / f"{package}-py3-none-any.whl") as wheel:
        expected = modules | {
            f"{info}/{path}"
            for path in ("METADATA", "WHEEL", "RECORD", "licenses/LICENSE", "entry_points.txt")
        }
        if set(wheel.namelist()) != expected or len(wheel.namelist()) != len(expected):
            raise ValueError("Wheel contains missing or unexpected files")
        validate_metadata(wheel.read(f"{info}/METADATA"), version)
    with tarfile.open(directory / f"{package}.tar.gz") as archive:
        expected = {
            f"{package}/{p}"
            for p in modules
            | {
                ".gitignore",
                "pyproject.toml",
                "README.md",
                "CHANGELOG.md",
                "RELEASING.md",
                "docs/terminal.svg",
                "LICENSE",
                "PKG-INFO",
            }
        }
        if (
            set(archive.getnames()) != expected
            or len(archive.getnames()) != len(expected)
            or not all(item.isfile() for item in archive)
        ):
            raise ValueError("Source package contains missing or unexpected files")
        metadata = archive.extractfile(f"{package}/PKG-INFO")
        if metadata is None:
            raise ValueError("No package metadata")
        validate_metadata(metadata.read(), version)


def checksums(directory: Path) -> str:
    return "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        for path in sorted(directory.iterdir())
        if path.name != "SHA256SUMS"
    )


def prepare(tag: str, output: Path) -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    if not re.fullmatch(r"v\d+\.\d+\.\d+", tag) or tag != f"v{version}":
        raise ValueError(f"Expected tag v{version}")
    notes = release_notes(version)
    dest = output.resolve() / tag
    if dest.exists():
        raise FileExistsError(f"Choose another output directory. Already exists: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "artifacts"
        stage.mkdir()
        for python in PYTHONS:
            check(python, export=stage if python == PYTHONS[-1] else None)
        verify(stage, version)
        (stage / "NOTES.md").write_text(notes, encoding="utf-8", newline="\n")
        (stage / "SHA256SUMS").write_text(checksums(stage), encoding="ascii", newline="\n")
        stage.rename(dest)
    print(f"Verified release files in {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", help="Version tag, such as v0.1.0")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    prepare(args.tag, args.output)

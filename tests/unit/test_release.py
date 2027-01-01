"""Release safety checks. No builds, network calls or real GitHub operations."""

import hashlib

import pytest

from scripts import release


@pytest.mark.parametrize("tag", ["main", "v1", "../v0.1.0", "v9.9.9", "0.1.0"])
def test_invalid_tag_stops_before_build(tag, tmp_path, monkeypatch):
    monkeypatch.setattr(release, "check", lambda *a, **kw: pytest.fail("unexpected build"))
    with pytest.raises(ValueError, match="Expected tag"):
        release.prepare(tag, tmp_path)


def test_metadata_rejects_mismatch():
    with pytest.raises(ValueError, match="identity"):
        release.validate_metadata(b"Name: c3\nVersion: 4.2.0\n", "0.1.0")


def test_checksums_skip_manifest(tmp_path):
    (tmp_path / "SHA256SUMS").write_bytes(b"old")
    (tmp_path / "package.whl").write_bytes(b"fixture")
    assert release.checksums(tmp_path) == hashlib.sha256(b"fixture").hexdigest() + "  package.whl\n"


def test_release_is_atomic(tmp_path, monkeypatch):
    version = release.tomllib.loads((release.ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    tag = "v" + version

    def fail(*args, **kwargs):
        raise RuntimeError("failed verification")

    monkeypatch.setattr(release, "check", fail)
    with pytest.raises(RuntimeError, match="failed verification"):
        release.prepare(tag, tmp_path)
    assert not list(tmp_path.iterdir())
    (tmp_path / tag).mkdir()
    with pytest.raises(FileExistsError):
        release.prepare(tag, tmp_path)

"""Shared policy for model-visible paths."""

import os
import stat
from pathlib import Path

from c3.core.errors import SecurityError


def excluded(path: Path, *, project_config: bool = False) -> bool:
    name = path.name.casefold().rstrip(" .")
    if (
        (name == ".c3.toml" and not project_config)
        or name
        in {
            ".git",
            ".ssh",
            ".aws",
            ".gnupg",
            ".c3",
            ".netrc",
            ".git-credentials",
            ".kube",
            ".docker",
            ".venv",
            "node_modules",
            ".npmrc",
            ".pypirc",
            "credentials.json",
            "id_rsa",
            "id_ed25519",
        }
        or name.startswith(".env")
        or name.endswith((".pem", ".key", ".p12", ".pfx"))
    ):
        return True
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return (
        bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
        or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))
        or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1)
    )


def _reserved(path: Path) -> bool:
    # Python 3.11 and 3.12 only provide the pathlib implementation.
    check = getattr(os.path, "isreserved", None)
    return bool(check(path)) if check is not None else path.is_reserved()


def checked_path(root: Path, raw: str, *, project_config: bool = False) -> Path:
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        raise SecurityError("Invalid project path.")
    root = root.resolve()
    target = Path(raw)
    if (target.anchor and not target.is_absolute()) or target.drive.startswith("\\\\"):
        raise SecurityError("Use a local project path.")
    try:
        parts = (root / target).relative_to(root).parts
        current = root
        for part in parts:
            current /= part
            if (
                part == ".."
                or (
                    os.name == "nt"
                    and (":" in part or part.endswith((" ", ".")) or _reserved(current))
                )
                or excluded(current, project_config=project_config)
            ):
                raise SecurityError("Protected or linked path.")
        resolved = current.resolve()
        resolved.relative_to(root)
        if resolved != current:
            raise SecurityError("Linked paths are unavailable.")
        return resolved
    except (ValueError, OSError, RuntimeError) as exc:
        raise SecurityError("Path must stay inside the project.") from exc

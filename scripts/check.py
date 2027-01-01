"""Run the release checks in disposable environments using uv."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = "Scripts" if os.name == "nt" else "bin"
EXE = ".exe" if os.name == "nt" else ""


def check(version: str, export: Path | None = None) -> None:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("C3_", "VIRTUAL_ENV", "PYTHONPATH"))
    }
    env["PYTHONUTF8"] = "1"

    def run(*args: str | Path, cwd: Path = ROOT) -> None:
        subprocess.run(args, cwd=cwd, env=env, check=True)

    with tempfile.TemporaryDirectory(prefix="c3-check-") as temp:
        work = Path(temp)
        dev = work / "dev"
        env["UV_PROJECT_ENVIRONMENT"] = str(dev)
        run("uv", "sync", "--locked", "--extra", "dev", "--python", version)
        python = dev / BIN / f"python{EXE}"
        run(python, "-m", "ruff", "check", ".")
        run(python, "-m", "mypy", "c3")
        run(python, "-m", "pytest", "-q", "--cov=c3", "--cov-report=term", "--tb=short")

        # uv builds the wheel from the sdist, exercising both distribution formats.
        dist = work / "dist"
        run("uv", "build", "--python", python, "--out-dir", dist)
        (wheel,) = dist.glob("*.whl")
        clean = work / "clean"
        run("uv", "venv", "--python", python, clean)
        runtime = clean / BIN / f"python{EXE}"
        run("uv", "pip", "install", "--python", runtime, wheel, cwd=work)
        run("uv", "pip", "check", "--python", runtime, cwd=work)
        run(runtime, "-I", "-c", "from c3.cli.app import C3App; C3App()", cwd=work)
        expected = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
            "version"
        ]
        for command in ([clean / BIN / f"c3{EXE}"], [runtime, "-I", "-m", "c3"]):
            output = subprocess.check_output(
                [*command, "--version"], cwd=work, env=env, text=True, timeout=15
            ).strip()
            if output != f"c3 {expected}":
                raise RuntimeError(f"Unexpected version output {output!r}")
        if export is not None:
            (sdist,) = dist.glob("*.tar.gz")
            for artifact in (wheel, sdist):
                shutil.copyfile(artifact, export / artifact.name)
        print(f"Python {version} passed, including clean wheel installation")


if __name__ == "__main__":
    check(sys.argv[1] if len(sys.argv) > 1 else sys.executable)

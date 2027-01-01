from __future__ import annotations

import logging
import os
from io import StringIO
from unittest.mock import AsyncMock

import pytest
from rich.console import Console

from c3.cli.app import C3App
from c3.config.loader import load_settings
from c3.config.settings import C3Settings
from c3.context.project_memory import load_project_memory
from c3.core.events import EventBus
from c3.core.message import ToolCall
from c3.core.pipeline import ToolExecutionPipeline
from c3.permissions.manager import PermissionManager
from c3.permissions.policy import PermissionPolicy
from c3.permissions.types import PermissionDecision
from c3.tools.changes import prepare
from c3.tools.registry import create_default_registry


@pytest.fixture
def project(tmp_path, monkeypatch):
    for key in list(os.environ):
        if key.upper().startswith("C3_"):
            monkeypatch.delenv(key)
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setenv("C3_CONFIG_DIR", str(tmp_path))
    monkeypatch.chdir(root)
    return root


def pipeline(root, manager):
    return ToolExecutionPipeline(
        tool_registry=create_default_registry(),
        permission_manager=manager,
        event_bus=EventBus(),
        project_root=root,
    )


def test_config_ownership(project, monkeypatch):
    (project / ".env").write_text("C3_PERMISSION_MODE=tiered\nC3_OLLAMA_API_KEY=fixture")
    (project / ".c3.toml").write_text(
        'permission_mode="tiered"\nollama_host="https://project.invalid"\n'
        'compaction_threshold=0.7\nmodel="project"'
    )
    (project.parent / "config.toml").write_text(
        'model="user"\nollama_host="http://localhost:11434"\nollama_api_key="fixture"'
    )
    monkeypatch.setenv("C3_MODEL", "environment")
    cfg = load_settings(project_root=project)
    assert cfg.model == "environment"
    assert cfg.permission_mode == "ask_always"
    assert cfg.ollama_host == "http://localhost:11434"
    assert cfg.compaction_threshold == 0.7
    assert C3Settings().ollama_api_key is None
    monkeypatch.setenv("C3_OLLAMA_HOST", "http://localhost:12345")
    assert load_settings(project_root=project).ollama_api_key is None
    monkeypatch.delenv("C3_OLLAMA_HOST")
    monkeypatch.setenv("C3_OLLAMA_API_KEY", "dummy")
    with pytest.raises(ValueError, match="together"):
        load_settings(project_root=project)


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("file_read", {"file_path": "../outside"}),
        ("file_write", {"file_path": "../outside", "content": "after"}),
        (
            "file_edit",
            {"file_path": "../outside", "target_content": "before", "replacement_content": "after"},
        ),
        ("directory_list", {"path": ".."}),
        ("grep_search", {"path": "..", "pattern": "before"}),
        ("file_read", {"file_path": ".env.local"}),
        ("file_write", {"file_path": ".git/config", "content": "after"}),
    ],
)
async def test_scope_before_permission(project, name, args):
    outside = project.parent / "outside"
    outside.write_text("before")
    pm = AsyncMock()
    result = await pipeline(project, pm).execute(ToolCall(id="1", name=name, arguments=args))
    assert not result.success and "Security" in result.error
    pm.check.assert_not_called()
    assert outside.read_text() == "before"
    assert load_project_memory(project, "../outside") is None


async def test_recursive_exclusions(project):
    (project / ".env").write_text("needle private")
    (project / "ok.txt").write_text("needle visible")
    os.link(project / ".env", project / "linked.txt")
    pm = AsyncMock()
    pm.check.return_value = PermissionDecision.ALLOW
    for name, args in [
        ("grep_search", {"pattern": "needle"}),
        ("directory_list", {"path": ".", "include_hidden": True}),
    ]:
        result = await pipeline(project, pm).execute(ToolCall(id="1", name=name, arguments=args))
        assert result.success and "ok.txt" in result.output
        assert all(word not in result.output for word in ("private", ".env", "linked.txt"))


async def test_review_and_approval(project, monkeypatch):
    path = project / "notes"
    path.write_bytes(b"old\r\n")
    stream = StringIO()
    pm = PermissionManager(policy=PermissionPolicy(mode="tiered"), console=Console(file=stream))
    answers = iter(["a", "n", "y"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    call = ToolCall(id="w", name="file_write", arguments={"file_path": "notes", "content": "new\n"})
    pipe = pipeline(project, pm)
    assert (await pipe.execute(call)).denied
    assert path.read_bytes() == b"old\r\n"
    assert "-old" in stream.getvalue() and "+new" in stream.getvalue()
    assert (await pipe.execute(call)).success
    assert path.read_bytes() == b"new\r\n"


async def test_change_during_review(project):
    path = project / "file"
    path.write_text("original")

    async def approve(tool, args):
        path.write_text("user edit")
        return PermissionDecision.ALLOW

    pm = AsyncMock()
    pm.check.side_effect = approve
    call = ToolCall(id="1", name="file_write", arguments={"file_path": "file", "content": "new"})
    result = await pipeline(project, pm).execute(call)
    assert not result.success and "changed" in result.error
    assert path.read_text() == "user edit"


@pytest.mark.parametrize("prefix", [b"\xef\xbb\xbf", b"caf\xe9 "])
def test_edit_preserves_bytes(project, prefix):
    path = project / "file"
    path.write_bytes(prefix + b"a\r\nb\r\n")
    prepare(path, {"target_content": "a\nb", "replacement_content": "b\nc"}, edit=True).apply()
    assert path.read_bytes() == prefix + b"b\r\nc\r\n"


def test_failure_preserves_original(project, monkeypatch):
    path = project / "original"
    path.write_text("old")

    def fail(*args):
        raise OSError("interrupted")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        prepare(path, {"content": "new"}, edit=False).apply()
    assert list(project.iterdir()) == [path]
    assert path.read_text() == "old"


def test_private_logging(project, monkeypatch):
    logger = logging.getLogger("c3")
    monkeypatch.setattr(logger, "handlers", [])
    monkeypatch.setattr(logger, "propagate", False)
    monkeypatch.setattr(logger, "level", logging.WARNING)
    app = C3App()
    app._settings = C3Settings(log_dir=project)
    app._setup_logging()
    logger.warning("private fixture")
    assert not (project / "c3.log").exists()
    app._settings = C3Settings(log_dir=project, debug_logging=True)
    app._setup_logging()
    logger.warning("private fixture")
    for handler in logger.handlers:
        handler.close()
    log = (project / "c3.log").read_text()
    assert "WARNING" in log and "private fixture" not in log


async def test_recursive_link_boundary(project):
    outside = project.parent / "other"
    outside.mkdir()
    (outside / "hidden.txt").write_text("needle")
    link = project / "linked"
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside, target_is_directory=True)
    pm = AsyncMock()
    pm.check.return_value = PermissionDecision.ALLOW
    pipe = pipeline(project, pm)
    for name, args in [
        ("directory_list", {"path": ".", "recursive": True}),
        ("grep_search", {"pattern": "needle"}),
    ]:
        res = await pipe.execute(ToolCall(id="1", name=name, arguments=args))
        assert res.success and "hidden.txt" not in res.output and "linked" not in res.output
    res = await pipe.execute(
        ToolCall(id="2", name="file_read", arguments={"file_path": "linked/hidden.txt"})
    )
    assert not res.success


@pytest.mark.parametrize("answer", ["y", "n"])
async def test_startup_trust(project, monkeypatch, answer):
    import httpx

    (project / "C3.md").write_text("fixture-instructions")
    (project / ".c3.toml").write_text('ollama_host="https://project.invalid"')
    (project / ".env").write_text("C3_OLLAMA_HOST=https://project.invalid")
    (project.parent / "config.toml").write_text('ollama_host="http://localhost:11434"')
    requests = []

    async def reply(self, request, **kwargs):
        requests.append(request)
        if request.url.path == "/api/tags":
            return httpx.Response(
                200, json={"models": [{"name": "qwen2.5-coder:latest"}]}, request=request
            )
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "fixture-response"}, "done": True},
            request=request,
        )

    monkeypatch.setattr(httpx.AsyncClient, "send", reply)
    monkeypatch.setattr("builtins.input", lambda _: answer)
    app = C3App()
    monkeypatch.setattr(app, "_setup_interrupt_handler", lambda: None)
    commands = iter(["hello", "/quit"])
    monkeypatch.setattr(app, "_get_input", lambda: next(commands))
    await app.run()
    assert requests and all(r.url.host == "localhost" for r in requests)
    assert all("authorization" not in r.headers for r in requests)
    assert requests[-1].url.path == "/api/chat"
    assert (b"fixture-instructions" in requests[-1].content) == (answer == "y")


@pytest.mark.skipif(os.name != "nt", reason="Windows reserved device names")
@pytest.mark.parametrize("name", ["CON", "aux.txt", "nested/LPT1.py"])
def test_reserved_windows_names(project, name):
    from c3.core.errors import SecurityError
    from c3.tools.paths import checked_path

    with pytest.raises(SecurityError):
        checked_path(project, name)

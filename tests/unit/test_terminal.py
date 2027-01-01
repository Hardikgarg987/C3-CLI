"""Terminal flows with synthetic model responses and isolated folders."""

from __future__ import annotations

from io import StringIO

import httpx
import pytest
from rich.console import Console

from c3.cli.app import C3App
from c3.cli.input_handler import parse_input
from c3.cli.renderer import Renderer
from c3.cli.session import inspect_provider
from c3.cli.theme import C3_THEME
from c3.core.events import EngineEvent, EventBus
from c3.permissions.manager import PermissionManager
from c3.permissions.policy import PermissionPolicy
from c3.permissions.types import PermissionDecision
from c3.providers.ollama import OllamaProvider
from c3.tools.file_edit import FileEditTool


@pytest.mark.parametrize(
    ("shortcut", "command"),
    [("/?", "/help"), ("/m 1", "/model"), ("/s", "/status"), ("/q", "/quit"), ("/exit", "/quit")],
)
def test_shortcuts(shortcut, command):
    assert parse_input(shortcut).content == command


@pytest.fixture
def terminal():
    return Console(file=StringIO(), width=48, theme=C3_THEME, color_system=None)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (None, "Offline"),
        (401, "Access denied"),
        (503, "Server error"),
        ({}, "Unexpected response"),
        ({"models": []}, "No local models"),
        ({"models": [{"name": "other"}]}, "Model unavailable"),
        ({"models": [{"name": "demo:latest"}]}, "Ready"),
    ],
)
async def test_connection_messages(monkeypatch, reply, expected):
    async def respond(self, request, **kwargs):
        if reply is None:
            raise httpx.ConnectError("offline")
        if isinstance(reply, int):
            return httpx.Response(reply, request=request)
        return httpx.Response(200, json=reply, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", respond)
    provider = OllamaProvider("demo")
    try:
        state = await inspect_provider(provider)
        assert state.label == expected
        assert state.ready == (expected == "Ready")
    finally:
        await provider.close()


async def test_recover_and_switch(monkeypatch, terminal, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("C3_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("C3_OLLAMA_HOST", "http://127.0.0.1:11434")
    monkeypatch.setenv("C3_PROVIDER", "ollama")
    monkeypatch.setenv("C3_MODEL", "missing")
    calls = []

    async def respond(self, request, **kwargs):
        calls.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                request=request,
                json={"models": [{"name": "zeta"}, {"name": "alpha"}, {"name": "remote:cloud"}]},
            )
        assert b'"alpha"' in request.content
        return httpx.Response(
            200, request=request, json={"message": {"content": "streamed answer"}, "done": True}
        )

    commands = iter(["not sent", "/m 1", "/models", "/m 9", "/m 1", "/s", "hello", "/?", "/q"])
    app = C3App()
    app._console = terminal
    monkeypatch.setattr(httpx.AsyncClient, "send", respond)
    monkeypatch.setattr(app, "_get_input", lambda: next(commands))
    monkeypatch.setattr(app, "_setup_interrupt_handler", lambda: None)
    await app.run()
    text = terminal.file.getvalue()
    assert "Request not sent" in text and "streamed answer" in text
    assert "remote:cloud" not in text and "Switched to alpha" in text
    assert calls.count("/api/chat") == 1
    assert "Available commands" in text


async def test_diff_is_literal_and_declines_by_default(monkeypatch, terminal, tmp_path):
    monkeypatch.chdir(tmp_path)
    pm = PermissionManager(PermissionPolicy(), terminal)
    monkeypatch.setattr("builtins.input", lambda _: "")
    result = await pm.check(
        FileEditTool(),
        {
            "file_path": str(tmp_path / "demo.py"),
            "_preview": "--- before\n+++ after\n@@ -1 +1 @@\n-old\n+[bold]new[/bold]\n",
        },
    )
    assert result == PermissionDecision.DENY
    text = terminal.file.getvalue()
    assert "+1  -1" in text and "+[bold]new[/bold]" in text
    assert "demo.py" in text and "[a]" not in text


def test_wait_indicator_stops():
    console = Console(theme=C3_THEME, file=StringIO(), force_terminal=True)
    events = EventBus()
    renderer = Renderer(events, console)
    events.emit(EngineEvent.LLM_STREAM_START)
    assert renderer._waiting is not None
    events.emit(EngineEvent.LLM_STREAM_TOKEN, {"token": "[red]literal[/red]"})
    assert renderer._waiting is None
    assert "[red]literal[/red]" in console.file.getvalue()
    events.emit(EngineEvent.LLM_STREAM_START)
    events.emit(EngineEvent.TURN_COMPLETE)
    assert renderer._waiting is None

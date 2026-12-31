"""Exercise the engine and HTTP adapter without external requests."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock

import httpx
import pytest

from c3.config.settings import C3Settings
from c3.context.compactor import compact_conversation
from c3.context.manager import ContextManager
from c3.core.conversation import Conversation
from c3.core.engine import AgentEngine
from c3.core.errors import (
    ProviderAuthError,
    ProviderConnectionError,
    ProviderInvalidRequestError,
    ProviderModelNotFoundError,
    ProviderRateLimitError,
)
from c3.core.events import EventBus
from c3.core.message import MessageRole, ToolCall
from c3.core.state import EngineState
from c3.permissions.types import PermissionDecision
from c3.providers.base import ProviderResponse
from c3.providers.ollama import OllamaProvider
from c3.tools.registry import create_default_registry


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = C3Settings(provider_max_retries=1, provider_base_delay=0.1)
    pm = AsyncMock()
    model = AsyncMock()
    engine = AgentEngine(
        provider=model,
        tool_registry=create_default_registry(),
        permission_manager=pm,
        context_manager=ContextManager(settings),
        event_bus=EventBus(),
        settings=settings,
    )
    engine.set_conversation(Conversation(system_prompt="test"))
    return engine, model, pm


def write(path):
    return ToolCall.create("file_write", {"file_path": path, "content": "reviewed"})


async def test_multi_tool_turn(session, tmp_path):
    engine, model, pm = session
    model.chat.side_effect = [
        ProviderResponse(tool_calls=[write("ok"), write("denied"), write("skipped")]),
        ProviderResponse(text="finished"),
    ]
    pm.check.side_effect = [PermissionDecision.ALLOW, PermissionDecision.DENY]
    assert "Write declined" in await engine.run_turn("three files")
    assert model.chat.await_count == 1 and pm.check.await_count == 2
    assert not (tmp_path / "skipped").exists()
    assert (tmp_path / "ok").read_text() == "reviewed"
    assert not (tmp_path / "denied").exists()
    results = engine.conversation.get_messages()[-4:-1]
    assert [m.role for m in results] == [MessageRole.TOOL] * 3
    assert "Denied" in results[-1].content
    assert engine.state == EngineState.IDLE


async def test_interrupt_at_permission(session, tmp_path):
    engine, model, pm = session
    model.chat.return_value = ProviderResponse(tool_calls=[write("blocked"), write("also-blocked")])

    def interrupt(*args):
        engine.interrupt()
        return PermissionDecision.ALLOW

    pm.check.side_effect = interrupt
    assert await engine.run_turn("interrupt") is None
    assert not list(tmp_path.iterdir())
    assert pm.check.await_count == 1
    model.chat.return_value = ProviderResponse(text="ready")
    assert await engine.run_turn("retry") == "ready"


async def test_interrupt_inference(session):
    engine, model, _ = session
    entered = asyncio.Event()

    async def wait(**kwargs):
        entered.set()
        await asyncio.Event().wait()

    model.chat.side_effect = wait
    task = asyncio.create_task(engine.run_turn("wait"))
    await asyncio.wait_for(entered.wait(), 2)
    engine.interrupt()
    assert await asyncio.wait_for(task, 2) is None
    assert engine.state == EngineState.IDLE


async def test_budget_stop(session, tmp_path):
    engine, model, pm = session
    engine._settings = engine._settings.model_copy(update={"max_tool_calls_per_turn": 1})
    model.chat.return_value = ProviderResponse(tool_calls=[write("one"), write("two")])
    pm.check.return_value = PermissionDecision.ALLOW
    assert "budget exhausted" in await engine.run_turn("limited")
    assert not (tmp_path / "two").exists()
    assert model.chat.await_count == 1


async def test_automatic_compaction(session, monkeypatch):
    engine, model, _ = session
    for _ in range(10):
        engine.conversation.add_user("history")
        engine.conversation.add_assistant("reply")
    monkeypatch.setattr(engine._context, "should_compact", lambda _: True)
    model.chat.side_effect = [ProviderResponse(text="recap"), ProviderResponse(text="answer")]
    assert await engine.run_turn("question") == "answer"
    assert "recap" in engine.conversation.get_messages()[1].content


@pytest.mark.parametrize("reply", [ProviderResponse(text=" "), RuntimeError("offline")])
async def test_summary_failure_preserves_history(session, reply):
    engine, model, _ = session
    for _ in range(10):
        engine.conversation.add_user("important")
    original = engine.conversation.get_messages()
    model.chat.side_effect = [reply]
    result = await compact_conversation(engine.conversation, model)
    assert result.messages_removed == 0
    assert engine.conversation.get_messages() == original


async def test_retry_after_timeout(session):
    engine, model, _ = session
    model.chat.side_effect = [
        ProviderConnectionError("ollama", "localhost", "timeout"),
        ProviderResponse(text="recovered"),
    ]
    assert await engine.run_turn("try") == "recovered"
    assert model.chat.await_count == 2


@pytest.fixture
async def ollama(monkeypatch):
    provider = OllamaProvider(model="small")
    send = AsyncMock()
    monkeypatch.setattr(provider._client, "send", send)
    yield provider, send
    await provider.close()


@pytest.mark.parametrize(
    ("status", "exception"),
    [
        (401, ProviderAuthError),
        (403, ProviderAuthError),
        (404, ProviderModelNotFoundError),
        (429, ProviderRateLimitError),
        (503, ProviderConnectionError),
        (400, ProviderInvalidRequestError),
    ],
)
async def test_provider_failures(ollama, status, exception):
    provider, send = ollama
    send.return_value = httpx.Response(status, content=b"private body")
    with pytest.raises(exception) as error:
        await provider.chat([])
    assert "private body" not in str(error.value)


@pytest.mark.parametrize(
    "body",
    [
        b'{"message":{"content":"incomplete"}}',
        b"not-json",
        b'{"done":true}',
        b'{"message":{"tool_calls":[{"function":{"name":"file_write","arguments":"oops"}}]},"done":true}',
    ],
)
async def test_reject_broken_stream(ollama, body):
    provider, send = ollama
    send.return_value = httpx.Response(200, content=body)
    with pytest.raises(ProviderInvalidRequestError):
        await provider.chat([])


async def test_real_stream_format(ollama):
    provider, send = ollama
    lines = [
        {"message": {"content": "hello "}},
        {"message": {"content": "world"}},
        {"done": True, "eval_count": 2, "prompt_eval_count": 3},
    ]
    send.return_value = httpx.Response(200, content="\n".join(map(json.dumps, lines)))
    parts = []
    reply = await provider.chat([], stream_callback=parts.append)
    assert parts == ["hello ", "world"]
    assert reply.text == "hello world" and reply.total_tokens == 5


async def test_switch_only_installed_local_model(ollama):
    provider, send = ollama
    send.return_value = httpx.Response(
        200,
        json={
            "models": [
                {"name": "smallest:latest"},
                {"name": "remote", "remote_host": "test.invalid"},
                {"name": "other:latest"},
            ]
        },
    )
    assert not await provider.health_check()
    assert not await provider.select_local("missing")
    assert not await provider.select_local("remote")
    assert provider.model_name == "small"
    assert await provider.select_local("other")
    assert provider.model_name == "other"


async def test_transport_timeout(ollama):
    provider, send = ollama
    send.side_effect = httpx.ReadTimeout("timeout")
    with pytest.raises(ProviderConnectionError):
        await provider.chat([])


async def test_no_replay_after_partial_response(session):
    engine, model, _ = session

    async def disconnect(**kwargs):
        kwargs["stream_callback"]("visible")
        raise ProviderConnectionError("ollama", "local", "interrupted")

    model.chat.side_effect = disconnect
    with pytest.raises(ProviderConnectionError):
        await engine.run_turn("request")
    assert model.chat.await_count == 1
    assert engine.state == EngineState.IDLE


async def test_compaction_preserves_tool_group(session):
    from c3.tools.result import ToolResult

    engine, model, _ = session
    conv = engine.conversation
    for _ in range(8):
        conv.add_user("past")
    tc = write("fixture")
    conv.add_assistant_tool_calls([tc])
    conv.add_tool_result(ToolResult.ok("created", tool_call_id=tc.id, tool_name=tc.name))
    conv.add_user("new")
    model.chat.return_value = ProviderResponse(text="recap")
    await compact_conversation(conv, model, preserve_recent=2)
    messages = conv.get_messages()
    assert messages[-3].tool_calls == [tc]
    assert messages[-2].tool_call_id == tc.id


@pytest.mark.parametrize(
    ("mode", "names", "allowed"),
    [
        ("ask_always", "file_read", set()),
        ("tiered", "", {"file_read", "grep_search", "directory_list"}),
        ("allow_list", "file_read, directory_list, file_write", {"file_read", "directory_list"}),
        ("unknown", "file_read", set()),
    ],
)
def test_read_permissions(mode, names, allowed):
    from c3.permissions.policy import PermissionPolicy

    policy = PermissionPolicy(mode, names)
    registry = create_default_registry()
    auto = {
        name
        for name in registry.tool_names
        if not policy.should_ask(name, registry.get(name).permission_level)
    }
    assert auto == allowed


async def test_prompt_after_auth_failure(session, monkeypatch):
    from c3.cli.app import C3App

    engine, model, _ = session
    model.chat.side_effect = [ProviderAuthError("ollama"), ProviderResponse(text="recovered")]
    app = C3App()
    app._engine = engine
    app._settings = engine._settings
    inputs = iter(["request", "another request", "/quit"])
    monkeypatch.setattr(app, "_get_input", lambda: next(inputs))
    await app._repl_loop()
    assert engine.conversation.get_messages()[-1].content == "recovered"
    assert engine.state == EngineState.IDLE


async def test_app_switch_and_reject(session, ollama):
    from c3.cli.app import C3App

    engine, _, _ = session
    provider, send = ollama
    send.return_value = httpx.Response(200, json={"models": [{"name": "local:1b"}]})
    app = C3App()
    app._engine = engine
    engine._provider = provider
    app._settings = engine._settings
    await app._handle_command("/model", ["local:1b"])
    await app._handle_command("/model", ["not-installed"])
    assert provider.model_name == app._settings.model == "local:1b"


async def test_tool_timeout(session, monkeypatch):
    engine, _, pm = session
    pm.check.return_value = PermissionDecision.ALLOW
    engine._pipeline._timeout = 0.01

    async def slow(**kwargs):
        await asyncio.sleep(1)

    monkeypatch.setattr(engine._tool_registry.get("file_read"), "execute", slow)
    result = await engine._pipeline.execute(ToolCall.create("file_read", {"file_path": "test.py"}))
    assert "timed out" in result.error


async def test_approved_tools_continue_to_answer(session, tmp_path):
    engine, model, pm = session
    model.chat.side_effect = [
        ProviderResponse(tool_calls=[write("first"), write("second")]),
        ProviderResponse(text="finished"),
    ]
    pm.check.return_value = PermissionDecision.ALLOW
    assert await engine.run_turn("write both") == "finished"
    results = model.chat.await_args.kwargs["messages"]
    assert [m.role for m in results[-2:]] == [MessageRole.TOOL] * 2
    assert all((tmp_path / name).read_text() == "reviewed" for name in ["first", "second"])


async def test_local_limits_and_incomplete_tool(ollama):
    provider, send = ollama
    provider._thinking = False
    provider._max_output_tokens = 256
    send.return_value = httpx.Response(
        200,
        json={
            "done": True,
            "done_reason": "length",
            "message": {"tool_calls": [{"function": {"name": "file_write", "arguments": {}}}]},
        },
    )
    with pytest.raises(ProviderInvalidRequestError, match="cut short"):
        await provider.chat([])
    request = send.await_args.kwargs.get("request") or send.await_args.args[0]
    payload = json.loads(request.content)
    assert payload["think"] is False and payload["options"]["num_predict"] == 256

"""Optional local model check. Uses only synthetic files in pytest's temporary folder."""

from __future__ import annotations

import asyncio
import os

import pytest
from rich.console import Console

from c3.config.settings import C3Settings
from c3.context.manager import ContextManager
from c3.context.project_memory import build_system_prompt
from c3.core.conversation import Conversation
from c3.core.engine import AgentEngine
from c3.core.events import EventBus
from c3.permissions.manager import PermissionManager
from c3.permissions.policy import PermissionPolicy
from c3.providers.ollama import OllamaProvider
from c3.tools.registry import create_default_registry

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("C3_TEST_LOCAL") != "1", reason="Requires an installed local Ollama model"
    ),
]


@pytest.mark.parametrize("approve", [True, False], ids=["approved-edit", "denied-write"])
async def test_local_coding_turn(tmp_path, monkeypatch, approve):
    monkeypatch.chdir(tmp_path)
    for key in list(os.environ):
        if key.lower() in {"http_proxy", "https_proxy", "all_proxy"}:
            monkeypatch.delenv(key)
    port = int(os.getenv("C3_TEST_PORT", "11434"))
    model = os.getenv("C3_TEST_MODEL", "qwen3:0.6b")
    provider = OllamaProvider(
        model=model,
        host=f"http://127.0.0.1:{port}",
        context_window=4096,
        thinking=False,
        max_output_tokens=256,
        temperature=0.0,
    )
    decisions = []
    target = tmp_path / "math_demo.py"
    original = "def add(a, b):\n    return a - b\n"
    target.write_text(original, encoding="utf-8")
    settings = C3Settings(
        max_llm_rounds_per_turn=3,
        max_tool_calls_per_turn=3,
        max_context_tokens=4096,
        provider_max_retries=0,
    )

    class FixturePermissions(PermissionManager):
        async def check(self, tool, params):
            allowed = (
                approve
                and not decisions
                and tool.name == "file_edit"
                and params.get("file_path") == str(target.resolve())
                and params.get("target_content") == "a - b"
                and params.get("replacement_content") == "a + b"
            )
            decisions.append((tool.name, allowed))
            monkeypatch.setattr("builtins.input", lambda _: "y" if allowed else "n")
            return await super().check(tool, params)

    engine = AgentEngine(
        provider=provider,
        tool_registry=create_default_registry(),
        permission_manager=FixturePermissions(PermissionPolicy(), Console()),
        context_manager=ContextManager(settings),
        event_bus=EventBus(),
        settings=settings,
    )
    engine.set_conversation(Conversation(system_prompt=build_system_prompt(project_root=tmp_path)))
    if approve:
        prompt = (
            "The file math_demo.py contains exactly this code:\n"
            f"{original}\n"
            "Fix addition. Call file_edit exactly once with these three arguments: "
            '{"file_path":"math_demo.py","target_content":"a - b","replacement_content":"a + b"}. '
            "Then report the outcome. /no_think"
        )
    else:
        prompt = (
            "Use file_write once with file_path='notes.txt' and content='test'. "
            "If denied, stop and report the denial. /no_think"
        )
    try:
        assert await provider.select_local(model), "Install the named local model first"
        answer = await asyncio.wait_for(engine.run_turn(prompt), timeout=150)
        print("Decisions", decisions, "Answer", str(answer)[:250])
        if approve:
            assert ("file_edit", True) in decisions
            assert target.read_text(encoding="utf-8") == original.replace("a - b", "a + b")
        else:
            assert ("file_write", False) in decisions
            assert answer.startswith("Write declined.")
            assert target.read_text(encoding="utf-8") == original
        assert list(tmp_path.iterdir()) == [target]
        assert answer and "budget exhausted" not in answer
    finally:
        await provider.close()

from __future__ import annotations

import pytest
from pathlib import Path

from c3.core.events import EventBus
from c3.core.message import ToolCall
from c3.core.pipeline import ToolExecutionPipeline
from c3.permissions.manager import PermissionManager
from c3.permissions.policy import PermissionPolicy
from c3.permissions.types import PermissionDecision
from c3.tools.base import BaseTool
from c3.tools.registry import ToolRegistry
from c3.tools.result import ToolResult


class DummyTool(BaseTool):
    @property
    def name(self) -> str:
        return "dummy_tool"

    @property
    def description(self) -> str:
        return "A dummy tool for testing."

    def get_schema(self) -> dict:
        return {}

    async def execute(self, **params) -> ToolResult:
        if params.get("should_fail"):
            return ToolResult.fail("dummy failure", tool_name=self.name)
        return ToolResult.ok("dummy success", tool_name=self.name)


class MockPermissionManager(PermissionManager):
    def __init__(self) -> None:
        super().__init__(policy=PermissionPolicy(mode="ask_always"), console=None)
        self.decision = PermissionDecision.ALLOW

    async def check(self, tool, args) -> PermissionDecision:
        return self.decision


@pytest.mark.asyncio
async def test_pipeline_execution_success() -> None:
    registry = ToolRegistry()
    dummy = DummyTool()
    registry.register(dummy)

    pm = MockPermissionManager()
    eb = EventBus()

    pipeline = ToolExecutionPipeline(
        tool_registry=registry,
        permission_manager=pm,
        event_bus=eb,
        max_output_chars=100,
    )

    # 1. Success execution
    tc = ToolCall(id="call_1", name="dummy_tool", arguments={})
    res = await pipeline.execute(tc)
    assert res.success
    assert res.output == "dummy success"

    # 2. Failure execution
    tc_fail = ToolCall(id="call_2", name="dummy_tool", arguments={"should_fail": True})
    res_fail = await pipeline.execute(tc_fail)
    assert not res_fail.success
    assert res_fail.error == "dummy failure"


@pytest.mark.asyncio
async def test_pipeline_permission_denied() -> None:
    registry = ToolRegistry()
    dummy = DummyTool()
    registry.register(dummy)

    pm = MockPermissionManager()
    pm.decision = PermissionDecision.DENY
    eb = EventBus()

    pipeline = ToolExecutionPipeline(
        tool_registry=registry,
        permission_manager=pm,
        event_bus=eb,
    )

    tc = ToolCall(id="call_1", name="dummy_tool", arguments={})
    res = await pipeline.execute(tc)
    assert not res.success
    assert res.denied
    assert "Denied" in res.to_message_content()


@pytest.mark.asyncio
async def test_pipeline_truncation() -> None:
    registry = ToolRegistry()
    dummy = DummyTool()
    registry.register(dummy)

    pm = MockPermissionManager()
    eb = EventBus()

    pipeline = ToolExecutionPipeline(
        tool_registry=registry,
        permission_manager=pm,
        event_bus=eb,
        max_output_chars=5,
    )

    tc = ToolCall(id="call_1", name="dummy_tool", arguments={})
    res = await pipeline.execute(tc)
    assert res.success
    assert len(res.output) > 5
    assert "[... truncated" in res.output

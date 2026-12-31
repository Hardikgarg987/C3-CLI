"""
Tool execution pipeline — the assembly line for tool calls.

Every tool call passes through 6 stages:
  1. VALIDATE  — Schema check, tool exists
  2. SANITIZE  — Path traversal guard, injection prevention
  3. PERMISSION — Ask user y/n
  4. EXECUTE   — Run the tool with timeout
  5. FORMAT    — Truncate oversized output
  6. RECORD    — Emit events for observers

Each stage can short-circuit the pipeline (e.g., unknown tool,
permission denied, execution error). Errors are captured as
ToolResult.fail() — they're fed back to the LLM, not raised.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from c3.core.errors import SecurityError
from c3.core.events import EngineEvent, EventBus
from c3.permissions.types import PermissionDecision
from c3.tools.changes import prepare
from c3.tools.paths import checked_path
from c3.tools.result import ToolResult

if TYPE_CHECKING:
    from c3.core.message import ToolCall
    from c3.core.state import TurnState
    from c3.permissions.manager import PermissionManager
    from c3.tools.base import BaseTool
    from c3.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


class ToolExecutionPipeline:
    """
    Processes tool calls through the full execution pipeline.

    The pipeline is the engine's "hands" — it takes what the LLM
    wants to do and makes it happen safely.
    """

    def __init__(
        self,
        tool_registry: ToolRegistry,
        permission_manager: PermissionManager,
        event_bus: EventBus,
        project_root: Path | None = None,
        max_output_chars: int = 50_000,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._tools = tool_registry
        self._permissions = permission_manager
        self._events = event_bus
        self._project_root = project_root or Path.cwd()
        self._max_output_chars = max_output_chars
        self._timeout = timeout_seconds

    async def execute(self, tool_call: ToolCall, *, turn: TurnState | None = None) -> ToolResult:
        """
        Execute a single tool call through all pipeline stages.

        Returns a ToolResult — NEVER raises. Errors are captured
        as ToolResult.fail() so the LLM can see and adapt.
        """
        # ── Stage 1: VALIDATE ────────────────────────────────

        tool = self._tools.get(tool_call.name)
        if tool is None:
            logger.warning("Unknown tool requested: %s", tool_call.name)
            return ToolResult.fail(
                error=f"Unknown tool: '{tool_call.name}'. Available tools: {self._tools.tool_names}",
                tool_call_id=tool_call.id,
                tool_name=tool_call.name,
            )

        # Validate parameters
        validation_error = tool.validate_params(tool_call.arguments)
        if validation_error:
            logger.warning(
                "Tool '%s' parameter validation failed: %s",
                tool_call.name,
                validation_error,
            )
            return ToolResult.fail(
                error=f"Invalid parameters: {validation_error}",
                tool_call_id=tool_call.id,
                tool_name=tool_call.name,
            )

        # ── Stage 2: SANITIZE ────────────────────────────────

        try:
            sanitized_args = self._sanitize_args(tool, tool_call.arguments)
            change = None
            if tool.name in {"file_write", "file_edit"}:
                change = prepare(Path(sanitized_args["file_path"]), sanitized_args,
                                 edit=tool.name == "file_edit", root=self._project_root)
        except (SecurityError, OSError, ValueError, TypeError, AttributeError, KeyError) as e:
            logger.error("Security violation in tool '%s': %s", tool_call.name, e)
            return ToolResult.fail(
                error=f"Security error: {e}",
                tool_call_id=tool_call.id,
                tool_name=tool_call.name,
            )

        # ── Stage 3: PERMISSION ──────────────────────────────

        self._events.emit(
            EngineEvent.TOOL_PERMISSION_REQ,
            {
                "tool_name": tool.name,
                "arguments": sanitized_args,
                "description": tool.describe_action(sanitized_args),
            },
        )

        review = dict(sanitized_args)
        if change:
            review["_preview"] = change.diff
        decision = await self._permissions.check(tool, review)

        if decision == PermissionDecision.DENY or (turn and turn.interrupted):
            logger.info("Permission denied for tool '%s'", tool.name)
            self._events.emit(
                EngineEvent.TOOL_PERMISSION_DENIED,
                {"tool_name": tool.name},
            )
            return ToolResult.permission_denied(
                tool_call_id=tool_call.id,
                tool_name=tool.name,
            )

        # ── Stage 4: EXECUTE ─────────────────────────────────

        self._events.emit(
            EngineEvent.TOOL_EXEC_START,
            {"tool_name": tool.name, "arguments": sanitized_args},
        )

        try:
            execution = self._sanitize_args(tool, sanitized_args)
        except SecurityError as exc:
            return ToolResult.fail(str(exc), tool_call_id=tool_call.id, tool_name=tool.name)
        if change:
            execution["_change"] = change
        result = await self._execute_with_timeout(tool, execution)
        result.tool_call_id = tool_call.id
        result.tool_name = tool.name

        # ── Stage 5: FORMAT ──────────────────────────────────

        result = self._truncate_output(result)

        # ── Stage 6: RECORD ──────────────────────────────────

        if result.success:
            self._events.emit(
                EngineEvent.TOOL_EXEC_COMPLETE,
                {"tool_name": tool.name, "success": True},
            )
        else:
            self._events.emit(
                EngineEvent.TOOL_EXEC_ERROR,
                {"tool_name": tool.name, "error": result.error},
            )

        return result

    # ── Pipeline Stages (Internal) ───────────────────────────

    def _sanitize_args(self, tool: BaseTool, args: dict[str, Any]) -> dict[str, Any]:
        sanitized = {k: v for k, v in args.items() if not k.startswith("_")}
        if tool.name in {"file_edit", "file_write", "file_read"}:
            key = "file_path"
        elif tool.name in {"grep_search", "directory_list"}:
            key = "path"
        else:
            return sanitized
        path = checked_path(self._project_root, sanitized.get(key, "."))
        sanitized[key] = str(path)
        return sanitized

    async def _execute_with_timeout(
        self, tool: BaseTool, args: dict[str, Any]
    ) -> ToolResult:
        """Execute a tool with timeout protection."""
        timeout = min(self._timeout, tool.timeout_seconds)
        try:
            result = await asyncio.wait_for(
                tool.execute(**args),
                timeout=timeout,
            )
            return result
        except TimeoutError:
            logger.error(
                "Tool '%s' timed out after %.1fs",
                tool.name,
                timeout,
            )
            return ToolResult.fail(
                error=f"Tool timed out after {timeout:.1f}s",
                tool_name=tool.name,
            )
        except Exception as e:
            logger.exception("Tool '%s' raised an unhandled exception", tool.name)
            return ToolResult.fail(
                error=f"Execution failed: {type(e).__name__}: {e}",
                tool_name=tool.name,
            )

    def _truncate_output(self, result: ToolResult) -> ToolResult:
        """Truncate oversized tool output to prevent context blowup."""
        if len(result.output) <= self._max_output_chars:
            return result

        truncated = result.output[: self._max_output_chars]
        omitted = len(result.output) - self._max_output_chars

        logger.info(
            "Truncated tool output from %d to %d chars (%d omitted)",
            len(result.output),
            self._max_output_chars,
            omitted,
        )

        return ToolResult(
            success=result.success,
            output=truncated + f"\n\n[... truncated, {omitted:,} chars omitted]",
            tool_call_id=result.tool_call_id,
            tool_name=result.tool_name,
            error=result.error,
            denied=result.denied,
        )

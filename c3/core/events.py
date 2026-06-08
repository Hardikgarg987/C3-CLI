"""
Event system for C3 — the nervous system of the engine.

The engine emits events. The UI subscribes. They never call each other directly.

This decoupling gives us:
- Testability: Test the engine without a UI (subscribe assertion handlers)
- Replaceability: Swap Rich TUI for a web UI, nothing changes in the engine
- Observability: Subscribe a logger to every event for free
- Debuggability: Replay events to reproduce exact behavior
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)

# Type alias for event handler callbacks
EventHandler = Callable[[Any], None]


class EngineEvent(Enum):
    """
    All events the engine can emit.

    Grouped by subsystem for clarity. Event data payloads are
    documented inline — always dicts for consistency.
    """

    # ── State Machine ────────────────────────────────────────
    # Data: {"from": str, "to": str, "turn_id": str | None}
    STATE_CHANGED = "state_changed"

    # ── LLM Interaction ──────────────────────────────────────
    # Data: None
    LLM_STREAM_START = "llm_stream_start"
    # Data: {"token": str}
    LLM_STREAM_TOKEN = "llm_stream_token"
    # Data: {"text": str}  (full accumulated text)
    LLM_STREAM_END = "llm_stream_end"
    # Data: {"tool_calls": list[dict]}
    LLM_TOOL_CALLS = "llm_tool_calls"

    # ── Tool Execution ───────────────────────────────────────
    # Data: {"tool_name": str, "arguments": dict, "description": str}
    TOOL_PERMISSION_REQ = "tool_permission_request"
    # Data: {"tool_name": str, "arguments": dict}
    TOOL_EXEC_START = "tool_exec_start"
    # Data: {"tool_name": str, "result": dict}
    TOOL_EXEC_COMPLETE = "tool_exec_complete"
    # Data: {"tool_name": str, "error": str}
    TOOL_EXEC_ERROR = "tool_exec_error"
    # Data: {"tool_name": str}
    TOOL_PERMISSION_DENIED = "tool_permission_denied"

    # ── Context Management ───────────────────────────────────
    # Data: {"used_tokens": int, "max_tokens": int, "percentage": float}
    CONTEXT_USAGE = "context_usage"
    # Data: None
    COMPACTION_START = "compaction_start"
    # Data: {"old_tokens": int, "new_tokens": int, "savings_pct": float}
    COMPACTION_COMPLETE = "compaction_complete"

    # ── Turn Lifecycle ───────────────────────────────────────
    # Data: {"turn_id": str}
    TURN_START = "turn_start"
    # Data: {"turn_id": str, "tool_calls": int, "llm_rounds": int, "elapsed": float}
    TURN_COMPLETE = "turn_complete"
    # Data: {"error": str, "retryable": bool}
    TURN_ERROR = "turn_error"
    # Data: {"tool_calls": int, "llm_rounds": int, "remaining_tools": int, "remaining_rounds": int}
    TURN_BUDGET_WARNING = "turn_budget_warning"

    # ── System ───────────────────────────────────────────────
    # Data: None
    INTERRUPT = "interrupt"
    # Data: {"error": str}
    FATAL_ERROR = "fatal_error"


class EventBus:
    """
    Simple synchronous publish/subscribe event bus.

    Thread-safe for single-threaded async usage. Handlers are called
    synchronously in subscription order. A failing handler NEVER
    crashes the engine — errors are logged and swallowed.

    Usage:
        bus = EventBus()
        bus.subscribe(EngineEvent.STATE_CHANGED, lambda data: print(data))
        bus.emit(EngineEvent.STATE_CHANGED, {"from": "idle", "to": "processing"})
    """

    def __init__(self) -> None:
        self._handlers: dict[EngineEvent, list[EventHandler]] = defaultdict(list)
        self._global_handlers: list[EventHandler] = []

    def subscribe(self, event: EngineEvent, handler: EventHandler) -> None:
        """
        Subscribe a handler to a specific event type.

        Args:
            event: The event type to listen for.
            handler: Callable that receives the event data (Any).
        """
        self._handlers[event].append(handler)

    def subscribe_all(self, handler: EventHandler) -> None:
        """
        Subscribe a handler to ALL events.

        Useful for logging, metrics, or debugging.
        The handler receives a tuple of (event_type, data).
        """
        self._global_handlers.append(handler)

    def emit(self, event: EngineEvent, data: Any = None) -> None:
        """
        Emit an event to all subscribed handlers.

        Handlers are called synchronously. If a handler raises,
        the error is logged but does NOT propagate — the engine
        must never crash due to a subscriber failure.
        """
        # Specific handlers
        for handler in self._handlers.get(event, []):
            try:
                handler(data)
            except Exception:
                logger.exception(
                    "Event handler failed for %s (handler: %s)",
                    event.value,
                    getattr(handler, "__name__", repr(handler)),
                )

        # Global handlers
        for handler in self._global_handlers:
            try:
                handler((event, data))
            except Exception:
                logger.exception(
                    "Global event handler failed for %s",
                    event.value,
                )

    def clear(self) -> None:
        """Remove all handlers. Used in testing."""
        self._handlers.clear()
        self._global_handlers.clear()

    @property
    def handler_count(self) -> int:
        """Total number of registered handlers (for debugging)."""
        specific = sum(len(handlers) for handlers in self._handlers.values())
        return specific + len(self._global_handlers)

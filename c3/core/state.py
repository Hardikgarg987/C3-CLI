"""
Engine state machine definitions.

The engine is a formal finite state machine. States are explicit,
transitions are validated, and turn tracking provides budgets
and metrics for each user interaction cycle.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING
from uuid import uuid4

if TYPE_CHECKING:
    from c3.core.message import ToolCall
    from c3.tools.result import ToolResult

from c3.core.errors import EngineStateError


class EngineState(Enum):
    """
    The 8 states of the engine state machine.

    Each state represents a distinct phase in the agentic loop.
    Transitions between states are validated — illegal transitions
    raise EngineStateError immediately.
    """

    IDLE = "idle"  # Waiting for user input
    PROCESSING = "processing"  # Building request for LLM
    AWAITING_LLM = "awaiting_llm"  # Waiting for LLM response (streaming)
    TOOL_DISPATCHING = "tool_dispatching"  # Routing tool calls through pipeline
    AWAITING_PERMISSION = "awaiting_permission"  # Blocked on user permission
    EXECUTING_TOOL = "executing_tool"  # Running a tool
    COMPACTING = "compacting"  # Compacting context window
    RESPONDING = "responding"  # Rendering final text to user
    ERROR = "error"  # Handling an error

    @classmethod
    def validate_transition(cls, from_state: EngineState, to_state: EngineState) -> None:
        """
        Validate that a state transition is legal.

        Raises:
            EngineStateError: If the transition is not in the table.
        """
        valid = _VALID_TRANSITIONS.get(from_state, set())
        if to_state not in valid:
            raise EngineStateError(
                f"Illegal state transition: {from_state.value} → {to_state.value}. "
                f"Valid targets from {from_state.value}: "
                f"{{{', '.join(s.value for s in valid)}}}"
            )


# ── Transition Table ─────────────────────────────────────
# This is the complete, exhaustive set of legal transitions.
# Any transition not in this table is a bug and will raise.
_VALID_TRANSITIONS: dict[EngineState, set[EngineState]] = {
    EngineState.IDLE: {EngineState.PROCESSING},
    EngineState.PROCESSING: {
        EngineState.AWAITING_LLM, EngineState.COMPACTING, EngineState.RESPONDING, EngineState.ERROR
    },
    EngineState.AWAITING_LLM: {EngineState.TOOL_DISPATCHING, EngineState.RESPONDING, EngineState.ERROR},
    EngineState.TOOL_DISPATCHING: {
        EngineState.AWAITING_PERMISSION,
        EngineState.EXECUTING_TOOL,
        EngineState.RESPONDING,
        EngineState.ERROR,
    },
    EngineState.AWAITING_PERMISSION: {
        EngineState.EXECUTING_TOOL,
        EngineState.TOOL_DISPATCHING,
        EngineState.RESPONDING,
    },
    EngineState.EXECUTING_TOOL: {
        EngineState.COMPACTING,
        EngineState.PROCESSING,
        EngineState.TOOL_DISPATCHING,
        EngineState.ERROR,
    },
    EngineState.COMPACTING: {EngineState.PROCESSING, EngineState.ERROR},
    EngineState.RESPONDING: {EngineState.IDLE},
    EngineState.ERROR: {EngineState.IDLE, EngineState.PROCESSING},
}


# ── Turn State ───────────────────────────────────────────────────


@dataclass
class TurnState:
    """
    Working memory for a single user→response cycle (a "turn").

    A turn starts when the user sends a message and ends when the
    assistant produces a final text response (or errors out, or
    the budget is exhausted).

    The turn tracks:
    - Budget limits (max tool calls, max LLM rounds)
    - Progress counters
    - Pending and completed tool calls
    - Errors encountered
    - Interrupt flag
    - Timing
    """

    turn_id: str = field(default_factory=lambda: uuid4().hex[:16])
    started_at: float = field(default_factory=time.monotonic)

    # ── Budget ───────────────────────────────────────────────

    max_tool_calls: int = 25
    max_llm_rounds: int = 15

    # ── Progress Counters ────────────────────────────────────

    tool_calls_made: int = 0
    llm_rounds_made: int = 0

    # ── Tool Call Tracking ───────────────────────────────────

    pending_tool_calls: deque[ToolCall] = field(default_factory=deque)
    completed_tool_call_ids: set[str] = field(default_factory=set)
    tool_results: list[ToolResult] = field(default_factory=list)

    # ── Error Tracking ───────────────────────────────────────

    errors: list[str] = field(default_factory=list)

    # ── Interrupt ────────────────────────────────────────────

    interrupted: bool = False

    # ── Computed Properties ──────────────────────────────────

    @property
    def budget_exhausted(self) -> bool:
        """True if either budget limit has been reached."""
        return (
            self.tool_calls_made >= self.max_tool_calls
            or self.llm_rounds_made >= self.max_llm_rounds
        )

    @property
    def elapsed_seconds(self) -> float:
        """Wall-clock time since the turn started."""
        return time.monotonic() - self.started_at

    @property
    def tool_calls_remaining(self) -> int:
        """How many more tool calls are allowed."""
        return max(0, self.max_tool_calls - self.tool_calls_made)

    @property
    def llm_rounds_remaining(self) -> int:
        """How many more LLM round-trips are allowed."""
        return max(0, self.max_llm_rounds - self.llm_rounds_made)

    def record_tool_call(self) -> None:
        """Increment the tool call counter."""
        self.tool_calls_made += 1

    def record_llm_round(self) -> None:
        """Increment the LLM round counter."""
        self.llm_rounds_made += 1

    def record_error(self, error: str) -> None:
        """Record an error that occurred during this turn."""
        self.errors.append(error)

    def summary(self) -> dict[str, str | int | float]:
        """Turn summary for logging/events."""
        return {
            "turn_id": self.turn_id,
            "tool_calls": self.tool_calls_made,
            "llm_rounds": self.llm_rounds_made,
            "errors": len(self.errors),
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "interrupted": self.interrupted,
        }

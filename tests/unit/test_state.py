from __future__ import annotations

import pytest

from c3.core.errors import EngineStateError
from c3.core.state import EngineState, TurnState


def test_valid_state_transitions() -> None:
    # Test valid transitions
    EngineState.validate_transition(EngineState.IDLE, EngineState.PROCESSING)
    EngineState.validate_transition(EngineState.PROCESSING, EngineState.AWAITING_LLM)
    EngineState.validate_transition(EngineState.AWAITING_LLM, EngineState.TOOL_DISPATCHING)
    EngineState.validate_transition(EngineState.TOOL_DISPATCHING, EngineState.EXECUTING_TOOL)
    EngineState.validate_transition(EngineState.EXECUTING_TOOL, EngineState.PROCESSING)


def test_invalid_state_transitions() -> None:
    # Test invalid transitions
    with pytest.raises(EngineStateError) as excinfo:
        EngineState.validate_transition(EngineState.IDLE, EngineState.AWAITING_LLM)
    assert "Illegal state transition: idle → awaiting_llm" in str(excinfo.value)

    with pytest.raises(EngineStateError):
        EngineState.validate_transition(EngineState.RESPONDING, EngineState.PROCESSING)


def test_turn_state_budget() -> None:
    turn = TurnState(max_tool_calls=5, max_llm_rounds=3)
    assert not turn.budget_exhausted
    assert turn.tool_calls_remaining == 5
    assert turn.llm_rounds_remaining == 3
    assert turn.tool_results == []

    turn.record_tool_call()
    assert turn.tool_calls_made == 1
    assert turn.tool_calls_remaining == 4

    turn.record_llm_round()
    assert turn.llm_rounds_made == 1
    assert turn.llm_rounds_remaining == 2

    # Exhaust tool call budget
    for _ in range(4):
        turn.record_tool_call()
    assert turn.budget_exhausted
    assert turn.tool_calls_remaining == 0

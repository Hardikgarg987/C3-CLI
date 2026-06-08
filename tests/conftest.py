"""
Shared test fixtures for C3 test suite.
"""

from __future__ import annotations

import pytest

from c3.config.settings import C3Settings
from c3.core.conversation import Conversation
from c3.core.events import EventBus
from c3.tools.registry import ToolRegistry, create_default_registry


@pytest.fixture
def settings() -> C3Settings:
    """Default test settings."""
    return C3Settings(
        provider="ollama",
        model="qwen2.5-coder",
        ollama_host="http://localhost:11434",
        max_context_tokens=4096,
        compaction_threshold=0.80,
        max_tool_calls_per_turn=10,
        max_llm_rounds_per_turn=5,
    )


@pytest.fixture
def event_bus() -> EventBus:
    """Fresh event bus for testing."""
    return EventBus()


@pytest.fixture
def conversation() -> Conversation:
    """Conversation with a test system prompt."""
    return Conversation(system_prompt="You are a test assistant.")


@pytest.fixture
def tool_registry() -> ToolRegistry:
    """Registry with all V1 tools loaded."""
    return create_default_registry()

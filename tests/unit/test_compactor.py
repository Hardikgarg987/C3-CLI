from __future__ import annotations

import pytest

from c3.context.compactor import compact_conversation
from c3.core.conversation import Conversation
from c3.providers.base import BaseProvider, ProviderResponse


class MockProvider(BaseProvider):
    async def chat(self, messages, tools=None, stream_callback=None) -> ProviderResponse:
        return ProviderResponse(text="Mocked Summary of the conversation.")

    def count_tokens(self, text: str) -> int:
        return len(text) // 4

    @property
    def max_context_tokens(self) -> int:
        return 4096

    @property
    def model_name(self) -> str:
        return "mock-model"

    async def health_check(self) -> bool:
        return True


@pytest.mark.asyncio
async def test_compactor_no_action_needed() -> None:
    conv = Conversation(system_prompt="System Prompt")
    conv.add_user("User input 1")
    conv.add_assistant("Assistant response 1")

    # With preserve_recent = 6, 2 messages (user, assistant) + 1 system
    # should NOT trigger compaction.
    provider = MockProvider()
    result = await compact_conversation(conv, provider, preserve_recent=6)
    assert result.messages_removed == 0
    assert result.old_tokens == 0


@pytest.mark.asyncio
async def test_compactor_triggers_compaction() -> None:
    conv = Conversation(system_prompt="System Prompt")
    for i in range(10):
        conv.add_user(f"User input {i}")
        conv.add_assistant(f"Assistant response {i}")

    provider = MockProvider()
    # Total messages: 1 system + 20 exchanges = 21 messages.
    # Preserve recent: 4 messages.
    # We expect 21 - 1 (system) - 4 (recent) = 16 messages to be summarized/removed.
    result = await compact_conversation(conv, provider, preserve_recent=4)

    assert result.messages_removed == 16
    assert result.messages_added == 1
    # New message list should have:
    # Index 0: System Prompt
    # Index 1: Summary Message (Assistant)
    # Index 2-5: The 4 recent messages
    messages = conv.get_messages()
    assert len(messages) == 6
    assert messages[0].content == "System Prompt"
    assert "[Conversation Summary]" in messages[1].content
    assert messages[2].content == "User input 8"
    assert messages[5].content == "Assistant response 9"

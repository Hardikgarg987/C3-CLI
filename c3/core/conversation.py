"""
Conversation state management.

The Conversation is an ordered, append-mostly list of Messages.
It is the single source of truth for the dialogue history.

Design:
- Messages are immutable once added.
- The conversation itself is mutable (append, replace for compaction).
- Thread-safe for single-threaded async usage (no locks needed).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from c3.core.message import Message, MessageRole, ToolCall

if TYPE_CHECKING:
    from c3.tools.result import ToolResult

logger = logging.getLogger(__name__)


class Conversation:
    """
    Manages the ordered sequence of messages in a session.

    This is NOT a chat history for display — it's the exact message list
    that gets sent to the LLM on every call. Every message here consumes
    context window tokens.
    """

    def __init__(self, system_prompt: str | None = None) -> None:
        self._messages: list[Message] = []
        if system_prompt:
            self._messages.append(Message.system(system_prompt))

    # ── Append Operations ────────────────────────────────────

    def add_system(self, content: str) -> None:
        """Set or replace the system prompt (always position 0)."""
        if self._messages and self._messages[0].role == MessageRole.SYSTEM:
            self._messages[0] = Message.system(content)
        else:
            self._messages.insert(0, Message.system(content))

    def add_user(self, content: str) -> None:
        """Add a user message."""
        self._messages.append(Message.user(content))

    def add_assistant(self, content: str) -> None:
        """Add an assistant text response."""
        self._messages.append(Message.assistant(content))

    def add_assistant_tool_calls(
        self, tool_calls: list[ToolCall], content: str | None = None
    ) -> None:
        """Add an assistant message requesting tool calls."""
        self._messages.append(Message.assistant_tool_calls(tool_calls, content))

    def add_tool_result(self, result: ToolResult) -> None:
        """Add a tool result message."""
        self._messages.append(
            Message.tool_result(
                tool_call_id=result.tool_call_id,
                tool_name=result.tool_name,
                content=result.to_message_content(),
            )
        )

    # ── Read Operations ──────────────────────────────────────

    def get_messages(self) -> list[Message]:
        """Get all messages (for sending to the LLM)."""
        return list(self._messages)

    def get_messages_as_dicts(self) -> list[dict[str, Any]]:
        """Get all messages serialized as dicts (for provider APIs)."""
        return [msg.to_dict() for msg in self._messages]

    @property
    def message_count(self) -> int:
        """Total number of messages."""
        return len(self._messages)

    @property
    def is_empty(self) -> bool:
        """True if no messages (or only a system prompt)."""
        non_system = [m for m in self._messages if m.role != MessageRole.SYSTEM]
        return len(non_system) == 0

    def get_last_assistant_message(self) -> Message | None:
        """Get the most recent assistant message, if any."""
        for msg in reversed(self._messages):
            if msg.role == MessageRole.ASSISTANT:
                return msg
        return None

    # ── Mutation Operations (for compaction) ─────────────────

    def replace_with(self, messages: list[Message]) -> None:
        """
        Replace the entire conversation with a new message list.

        Used by the compactor to swap old history with a summary.
        This is the ONLY destructive operation on the conversation.
        """
        old_count = len(self._messages)
        self._messages = list(messages)
        logger.info(
            "Conversation replaced: %d messages → %d messages",
            old_count,
            len(self._messages),
        )

    def clear(self) -> None:
        """Clear all messages except the system prompt."""
        system = None
        if self._messages and self._messages[0].role == MessageRole.SYSTEM:
            system = self._messages[0]
        self._messages = [system] if system else []

    # ── Debug ────────────────────────────────────────────────

    def summary(self) -> str:
        """Human-readable summary of the conversation state."""
        role_counts: dict[str, int] = {}
        for msg in self._messages:
            role_counts[msg.role.value] = role_counts.get(msg.role.value, 0) + 1
        parts = [f"{role}={count}" for role, count in sorted(role_counts.items())]
        return f"Conversation({', '.join(parts)}, total={len(self._messages)})"

    def __repr__(self) -> str:
        return self.summary()

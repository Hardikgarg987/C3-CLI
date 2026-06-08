"""
Message dataclasses for the conversation protocol.

These represent the messages exchanged between the user, assistant, and tools.
They follow the OpenAI-compatible message format (which Ollama also uses),
making provider switching straightforward.

Design: Immutable dataclasses. Once created, a message never changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4


class MessageRole(Enum):
    """The role of a message sender."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


@dataclass(frozen=True)
class ToolCall:
    """
    A tool call requested by the assistant.

    The LLM returns these when it wants to use a tool. Each tool call
    has a unique ID (used to match with the corresponding ToolResult).
    """

    id: str
    name: str
    arguments: dict[str, Any]

    @staticmethod
    def create(name: str, arguments: dict[str, Any]) -> ToolCall:
        """Factory method — generates a unique ID automatically."""
        return ToolCall(
            id=f"call_{uuid4().hex[:12]}",
            name=name,
            arguments=arguments,
        )


@dataclass(frozen=True)
class Message:
    """
    A single message in the conversation.

    This is the universal message type. The `role` field determines
    the semantics, and optional fields carry role-specific data.
    """

    role: MessageRole
    content: str | None = None

    # Only present when role == ASSISTANT and the LLM wants to call tools
    tool_calls: list[ToolCall] = field(default_factory=list)

    # Only present when role == TOOL (the result of a tool call)
    tool_call_id: str | None = None
    tool_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """
        Serialize to the OpenAI-compatible message format.

        This format is understood by Ollama, Anthropic (with translation),
        and all OpenAI-compatible providers.
        """
        msg: dict[str, Any] = {"role": self.role.value}

        if self.content is not None:
            msg["content"] = self.content

        if self.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": tc.arguments,
                    },
                }
                for tc in self.tool_calls
            ]

        if self.tool_call_id is not None:
            msg["tool_call_id"] = self.tool_call_id

        return msg

    @staticmethod
    def system(content: str) -> Message:
        """Create a system message."""
        return Message(role=MessageRole.SYSTEM, content=content)

    @staticmethod
    def user(content: str) -> Message:
        """Create a user message."""
        return Message(role=MessageRole.USER, content=content)

    @staticmethod
    def assistant(content: str) -> Message:
        """Create an assistant text response."""
        return Message(role=MessageRole.ASSISTANT, content=content)

    @staticmethod
    def assistant_tool_calls(tool_calls: list[ToolCall], content: str | None = None) -> Message:
        """Create an assistant message that requests tool calls."""
        return Message(
            role=MessageRole.ASSISTANT,
            content=content,
            tool_calls=tool_calls,
        )

    @staticmethod
    def tool_result(tool_call_id: str, tool_name: str, content: str) -> Message:
        """Create a tool result message."""
        return Message(
            role=MessageRole.TOOL,
            content=content,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
        )

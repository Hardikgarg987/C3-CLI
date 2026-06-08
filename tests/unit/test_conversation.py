from __future__ import annotations

import pytest

from c3.core.conversation import Conversation
from c3.core.message import Message, MessageRole, ToolCall
from c3.tools.result import ToolResult


def test_conversation_initialization() -> None:
    conv = Conversation()
    assert conv.message_count == 0
    assert conv.is_empty

    conv_sys = Conversation(system_prompt="You are C3.")
    assert conv_sys.message_count == 1
    assert conv_sys.get_messages()[0].role == MessageRole.SYSTEM
    assert conv_sys.get_messages()[0].content == "You are C3."
    assert conv_sys.is_empty  # True because non-system count is 0


def test_add_messages() -> None:
    conv = Conversation(system_prompt="You are C3.")
    conv.add_user("Hello")
    assert conv.message_count == 2
    assert not conv.is_empty
    assert conv.get_messages()[1].role == MessageRole.USER
    assert conv.get_messages()[1].content == "Hello"

    conv.add_assistant("Hi there!")
    assert conv.message_count == 3
    assert conv.get_last_assistant_message().content == "Hi there!"

    tool_call = ToolCall(id="call_123", name="file_read", arguments={"file_path": "foo.py"})
    conv.add_assistant_tool_calls(tool_calls=[tool_call], content="Let me read the file.")
    assert conv.message_count == 4
    assert conv.get_messages()[3].role == MessageRole.ASSISTANT
    assert conv.get_messages()[3].tool_calls == [tool_call]

    result = ToolResult.ok(output="content", tool_name="file_read", tool_call_id="call_123")
    conv.add_tool_result(result)
    assert conv.message_count == 5
    assert conv.get_messages()[4].role == MessageRole.TOOL


def test_mutation_and_clear() -> None:
    conv = Conversation(system_prompt="You are C3.")
    conv.add_user("Hello")
    conv.add_assistant("Hi")

    conv.clear()
    assert conv.message_count == 1
    assert conv.get_messages()[0].role == MessageRole.SYSTEM
    assert conv.is_empty

    messages = [Message.user("new user"), Message.assistant("new assistant")]
    conv.replace_with(messages)
    assert conv.message_count == 2
    assert conv.get_messages()[0].content == "new user"

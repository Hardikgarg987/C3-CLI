from __future__ import annotations

from c3.context.tokenizer import count_message_tokens, count_tokens


def test_count_tokens_empty() -> None:
    assert count_tokens("") == 0
    assert count_tokens(None) == 0


def test_count_tokens_simple() -> None:
    # Basic token counting validation
    text = "Hello world"
    tokens = count_tokens(text)
    assert tokens > 0


def test_count_message_tokens() -> None:
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hello!"},
        {
            "role": "assistant",
            "content": "Hi!",
            "tool_calls": [
                {
                    "id": "tc_1",
                    "type": "function",
                    "function": {"name": "test_tool", "arguments": {"arg1": "value"}},
                }
            ],
        },
    ]

    total_tokens = count_message_tokens(messages)
    assert total_tokens > 20  # Should be at least message content + overhead tokens

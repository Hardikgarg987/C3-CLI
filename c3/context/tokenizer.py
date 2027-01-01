"""
Token counting utilities.

Provides approximate token counting for context window management.
Uses tiktoken when available, falls back to character-based estimation.

Note: Ollama doesn't expose exact token counts, so we use approximation.
The compaction threshold has enough margin to tolerate estimation errors.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Approximate chars per token (varies by model, 4 is a safe average)
_CHARS_PER_TOKEN = 4

# Try to use tiktoken for better estimates
_tiktoken_encoding = None

try:
    import tiktoken

    _tiktoken_encoding = tiktoken.get_encoding("cl100k_base")
    logger.debug("Using tiktoken for token counting (cl100k_base)")
except (ImportError, Exception) as e:
    logger.debug("tiktoken not available, using char-based estimation: %s", e)


def count_tokens(text: str) -> int:
    """
    Estimate the number of tokens in a text string.

    Uses tiktoken if available, otherwise falls back to
    character-based estimation (~4 chars per token).
    """
    if not text:
        return 0

    if _tiktoken_encoding is not None:
        try:
            return len(_tiktoken_encoding.encode(text))
        except Exception:
            pass  # Fall through to estimation

    return max(1, len(text) // _CHARS_PER_TOKEN)


def count_message_tokens(messages: list[dict[str, Any]]) -> int:
    """
    Estimate total tokens across a list of message dicts.

    Accounts for message structure overhead (role, separators)
    in addition to content tokens.
    """
    total = 0
    for msg in messages:
        # Per-message overhead (role, separators, etc.)
        total += 4  # Approximate overhead per message

        # Content tokens
        content = msg.get("content", "")
        if content:
            total += count_tokens(content)

        # Tool call tokens (arguments can be large)
        for tc in msg.get("tool_calls", []):
            func = tc.get("function", {})
            total += count_tokens(func.get("name", ""))
            args = func.get("arguments", {})
            if isinstance(args, str):
                total += count_tokens(args)
            elif isinstance(args, dict):
                import json

                total += count_tokens(json.dumps(args))

    # Final overhead
    total += 3  # Reply priming tokens

    return total

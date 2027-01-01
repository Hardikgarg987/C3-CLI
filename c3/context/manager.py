"""
Context manager — orchestrates token tracking and compaction.

The single point of contact for the engine to manage context window usage.
Wraps the tokenizer and compactor into a clean interface.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from c3.context.compactor import CompactionResult, compact_conversation
from c3.context.tokenizer import count_message_tokens

if TYPE_CHECKING:
    from c3.config.settings import C3Settings
    from c3.core.conversation import Conversation
    from c3.providers.base import BaseProvider

logger = logging.getLogger(__name__)


@dataclass
class ContextUsage:
    """Current context window usage stats."""

    used_tokens: int
    max_tokens: int

    @property
    def percentage(self) -> float:
        if self.max_tokens == 0:
            return 1.0
        return self.used_tokens / self.max_tokens

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.max_tokens - self.used_tokens)

    def __repr__(self) -> str:
        return (
            f"ContextUsage(used={self.used_tokens:,}, "
            f"max={self.max_tokens:,}, "
            f"usage={self.percentage:.1%})"
        )


class ContextManager:
    """
    Manages context window usage and triggers compaction.

    Usage:
        ctx = ContextManager(settings)
        usage = ctx.get_usage(conversation)
        if ctx.should_compact(conversation):
            result = await ctx.compact(conversation, provider)
    """

    def __init__(self, settings: C3Settings) -> None:
        self._max_tokens = settings.max_context_tokens
        self._threshold = settings.compaction_threshold
        self._preserve_recent = settings.compaction_preserve_recent

    def get_usage(self, conversation: Conversation) -> ContextUsage:
        """Calculate current context window usage."""
        messages_as_dicts = conversation.get_messages_as_dicts()
        used = count_message_tokens(messages_as_dicts)
        return ContextUsage(used_tokens=used, max_tokens=self._max_tokens)

    def should_compact(self, conversation: Conversation) -> bool:
        """Check if compaction should be triggered."""
        usage = self.get_usage(conversation)
        should = usage.percentage >= self._threshold

        if should:
            logger.info(
                "Context threshold reached: %s (threshold: %.0f%%)",
                usage,
                self._threshold * 100,
            )

        return should

    async def compact(
        self,
        conversation: Conversation,
        provider: BaseProvider,
    ) -> CompactionResult:
        """
        Compact the conversation to free context space.

        Delegates to the compactor module.
        """
        return await compact_conversation(
            conversation=conversation,
            provider=provider,
            preserve_recent=self._preserve_recent,
        )

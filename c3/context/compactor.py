"""
Conversation compactor — summarizes old messages to free context space.

This is the "lossy compression" layer. When the context window fills up,
the compactor:
1. Identifies messages that can be summarized
2. Asks the LLM to produce a concise summary
3. Replaces old messages with the summary
4. Preserves recent messages verbatim

The result: the conversation can continue indefinitely, at the cost
of losing granular detail from earlier exchanges.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from c3.core.conversation import Conversation
    from c3.providers.base import BaseProvider

from c3.core.message import Message, MessageRole

logger = logging.getLogger(__name__)


@dataclass
class CompactionResult:
    """Metrics from a compaction operation."""

    old_tokens: int
    new_tokens: int
    messages_removed: int
    messages_added: int

    @property
    def savings_percentage(self) -> float:
        if self.old_tokens == 0:
            return 0.0
        return round((1 - self.new_tokens / self.old_tokens) * 100, 1)


# The meta-prompt used to ask the LLM to summarize the conversation
_COMPACTION_PROMPT = """\
Summarize the following conversation between a user and an AI coding assistant.
Your summary must preserve:

1. **Current task**: What the user is working on right now
2. **Files touched**: Every file that was read, created, or modified (with paths)
3. **Key decisions**: Any design decisions, preferences, or constraints established
4. **Current state**: Where things stand — what's done, what's in progress, what's next
5. **Errors/issues**: Any problems encountered and how they were resolved

Be concise but complete. This summary will replace the conversation history,
so anything not included here will be lost.

---
CONVERSATION TO SUMMARIZE:

{conversation_text}
"""


async def compact_conversation(
    conversation: Conversation,
    provider: BaseProvider,
    preserve_recent: int = 6,
) -> CompactionResult:
    """
    Compact the conversation by summarizing older messages.

    Strategy:
    1. Keep system prompt (always index 0)
    2. Keep last `preserve_recent` messages verbatim
    3. Summarize everything in between
    4. Replace conversation with: [system, summary, ...recent]

    Args:
        conversation: The conversation to compact.
        provider: The LLM provider (used to generate the summary).
        preserve_recent: Number of recent messages to keep verbatim.

    Returns:
        CompactionResult with metrics about what happened.
    """
    from c3.context.tokenizer import count_message_tokens


    messages = conversation.get_messages()

    if len(messages) <= preserve_recent + 2:
        # Not enough messages to compact
        logger.debug("Skipping compaction: only %d messages", len(messages))
        return CompactionResult(
            old_tokens=0,
            new_tokens=0,
            messages_removed=0,
            messages_added=0,
        )

    # ── Identify segments ────────────────────────────────────

    # System prompt is always first
    system_msg = None
    start_idx = 0
    if messages[0].role == MessageRole.SYSTEM:
        system_msg = messages[0]
        start_idx = 1

    # Recent messages to preserve
    boundary = len(messages) - max(1, preserve_recent)
    while boundary > start_idx and messages[boundary].role == MessageRole.TOOL:
        boundary -= 1
    recent_messages = messages[boundary:]
    messages_to_summarize = messages[start_idx:boundary]

    if not messages_to_summarize:
        logger.debug("No messages to summarize")
        return CompactionResult(
            old_tokens=0,
            new_tokens=0,
            messages_removed=0,
            messages_added=0,
        )

    # ── Build the summary text ───────────────────────────────

    conversation_text = _format_messages_for_summary(messages_to_summarize)
    old_tokens = count_message_tokens(
        [m.to_dict() for m in messages_to_summarize]
    )

    # ── Ask the LLM to summarize ─────────────────────────────

    logger.info(
        "Compacting %d messages (%d estimated tokens)...",
        len(messages_to_summarize),
        old_tokens,
    )

    summary_prompt = _COMPACTION_PROMPT.format(conversation_text=conversation_text)

    try:
        response = await provider.chat(
            messages=[
                Message.system(
                    "You are a conversation summarizer. Be concise but preserve all important details."
                ),
                Message.user(summary_prompt),
            ],
            tools=None,  # No tool use during compaction
        )
        summary_text = (response.text or "").strip()
        if not summary_text:
            raise ValueError("Empty summary")
    except Exception:
        logger.warning("Summary unavailable. Preserving original conversation.")
        return CompactionResult(old_tokens, old_tokens, 0, 0)

    # ── Build new message list ───────────────────────────────

    summary_msg = Message.assistant(f"[Conversation Summary]\n{summary_text}")

    new_messages = []
    if system_msg:
        new_messages.append(system_msg)
    new_messages.append(summary_msg)
    new_messages.extend(recent_messages)

    new_tokens = count_message_tokens([m.to_dict() for m in [summary_msg]])

    # ── Replace conversation ─────────────────────────────────

    conversation.replace_with(new_messages)

    result = CompactionResult(
        old_tokens=old_tokens,
        new_tokens=new_tokens,
        messages_removed=len(messages_to_summarize),
        messages_added=1,  # The summary message
    )

    logger.info(
        "Compaction complete: %d messages → 1 summary, "
        "~%d tokens → ~%d tokens (%.1f%% savings)",
        result.messages_removed,
        result.old_tokens,
        result.new_tokens,
        result.savings_percentage,
    )

    return result


def _format_messages_for_summary(messages: list[Message]) -> str:
    """Format messages into a readable text for the summarizer."""
    parts = []
    for msg in messages:
        role = msg.role.value.upper()

        if msg.role == MessageRole.ASSISTANT and msg.tool_calls:
            tool_names = [tc.name for tc in msg.tool_calls]
            parts.append(f"[{role}] Called tools: {', '.join(tool_names)}")
            if msg.content:
                parts.append(f"  Text: {msg.content}")
        elif msg.role == MessageRole.TOOL:
            content_preview = (msg.content or "")[:500]
            parts.append(
                f"[{role}] (tool_call_id={msg.tool_call_id}) {content_preview}"
            )
        else:
            parts.append(f"[{role}] {msg.content or ''}")

    return "\n".join(parts)

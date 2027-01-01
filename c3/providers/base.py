"""
Base provider abstraction — the contract all LLM providers implement.

Design:
- Every provider implements the same interface (BaseProvider).
- The engine depends on BaseProvider, never on a concrete provider.
- Adding a new provider = one new file, zero changes to engine.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from c3.core.message import Message, ToolCall


@dataclass
class ProviderResponse:
    """
    The response from an LLM provider.

    Either `text` OR `tool_calls` will be populated — never both
    (in standard tool-use flow, though some models may include
    text alongside tool calls).
    """

    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)

    # Usage stats (optional — not all providers report these)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None

    @property
    def has_tool_calls(self) -> bool:
        """True if the LLM wants to call tools."""
        return len(self.tool_calls) > 0

    @property
    def is_text_response(self) -> bool:
        """True if this is a final text response (no tool calls)."""
        return not self.has_tool_calls and self.text is not None


# Type alias for streaming callback
StreamCallback = Callable[[str], None]


class BaseProvider(ABC):
    """
    Abstract base class for all LLM providers.

    Every provider MUST implement:
    - chat(): Send messages to the LLM and get a response
    - count_tokens(): Estimate token count for text
    - max_context_tokens: The model's context window size
    - model_name: The name of the active model

    Providers SHOULD support streaming via the stream_callback parameter.
    """

    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        *,
        stream_callback: StreamCallback | None = None,
    ) -> ProviderResponse:
        """
        Send a conversation to the LLM and get a response.

        Args:
            messages: The full conversation history.
            tools: JSON schemas of available tools (None = no tool use).
            stream_callback: Optional callback invoked with each token
                            as it streams in. If None, response is returned
                            as a complete block.

        Returns:
            ProviderResponse with either text or tool_calls.

        Raises:
            ProviderConnectionError: Cannot reach the provider.
            ProviderRateLimitError: Rate limited.
            ProviderAuthError: Authentication failed.
            ProviderInvalidRequestError: Malformed request.
            ProviderModelNotFoundError: Model not available.
        """

    @abstractmethod
    def count_tokens(self, text: str) -> int:
        """
        Estimate the token count for a string.

        This doesn't need to be exact — it's used for context window
        management, where approximate counts are sufficient.
        """

    @property
    @abstractmethod
    def max_context_tokens(self) -> int:
        """The maximum context window size for the active model."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """The name of the active model."""

    @abstractmethod
    async def health_check(self) -> bool:
        """
        Check if the provider is reachable and the model is available.

        Returns:
            True if healthy, False otherwise.
        """

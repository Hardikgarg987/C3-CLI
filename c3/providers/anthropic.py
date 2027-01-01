"""
Anthropic provider — stub implementation.

This provider is wired into the registry but not yet functional.
It will raise ProviderNotConfiguredError when used.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from c3.core.errors import ProviderNotConfiguredError
from c3.providers.base import BaseProvider, ProviderResponse, StreamCallback

if TYPE_CHECKING:
    from c3.config.settings import C3Settings
    from c3.core.message import Message


class AnthropicProvider(BaseProvider):
    """Anthropic Claude API provider (not yet implemented)."""

    def __init__(self, settings: C3Settings) -> None:
        self._model = settings.model

    async def chat(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        *,
        stream_callback: StreamCallback | None = None,
    ) -> ProviderResponse:
        raise ProviderNotConfiguredError("anthropic")

    def count_tokens(self, text: str) -> int:
        return len(text) // 4

    @property
    def max_context_tokens(self) -> int:
        return 200_000  # Claude's context window

    @property
    def model_name(self) -> str:
        return self._model

    async def health_check(self) -> bool:
        return False

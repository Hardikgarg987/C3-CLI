"""
OpenAI-compatible provider — stub implementation.

Covers any API that follows the OpenAI chat completions format:
Ollama (alternate mode), Together AI, Groq, vLLM, etc.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from c3.core.errors import ProviderNotConfiguredError
from c3.providers.base import BaseProvider, ProviderResponse, StreamCallback

if TYPE_CHECKING:
    from c3.config.settings import C3Settings
    from c3.core.message import Message


class OpenAICompatProvider(BaseProvider):
    """OpenAI-compatible API provider (not yet implemented)."""

    def __init__(self, settings: C3Settings) -> None:
        self._model = settings.model

    async def chat(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        *,
        stream_callback: StreamCallback | None = None,
    ) -> ProviderResponse:
        raise ProviderNotConfiguredError("openai_compat")

    def count_tokens(self, text: str) -> int:
        return len(text) // 4

    @property
    def max_context_tokens(self) -> int:
        return 8192

    @property
    def model_name(self) -> str:
        return self._model

    async def health_check(self) -> bool:
        return False

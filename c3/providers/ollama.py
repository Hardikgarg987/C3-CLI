"""
Ollama LLM provider — the V1 workhorse.

Communicates with a locally-running Ollama instance via its REST API.
Supports:
- Streaming token-by-token responses
- Tool/function calling (for models that support it)
- Model availability checking
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import httpx

from c3.core.errors import (
    ProviderAuthError,
    ProviderConnectionError,
    ProviderInvalidRequestError,
    ProviderModelNotFoundError,
    ProviderRateLimitError,
)
from c3.core.message import Message, MessageRole, ToolCall
from c3.providers.base import BaseProvider, ProviderResponse, StreamCallback

logger = logging.getLogger(__name__)

# Ollama's default context window varies by model, but 8192 is a safe default
_DEFAULT_CONTEXT_WINDOW = 8192

# Token estimation: ~4 chars per token is a reasonable approximation
_CHARS_PER_TOKEN = 4


class OllamaProvider(BaseProvider):
    """
    Ollama provider implementation.

    Connects to a locally-running Ollama instance (default: http://localhost:11434).
    Uses the /api/chat endpoint for conversation with tool support.
    """

    def __init__(
        self,
        model: str,
        host: str = "http://localhost:11434",
        context_window: int = _DEFAULT_CONTEXT_WINDOW,
        timeout: float = 120.0,
        api_key: str | None = None,
        max_output_tokens: int | None = None,
        thinking: bool | None = None,
        temperature: float | None = None,
    ) -> None:
        self._model = model
        self._host = host.rstrip("/")
        self._context_window = context_window
        self._timeout = timeout
        self._max_output_tokens = max_output_tokens
        self._thinking = thinking
        self._temperature = temperature
        headers = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._client = httpx.AsyncClient(
            base_url=self._host,
            headers=headers,
            timeout=httpx.Timeout(self._timeout, connect=10.0),
            trust_env=httpx.URL(self._host).host not in {"localhost", "127.0.0.1", "::1"},
        )

    # ── BaseProvider Implementation ──────────────────────────

    async def chat(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        *,
        stream_callback: StreamCallback | None = None,
    ) -> ProviderResponse:
        """Send messages to Ollama and get a response (with streaming)."""
        payload = self._build_payload(messages, tools)

        try:
            if stream_callback:
                return await self._chat_streaming(payload, stream_callback)
            else:
                return await self._chat_blocking(payload)

        except httpx.ConnectError as e:
            raise ProviderConnectionError(
                provider="ollama",
                host=self._host,
                cause=f"Connection refused. Is Ollama running? ({e})",
            ) from e
        except httpx.TimeoutException as e:
            raise ProviderConnectionError(
                provider="ollama",
                host=self._host,
                cause=f"Request timed out after {self._timeout}s",
            ) from e

        except httpx.TransportError as e:
            raise ProviderConnectionError(
                provider="ollama", host=self._host, cause="Connection interrupted"
            ) from e

    def count_tokens(self, text: str) -> int:
        """Approximate token count (~4 chars per token)."""
        return len(text) // _CHARS_PER_TOKEN

    @property
    def max_context_tokens(self) -> int:
        return self._context_window

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_local(self) -> bool:
        return self._client.base_url.host in {"localhost", "127.0.0.1", "::1"}

    async def installed_models(self) -> list[str]:
        """List available local models without pulling weights or changing hosts."""
        response = await self._client.get("/api/tags")
        if response.status_code != 200:
            response.raise_for_status()
        return [
            entry["name"]
            for entry in response.json()["models"]
            if isinstance(entry, dict)
            and isinstance(entry.get("name"), str)
            and not entry.get("remote_host")
            and not entry.get("remote_model")
            and not entry["name"].endswith(("-cloud", ":cloud"))
        ]

    async def select_local(self, model: str) -> bool:
        if not self.is_local or not model or model.lower().endswith(("-cloud", ":cloud")):
            return False
        try:
            async with asyncio.timeout(5):
                models = await self.installed_models()
        except (TimeoutError, httpx.HTTPError, ValueError, KeyError, TypeError):
            return False
        if model not in models and f"{model}:latest" not in models:
            return False
        self._model = model
        return True

    async def health_check(self) -> bool:
        """Check if Ollama is running and the model is available."""
        try:
            # Check Ollama is running
            response = await self._client.get("/api/tags")
            if response.status_code == 200:
                # Check if our model is available
                data = response.json()
                available_models = [m.get("name", "") for m in data.get("models", [])]

                # Ollama model names can include tags (e.g., "qwen2.5-coder:latest")
                model_found = any(
                    model_name in {self._model, self._model + ":latest"}
                    for model_name in available_models
                )

                if model_found:
                    return True

                # If an API key is set, we might be using a cloud provider whose tags endpoint
                # does not list all available cloud models. In this case, we assume the model
                # is available if we got a 200 from the tags endpoint.
                if "Authorization" in self._client.headers:
                    return True

                logger.warning(
                    "Model '%s' not found in Ollama. Available: %s",
                    self._model,
                    available_models,
                )
                return False

            # If api_key is set and we get a different status code (like 404 for /api/tags),
            # let's try a simple GET to base url "/" to see if the host is reachable.
            if response.status_code == 404 and "Authorization" in self._client.headers:
                resp = await self._client.get("/")
                return resp.status_code == 200

            return False

        except (httpx.HTTPError, ValueError, AttributeError, TypeError):
            return False

    # ── Internal Methods ─────────────────────────────────────

    def _build_payload(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        """Build the Ollama /api/chat request payload."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [self._format_message(msg) for msg in messages],
            "stream": True,  # Always request streaming from Ollama
            "options": {
                "num_ctx": self._context_window,
            },
        }

        if self._temperature is not None:
            payload["options"]["temperature"] = self._temperature
        if self._thinking is not None:
            payload["think"] = self._thinking
        if self._max_output_tokens is not None:
            payload["options"]["num_predict"] = self._max_output_tokens
        if tools:
            payload["tools"] = tools

        return payload

    def _format_message(self, msg: Message) -> dict[str, Any]:
        """
        Convert a C3 Message to Ollama's message format.

        Ollama follows the OpenAI format closely, so this is mostly
        a pass-through with minor adjustments.
        """
        formatted: dict[str, Any] = {"role": msg.role.value}

        if msg.content is not None:
            formatted["content"] = msg.content

        # Tool calls from assistant
        if msg.tool_calls:
            formatted["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": tc.arguments,
                    },
                }
                for tc in msg.tool_calls
            ]

        # Tool result message
        if msg.role == MessageRole.TOOL:
            # Ollama expects tool results as role=tool with content
            formatted["tool_call_id"] = msg.tool_call_id
            formatted["tool_name"] = msg.tool_name

        return formatted

    async def _chat_streaming(
        self,
        payload: dict[str, Any],
        stream_callback: StreamCallback,
    ) -> ProviderResponse:
        """Send a streaming chat request to Ollama."""
        accumulated_text = ""
        tool_calls: list[ToolCall] = []
        prompt_tokens = None
        completion_tokens = None
        finished = False

        async with self._client.stream(
            "POST",
            "/api/chat",
            json=payload,
        ) as response:
            if response.status_code == 404:
                raise ProviderModelNotFoundError(provider="ollama", model=self._model)
            if response.status_code in {401, 403}:
                raise ProviderAuthError("ollama")
            if response.status_code == 429:
                retry = response.headers.get("retry-after", "")
                delay = float(retry) if retry.isdecimal() and len(retry) <= 4 else None
                raise ProviderRateLimitError("ollama", delay)
            if response.status_code in {502, 503, 504}:
                raise ProviderConnectionError(
                    "ollama", self._host, "Server temporarily unavailable"
                )
            if response.status_code != 200:
                detail = f"HTTP {response.status_code}. Check model and tool support."
                raise ProviderInvalidRequestError("ollama", detail)

            async for line in response.aiter_lines():
                if not line:
                    continue

                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ProviderInvalidRequestError("ollama", "Malformed stream") from exc
                if not isinstance(chunk, dict) or not isinstance(chunk.get("message", {}), dict):
                    raise ProviderInvalidRequestError("ollama", "Invalid message")

                # Handle error responses
                if "error" in chunk:
                    raise ProviderInvalidRequestError(
                        provider="ollama",
                        detail="Generation failed. Check the Ollama server.",
                    )

                # Extract message content
                message = chunk.get("message", {})
                content = message.get("content", "")

                if not isinstance(content, str) or (
                    message.get("tool_calls") is not None
                    and not isinstance(message["tool_calls"], list)
                ):
                    raise ProviderInvalidRequestError("ollama", "Invalid stream content")
                if content:
                    accumulated_text += content
                    stream_callback(content)

                # Extract tool calls (sent in the final chunk)
                if message.get("tool_calls"):
                    for tc_data in message["tool_calls"]:
                        func = tc_data.get("function") if isinstance(tc_data, dict) else None
                        if (
                            not isinstance(func, dict)
                            or not isinstance(func.get("name"), str)
                            or not isinstance(func.get("arguments", {}), dict)
                        ):
                            raise ProviderInvalidRequestError("ollama", "Malformed tool call")
                        tool_calls.append(
                            ToolCall.create(
                                name=func.get("name", ""),
                                arguments=func.get("arguments", {}),
                            )
                        )

                # Final chunk — extract usage stats
                if chunk.get("done") is True:
                    if chunk.get("done_reason") == "length":
                        raise ProviderInvalidRequestError(
                            "ollama", "Response cut short. Reduce the request size."
                        )
                    finished = True
                    prompt_tokens = chunk.get("prompt_eval_count")
                    completion_tokens = chunk.get("eval_count")

                    break

        if not finished or not (accumulated_text.strip() or tool_calls):
            raise ProviderInvalidRequestError("ollama", "Empty or interrupted response. Try again.")

        return ProviderResponse(
            text=accumulated_text if accumulated_text else None,
            tool_calls=tool_calls,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=(
                (prompt_tokens or 0) + (completion_tokens or 0)
                if prompt_tokens or completion_tokens
                else None
            ),
        )

    async def _chat_blocking(self, payload: dict[str, Any]) -> ProviderResponse:
        """
        Non-streaming fallback: collect all chunks internally.
        Used when no stream_callback is provided (e.g., during compaction).
        """
        return await self._chat_streaming(payload, lambda _: None)

    # ── Lifecycle ────────────────────────────────────────────

    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()

"""
Structured exception hierarchy for C3.

Design principle: Every exception carries enough context to produce
a useful error message WITHOUT catching and re-wrapping. Each exception
knows its own severity and whether it's retryable.
"""

from __future__ import annotations

from enum import Enum


class ErrorSeverity(Enum):
    """How bad is this error?"""

    WARNING = "warning"  # Non-fatal, operation can continue
    ERROR = "error"  # Operation failed, turn can continue
    FATAL = "fatal"  # Session must end


class C3Error(Exception):
    """
    Base exception for all C3 errors.

    Every C3 exception carries:
    - A human-readable message
    - Severity level
    - Whether the error is retryable
    - Optional context dict for structured logging
    """

    severity: ErrorSeverity = ErrorSeverity.ERROR
    retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        context: dict[str, object] | None = None,
    ) -> None:
        super().__init__(message)
        self.context = context or {}


# ── Provider Errors ──────────────────────────────────────────────


class ProviderError(C3Error):
    """Base for all LLM provider errors."""


class ProviderConnectionError(ProviderError):
    """Cannot reach the provider (network issue, service down)."""

    retryable = True

    def __init__(self, provider: str, host: str, cause: str) -> None:
        super().__init__(
            f"Cannot connect to {provider} at {host}: {cause}",
            context={"provider": provider, "host": host, "cause": cause},
        )


class ProviderRateLimitError(ProviderError):
    """Rate limited by the provider."""

    retryable = True

    def __init__(self, provider: str, retry_after: float | None = None) -> None:
        msg = f"Rate limited by {provider}"
        if retry_after is not None:
            msg += f" (retry after {retry_after:.1f}s)"
        super().__init__(msg, context={"provider": provider, "retry_after": retry_after})
        self.retry_after = retry_after


class ProviderAuthError(ProviderError):
    """Authentication failed (bad API key, expired token)."""

    severity = ErrorSeverity.FATAL
    retryable = False

    def __init__(self, provider: str) -> None:
        super().__init__(
            f"Authentication failed for {provider}. Check your API key.",
            context={"provider": provider},
        )


class ProviderInvalidRequestError(ProviderError):
    """The request was malformed (bad schema, unsupported feature)."""

    retryable = False

    def __init__(self, provider: str, detail: str) -> None:
        super().__init__(
            f"Invalid request to {provider}: {detail}",
            context={"provider": provider, "detail": detail},
        )


class ProviderNotConfiguredError(ProviderError):
    """Provider exists but is not configured (stub provider)."""

    severity = ErrorSeverity.FATAL
    retryable = False

    def __init__(self, provider: str) -> None:
        super().__init__(
            f"Provider '{provider}' is not configured. "
            f"Currently only 'ollama' is fully supported.",
            context={"provider": provider},
        )


class ProviderModelNotFoundError(ProviderError):
    """The requested model is not available on the provider."""

    severity = ErrorSeverity.FATAL
    retryable = False

    def __init__(self, provider: str, model: str) -> None:
        super().__init__(
            f"Model '{model}' not found on {provider}. "
            f"Run 'ollama pull {model}' to download it.",
            context={"provider": provider, "model": model},
        )


# ── Tool Errors ──────────────────────────────────────────────────


class ToolError(C3Error):
    """Base for all tool execution errors."""

    def __init__(self, tool_name: str, message: str, **kwargs: object) -> None:
        super().__init__(f"Tool '{tool_name}': {message}", **kwargs)  # type: ignore[arg-type]
        self.tool_name = tool_name


class ToolNotFoundError(ToolError):
    """Requested tool does not exist in the registry."""

    def __init__(self, tool_name: str) -> None:
        super().__init__(tool_name, f"Tool '{tool_name}' not found in registry")


class ToolValidationError(ToolError):
    """Tool parameters failed schema validation."""

    def __init__(self, tool_name: str, detail: str) -> None:
        super().__init__(tool_name, f"Invalid parameters: {detail}")


class ToolExecutionError(ToolError):
    """Tool execution failed at runtime."""

    def __init__(self, tool_name: str, cause: str) -> None:
        super().__init__(tool_name, f"Execution failed: {cause}")


class ToolTimeoutError(ToolError):
    """Tool execution exceeded its timeout."""

    def __init__(self, tool_name: str, timeout: float) -> None:
        super().__init__(tool_name, f"Timed out after {timeout:.1f}s")


# ── Permission Errors ────────────────────────────────────────────


class PermissionDeniedError(C3Error):
    """User denied permission for a tool call."""

    severity = ErrorSeverity.WARNING
    retryable = False

    def __init__(self, tool_name: str) -> None:
        super().__init__(
            f"Permission denied for tool '{tool_name}'",
            context={"tool_name": tool_name},
        )


# ── Security Errors ──────────────────────────────────────────────


class SecurityError(C3Error):
    """A security violation was detected (path traversal, injection, etc)."""

    severity = ErrorSeverity.ERROR
    retryable = False


# ── Config Errors ────────────────────────────────────────────────


class ConfigError(C3Error):
    """Configuration is invalid or missing."""

    severity = ErrorSeverity.FATAL
    retryable = False


# ── Engine Errors ────────────────────────────────────────────────


class EngineStateError(C3Error):
    """Illegal state transition in the engine state machine."""

    severity = ErrorSeverity.FATAL
    retryable = False


class ContextOverflowError(C3Error):
    """Context window is full even after compaction."""

    severity = ErrorSeverity.ERROR
    retryable = False

"""
Provider registry — maps provider names to their classes.

Adding a new provider:
1. Create a new file in c3/providers/ implementing BaseProvider
2. Add it to the PROVIDERS dict below
3. Done. No other changes needed anywhere.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from c3.core.errors import ConfigError

if TYPE_CHECKING:
    from c3.config.settings import C3Settings
    from c3.providers.base import BaseProvider


def create_provider(settings: C3Settings) -> BaseProvider:
    """
    Factory function: create the appropriate provider based on settings.

    Args:
        settings: The application settings containing provider config.

    Returns:
        A configured BaseProvider instance.

    Raises:
        ConfigError: If the provider name is unknown.
    """
    provider_name = settings.provider.lower()

    if provider_name == "ollama":
        from c3.providers.ollama import OllamaProvider

        return OllamaProvider(
            model=settings.model,
            host=settings.ollama_host,
            context_window=settings.max_context_tokens,
            api_key=settings.ollama_api_key,
            max_output_tokens=settings.max_output_tokens,
            thinking=settings.thinking,
        )

    elif provider_name == "anthropic":
        from c3.providers.anthropic import AnthropicProvider

        return AnthropicProvider(settings=settings)

    elif provider_name == "openai_compat":
        from c3.providers.openai_compat import OpenAICompatProvider

        return OpenAICompatProvider(settings=settings)

    else:
        raise ConfigError(
            f"Unknown provider: '{provider_name}'. "
            f"Available providers: ollama, anthropic, openai_compat"
        )


def get_available_providers() -> list[str]:
    """List all registered provider names."""
    return ["ollama", "anthropic", "openai_compat"]

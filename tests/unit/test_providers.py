from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from c3.config.settings import C3Settings
from c3.providers.ollama import OllamaProvider
from c3.providers.registry import create_provider


def test_ollama_provider_init_without_key() -> None:
    """Test that OllamaProvider initializes without Authorization header by default."""
    provider = OllamaProvider(
        model="gpt-oss:20b-cloud",
        host="https://api.cloud-ollama.com",
    )
    assert provider.model_name == "gpt-oss:20b-cloud"
    assert "Authorization" not in provider._client.headers


def test_ollama_provider_init_with_key() -> None:
    """Test that OllamaProvider initializes with Authorization header when API key is provided."""
    provider = OllamaProvider(
        model="gpt-oss:20b-cloud",
        host="https://api.cloud-ollama.com",
        api_key="test-secret-key",
    )
    assert provider.model_name == "gpt-oss:20b-cloud"
    assert provider._client.headers["Authorization"] == "Bearer test-secret-key"


@pytest.mark.asyncio
async def test_ollama_provider_health_check_local_success() -> None:
    """Test health check when local Ollama returns 200 with matching model name."""
    provider = OllamaProvider(
        model="qwen2.5-coder",
        host="http://localhost:11434",
    )

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "models": [{"name": "qwen2.5-coder:latest"}, {"name": "llama3"}]
    }

    with patch.object(provider._client, "get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response
        result = await provider.health_check()
        assert result is True
        mock_get.assert_called_once_with("/api/tags")


@pytest.mark.asyncio
async def test_ollama_provider_health_check_local_missing_model() -> None:
    """Test health check when local Ollama returns 200 but model is missing."""
    provider = OllamaProvider(
        model="qwen2.5-coder",
        host="http://localhost:11434",
    )

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "models": [{"name": "llama3"}]
    }

    with patch.object(provider._client, "get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response
        result = await provider.health_check()
        assert result is False


@pytest.mark.asyncio
async def test_ollama_provider_health_check_cloud_success() -> None:
    """Test health check when cloud provider with key returns 200 on tags but doesn't list the model."""
    provider = OllamaProvider(
        model="gpt-oss:20b-cloud",
        host="https://api.cloud-ollama.com",
        api_key="test-secret-key",
    )

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "models": []  # Empty or model lists not exposed/filtered
    }

    with patch.object(provider._client, "get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response
        result = await provider.health_check()
        assert result is True
        mock_get.assert_called_once_with("/api/tags")


@pytest.mark.asyncio
async def test_ollama_provider_health_check_cloud_fallback() -> None:
    """Test health check cloud fallback when tags fails with 404 but root endpoint is reachable."""
    provider = OllamaProvider(
        model="gpt-oss:20b-cloud",
        host="https://api.cloud-ollama.com",
        api_key="test-secret-key",
    )

    mock_tags_response = MagicMock()
    mock_tags_response.status_code = 404

    mock_root_response = MagicMock()
    mock_root_response.status_code = 200

    def mock_get_side_effect(url: str, *args, **kwargs):
        if url == "/api/tags":
            return mock_tags_response
        elif url == "/":
            return mock_root_response
        raise ValueError(f"Unexpected URL: {url}")

    with patch.object(provider._client, "get", new_callable=AsyncMock) as mock_get:
        mock_get.side_effect = mock_get_side_effect
        result = await provider.health_check()
        assert result is True
        assert mock_get.call_count == 2


def test_registry_create_ollama_provider_with_key() -> None:
    """Test that registry factory successfully propagates the API key to OllamaProvider."""
    settings = C3Settings(
        provider="ollama",
        model="gpt-oss:20b-cloud",
        ollama_host="https://api.cloud-ollama.com",
        ollama_api_key="my-key-123",
    )
    provider = create_provider(settings)
    assert isinstance(provider, OllamaProvider)
    assert provider.model_name == "gpt-oss:20b-cloud"
    assert provider._client.headers["Authorization"] == "Bearer my-key-123"

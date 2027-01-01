"""Terminal views for connection checks, model choice and the current folder."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

import httpx
from rich.panel import Panel
from rich.text import Text

from c3 import __version__
from c3.providers.ollama import OllamaProvider

if TYPE_CHECKING:
    from rich.console import Console

    from c3.providers.base import BaseProvider


@dataclass(frozen=True)
class Connection:
    label: str
    ready: bool
    hint: str = ""
    models: tuple[str, ...] = ()


async def inspect_provider(provider: BaseProvider) -> Connection:
    """Inspect the configured host without downloading or selecting a model."""
    try:
        async with asyncio.timeout(5):
            if not isinstance(provider, OllamaProvider) or not provider.is_local:
                if await provider.health_check():
                    return Connection("Server reachable", True, "Using your configured provider.")
                return Connection(
                    "Unavailable", False, "Check the provider address and credentials."
                )
            models = tuple(sorted(await provider.installed_models()))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403):
            return Connection("Access denied", False, "Check your Ollama credentials.")
        return Connection("Server error", False, "Check the Ollama address, then run /status.")
    except (TimeoutError, httpx.TransportError):
        return Connection(
            "Offline",
            False,
            "Start Ollama with ollama serve in another terminal, then run /status.\nNew to Ollama? Install it from ollama.com/download.",
        )
    except (ValueError, KeyError, TypeError):
        return Connection("Unexpected response", False, "Check that the server is running Ollama.")
    if not models:
        return Connection(
            "No local models",
            False,
            "Install a tool-capable model in another terminal, then run /models.\n"
            "Example  ollama pull qwen3:0.6b",
        )
    if provider.model_name not in models and provider.model_name + ":latest" not in models:
        return Connection(
            "Model unavailable", False, "Use /models to choose an installed model.", models
        )
    return Connection("Ready", True, models=models)


def session_panel(
    console: Console, folder: str, model: str, provider: str, mode: str, state: Connection
) -> None:
    body = Text()
    body.append("C3", "brand")
    body.append(f"  v{__version__}   /   ", "dim")
    body.append(folder, "bold")
    body.append("\n\n")
    body.append(state.label, "success" if state.ready else "warning")
    body.append(f"   {model}  ·  {provider}")
    modes = {
        "ask_always": "Ask before reads",
        "tiered": "Reads approved",
        "allow_list": "Selected reads approved",
    }
    body.append("\n" + modes.get(mode, "Ask before reads") + "  ·  Review every edit", "dim")
    if state.hint:
        body.append("\n\n" + state.hint, "warning" if not state.ready else "dim")
    console.print(Panel(body, padding=(0, 1), border_style="border", width=min(78, console.width)))
    console.print(
        "[brand.secondary]/models[/]  Choose model    [brand.secondary]/help[/]  Commands    "
        "[brand.secondary]/q[/]  Quit",
        highlight=False,
    )


def model_list(console: Console, models: tuple[str, ...], active: str) -> None:
    console.print("\n[bold]Installed models[/]")
    for number, model in enumerate(models, 1):
        row = Text(f"  {number:>2}  ", style="brand.secondary")
        row.append(model, "default")
        if model in (active, active + ":latest"):
            row.append("  · active", "success")
        console.print(row)
    console.print("Use /model 1 or /model NAME for this session.", style="dim")

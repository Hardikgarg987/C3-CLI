"""
Input handler — parses user input and detects slash commands.

Separates user text input from slash commands (/help, /compact, etc).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class InputType(Enum):
    """The type of user input."""

    TEXT = "text"  # Normal text message for the LLM
    COMMAND = "command"  # Slash command
    EMPTY = "empty"  # Empty input (just pressed Enter)


@dataclass
class ParsedInput:
    """Result of parsing user input."""

    input_type: InputType
    content: str  # The text content or command name
    args: list[str]  # Command arguments (for slash commands)


# ── Slash Command Definitions ────────────────────────────────────

COMMANDS: dict[str, str] = {
    "/status": "Check the connection and current folder",
    "/models": "List installed local models",
    "/help": "Show available commands",
    "/compact": "Manually trigger conversation compaction",
    "/clear": "Clear conversation history (keeps system prompt)",
    "/model": "Switch with /model NAME or /model 1 after /models",
    "/context": "Show context window usage",
    "/quit": "Exit C3",
}

ALIASES = {
    "/?": "/help",
    "/h": "/help",
    "/m": "/model",
    "/s": "/status",
    "/q": "/quit",
    "/exit": "/quit",
}


def parse_input(raw: str) -> ParsedInput:
    """
    Parse raw user input into a structured ParsedInput.

    Rules:
    - Empty or whitespace-only → EMPTY
    - Starts with "/" → COMMAND (with optional args)
    - Everything else → TEXT (for the LLM)
    """
    stripped = raw.strip()

    if not stripped:
        return ParsedInput(input_type=InputType.EMPTY, content="", args=[])

    if stripped.startswith("/"):
        parts = stripped.split(maxsplit=1)
        command = parts[0].lower()
        command = ALIASES.get(command, command)
        args = parts[1].split() if len(parts) > 1 else []
        return ParsedInput(input_type=InputType.COMMAND, content=command, args=args)

    return ParsedInput(input_type=InputType.TEXT, content=stripped, args=[])


def get_help_text() -> str:
    """Generate the help text showing all available commands."""
    lines = ["[bold]Available commands:[/bold]\n"]
    for cmd, desc in COMMANDS.items():
        lines.append(f"  [key]{cmd:<12}[/key] [dim]{desc}[/dim]")
    lines.append("")
    lines.append(
        "[brand.secondary]/?[/] help   [brand.secondary]/m[/] model   "
        "[brand.secondary]/s[/] status   [brand.secondary]/q[/] quit"
    )
    lines.append("[dim]Ctrl+C stops a turn. Press Enter to decline a file request.[/dim]")
    return "\n".join(lines)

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
    "/help": "Show available commands",
    "/compact": "Manually trigger conversation compaction",
    "/clear": "Clear conversation history (keeps system prompt)",
    "/model": "Show the model or switch with /model NAME (installed local models only)",
    "/context": "Show context window usage",
    "/quit": "Exit C3",
    "/exit": "Exit C3",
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
        args = parts[1].split() if len(parts) > 1 else []
        return ParsedInput(input_type=InputType.COMMAND, content=command, args=args)

    return ParsedInput(input_type=InputType.TEXT, content=stripped, args=[])


def get_help_text() -> str:
    """Generate the help text showing all available commands."""
    lines = ["[bold]Available commands:[/bold]\n"]
    for cmd, desc in COMMANDS.items():
        lines.append(f"  [key]{cmd:<12}[/key] [dim]{desc}[/dim]")
    lines.append("")
    lines.append("[dim]Type any other text to chat with the AI.[/dim]")
    return "\n".join(lines)

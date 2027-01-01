"""
Renderer — formats and displays engine output in the terminal.

The renderer subscribes to engine events and translates them into
Rich console output. It's the bridge between the event bus and
the terminal.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.panel import Panel

from c3.cli.theme import C3_THEME
from c3.core.events import EngineEvent, EventBus

if TYPE_CHECKING:
    from rich.status import Status

logger = logging.getLogger(__name__)


class Renderer:
    """
    Renders engine events to the terminal using Rich.

    Subscribes to the EventBus and displays:
    - Streaming LLM text (token by token)
    - Tool execution status (spinners, results)
    - Errors and warnings
    - Context usage updates
    """

    def __init__(self, event_bus: EventBus, console: Console | None = None) -> None:
        self._console = console or Console(theme=C3_THEME)
        self._event_bus = event_bus

        # Streaming state
        self._streaming_text = ""
        self._waiting: Status | None = None

        # Subscribe to events
        self._subscribe()

    def _subscribe(self) -> None:
        """Subscribe to all relevant engine events."""
        self._event_bus.subscribe(EngineEvent.LLM_STREAM_START, self._on_stream_start)
        self._event_bus.subscribe(EngineEvent.LLM_STREAM_TOKEN, self._on_stream_token)
        self._event_bus.subscribe(EngineEvent.LLM_STREAM_END, self._on_stream_end)
        self._event_bus.subscribe(EngineEvent.TOOL_EXEC_START, self._on_tool_start)
        self._event_bus.subscribe(EngineEvent.TOOL_EXEC_COMPLETE, self._on_tool_complete)
        self._event_bus.subscribe(EngineEvent.TOOL_EXEC_ERROR, self._on_tool_error)
        self._event_bus.subscribe(EngineEvent.TOOL_PERMISSION_DENIED, self._on_tool_denied)
        self._event_bus.subscribe(EngineEvent.COMPACTION_START, self._on_compaction_start)
        self._event_bus.subscribe(EngineEvent.COMPACTION_COMPLETE, self._on_compaction_complete)
        self._event_bus.subscribe(EngineEvent.TURN_ERROR, self._on_turn_error)
        self._event_bus.subscribe(EngineEvent.TURN_BUDGET_WARNING, self._on_budget_warning)
        self._event_bus.subscribe(EngineEvent.TURN_COMPLETE, self._on_turn_complete)
        self._event_bus.subscribe(EngineEvent.INTERRUPT, self._on_interrupt)

    # ── Streaming Handlers ───────────────────────────────────

    def _stop_waiting(self) -> None:
        if self._waiting:
            self._waiting.stop()
            self._waiting = None

    def _on_stream_start(self, _data: Any) -> None:
        """LLM started generating a response."""
        self._streaming_text = ""
        self._stop_waiting()
        if self._console.is_terminal:
            self._waiting = self._console.status("Waiting for model  ·  Ctrl+C to stop")
            self._waiting.start()

    def _on_stream_token(self, data: Any) -> None:
        """Received a streaming token from the LLM."""
        token = data.get("token", "") if data else ""
        self._stop_waiting()
        if token and not self._streaming_text:
            self._console.print("C3", style="brand")
        token = "".join(c for c in token if c.isprintable() or c in "\n\t")
        self._streaming_text += token
        # Print token directly for real-time streaming
        self._console.print(token, end="", highlight=False, markup=False, emoji=False)

    def _on_stream_end(self, data: Any) -> None:
        """LLM finished generating."""
        self._stop_waiting()
        if self._streaming_text:
            # Print a newline after streaming
            self._console.print()
            self._streaming_text = ""

    # ── Tool Execution Handlers ──────────────────────────────

    def _on_tool_start(self, data: Any) -> None:
        """A tool started executing."""
        tool_name = data.get("tool_name", "?") if data else "?"
        self._console.print(f"  Running {tool_name}…", style="dim", markup=False)

    def _on_tool_complete(self, data: Any) -> None:
        """A tool finished executing."""
        tool_name = data.get("tool_name", "?") if data else "?"
        self._console.print(f"  Done  ·  {tool_name}", style="success", markup=False)

    def _on_tool_error(self, data: Any) -> None:
        """A tool encountered an error."""
        tool_name = data.get("tool_name", "?") if data else "?"
        error = data.get("error", "Unknown error") if data else "Unknown error"
        self._console.print(
            f"  [error]✗ {escape(str(tool_name))}[/error] [dim]{escape(str(error))}[/dim]"
        )

    def _on_tool_denied(self, data: Any) -> None:
        """User denied permission for a tool."""
        tool_name = data.get("tool_name", "?") if data else "?"
        if tool_name in {"file_write", "file_edit"}:
            self._console.print(
                "Write declined. That change was not applied. Turn stopped.", style="warning"
            )
            return
        self._console.print(f"  [warning]⊘ {tool_name}[/warning] [dim]permission denied[/dim]")

    # ── Context Management Handlers ──────────────────────────

    def _on_compaction_start(self, _data: Any) -> None:
        """Context compaction started."""
        self._console.print("\n[info]Summarizing earlier messages…[/info]")

    def _on_compaction_complete(self, data: Any) -> None:
        """Context compaction finished."""
        if data:
            if not data.get("messages_removed"):
                self._console.print("No summary created. Conversation unchanged.")
                return
            savings = data.get("savings_pct", 0)
            self._console.print(
                f"[success]✓ Compaction complete[/success] [dim]({savings:.1f}% savings)[/dim]\n"
            )

    # ── Turn Lifecycle Handlers ──────────────────────────────

    def _on_turn_error(self, data: Any) -> None:
        """An error occurred during the turn."""
        self._on_stream_end(None)
        if data:
            error = data.get("error", "Unknown error")
            retryable = data.get("retryable", False)
            if retryable:
                self._console.print(f"[warning]⚠ {escape(str(error))}[/warning]")
            else:
                self._console.print(f"[error]✗ {escape(str(error))}[/error]")

    def _on_budget_warning(self, data: Any) -> None:
        """Turn budget is exhausted."""
        self._console.print(
            "\n[warning]⚠ Turn budget exhausted[/warning] "
            "[dim](too many tool calls or LLM rounds)[/dim]\n"
        )

    def _on_turn_complete(self, data: Any) -> None:
        """Turn finished — show stats."""
        self._on_stream_end(None)
        if data:
            tool_calls = data.get("tool_calls", 0)
            elapsed = data.get("elapsed_seconds", 0)
            if tool_calls > 0:
                self._console.print(f"\n[dim]Tools used  {tool_calls}   ·   {elapsed:.1f}s[/dim]\n")

    def _on_interrupt(self, _data: Any) -> None:
        """User interrupted the turn."""
        self._on_stream_end(None)
        self._console.print("\n[warning]⚠ Interrupted[/warning]")

    # ── Direct Rendering Methods ─────────────────────────────

    def render_markdown(self, text: str) -> None:
        """Render markdown text to the console."""
        self._console.print(Markdown(text))

    def render_error(self, message: str) -> None:
        """Render an error message."""
        self._console.print(f"[error]Error:[/error] {message}")

    def render_info(self, message: str) -> None:
        """Render an info message."""
        self._console.print(f"[info]{message}[/info]")

    def render_panel(self, content: str, title: str = "", style: str = "border") -> None:
        """Render a bordered panel."""
        self._console.print(Panel(content, title=title, border_style=style))

    @property
    def console(self) -> Console:
        """Access the underlying Rich console."""
        return self._console

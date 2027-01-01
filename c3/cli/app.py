"""
C3 Application — the main CLI application that ties everything together.

This is the top-level orchestrator that:
1. Initializes all subsystems (config → provider → tools → engine)
2. Runs the REPL loop (prompt → engine → render)
3. Handles slash commands
4. Manages the session lifecycle
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TYPE_CHECKING

from rich.console import Console

from c3.cli.input_handler import InputType, get_help_text, parse_input
from c3.cli.renderer import Renderer
from c3.cli.session import Connection, inspect_provider, model_list, session_panel
from c3.cli.theme import C3_THEME, GOODBYE_TEXT
from c3.config.loader import load_settings
from c3.context.manager import ContextManager
from c3.context.project_memory import build_system_prompt, load_project_memory
from c3.core.conversation import Conversation
from c3.core.engine import AgentEngine
from c3.core.errors import ProviderError
from c3.core.events import EventBus
from c3.permissions.manager import PermissionManager
from c3.permissions.policy import PermissionPolicy
from c3.providers.ollama import OllamaProvider
from c3.providers.registry import create_provider
from c3.tools.registry import create_default_registry

if TYPE_CHECKING:
    from c3.config.settings import C3Settings

logger = logging.getLogger(__name__)


class C3App:
    """
    The main C3 application.

    Initializes all subsystems, runs the REPL, and manages
    the session lifecycle.
    """

    def __init__(self) -> None:
        self._console = Console(theme=C3_THEME)
        self._project_root = Path.cwd()
        self._connection: Connection | None = None
        self._listed: tuple[str, ...] = ()

        # These are initialized in _setup()
        self._settings: C3Settings | None = None
        self._engine: AgentEngine | None = None
        self._renderer: Renderer | None = None
        self._event_bus: EventBus | None = None

        # Interrupt handling
        self._interrupt_count = 0
        self._last_interrupt_time = 0.0
        self._log_handler: logging.Handler | None = None

    async def run(self) -> None:
        """Main entry point — setup, welcome, then REPL loop."""
        try:
            await self._setup()
            await self._repl_loop()
        except KeyboardInterrupt:
            pass
        finally:
            await self._shutdown()

    # ── Setup ────────────────────────────────────────────────

    async def _setup(self) -> None:
        """Initialize all subsystems."""
        # Load config
        self._settings = load_settings(project_root=self._project_root)

        # Setup logging
        self._setup_logging()

        # Create event bus (first — everything else uses it)
        self._event_bus = EventBus()

        # Create provider
        provider = create_provider(self._settings)

        # Health check
        with self._console.status("Checking model availability…", spinner="dots"):
            self._connection = await inspect_provider(provider)
        self._show_welcome()
        if self._connection.ready:
            self._console.print("Try  Explain the structure of this folder.", style="dim")

        tool_registry = create_default_registry()

        # Create permission system
        policy = PermissionPolicy(
            mode=self._settings.permission_mode, read_allow_list=self._settings.read_allow_list
        )
        permission_manager = PermissionManager(
            policy=policy,
            console=self._console,
        )

        # Create context manager
        context_manager = ContextManager(self._settings)

        # Create the engine
        self._engine = AgentEngine(
            provider=provider,
            tool_registry=tool_registry,
            permission_manager=permission_manager,
            context_manager=context_manager,
            event_bus=self._event_bus,
            settings=self._settings,
        )

        # Initialize conversation with system prompt
        project_memory = None
        memory = load_project_memory(self._project_root, self._settings.project_memory_file)
        if memory:
            self._console.print(
                f"Project instructions found in {self._settings.project_memory_file}. "
                "Only include instructions you trust.",
                markup=False,
            )
            try:
                if input(
                    "Include project instructions in this session? [y/N] "
                ).strip().lower() in {"y", "yes"}:
                    project_memory = memory
            except (EOFError, KeyboardInterrupt):
                pass
        system_prompt = build_system_prompt(
            project_memory=project_memory,
            project_root=self._project_root,
        )
        conversation = Conversation(system_prompt=system_prompt)
        self._engine.set_conversation(conversation)

        # Create renderer (subscribes to events)
        self._renderer = Renderer(self._event_bus, self._console)

        # Setup interrupt handler
        self._setup_interrupt_handler()

        logger.info(
            "C3 initialized: provider=%s, model=%s, tools=%s",
            self._settings.provider,
            self._settings.model,
            tool_registry.tool_names,
        )

    def _setup_logging(self) -> None:
        """Configure logging based on settings."""
        assert self._settings is not None

        root_logger = logging.getLogger("c3")
        root_logger.propagate = False
        if not self._settings.debug_logging:
            self._log_handler = logging.NullHandler()
            root_logger.addHandler(self._log_handler)
            return

        class MetadataOnly(logging.Formatter):
            def format(self, record: logging.LogRecord) -> str:
                return f"{self.formatTime(record)} {record.levelname} {record.name}:{record.lineno}"

        log_dir = self._settings.log_dir
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            log_dir / "c3.log", maxBytes=512_000, backupCount=2, encoding="utf-8"
        )
        handler.setFormatter(MetadataOnly())
        root_logger.setLevel(logging.DEBUG)
        self._log_handler = handler
        root_logger.addHandler(handler)

    def _setup_interrupt_handler(self) -> None:
        """
        Setup Ctrl+C handler.

        First Ctrl+C: graceful interrupt (stop current tool)
        Second Ctrl+C within 2s: force stop
        Third Ctrl+C: exit
        """

        def handler(sig: int, frame: object) -> None:
            now = time.monotonic()
            if now - self._last_interrupt_time < 2.0:
                self._interrupt_count += 1
            else:
                self._interrupt_count = 1
            self._last_interrupt_time = now

            if self._engine and self._engine.current_turn and self._interrupt_count == 1:
                self._console.print(
                    "Stopping turn. If a permission prompt is open, enter n to finish."
                )
            if self._interrupt_count >= 3:
                self._console.print("\n[dim]Force exiting...[/dim]")
                sys.exit(130)
            elif self._interrupt_count == 2:
                self._console.print("\n[warning]Force stopping turn...[/warning]")
                if self._engine:
                    self._engine.interrupt()
            else:
                if self._engine:
                    self._engine.interrupt()

        signal.signal(signal.SIGINT, handler)

    # ── Welcome ──────────────────────────────────────────────

    def _show_welcome(self) -> None:
        """Display the welcome banner."""
        assert self._settings is not None

        assert self._connection is not None
        session_panel(
            self._console,
            self._project_root.name or str(self._project_root),
            self._settings.model,
            self._settings.provider,
            self._settings.permission_mode,
            self._connection,
        )

    async def _refresh(self) -> Connection:
        assert self._engine is not None
        with self._console.status("Checking model availability…"):
            self._connection = await inspect_provider(self._engine._provider)
        return self._connection

    # ── REPL Loop ────────────────────────────────────────────

    async def _repl_loop(self) -> None:
        """The main read-eval-print loop."""
        assert self._engine is not None
        assert self._settings is not None

        while True:
            try:
                # Get user input
                raw_input = await asyncio.get_event_loop().run_in_executor(None, self._get_input)

                # Parse input
                parsed = parse_input(raw_input)

                if parsed.input_type == InputType.EMPTY:
                    continue

                elif parsed.input_type == InputType.COMMAND:
                    should_quit = await self._handle_command(parsed.content, parsed.args)
                    if should_quit:
                        break

                elif parsed.input_type == InputType.TEXT:
                    if (
                        self._connection
                        and not self._connection.ready
                        and not (await self._refresh()).ready
                    ):
                        self._show_welcome()
                        self._console.print("Request not sent. Retry when ready.", style="warning")
                        continue
                    # Reset interrupt count for new turns
                    self._interrupt_count = 0
                    # Run the engine
                    await self._engine.run_turn(parsed.content)

            except ProviderError as exc:
                self._connection = Connection("Check connection", False)
                self._console.print(str(exc), style="error", markup=False)
                self._console.print(
                    "Use /status to check the connection or /models to switch.", style="dim"
                )
            except EOFError:
                break
            except KeyboardInterrupt:
                # Handled by signal handler, but just in case
                continue

    def _get_input(self) -> str:
        """Get user input with a styled prompt."""
        try:
            return input("\n> ")
        except (EOFError, KeyboardInterrupt):
            raise

    # ── Command Handling ─────────────────────────────────────

    async def _handle_command(self, command: str, args: list[str]) -> bool:
        """
        Handle a slash command.

        Returns True if the app should quit.
        """
        assert self._engine is not None
        assert self._settings is not None

        if command in ("/quit", "/exit"):
            return True

        elif command == "/help":
            self._console.print(get_help_text())

        elif command == "/compact":
            self._console.print("Summarizing earlier messages…", style="dim")
            result = await self._engine._context.compact(
                conversation=self._engine.conversation,
                provider=self._engine._provider,
            )
            if not result.messages_removed:
                self._console.print("No summary created. Conversation unchanged.")
                return False
            self._console.print(
                f"[success]✓ Compacted:[/success] "
                f"{result.messages_removed} messages → 1 summary "
                f"({result.savings_percentage:.1f}% savings)"
            )

        elif command == "/clear":
            self._engine.conversation.clear()
            self._console.print(
                "Conversation cleared. Project instructions and permissions are unchanged."
            )

        elif command == "/context":
            usage = self._engine._context.get_usage(self._engine.conversation)
            msg_count = self._engine.conversation.message_count
            self._console.print(
                f"[info]Context usage:[/info] "
                f"{usage.used_tokens:,}/{usage.max_tokens:,} tokens "
                f"({usage.percentage:.1%}) · "
                f"{msg_count} messages"
            )

        elif command == "/status":
            await self._refresh()
            self._show_welcome()
            self._console.print(str(self._project_root), markup=False, highlight=False)

        elif command == "/models":
            state = await self._refresh()
            self._listed = state.models
            if self._listed:
                model_list(self._console, self._listed, self._settings.model)
            else:
                self._show_welcome()
                if state.ready:
                    self._console.print("Model selection requires a local Ollama server.")

        elif command == "/model":
            if not args:
                self._console.print(
                    f"Model  {self._settings.model} via {self._settings.provider}", markup=False
                )
                return False
            name = args[0]
            if name.isascii() and name.isdigit():
                index = int(name) if len(name) <= 6 else 0
                if not 1 <= index <= len(self._listed):
                    self._console.print("Run /models and choose a listed number.", style="warning")
                    return False
                name = self._listed[index - 1]
            provider = self._engine._provider
            if (
                len(args) == 1
                and isinstance(provider, OllamaProvider)
                and await provider.select_local(name)
            ):
                self._settings = self._settings.model_copy(update={"model": name})
                self._connection = Connection("Ready", True)
                self._console.print(
                    f"Switched to {name} for this session.", markup=False, style="success"
                )
            else:
                self._console.print(
                    "Model unchanged. Use /models to check local availability.", style="warning"
                )

        else:
            self._console.print(
                f"Unknown command {command}. Type /help for commands.",
                style="warning",
                markup=False,
            )

        return False

    # ── Shutdown ─────────────────────────────────────────────

    async def _shutdown(self) -> None:
        """Clean shutdown — close connections, save state."""
        self._console.print(GOODBYE_TEXT)

        # Close the provider's HTTP client
        if self._engine and hasattr(self._engine._provider, "close"):
            await self._engine._provider.close()

        logger.info("C3 shutdown complete")
        if self._log_handler:
            logging.getLogger("c3").removeHandler(self._log_handler)
            self._log_handler.close()

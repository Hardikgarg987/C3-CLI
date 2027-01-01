"""
Permission manager — the user-facing permission prompt system.

This is the bridge between the engine (which needs permission decisions)
and the user (who grants or denies them). It uses Rich to render
clear, informative permission prompts in the terminal.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from c3.permissions.types import PermissionDecision, PermissionLevel

if TYPE_CHECKING:
    from c3.permissions.policy import PermissionPolicy
    from c3.tools.base import BaseTool

logger = logging.getLogger(__name__)


class PermissionManager:
    """
    Manages permission requests for tool execution.

    Workflow:
    1. Engine calls check() before executing a tool
    2. Manager consults the policy to decide if we need to ask
    3. If yes, prompts the user with a Rich panel
    4. Returns the user's decision
    """

    def __init__(
        self,
        policy: PermissionPolicy,
        console: Console | None = None,
    ) -> None:
        self._policy = policy
        self._console = console or Console()

    async def check(
        self,
        tool: BaseTool,
        params: dict[str, Any],
    ) -> PermissionDecision:
        """
        Check if a tool call is permitted.

        Args:
            tool: The tool being called.
            params: The parameters for the tool call.

        Returns:
            PermissionDecision (ALLOW, DENY, or ALLOW_SESSION).
        """
        # Check policy first — maybe we don't need to ask
        if tool.name not in {"file_write", "file_edit"} and not self._policy.should_ask(tool.name, tool.permission_level):
            return PermissionDecision.ALLOW

        # We need to ask the user
        decision = await self._prompt_user(tool, params)

        # Record session override if applicable
        if decision == PermissionDecision.ALLOW_SESSION:
            self._policy.record_session_override(tool.name, decision)

        return decision

    async def _prompt_user(
        self,
        tool: BaseTool,
        params: dict[str, Any],
    ) -> PermissionDecision:
        """
        Display a permission prompt and wait for user input.

        The prompt shows:
        - Tool name
        - What it will do (human-readable description)
        - The options: [y]es, [n]o, [a]lways (for this session)
        """
        # Build the description
        action_desc = tool.describe_action(params)

        # Determine border color based on permission level
        border_style = {
            PermissionLevel.READ_ONLY: "cyan",
            PermissionLevel.REQUIRES_APPROVAL: "yellow",
            PermissionLevel.DANGEROUS: "red",
        }.get(tool.permission_level, "yellow")

        # Build the prompt content
        content = Text()
        content.append("Tool: ", style="bold")
        content.append(tool.name, style="bold cyan")
        content.append("\n")
        content.append("Action: ", style="bold")
        def visible(value: str) -> str:
            return "".join(c if c.isprintable() or c == "\n" else ascii(c)[1:-1] for c in value)
        content.append(visible(action_desc), style="white")
        if "_preview" in params:
            content.append("\n\n" + visible(params["_preview"]))
        read_only = tool.name in {"file_read", "directory_list", "grep_search"}
        content.append("\n\n")
        content.append("Allow? ", style="bold")
        content.append("[y]es  [n]o" + ("  [a]lways (session)" if read_only else ""), style="dim")

        panel = Panel(
            content,
            title="🔐 Permission Request",
            border_style=border_style,
            padding=(0, 1),
        )

        self._console.print(panel)

        # Get user input — run in executor to avoid blocking the event loop
        decision = await asyncio.get_event_loop().run_in_executor(
            None, self._get_user_input, read_only
        )

        return decision

    def _get_user_input(self, read_only: bool) -> PermissionDecision:
        """
        Synchronous user input handler.

        Runs in a thread executor to avoid blocking async operations.
        """
        while True:
            try:
                response = input("  > ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                return PermissionDecision.DENY

            if response in ("y", "yes"):
                return PermissionDecision.ALLOW
            elif response in ("n", "no"):
                return PermissionDecision.DENY
            elif read_only and response in ("a", "always"):
                return PermissionDecision.ALLOW_SESSION
            else:
                self._console.print(
                    "  [dim]Please choose one of the displayed options.[/dim]"
                )

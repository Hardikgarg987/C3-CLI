"""
Permission policy — rules for when to ask permission.

The policy determines whether a given tool call needs user approval
based on the permission mode, tool type, and session history.
"""

from __future__ import annotations

import logging

from c3.permissions.types import PermissionDecision, PermissionLevel

logger = logging.getLogger(__name__)


class PermissionPolicy:
    """
    Determines whether a tool call requires user permission.

    Policies:
    - ask_always: Every tool call requires explicit approval (V1 default)
    - tiered: Auto-approve reads, ask for writes
    - allow_list: Allow specific read tools selected in the user configuration
    """

    def __init__(self, mode: str = "ask_always", read_allow_list: str = "") -> None:
        self._approved_reads = {name.strip() for name in read_allow_list.split(",")}
        self._mode = mode
        # Session-level overrides (tool_name → decision)
        self._session_overrides: dict[str, PermissionDecision] = {}

    def should_ask(self, tool_name: str, permission_level: PermissionLevel) -> bool:
        """
        Determine if we need to ask the user for permission.

        Returns:
            True if we should prompt the user, False if auto-approved.
        """
        if permission_level != PermissionLevel.READ_ONLY:
            return True
        # Check session overrides first
        if tool_name in self._session_overrides:
            override = self._session_overrides[tool_name]
            if override == PermissionDecision.ALLOW_SESSION:
                logger.debug(
                    "Tool '%s' auto-approved (session override)", tool_name
                )
                return False

        if self._mode == "ask_always":
            return True

        elif self._mode == "tiered":
            # Auto-approve read-only tools
            return permission_level != PermissionLevel.READ_ONLY

        elif self._mode == "allow_list":
            return tool_name not in self._approved_reads

        # Unknown mode — fail safe by asking
        return True

    def record_session_override(
        self, tool_name: str, decision: PermissionDecision
    ) -> None:
        """
        Record a session-level permission override.

        Called when the user chooses "allow for session" (ALLOW_SESSION).
        """
        if decision in (PermissionDecision.ALLOW_SESSION, PermissionDecision.ALLOW_ALWAYS):
            self._session_overrides[tool_name] = decision
            logger.info(
                "Permission override recorded: %s → %s", tool_name, decision.value
            )

    def clear_session_overrides(self) -> None:
        """Clear all session-level overrides (e.g., when starting a new session)."""
        self._session_overrides.clear()

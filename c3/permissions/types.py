"""
Permission type definitions.

Enums for permission levels and user decisions.
Kept separate from the manager so tools can import
these without circular dependencies.
"""

from __future__ import annotations

from enum import Enum


class PermissionLevel(Enum):
    """
    How sensitive is this tool operation?

    Used by tools to declare their default permission requirements.
    """

    READ_ONLY = "read_only"  # Observes but doesn't modify (e.g., file_read)
    REQUIRES_APPROVAL = "requires_approval"  # Modifies state (e.g., file_write, file_edit)
    DANGEROUS = "dangerous"  # Potentially destructive (e.g., shell_exec, git push)


class PermissionDecision(Enum):
    """The user's response to a permission request."""

    ALLOW = "allow"  # Allow this specific call
    DENY = "deny"  # Deny this specific call
    ALLOW_SESSION = "allow_session"  # Allow all calls to this tool for this session
    ALLOW_ALWAYS = "allow_always"  # Allow all calls to this tool permanently (future)

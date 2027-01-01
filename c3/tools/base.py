"""
Base tool abstraction — the contract all tools implement.

Design:
- Each tool is a self-contained class.
- Tools declare their own JSON schema (so the LLM knows how to call them).
- Tools declare their own permission level.
- Tools validate their own parameters.
- Tools describe their own actions (for the permission prompt).
- Adding a new tool = adding a new file + registering it. Zero changes elsewhere.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from c3.permissions.types import PermissionLevel

if TYPE_CHECKING:
    from c3.tools.result import ToolResult


class BaseTool(ABC):
    """
    Abstract base class for all C3 tools.

    Every tool MUST implement:
    - name: Unique identifier for the tool
    - description: What this tool does (shown to the LLM)
    - get_schema(): JSON schema for the tool's parameters
    - execute(): The actual tool logic

    Every tool SHOULD implement:
    - validate_params(): Parameter validation before execution
    - describe_action(): Human-readable description for permission prompts
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool identifier (e.g., 'file_read', 'shell_exec')."""

    @property
    @abstractmethod
    def description(self) -> str:
        """What this tool does — shown to the LLM in the tool schema."""

    @abstractmethod
    def get_schema(self) -> dict[str, Any]:
        """
        Return the JSON schema for this tool.

        This follows the OpenAI function calling format:
        {
            "type": "function",
            "function": {
                "name": "tool_name",
                "description": "What it does",
                "parameters": {
                    "type": "object",
                    "properties": { ... },
                    "required": [ ... ]
                }
            }
        }
        """

    @abstractmethod
    async def execute(self, **params: Any) -> ToolResult:
        """
        Execute the tool with the given parameters.

        Args:
            **params: Tool-specific parameters (already validated).

        Returns:
            ToolResult with the outcome.
        """

    # ── Optional Overrides ───────────────────────────────────

    @property
    def permission_level(self) -> PermissionLevel:
        """
        The permission level for this tool.

        Override this in subclasses to change the default.
        Most tools require approval.
        """
        return PermissionLevel.REQUIRES_APPROVAL

    @property
    def timeout_seconds(self) -> float:
        """
        Maximum execution time for this tool.

        Override for tools that may take longer (e.g., shell commands).
        """
        return 30.0

    def validate_params(self, params: dict[str, Any]) -> str | None:
        """
        Validate parameters before execution.

        Returns:
            None if valid, or an error message string if invalid.
        """
        # Default: check that all required params are present
        schema = self.get_schema()
        func_schema = schema.get("function", {})
        param_schema = func_schema.get("parameters", {})
        required = param_schema.get("required", [])

        for req_param in required:
            if req_param not in params:
                return f"Missing required parameter: '{req_param}'"

        return None

    def describe_action(self, params: dict[str, Any]) -> str:
        """
        Human-readable description of what this tool call will do.

        Shown in the permission prompt so the user understands
        what they're approving.

        Override this for more specific descriptions.
        """
        return f"Execute tool '{self.name}' with parameters: {params}"

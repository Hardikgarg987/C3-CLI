"""
Tool result dataclass.

Every tool execution returns a ToolResult — success or failure.
This is the universal output type that gets serialized into the
conversation as a tool result message.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ToolResult:
    """
    The outcome of a tool execution.

    A ToolResult is always one of:
    - Success: output contains the result text
    - Error: success=False, error contains the error message
    - Denied: success=False, denied=True (user denied permission)
    """

    success: bool
    output: str
    tool_call_id: str = ""
    tool_name: str = ""
    error: str | None = None
    denied: bool = False

    def to_message_content(self) -> str:
        """
        Serialize to string for the conversation message.

        This is what the LLM sees as the tool result.
        """
        if self.denied:
            return f"[Permission Denied] The user denied permission to execute '{self.tool_name}'."

        if not self.success:
            return f"[Error] {self.error or 'Unknown error'}"

        return self.output

    # ── Factory Methods ──────────────────────────────────────

    @staticmethod
    def ok(output: str, tool_call_id: str = "", tool_name: str = "") -> ToolResult:
        """Create a successful result."""
        return ToolResult(
            success=True,
            output=output,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
        )

    @staticmethod
    def fail(
        error: str,
        tool_call_id: str = "",
        tool_name: str = "",
        output: str = "",
    ) -> ToolResult:
        """Create an error result."""
        return ToolResult(
            success=False,
            output=output,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            error=error,
        )

    @staticmethod
    def permission_denied(tool_call_id: str = "", tool_name: str = "") -> ToolResult:
        """Create a permission-denied result."""
        return ToolResult(
            success=False,
            output="",
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            error="Permission denied by user",
            denied=True,
        )

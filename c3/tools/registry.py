"""
Tool registry — discovers, manages, and provides access to all tools.

The registry is the single point of access for the engine to interact
with tools. It provides:
- Tool lookup by name
- JSON schemas for all tools (sent to the LLM)
- Tool execution by name
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from c3.tools.result import ToolResult

if TYPE_CHECKING:
    from c3.tools.base import BaseTool

logger = logging.getLogger(__name__)


class ToolRegistry:
    """
    Central registry for all available tools.

    Tools register themselves here. The engine queries the registry
    for schemas and executes tools through it.
    """

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """
        Register a tool instance.

        Raises:
            ValueError: If a tool with the same name is already registered.
        """
        if tool.name in self._tools:
            raise ValueError(
                f"Tool '{tool.name}' is already registered. "
                f"Tool names must be unique."
            )
        self._tools[tool.name] = tool
        logger.debug("Registered tool: %s", tool.name)

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name, or None if not found."""
        return self._tools.get(name)

    def get_schemas(self) -> list[dict[str, Any]]:
        """
        Get JSON schemas for all registered tools.

        This is the list sent to the LLM so it knows what tools
        are available and how to call them.
        """
        return [tool.get_schema() for tool in self._tools.values()]

    async def execute(self, tool_name: str, params: dict[str, Any]) -> ToolResult:
        """
        Execute a tool by name with the given parameters.

        This is a convenience method — the engine typically uses
        the ToolExecutionPipeline instead, which adds validation,
        permissions, and sanitization.
        """
        tool = self.get(tool_name)
        if tool is None:
            return ToolResult.fail(
                error=f"Unknown tool: '{tool_name}'",
                tool_name=tool_name,
            )

        try:
            return await tool.execute(**params)
        except Exception as e:
            logger.exception("Tool '%s' raised an unhandled exception", tool_name)
            return ToolResult.fail(
                error=f"Tool execution failed: {type(e).__name__}: {e}",
                tool_name=tool_name,
            )

    @property
    def tool_names(self) -> list[str]:
        """List all registered tool names."""
        return list(self._tools.keys())

    @property
    def tool_count(self) -> int:
        """Number of registered tools."""
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        return name in self._tools


def create_default_registry() -> ToolRegistry:
    """
    Create a ToolRegistry with all V1 tools registered.

    This is the standard way to get a fully-loaded registry.
    New tools are added here as they are implemented.
    """
    from c3.tools.dir_list import DirectoryListTool
    from c3.tools.file_edit import FileEditTool
    from c3.tools.file_read import FileReadTool
    from c3.tools.file_write import FileWriteTool
    from c3.tools.grep_search import GrepSearchTool

    registry = ToolRegistry()

    # V1 tools — file operations
    registry.register(FileReadTool())
    registry.register(FileWriteTool())
    registry.register(FileEditTool())

    # V1 tools — navigation and search
    registry.register(DirectoryListTool())
    registry.register(GrepSearchTool())

    logger.info("Tool registry initialized with %d tools: %s", registry.tool_count, registry.tool_names)
    return registry


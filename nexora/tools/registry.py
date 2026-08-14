"""
nexora.tools.registry
---------------------
The ToolRegistry holds all available tools and exposes them
to the LLM in OpenAI function-calling schema format.

Usage:
    registry = ToolRegistry.default()
    schemas = registry.openai_schemas()      # pass to LLM
    tool = registry.get("run_tests")         # look up by name
    event = registry.execute("read_file", path="main.py")
"""

from __future__ import annotations

from nexora.tools.base import BaseTool, ToolEvent
from nexora.tools.implementations import (
    ReadFileTool,
    WriteFileTool,
    RunCommandTool,
    SearchCodeTool,
    RunTestsTool,
    GitDiffTool,
    GitStatusTool,
)


class ToolRegistry:
    """Central registry of all available tools."""

    def __init__(self, tools: list[BaseTool]) -> None:
        self._tools: dict[str, BaseTool] = {t.name: t for t in tools}

    @classmethod
    def default(cls) -> "ToolRegistry":
        """Return a registry with all Phase 2 core tools registered."""
        return cls([
            ReadFileTool(),
            WriteFileTool(),
            RunCommandTool(),
            SearchCodeTool(),
            RunTestsTool(),
            GitDiffTool(),
            GitStatusTool(),
        ])

    def get(self, name: str) -> BaseTool:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' is not registered. Available: {self.names()}")
        return self._tools[name]

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def openai_schemas(self) -> list[dict]:
        """Return all tools as OpenAI function-calling schemas."""
        return [t.to_openai_schema() for t in self._tools.values()]

    def execute(self, tool_name: str, **kwargs) -> ToolEvent:
        """Look up a tool by name and execute it."""
        return self.get(tool_name).execute(**kwargs)

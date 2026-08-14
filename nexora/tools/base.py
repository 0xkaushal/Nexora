"""
nexora.tools.base
-----------------
Base interface every Nexora tool must implement.

Every tool has:
    name            — unique identifier
    description     — what the tool does (shown to the LLM)
    input_schema    — Pydantic model describing required inputs
    output_schema   — Pydantic model describing what is returned
    execute()       — the actual implementation
    timeout_seconds — hard limit on execution time
    permissions     — what categories of action this tool can perform

Every execution produces a ToolEvent that is emitted to the tracing
system (Phase 4). In Phase 2 it is simply stored on AgentState.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Type

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------


class Permission(str, Enum):
    READ_FILE = "read_file"
    WRITE_FILE = "write_file"
    EXECUTE_COMMAND = "execute_command"
    NETWORK = "network"
    GIT = "git"


# ---------------------------------------------------------------------------
# ToolEvent — every invocation produces one
# ---------------------------------------------------------------------------


class ToolEvent(BaseModel):
    """
    Observable record of a single tool invocation.

    In Phase 4 this will be emitted to the tracing system.
    For now it is stored in AgentState.tool_events.
    """

    tool: str
    input: dict[str, Any]
    output: str
    success: bool
    duration_ms: float
    error: str | None = None


# ---------------------------------------------------------------------------
# Base tool
# ---------------------------------------------------------------------------


class BaseTool(ABC):
    """
    Abstract base class for all Nexora tools.

    Subclasses must define:
        name
        description
        permissions
        InputSchema  (inner Pydantic class)
        _run(input) -> str
    """

    name: str
    description: str
    permissions: list[Permission] = []
    timeout_seconds: float = 30.0

    class InputSchema(BaseModel):
        """Override in subclass to define tool inputs."""
        pass

    def execute(self, **kwargs: Any) -> ToolEvent:
        """
        Validate inputs, run the tool, return a ToolEvent.
        This is the only public entry point — never call _run directly.
        """
        validated = self.InputSchema(**kwargs)
        start = time.perf_counter()

        try:
            output = self._run(validated)
            duration_ms = (time.perf_counter() - start) * 1000
            return ToolEvent(
                tool=self.name,
                input=validated.model_dump(),
                output=output,
                success=True,
                duration_ms=round(duration_ms, 2),
            )
        except Exception as exc:
            duration_ms = (time.perf_counter() - start) * 1000
            return ToolEvent(
                tool=self.name,
                input=validated.model_dump(),
                output="",
                success=False,
                duration_ms=round(duration_ms, 2),
                error=str(exc),
            )

    @abstractmethod
    def _run(self, input: BaseModel) -> str:
        """
        Tool implementation. Receives validated input, returns a string.
        Raise an exception on failure — execute() will catch it.
        """
        ...

    def to_openai_schema(self) -> dict[str, Any]:
        """
        Serialize this tool into the OpenAI function-calling schema format.
        Used by the LLM to know what tools are available.
        """
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.InputSchema.model_json_schema(),
            },
        }

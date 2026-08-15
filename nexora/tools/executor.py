"""
nexora.tools.executor
---------------------
The ToolExecutor sits between the agent and the registry.

Responsibilities:
  - Parse LLM tool_call responses (OpenAI function-calling format)
  - Dispatch to the correct tool in the registry
  - Enforce per-tool timeouts via threading
  - Collect and return ToolEvents
  - Never let a tool crash the agent loop
  - Inject the active Environment into tools that support it (Phase 3)

In Phase 4, ToolEvents will be forwarded to the tracing system.
For now they are returned to act_node and stored on AgentState.
"""

from __future__ import annotations

import json
import logging
import threading
from typing import Any, TYPE_CHECKING

from nexora.tools.base import ToolEvent
from nexora.tools.registry import ToolRegistry

if TYPE_CHECKING:
    from nexora.environment.base import Environment

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Executes tool calls parsed from LLM responses."""

    def __init__(
        self,
        registry: ToolRegistry,
        environment: "Environment | None" = None,
    ) -> None:
        self.registry = registry
        self.environment = environment

    def run(self, tool_name: str, tool_args: dict[str, Any]) -> ToolEvent:
        """
        Execute a single tool call with timeout enforcement.

        If an Environment is active, environment-aware tools (run_command,
        write_file, read_file, run_tests) will delegate execution to it
        rather than running on the host.

        Returns a ToolEvent regardless of success or failure —
        the agent loop must never crash due to a tool error.
        """
        logger.info("ToolExecutor: running '%s' with args %s", tool_name, tool_args)

        try:
            tool = self.registry.get(tool_name)
        except KeyError as exc:
            logger.warning("ToolExecutor: unknown tool '%s'", tool_name)
            return ToolEvent(
                tool=tool_name,
                input=tool_args,
                output="",
                success=False,
                duration_ms=0.0,
                error=str(exc),
            )

        # Inject environment into tool args for environment-aware tools
        if self.environment is not None:
            tool_args = {**tool_args, "_environment": self.environment}

        # Run in a thread so we can enforce the timeout
        result_container: list[ToolEvent] = []
        exc_container: list[Exception] = []

        def _target() -> None:
            try:
                event = tool.execute(**tool_args)
                result_container.append(event)
            except Exception as e:
                exc_container.append(e)

        thread = threading.Thread(target=_target, daemon=True)
        thread.start()
        thread.join(timeout=tool.timeout_seconds)

        if thread.is_alive():
            logger.error("ToolExecutor: '%s' timed out after %ss", tool_name, tool.timeout_seconds)
            return ToolEvent(
                tool=tool_name,
                input=tool_args,
                output="",
                success=False,
                duration_ms=tool.timeout_seconds * 1000,
                error=f"Tool timed out after {tool.timeout_seconds}s",
            )

        if exc_container:
            logger.error("ToolExecutor: '%s' raised: %s", tool_name, exc_container[0])
            return ToolEvent(
                tool=tool_name,
                input=tool_args,
                output="",
                success=False,
                duration_ms=0.0,
                error=str(exc_container[0]),
            )

        event = result_container[0]
        status = "OK" if event.success else "FAIL"
        logger.info(
            "ToolExecutor: '%s' %s in %.1fms", tool_name, status, event.duration_ms
        )
        return event

    def run_from_llm_call(self, tool_name: str, arguments_json: str) -> ToolEvent:
        """
        Parse the JSON arguments string from an LLM tool_call and execute.
        Handles malformed JSON gracefully.
        """
        try:
            args = json.loads(arguments_json)
        except json.JSONDecodeError as exc:
            logger.error("ToolExecutor: could not parse arguments JSON: %s", exc)
            return ToolEvent(
                tool=tool_name,
                input={"raw": arguments_json},
                output="",
                success=False,
                duration_ms=0.0,
                error=f"Invalid JSON arguments: {exc}",
            )
        return self.run(tool_name, args)


    def run(self, tool_name: str, tool_args: dict[str, Any]) -> ToolEvent:
        """
        Execute a single tool call with timeout enforcement.

        Returns a ToolEvent regardless of success or failure —
        the agent loop must never crash due to a tool error.
        """
        logger.info("ToolExecutor: running '%s' with args %s", tool_name, tool_args)

        try:
            tool = self.registry.get(tool_name)
        except KeyError as exc:
            logger.warning("ToolExecutor: unknown tool '%s'", tool_name)
            return ToolEvent(
                tool=tool_name,
                input=tool_args,
                output="",
                success=False,
                duration_ms=0.0,
                error=str(exc),
            )

        # Run in a thread so we can enforce the timeout
        result_container: list[ToolEvent] = []
        exc_container: list[Exception] = []

        def _target() -> None:
            try:
                event = tool.execute(**tool_args)
                result_container.append(event)
            except Exception as e:
                exc_container.append(e)

        thread = threading.Thread(target=_target, daemon=True)
        thread.start()
        thread.join(timeout=tool.timeout_seconds)

        if thread.is_alive():
            logger.error("ToolExecutor: '%s' timed out after %ss", tool_name, tool.timeout_seconds)
            return ToolEvent(
                tool=tool_name,
                input=tool_args,
                output="",
                success=False,
                duration_ms=tool.timeout_seconds * 1000,
                error=f"Tool timed out after {tool.timeout_seconds}s",
            )

        if exc_container:
            logger.error("ToolExecutor: '%s' raised: %s", tool_name, exc_container[0])
            return ToolEvent(
                tool=tool_name,
                input=tool_args,
                output="",
                success=False,
                duration_ms=0.0,
                error=str(exc_container[0]),
            )

        event = result_container[0]
        status = "OK" if event.success else "FAIL"
        logger.info(
            "ToolExecutor: '%s' %s in %.1fms", tool_name, status, event.duration_ms
        )
        return event

    def run_from_llm_call(self, tool_name: str, arguments_json: str) -> ToolEvent:
        """
        Parse the JSON arguments string from an LLM tool_call and execute.
        Handles malformed JSON gracefully.
        """
        try:
            args = json.loads(arguments_json)
        except json.JSONDecodeError as exc:
            logger.error("ToolExecutor: could not parse arguments JSON: %s", exc)
            return ToolEvent(
                tool=tool_name,
                input={"raw": arguments_json},
                output="",
                success=False,
                duration_ms=0.0,
                error=f"Invalid JSON arguments: {exc}",
            )
        return self.run(tool_name, args)

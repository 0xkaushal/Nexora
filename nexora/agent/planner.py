"""
nexora.agent.planner
--------------------
The Planner node.

Receives the task from AgentState, calls the LLM to produce a
structured plan (list of PlanStep objects), and returns an updated state.
"""

from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.language_models import BaseChatModel
from rich.console import Console

from nexora.agent.state import AgentState, AgentStatus, PlanStep

logger = logging.getLogger(__name__)
_console = Console()

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

PLANNER_SYSTEM_PROMPT = """\
You are the Planner for Nexora, an autonomous software-engineering agent.

Your job is to break a task into a clear, ordered list of concrete steps.

Rules:
- Each step must be a single, actionable unit of work.
- Steps must be ordered correctly — dependencies come first.
- Do not include steps that are vague like "think about the problem".
- Aim for 3 to 8 steps. Never more than 10.
- Return ONLY valid JSON — no markdown, no explanation.

Output format:
{
  "steps": [
    "Step description 1",
    "Step description 2",
    ...
  ]
}
"""


# ---------------------------------------------------------------------------
# Node function
# ---------------------------------------------------------------------------


def planner_node(state: AgentState, llm: BaseChatModel) -> dict:
    """
    LangGraph node: generate a plan from the task.

    Returns a dict of state fields to update (LangGraph merges these
    into the existing state).
    """
    logger.info("Planner: generating plan for task: %s", state.task)

    messages = [
        SystemMessage(content=PLANNER_SYSTEM_PROMPT),
        HumanMessage(content=f"Task:\n{state.task}"),
    ]

    try:
        response = llm.invoke(messages)
        raw = response.content.strip()

        # Strip markdown code fences if the model adds them
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        parsed = json.loads(raw)
        step_descriptions: list[str] = parsed["steps"]

        plan = [
            PlanStep(index=i, description=desc)
            for i, desc in enumerate(step_descriptions)
        ]

        logger.info("Planner: produced %d steps", len(plan))
        _console.print(f"\n[bold blue]Replanning...[/bold blue] ({len(plan)} steps)\n" if state.replan_count > 0 else "")

        return {
            "plan": plan,
            "current_step_index": 0,
            "status": AgentStatus.RUNNING,
            "messages": messages + [response],
            # Clear errors from the previous plan so they don't immediately
            # trigger another replan cycle on the fresh plan.
            "errors": [],
            "replan_count": state.replan_count + (1 if state.replan_count > 0 or state.errors else 0),
        }

    except Exception as exc:
        error_msg = f"Planner failed: {exc}"
        logger.error(error_msg)
        return {
            "errors": state.errors + [error_msg],
            "status": AgentStatus.FAILED,
        }

"""
nexora.agent.runtime
--------------------
The LangGraph agent graph for Phase 1.

Graph topology:
    START
      ↓
    plan          (Planner — generate a structured plan)
      ↓
    think         (Reasoner — reason about current step)
      ↓
    act           (Executor — placeholder until Phase 2 tools)
      ↓
    observe       (Observer — record what happened)
      ↓
    should_continue?
        ├─ next_step  → think  (more steps to do)
        ├─ replan     → plan   (something went wrong, replan)
        └─ end        → END    (all steps done or failed)
"""

from __future__ import annotations

import logging
from functools import partial
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from langgraph.graph import StateGraph, START, END

from nexora.agent.state import AgentState, AgentStatus, ActionRecord, Observation
from nexora.agent.planner import planner_node

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Node: think
# ---------------------------------------------------------------------------

THINK_SYSTEM_PROMPT = """\
You are an autonomous software-engineering agent called Nexora.

You are working through a plan step by step.
For the current step, reason carefully about what needs to be done.
Explain your reasoning clearly and concisely.
Do NOT perform any action yet — only think.
"""


def think_node(state: AgentState, llm: BaseChatModel) -> dict:
    """Reason about the current plan step."""
    step = state.current_step
    if step is None:
        return {"status": AgentStatus.COMPLETED}

    logger.info("Think: step %d — %s", step.index, step.description)

    messages = [
        SystemMessage(content=THINK_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"Task: {state.task}\n\n"
                f"Current step ({step.index + 1}/{len(state.plan)}): {step.description}\n\n"
                f"Previous observations:\n"
                + (
                    "\n".join(f"- {o.content}" for o in state.observations[-3:])
                    or "None yet."
                )
            )
        ),
    ]

    response: AIMessage = llm.invoke(messages)
    reasoning = response.content.strip()
    logger.debug("Think reasoning: %s", reasoning[:200])

    hypothesis = {"content": reasoning, "confidence": 0.7}

    return {
        "messages": messages + [response],
        "hypotheses": state.hypotheses + [hypothesis],  # type: ignore[arg-type]
    }


# ---------------------------------------------------------------------------
# Node: act
# ---------------------------------------------------------------------------


def act_node(state: AgentState, llm: BaseChatModel) -> dict:
    """
    Execute the current step.

    Phase 1: no real tools exist yet. The LLM produces a textual
    action description. Phase 2 will replace this with real tool dispatch.
    """
    step = state.current_step
    if step is None:
        return {}

    logger.info("Act: executing step %d", step.index)

    # Use the last hypothesis as the reasoning context
    reasoning = (
        state.hypotheses[-1].content
        if state.hypotheses
        else "No prior reasoning."
    )

    messages = [
        SystemMessage(
            content=(
                "You are Nexora, an autonomous agent. "
                "Based on your reasoning, describe what action you would take "
                "for this step. Be specific and concrete. "
                "In Phase 1 there are no real tools — describe what you would do."
            )
        ),
        HumanMessage(
            content=(
                f"Step: {step.description}\n\n"
                f"Reasoning: {reasoning}"
            )
        ),
    ]

    response: AIMessage = llm.invoke(messages)
    action_output = response.content.strip()

    action = ActionRecord(
        step_index=step.index,
        action_type="reasoning",
        input=step.description,
        output=action_output,
        success=True,
    )

    logger.info("Act: step %d completed", step.index)

    return {
        "actions": state.actions + [action],
        "messages": messages + [response],
    }


# ---------------------------------------------------------------------------
# Node: observe
# ---------------------------------------------------------------------------


def observe_node(state: AgentState) -> dict:
    """
    Record an observation from the last action and advance the plan.

    Phase 1: the observation is derived from the action output (no real
    environment yet). Phase 3 will wire in the real environment.
    """
    step = state.current_step
    if step is None:
        return {}

    last_action = (
        state.actions[-1]
        if state.actions and state.actions[-1].step_index == step.index
        else None
    )

    obs_content = (
        last_action.output if last_action else f"Step {step.index} completed (no output)."
    )

    observation = Observation(
        step_index=step.index,
        content=obs_content,
        source="agent_output",
    )

    # Advance the plan pointer
    updated_plan = list(state.plan)
    updated_plan[step.index] = step.model_copy(update={"done": True})

    logger.info("Observe: step %d observed, plan advanced", step.index)

    return {
        "observations": state.observations + [observation],
        "plan": updated_plan,
        "current_step_index": state.current_step_index + 1,
    }


# ---------------------------------------------------------------------------
# Node: finalise
# ---------------------------------------------------------------------------


def finalise_node(state: AgentState, llm: BaseChatModel) -> dict:
    """Synthesise all observations into a final result."""
    logger.info("Finalise: synthesising result")

    obs_summary = "\n".join(
        f"Step {o.step_index + 1}: {o.content}" for o in state.observations
    )

    messages = [
        SystemMessage(
            content=(
                "You are Nexora. You have completed all steps of a task. "
                "Write a concise summary of what was done and the final result."
            )
        ),
        HumanMessage(
            content=f"Task: {state.task}\n\nStep outcomes:\n{obs_summary}"
        ),
    ]

    response: AIMessage = llm.invoke(messages)

    return {
        "result": response.content.strip(),
        "status": AgentStatus.COMPLETED,
        "messages": messages + [response],
    }


# ---------------------------------------------------------------------------
# Edge: routing
# ---------------------------------------------------------------------------


def route(state: AgentState) -> Literal["think", "finalise", "plan", "__end__"]:
    """Decide what to do after observe."""

    if state.status == AgentStatus.FAILED:
        logger.warning("Route: status FAILED — ending")
        return "__end__"

    if state.is_plan_complete:
        logger.info("Route: plan complete — finalising")
        return "finalise"

    if state.errors and state.replan_count < state.max_replans:
        logger.info("Route: errors detected — replanning (%d/%d)", state.replan_count + 1, state.max_replans)
        return "plan"

    if state.current_step is not None:
        logger.info("Route: next step %d", state.current_step_index)
        return "think"

    return "finalise"


def route_after_plan(state: AgentState) -> Literal["think", "__end__"]:
    """After planning, go to think or end on failure."""
    if state.status == AgentStatus.FAILED:
        return "__end__"
    return "think"


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------


def build_graph(llm: BaseChatModel) -> StateGraph:
    """
    Construct and compile the Nexora Phase 1 agent graph.

    All nodes that need the LLM receive it via functools.partial so the
    graph builder remains a pure function — easy to test and swap models.
    """
    graph = StateGraph(AgentState)

    # Bind LLM to nodes that need it
    _plan = partial(planner_node, llm=llm)
    _think = partial(think_node, llm=llm)
    _act = partial(act_node, llm=llm)
    _finalise = partial(finalise_node, llm=llm)

    # Register nodes
    graph.add_node("plan", _plan)
    graph.add_node("think", _think)
    graph.add_node("act", _act)
    graph.add_node("observe", observe_node)
    graph.add_node("finalise", _finalise)

    # Edges
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", route_after_plan)
    graph.add_edge("think", "act")
    graph.add_edge("act", "observe")
    graph.add_conditional_edges("observe", route)
    graph.add_edge("finalise", END)

    return graph.compile()

"""
nexora.agent.runtime
--------------------
The LangGraph agent graph — Phase 2.

Graph topology:
    START
      ↓
    plan          (Planner — generate a structured plan)
      ↓
    think         (Reasoner — reason about current step)
      ↓
    act           (Executor — calls REAL tools via LLM function-calling)
      ↓
    observe       (Observer — record what happened)
      ↓
    should_continue?
        ├─ think     → next step
        ├─ plan      → replan (on errors, max 3x)
        ├─ finalise  → all steps done
        └─ __end__   → failed

Phase 2 change: act_node now uses LLM function-calling to select and
execute real tools from the ToolRegistry instead of hallucinating.
"""

from __future__ import annotations

import json
import logging
from functools import partial
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage, ToolMessage
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt
from rich.console import Console

from nexora.agent.state import AgentState, AgentStatus, ActionRecord, Observation
from nexora.agent.planner import planner_node
from nexora.tools.registry import ToolRegistry
from nexora.tools.executor import ToolExecutor

logger = logging.getLogger(__name__)
_console = Console()

# ---------------------------------------------------------------------------
# Node: think
# ---------------------------------------------------------------------------

THINK_SYSTEM_PROMPT = """\
You are an autonomous software-engineering agent called Nexora.

You are working through a plan step by step.
For the current step, reason carefully about:
1. What this step requires to be considered complete.
2. Which specific tool would accomplish it (read_file, write_file, run_command, run_tests, search_code, git_diff, git_status).
3. What exact arguments to pass to the tool.

Be specific about the tool and arguments. Do not be vague.
Do not take action yet — only reason.
"""


def think_node(state: AgentState, llm: BaseChatModel) -> dict:
    """Reason about the current plan step."""
    step = state.current_step
    if step is None:
        return {"status": AgentStatus.COMPLETED}

    logger.info("Think: step %d — %s", step.index, step.description)
    _console.print(f"  [dim]→ Step {step.index + 1}:[/dim] {step.description}")

    recent_obs = "\n".join(f"- {o.content}" for o in state.observations[-3:]) or "None yet."

    messages = [
        SystemMessage(content=THINK_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"Task: {state.task}\n\n"
                f"Current step ({step.index + 1}/{len(state.plan)}): {step.description}\n\n"
                f"Recent observations:\n{recent_obs}"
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
# Node: act  (Phase 2 — real tool dispatch)
# ---------------------------------------------------------------------------

ACT_SYSTEM_PROMPT = """\
You are Nexora, an autonomous software-engineering agent.

You have access to a set of tools. For the current step, choose the most
appropriate tool and call it with the correct arguments.

Rules:
- Call exactly ONE tool per step.
- Choose the tool that directly accomplishes the step goal.
- If the step requires writing or modifying a file, you MUST use write_file.
- If the step requires running tests, you MUST use run_tests or run_command.
- If the step requires reading a file, you MUST use read_file.
- NEVER use echo or run_command as a substitute for a real action.
- NEVER skip a step — every step must produce meaningful output.
- Never fabricate tool outputs — always use real tool calls.
"""


def act_node(state: AgentState, llm: BaseChatModel, executor: ToolExecutor) -> dict:
    """
    Execute the current step using real tool dispatch.

    Flow:
    1. Bind tools to the LLM (OpenAI function-calling format).
    2. LLM selects a tool and provides arguments.
    3. ToolExecutor runs the tool and returns a ToolEvent.
    4. ToolEvent output is fed back to the LLM for acknowledgement.
    5. ActionRecord and ToolEvent stored on state.
    """
    step = state.current_step
    if step is None:
        return {}

    logger.info("Act: executing step %d", step.index)

    reasoning = (
        state.hypotheses[-1].content
        if state.hypotheses
        else "No prior reasoning."
    )

    # --- Step 1: bind tools to LLM ---
    tools_schema = executor.registry.openai_schemas()
    llm_with_tools = llm.bind_tools(tools_schema)  # type: ignore[attr-defined]

    messages = [
        SystemMessage(content=ACT_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"Task: {state.task}\n\n"
                f"Step: {step.description}\n\n"
                f"Reasoning: {reasoning}"
            )
        ),
    ]

    # --- Step 2: LLM picks a tool ---
    response: AIMessage = llm_with_tools.invoke(messages)

    new_tool_events = list(state.tool_events)
    new_actions = list(state.actions)
    new_messages = list(messages) + [response]

    tool_output = ""

    if response.tool_calls:
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            tool_call_id = tool_call.get("id", tool_name)

            logger.info("Act: LLM selected tool '%s'", tool_name)

            # --- Step 3: execute the tool ---
            event = executor.run(tool_name, tool_args)
            new_tool_events.append(event.model_dump())

            tool_output = event.output if event.success else f"[ERROR] {event.error}"

            # Feed tool result back into message thread
            new_messages.append(
                ToolMessage(content=tool_output, tool_call_id=tool_call_id)
            )

            # Record action
            action = ActionRecord(
                step_index=step.index,
                action_type="tool_call",
                input=json.dumps(tool_args),
                output=tool_output,
                success=event.success,
                error=event.error,
            )
            new_actions.append(action)

            logger.info(
                "Act: tool '%s' %s in %.1fms",
                tool_name,
                "OK" if event.success else "FAIL",
                event.duration_ms,
            )
            status_icon = "[green]✓[/green]" if event.success else "[red]✗[/red]"
            _console.print(f"    {status_icon} [bold]{tool_name}[/bold] ({event.duration_ms:.0f}ms)")
    else:
        # LLM chose not to call a tool — treat response text as the output
        tool_output = response.content.strip()
        logger.info("Act: no tool call made — using LLM response as output")
        action = ActionRecord(
            step_index=step.index,
            action_type="reasoning",
            input=step.description,
            output=tool_output,
            success=True,
        )
        new_actions.append(action)

    return {
        "actions": new_actions,
        "tool_events": new_tool_events,
        "messages": new_messages,
    }


# ---------------------------------------------------------------------------
# Node: observe
# ---------------------------------------------------------------------------


def observe_node(state: AgentState) -> dict:
    """
    Record an observation from the last action and advance the plan.

    If the last action was a no-op (echo done) or failed, record an error
    so the router can decide whether to replan.
    """
    step = state.current_step
    if step is None:
        return {}

    last_action = next(
        (a for a in reversed(state.actions) if a.step_index == step.index),
        None,
    )

    obs_content = (
        last_action.output if last_action else f"Step {step.index} completed."
    )

    # Detect no-op: agent called echo done instead of doing real work
    is_noop = (
        last_action is not None
        and last_action.action_type == "tool_call"
        and last_action.input is not None
        and "echo done" in last_action.input
    )

    new_errors = list(state.errors)
    if is_noop:
        msg = f"Step {step.index} ({step.description}): agent performed a no-op instead of real action."
        logger.warning("Observe: %s", msg)
        new_errors.append(msg)
        obs_content = f"[NO-OP] {msg}"

    elif last_action and not last_action.success:
        msg = f"Step {step.index} ({step.description}): tool failed — {last_action.error}"
        logger.warning("Observe: %s", msg)
        new_errors.append(msg)

    observation = Observation(
        step_index=step.index,
        content=obs_content,
        source="tool" if (last_action and last_action.action_type == "tool_call") else "agent_output",
    )

    updated_plan = list(state.plan)
    updated_plan[step.index] = step.model_copy(update={"done": True})

    logger.info("Observe: step %d observed, plan advanced", step.index)

    return {
        "observations": state.observations + [observation],
        "plan": updated_plan,
        "current_step_index": state.current_step_index + 1,
        "errors": new_errors,
    }


# ---------------------------------------------------------------------------
# Node: finalise
# ---------------------------------------------------------------------------


def finalise_node(state: AgentState, llm: BaseChatModel) -> dict:
    """Synthesise all observations into a final result."""
    logger.info("Finalise: synthesising result")

    obs_summary = "\n".join(
        f"Step {o.step_index + 1} [{o.source}]: {o.content[:2000]}"
        for o in state.observations
    )

    errors_summary = ""
    if state.errors:
        errors_summary = "\n\nProblems encountered:\n" + "\n".join(
            f"- {e}" for e in state.errors
        )

    messages = [
        SystemMessage(
            content=(
                "You are Nexora. You have completed all steps of a task using real tools. "
                "Write a concise, honest summary of what was ACTUALLY done based solely on "
                "the real tool outputs below. "
                "If a step failed or produced no meaningful output, say so explicitly. "
                "Do NOT invent results that did not happen."
            )
        ),
        HumanMessage(
            content=(
                f"Task: {state.task}\n\n"
                f"Actual step outputs:\n{obs_summary}"
                f"{errors_summary}"
            )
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
    if state.status == AgentStatus.FAILED:
        logger.warning("Route: status FAILED — ending")
        return "__end__"

    if state.is_plan_complete:
        logger.info("Route: plan complete — finalising")
        return "finalise"

    # Only replan if there are errors AND we haven't hit the replan limit.
    # Errors are cleared by planner_node on each fresh plan, so lingering
    # errors here mean this plan produced them.
    if state.errors and state.replan_count < state.max_replans:
        logger.info("Route: errors detected — replanning (%d/%d)", state.replan_count + 1, state.max_replans)
        _console.print(f"  [yellow]⚠ Replanning ({state.replan_count + 1}/{state.max_replans})[/yellow]")
        return "plan"

    if state.errors and state.replan_count >= state.max_replans:
        logger.warning("Route: max replans reached — ending")
        _console.print("  [red]✗ Max replans reached. Giving up.[/red]")
        return "finalise"

    if state.current_step is not None:
        logger.info("Route: next step %d", state.current_step_index)
        return "think"

    return "finalise"


def route_after_plan(state: AgentState) -> Literal["think", "__end__"]:
    if state.status == AgentStatus.FAILED:
        return "__end__"
    return "think"


# ---------------------------------------------------------------------------
# Node: approve  (Human-in-the-loop — runs before act)
# ---------------------------------------------------------------------------


def approve_node(state: AgentState, llm: BaseChatModel, executor: ToolExecutor) -> dict:
    """
    Before executing a step, check if it will call write_file.
    If so, ask the LLM to predict the tool call, show the user what will be
    written, and pause via LangGraph interrupt() until the user approves or
    rejects.

    If the user rejects, the step is marked as a no-op error and the agent
    will replan.
    """
    step = state.current_step
    if step is None:
        return {}

    reasoning = (
        state.hypotheses[-1].content
        if state.hypotheses
        else "No prior reasoning."
    )

    # Ask the LLM (with tools bound) what it would do for this step
    tools_schema = executor.registry.openai_schemas()
    llm_with_tools = llm.bind_tools(tools_schema)  # type: ignore[attr-defined]

    probe_messages = [
        SystemMessage(content=ACT_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"Task: {state.task}\n\n"
                f"Step: {step.description}\n\n"
                f"Reasoning: {reasoning}\n\n"
                "Which tool will you call and with what arguments? "
                "Make the tool call now."
            )
        ),
    ]

    probe_response: AIMessage = llm_with_tools.invoke(probe_messages)

    # Check if write_file is among the planned tool calls
    write_calls = [
        tc for tc in (probe_response.tool_calls or [])
        if tc["name"] == "write_file"
    ]

    if not write_calls:
        # No file write planned — store the probe response so act_node can reuse it
        return {"pending_approval": None}

    # There is a write_file call — interrupt and ask the user
    write_call = write_calls[0]
    path = write_call["args"].get("path", "(unknown path)")
    content = write_call["args"].get("content", "")

    preview = content[:1000] + ("\n... [truncated]" if len(content) > 1000 else "")

    decision = interrupt({
        "message": (
            f"The agent wants to write to: {path}\n\n"
            f"--- Preview ---\n{preview}\n--- End Preview ---\n\n"
            "Approve? (yes/no)"
        ),
        "path": path,
        "content_length": len(content),
    })

    if str(decision).strip().lower() not in ("yes", "y"):
        logger.warning("Approve: user rejected write to '%s'", path)
        error_msg = f"User rejected write to '{path}' at step {step.index}."
        return {
            "pending_approval": None,
            "errors": state.errors + [error_msg],
        }

    logger.info("Approve: user approved write to '%s'", path)
    return {"pending_approval": None}


def route_after_approve(state: AgentState) -> Literal["act", "observe"]:
    """
    After approve_node: if the user rejected (an error was just added for this
    step), skip act and go straight to observe so the plan advances.
    """
    step = state.current_step
    if step is None:
        return "act"

    # Check if the most recent error is a rejection for the current step
    rejection_marker = f"User rejected write to"
    if state.errors and rejection_marker in state.errors[-1]:
        return "observe"
    return "act"


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------


def build_graph(
    llm: BaseChatModel,
    registry: ToolRegistry | None = None,
    checkpointer=None,
    environment=None,
) -> StateGraph:
    """
    Construct and compile the Nexora Phase 2 agent graph.

    registry defaults to ToolRegistry.default() (all 7 core tools).
    Pass a custom registry in tests to inject mock tools.

    Graph topology (Phase 2 + Human-in-the-loop):
        START → plan → think → approve → act → observe → route
                          ↑_________________________________|
                                                          → finalise → END
                                                          → plan (replan)
                                                          → __end__ (failed)

    approve uses LangGraph interrupt() to pause before any write_file call
    and wait for human confirmation.
    """
    if registry is None:
        registry = ToolRegistry.default()

    executor = ToolExecutor(registry, environment=environment)

    _plan = partial(planner_node, llm=llm)
    _think = partial(think_node, llm=llm)
    _approve = partial(approve_node, llm=llm, executor=executor)
    _act = partial(act_node, llm=llm, executor=executor)
    _finalise = partial(finalise_node, llm=llm)

    graph = StateGraph(AgentState)

    graph.add_node("plan", _plan)
    graph.add_node("think", _think)
    graph.add_node("approve", _approve)
    graph.add_node("act", _act)
    graph.add_node("observe", observe_node)
    graph.add_node("finalise", _finalise)

    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", route_after_plan)
    graph.add_edge("think", "approve")
    graph.add_conditional_edges("approve", route_after_approve)
    graph.add_edge("act", "observe")
    graph.add_conditional_edges("observe", route)
    graph.add_edge("finalise", END)

    return graph.compile(checkpointer=checkpointer)

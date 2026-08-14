"""
tests/test_planner.py
---------------------
Unit tests for the Planner node using a mock LLM.
No real API calls.
"""

import json
import pytest
from unittest.mock import MagicMock
from langchain_core.messages import AIMessage

from nexora.agent.state import AgentState, AgentStatus
from nexora.agent.planner import planner_node


def make_mock_llm(steps: list[str]) -> MagicMock:
    """Return a mock LLM that produces a valid plan JSON."""
    llm = MagicMock()
    payload = json.dumps({"steps": steps})
    llm.invoke.return_value = AIMessage(content=payload)
    return llm


def make_mock_llm_bad_json() -> MagicMock:
    llm = MagicMock()
    llm.invoke.return_value = AIMessage(content="not json at all")
    return llm


def make_mock_llm_markdown(steps: list[str]) -> MagicMock:
    """LLM wraps JSON in markdown fences."""
    llm = MagicMock()
    payload = f"```json\n{json.dumps({'steps': steps})}\n```"
    llm.invoke.return_value = AIMessage(content=payload)
    return llm


# ---------------------------------------------------------------------------
# Happy path
# ---------------------------------------------------------------------------


def test_planner_produces_steps():
    steps = ["Inspect the logs", "Identify root cause", "Apply fix", "Run tests"]
    llm = make_mock_llm(steps)
    state = AgentState(task="Fix the failing test")

    result = planner_node(state, llm)

    assert "plan" in result
    assert len(result["plan"]) == 4
    assert result["plan"][0].description == "Inspect the logs"
    assert result["status"] == AgentStatus.RUNNING
    assert result["current_step_index"] == 0


def test_planner_strips_markdown_fences():
    steps = ["Step A", "Step B"]
    llm = make_mock_llm_markdown(steps)
    state = AgentState(task="Some task")

    result = planner_node(state, llm)

    assert len(result["plan"]) == 2
    assert result["plan"][1].description == "Step B"


def test_planner_assigns_correct_indices():
    steps = ["Alpha", "Beta", "Gamma"]
    llm = make_mock_llm(steps)
    state = AgentState(task="Task")

    result = planner_node(state, llm)

    for i, step in enumerate(result["plan"]):
        assert step.index == i


# ---------------------------------------------------------------------------
# Failure path
# ---------------------------------------------------------------------------


def test_planner_handles_bad_json():
    llm = make_mock_llm_bad_json()
    state = AgentState(task="Task")

    result = planner_node(state, llm)

    assert result["status"] == AgentStatus.FAILED
    assert len(result["errors"]) > 0
    assert "Planner failed" in result["errors"][0]

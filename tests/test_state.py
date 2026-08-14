"""
tests/test_state.py
-------------------
Unit tests for AgentState and supporting types.
No LLM calls — pure schema validation.
"""

import pytest
from nexora.agent.state import (
    AgentState,
    AgentStatus,
    PlanStep,
    ActionRecord,
    Observation,
    Hypothesis,
)


def make_plan(n: int) -> list[PlanStep]:
    return [PlanStep(index=i, description=f"Step {i}") for i in range(n)]


# ---------------------------------------------------------------------------
# AgentState construction
# ---------------------------------------------------------------------------


def test_agent_state_defaults():
    state = AgentState(task="Fix the bug")
    assert state.task == "Fix the bug"
    assert state.status == AgentStatus.PENDING
    assert state.plan == []
    assert state.actions == []
    assert state.observations == []
    assert state.errors == []
    assert state.result is None
    assert state.current_step_index == 0
    assert state.replan_count == 0


def test_agent_state_requires_task():
    with pytest.raises(Exception):
        AgentState()  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# PlanStep helpers
# ---------------------------------------------------------------------------


def test_current_step_returns_correct_step():
    state = AgentState(task="t", plan=make_plan(3), current_step_index=1)
    assert state.current_step is not None
    assert state.current_step.index == 1


def test_current_step_returns_none_when_exhausted():
    state = AgentState(task="t", plan=make_plan(2), current_step_index=2)
    assert state.current_step is None


def test_is_plan_complete_false_when_steps_undone():
    state = AgentState(task="t", plan=make_plan(3))
    assert state.is_plan_complete is False


def test_is_plan_complete_true_when_all_done():
    plan = [PlanStep(index=i, description=f"s{i}", done=True) for i in range(3)]
    state = AgentState(task="t", plan=plan, current_step_index=3)
    assert state.is_plan_complete is True


def test_advance_step_marks_done_and_increments():
    state = AgentState(task="t", plan=make_plan(3))
    state.advance_step()
    assert state.plan[0].done is True
    assert state.current_step_index == 1


# ---------------------------------------------------------------------------
# Error recording
# ---------------------------------------------------------------------------


def test_record_error_appends():
    state = AgentState(task="t")
    state.record_error("something broke")
    state.record_error("another error")
    assert len(state.errors) == 2
    assert "something broke" in state.errors


# ---------------------------------------------------------------------------
# ActionRecord / Observation / Hypothesis construction
# ---------------------------------------------------------------------------


def test_action_record_defaults():
    a = ActionRecord(step_index=0, action_type="tool_call", input="ls -la")
    assert a.success is True
    assert a.error is None
    assert a.output == ""


def test_observation_defaults():
    o = Observation(step_index=0, content="tests passed")
    assert o.source == "environment"


def test_hypothesis_confidence_bounds():
    with pytest.raises(Exception):
        Hypothesis(content="x", confidence=1.5)
    with pytest.raises(Exception):
        Hypothesis(content="x", confidence=-0.1)

"""
nexora.agent.state
------------------
Strongly-typed agent state passed through the entire LangGraph graph.

Every field is explicit. No arbitrary dicts allowed.
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage


# ---------------------------------------------------------------------------
# Supporting types
# ---------------------------------------------------------------------------


class AgentStatus(str, Enum):
    """Lifecycle status of a single agent run."""

    PENDING = "pending"
    PLANNING = "planning"
    RUNNING = "running"
    REPLANNING = "replanning"
    COMPLETED = "completed"
    FAILED = "failed"


class PlanStep(BaseModel):
    """A single step inside the agent's plan."""

    index: int = Field(..., description="Zero-based position in the plan.")
    description: str = Field(..., description="What needs to be done in this step.")
    done: bool = Field(default=False, description="Whether this step is complete.")


class ActionRecord(BaseModel):
    """A record of a single action the agent took."""

    step_index: int = Field(..., description="Which plan step this action belongs to.")
    action_type: str = Field(..., description="Category of action, e.g. 'tool_call', 'reasoning'.")
    input: str = Field(..., description="What was passed to the action.")
    output: str = Field(default="", description="What the action returned.")
    success: bool = Field(default=True)
    error: str | None = Field(default=None)


class Observation(BaseModel):
    """An observation recorded after an action."""

    step_index: int
    content: str
    source: str = Field(default="environment", description="Where the observation came from.")


class Hypothesis(BaseModel):
    """A working hypothesis the agent formed during reasoning."""

    content: str
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


# ---------------------------------------------------------------------------
# Core AgentState
# ---------------------------------------------------------------------------


class AgentState(BaseModel):
    """
    The canonical state object for a Nexora agent run.

    This is the single source of truth passed through every node
    in the LangGraph graph. It must never be replaced by a raw dict.
    """

    # --- Task ---
    task: str = Field(..., description="The original task given to the agent.")

    # --- Plan ---
    plan: list[PlanStep] = Field(default_factory=list)
    current_step_index: int = Field(default=0)

    # --- Execution history ---
    actions: list[ActionRecord] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)

    # --- Tool events (Phase 2) ---
    # Every real tool call produces a ToolEvent stored here.
    # In Phase 4 these will be forwarded to the tracing system.
    tool_events: list[dict] = Field(default_factory=list)

    # --- LLM message thread (managed by LangGraph) ---
    messages: Annotated[list[BaseMessage], add_messages] = Field(default_factory=list)

    # --- Memory retrieval slots (filled in later phases) ---
    retrieved_experiences: list[dict] = Field(default_factory=list)
    retrieved_skills: list[dict] = Field(default_factory=list)
    retrieved_failures: list[dict] = Field(default_factory=list)

    # --- Errors & lifecycle ---
    errors: list[str] = Field(default_factory=list)
    status: AgentStatus = Field(default=AgentStatus.PENDING)
    result: str | None = Field(default=None, description="Final answer / output of the agent.")

    # --- Human-in-the-loop ---
    # Set by approve_node when a write_file is pending user confirmation.
    # Cleared after the action is executed.
    pending_approval: dict | None = Field(
        default=None,
        description="Details of a write_file action awaiting human approval.",
    )

    # --- Replan control ---
    replan_count: int = Field(default=0, description="How many times the agent has replanned.")
    max_replans: int = Field(default=3, description="Hard limit on replanning iterations.")

    model_config = ConfigDict(arbitrary_types_allowed=True)  # required for BaseMessage

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @property
    def current_step(self) -> PlanStep | None:
        if self.current_step_index < len(self.plan):
            return self.plan[self.current_step_index]
        return None

    @property
    def is_plan_complete(self) -> bool:
        return all(step.done for step in self.plan)

    def advance_step(self) -> None:
        """Mark the current step done and move to the next."""
        if self.current_step is not None:
            self.plan[self.current_step_index].done = True
        self.current_step_index += 1

    def record_error(self, error: str) -> None:
        self.errors.append(error)

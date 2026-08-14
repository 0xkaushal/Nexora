# AGENTS.md

## Project: Nexora

Nexora is a research-oriented autonomous agent runtime designed to investigate **self-improving agents**.

The core hypothesis is:

> An agent should improve its future behavior based on objectively evaluated past experience.

Nexora is not merely an LLM wrapper, chatbot, RAG system, or memory system.

The long-term goal is to build an agent that can:

1. Understand a task.
2. Plan how to solve it.
3. Execute actions using tools.
4. Observe the environment.
5. Evaluate the outcome.
6. Learn from success and failure.
7. Extract reusable knowledge and skills.
8. Improve strategy selection.
9. Apply learned behavior to future tasks.
10. Demonstrate measurable improvement over time.

---

# 1. Core Design Principle

The fundamental learning loop is:

```text
Task
  ↓
Plan
  ↓
Act
  ↓
Observe
  ↓
Evaluate
  ↓
Learn
  ↓
Update Experience / Skills / Strategies
  ↓
Future Behavior
  ↓
Improved Outcome
```

A component must not be called "learning" unless it can eventually produce a measurable behavioral improvement.

Simply storing information in a vector database is NOT considered learning.

Simply generating an LLM reflection is NOT considered learning.

---

# 2. Initial Environment

The first environment will be a controlled **software engineering environment**.

The agent should eventually be able to work with:

* source code
* tests
* terminal
* git
* logs
* documentation
* databases
* configuration
* APIs

Example tasks:

```text
Fix a failing test.
Investigate a production-like error.
Fix a bug.
Optimize a database query.
Identify the root cause of a failing pipeline.
Implement a small feature.
```

The environment must provide objective feedback whenever possible.

For example:

```text
Code change
    ↓
Run tests
    ↓
Tests pass / fail
```

This objective signal is more valuable than an LLM's subjective statement that the solution is correct.

---

# 3. Architecture

The system should evolve toward the following architecture:

```text
                         ┌─────────────┐
                         │    Task     │
                         └──────┬──────┘
                                ↓
                       ┌─────────────────┐
                       │     Planner     │
                       └────────┬────────┘
                                ↓
                       ┌─────────────────┐
                       │ Agent Runtime   │
                       │                 │
                       │ Think → Act     │
                       │   ↑      ↓      │
                       │ Replan ← Observe│
                       └────────┬────────┘
                                ↓
                         ┌─────────────┐
                         │ Environment │
                         └──────┬──────┘
                                ↓
                             Outcome
                                ↓
                        ┌──────────────┐
                        │  Evaluator   │
                        └──────┬───────┘
                               ↓
                     ┌───────────────────┐
                     │ Learning Engine   │
                     └─────────┬─────────┘
                               ↓
              ┌────────────────┼────────────────┐
              ↓                ↓                ↓
        Experiences        Failures          Skills
              │                │                │
              └────────────────┼────────────────┘
                               ↓
                         Strategies
                               ↓
                         Future Agent
```

---

# 4. Important Architectural Separation

Keep these concepts separate.

## Agent Runtime

Responsible for:

* reasoning
* planning
* tool selection
* execution
* observation
* replanning

## Environment

Responsible for:

* tools
* repositories
* databases
* test execution
* external systems
* objective outcomes

## Evaluator

Responsible for:

* determining whether the task succeeded
* calculating metrics
* generating reward
* identifying failures

## Learning Engine

Responsible for:

* extracting experience
* identifying patterns
* learning from failures
* creating skills
* updating strategies
* determining whether knowledge should be promoted

## Memory

Responsible for storing:

* experiences
* failures
* skills
* strategies
* evidence
* metadata

Do not combine these components into one giant agent prompt.

---

# 5. Technology Principles

Initial stack:

* Python
* LangGraph for orchestration
* Pydantic for typed schemas
* PostgreSQL
* pgvector
* Redis when required
* FastAPI
* Docker
* OpenTelemetry
* LangFuse or equivalent tracing
* pytest

Do not introduce infrastructure without a concrete requirement.

Prefer a simple architecture over premature distributed systems.

---

# 6. Agent State

Agent state must be strongly typed.

Conceptually:

```python
AgentState:
    task
    plan
    current_step
    actions
    observations
    hypotheses
    retrieved_experiences
    retrieved_skills
    retrieved_failures
    errors
    status
    result
```

Avoid passing arbitrary dictionaries throughout the system.

Use explicit schemas.

---

# 7. Tool System

Every tool must have:

```text
name
description
input schema
output schema
execution function
timeout
permissions
metadata
```

Example tools:

```text
read_file
search_code
write_file
run_tests
run_command
git_diff
git_status
query_database
inspect_logs
```

Every invocation must produce an observable event.

Example:

```json
{
  "event": "tool.executed",
  "tool": "run_tests",
  "success": true,
  "duration_ms": 1840
}
```

Never hide tool execution from the tracing system.

---

# 8. Episode Model

Every task execution is an episode.

An episode contains:

```text
Task
Initial State
Plan
Actions
Observations
Tool Calls
Errors
Final Result
Evaluation
Reward
Learning Updates
```

Episodes should be immutable after completion except for explicitly versioned evaluation or annotation updates.

---

# 9. Experience Model

An experience is NOT simply a conversation transcript.

An experience should capture:

```text
Situation
Task
Attempt
Actions
Outcome
Failure or Success
Root Cause
Successful Strategy
Generalized Lesson
Evidence
Confidence
```

Example:

```text
Situation:
Authentication tests failing.

Attempt:
Modified token validation logic.

Outcome:
Tests continued failing.

Root Cause:
The test fixture was generating expired tokens.

Lesson:
Inspect test fixtures and mocks before modifying production authentication logic.

Evidence:
Multiple successful debugging episodes.

Confidence:
0.91
```

---

# 10. Failure Memory

Failures are first-class learning objects.

Store:

```text
FailurePattern
    pattern
    context
    attempted_strategy
    failure_reason
    successful_correction
    occurrences
    successful_recoveries
    confidence
```

The agent should eventually be able to recognize:

```text
"This looks similar to a failure I encountered previously."
```

and modify its strategy before repeating the mistake.

---

# 11. Skill System

Skills are reusable, validated behaviors.

A skill should contain:

```text
name
description
preconditions
steps
expected observations
failure conditions
verification
evidence
version
confidence
success_rate
```

Example:

```text
Skill:
diagnose_database_connection_leak

Preconditions:
Database connection count is unexpectedly high.

Steps:
1. Inspect active connections.
2. Identify idle transactions.
3. Identify connection owner.
4. Inspect transaction lifecycle.
5. Inspect connection pool configuration.

Verification:
Connection count returns to expected baseline.
```

A skill must be backed by evidence.

Do not create permanent skills from a single anecdotal success unless explicitly configured to do so.

---

# 12. Strategy System

Strategies represent different approaches to solving a class of problems.

Example:

```text
Strategy A:
Inspect logs first.

Strategy B:
Inspect recent code changes first.

Strategy C:
Create a minimal reproduction first.
```

Track:

```text
strategy
task_type
context
attempt_count
success_count
failure_count
average_reward
confidence
```

Eventually strategy selection should depend on learned historical performance.

---

# 13. Learning Controller

The Learning Controller is responsible for deciding what should be learned from an episode.

After every episode:

```text
Episode
  ↓
Evaluate
  ↓
Was it successful?
  ↓
Was it novel?
  ↓
Was there a failure pattern?
  ↓
Is there a reusable strategy?
  ↓
Should existing knowledge be updated?
  ↓
Should a new skill be proposed?
```

The Learning Controller must not blindly save every LLM-generated reflection.

---

# 14. Evidence-Based Learning

Every learned object should have evidence.

Example:

```text
Skill X

Evidence:
17 successful episodes
3 unsuccessful episodes

Success Rate:
85%

Confidence:
0.89
```

A claim should become stronger as independent evidence accumulates.

Avoid:

```text
One successful example
      ↓
Universal rule
```

Prefer:

```text
Repeated evidence
      ↓
Pattern
      ↓
Candidate knowledge
      ↓
Validation
      ↓
Promoted knowledge
```

---

# 15. Evaluation

Evaluation is more important than reflection.

Prefer deterministic signals.

For software engineering tasks:

```text
tests_passed
tests_failed
regressions
build_success
lint_success
task_completion
execution_time
tool_calls
token_usage
cost
```

LLM-as-judge may be used where deterministic evaluation is impossible, but should not automatically be treated as ground truth.

---

# 16. Reward

Reward should reflect actual task success.

Example:

```text
reward =
    correctness
  + completeness
  + reliability
  + efficiency
  - unnecessary_cost
  - regressions
```

Reward functions must be versioned.

Never silently change the reward definition because doing so makes historical experiments incomparable.

---

# 17. Learning vs Memory

Memory:

> "I remember that this happened."

Learning:

> "Because this happened, I changed how I behave in similar situations."

Every learning feature must eventually answer:

```text
What changed in the agent's behavior?
Did the change improve performance?
```

---

# 18. Online vs Offline Learning

Online learning:

```text
Execute
 ↓
Evaluate
 ↓
Store experience
```

Online learning should be conservative.

Do not automatically modify model weights or production policies.

Offline learning:

```text
Collect episodes
 ↓
Analyze
 ↓
Generate candidate improvement
 ↓
Benchmark
 ↓
Regression testing
 ↓
Promote
```

All major behavior changes should pass offline evaluation before production promotion.

---

# 19. Version Everything

Version:

* prompts
* agent policies
* strategies
* skills
* reward functions
* evaluators
* models
* benchmark datasets
* learning algorithms

Example:

```text
planner:v1
planner:v2

skill:database-debugging:v1
skill:database-debugging:v2

reward:v1
reward:v2
```

Never silently mutate production behavior.

---

# 20. Benchmark

The project must have a benchmark.

Initial target:

```text
100 controlled tasks
```

Eventually:

```text
500+ tasks
```

Split into:

```text
Experience / development set
Validation set
Unseen test set
Regression set
Safety set
```

Measure:

```text
task success
reward
cost
latency
tool efficiency
failure rate
regression rate
```

---

# 21. Proving That the Agent Learns

Run controlled experiments.

Baseline:

```text
Agent without learning
```

Then compare:

```text
Baseline
Baseline + Experience Memory
Baseline + Failure Learning
Baseline + Skills
Baseline + Strategy Learning
Full Learning System
```

Example result:

```text
Baseline              54%
+ Experience          61%
+ Failure Learning    66%
+ Skills              72%
+ Strategy Learning   78%
```

These numbers are illustrative only.

The actual project must generate its own measurements.

The primary question is:

> Does performance improve because the system learned from previous episodes?

---

# 22. Regression Protection

Self-improvement can cause self-degradation.

Every candidate improvement must pass:

```text
New benchmark score > Existing benchmark score
```

while also satisfying:

```text
Regression tests pass
Safety tests pass
Previously solved tasks remain solved
```

Use a promotion gate.

---

# 23. Model Training

Do NOT start with model fine-tuning.

The progression should be:

```text
Memory
   ↓
Experience Learning
   ↓
Failure Learning
   ↓
Skill Learning
   ↓
Strategy Learning
   ↓
Policy Learning
   ↓
Model Optimization
```

Only introduce SFT/DPO/RL when there is sufficient high-quality trajectory data.

---

# 24. Safety Rules

The agent must never have unrestricted access to:

* production systems
* destructive database operations
* credentials
* arbitrary network access
* unrestricted shell execution

Use:

```text
sandbox
permissions
allowlists
timeouts
resource limits
approval gates
```

The agent should operate with the minimum privileges required for the current task.

---

# 25. Coding Standards

Prefer:

```text
small modules
strong typing
explicit interfaces
dependency injection
unit tests
integration tests
deterministic components
```

Avoid:

```text
giant agent.py
global state
untyped dictionaries
hidden side effects
magic prompts
hardcoded model behavior
```

Every important component should have a clear interface.

---

# 26. Testing Strategy

Use three levels.

## Unit tests

Test:

* memory
* retrieval
* evaluator
* reward calculation
* skill extraction
* strategy selection

## Integration tests

Test:

```text
Agent → Tool → Environment → Evaluation
```

## Learning tests

Test:

```text
Episode 1
 ↓
Learning
 ↓
Episode 2
 ↓
Behavior changes
```

A learning test should verify actual behavioral change rather than checking that a memory record was created.

---

# 27. Development Order

Build in this order:

```text
Phase 1
Basic Agent Runtime

Phase 2
Tool Runtime

Phase 3
Environment

Phase 4
Episode / Trace System

Phase 5
Evaluator

Phase 6
Reward

Phase 7
Experience Memory

Phase 8
Failure Memory

Phase 9
Skill Discovery

Phase 10
Strategy Learning

Phase 11
Learning Controller

Phase 12
Benchmark

Phase 13
Offline Promotion System

Phase 14
Policy Learning

Phase 15
Model Optimization
```

Do not skip directly to later phases.

Each phase must have measurable acceptance criteria.

---

# 28. Definition of Done

A feature is not complete because:

```text
the code runs
```

It is complete when:

```text
implemented
tested
observable
evaluated
documented
benchmarked
```

For learning features specifically:

```text
experience
 ↓
behavior change
 ↓
measured outcome
```

must be demonstrated.

---

# 29. First Milestone: V0.1

The first milestone is intentionally small.

Build an agent capable of solving controlled software-engineering tasks.

It must have:

```text
✓ Planner
✓ Tool runtime
✓ Docker sandbox
✓ Repository environment
✓ Test execution
✓ Episode recording
✓ Evaluation
✓ Reward
✓ PostgreSQL
✓ Basic tracing
```

Do NOT implement:

```text
✗ RL
✗ model fine-tuning
✗ autonomous skill creation
✗ complex distributed architecture
```

The first goal is:

> Build a reliable agent that produces high-quality trajectories and objective outcomes.

Everything else depends on this foundation.

---

# 30. North Star

The ultimate Nexora loop is:

```text
              ┌─────────────────────┐
              │        TASK         │
              └──────────┬──────────┘
                         ↓
                    PLAN / ACT
                         ↓
                    ENVIRONMENT
                         ↓
                      RESULT
                         ↓
                     EVALUATE
                         ↓
               ┌─────────────────┐
               │ LEARNING ENGINE │
               └────────┬────────┘
                        ↓
        ┌───────────────┼────────────────┐
        ↓               ↓                ↓
   EXPERIENCE        FAILURE          SKILL
        ↓               ↓                ↓
        └───────────────┼────────────────┘
                        ↓
                    STRATEGY
                        ↓
                    NEW POLICY
                        ↓
                   FUTURE TASK
                        ↓
                  BETTER BEHAVIOR
```

The ultimate success criterion is simple:

> **Nexora should become demonstrably better at solving tasks because of what it experienced previously.**

---

# 31. Voice Capabilities (Planned)

Nexora is designed to eventually support voice as a first-class interaction modality.

This means the agent should be able to:

* receive tasks via spoken language (speech-to-text)
* respond with synthesized speech (text-to-speech)
* operate in voice-driven environments without requiring a keyboard or screen

## Design Constraints

Voice must not change the core agent loop.

The learning loop remains:

```text
Task → Plan → Act → Observe → Evaluate → Learn
```

Voice is an input/output layer on top of the existing runtime, not a replacement for it.

## Planned Integration Points

```text
Voice Input
    ↓
Speech-to-Text (STT)
    ↓
Task / Instruction Text
    ↓
Agent Runtime (unchanged)
    ↓
Result Text
    ↓
Text-to-Speech (TTS)
    ↓
Voice Output
```

## Architecture Principles for Voice

* The STT and TTS components must be swappable modules behind a clean interface.
* The agent runtime must never depend directly on a specific voice provider.
* Voice sessions must still produce episodes and be traceable like any other interaction.
* Latency must be tracked as a metric — voice interactions are latency-sensitive.
* Multi-language support should be considered from the start given Nexora's Indic language potential (Sarvam AI integration is a candidate).

## What NOT to Do

* Do not build voice before the core runtime is stable.
* Do not couple the LangGraph graph to voice I/O.
* Do not skip episode recording for voice sessions.

## Development Order

Voice capabilities come after Phase 6 (Reward) at the earliest.

Suggested insertion point:

```text
Phase 6   Reward
    ↓
Phase 6.5 Voice I/O Layer (optional, non-blocking)
    ↓
Phase 7   Experience Memory
```

This ensures the agent is reliable before voice is layered on.

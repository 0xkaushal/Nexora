# Nexora — Known Issues

---

## Feature: Human-in-the-loop approval before file writes

**Status:** Implemented  
**Files:** `nexora/agent/runtime.py`, `nexora/agent/state.py`, `nexora/main.py`

### What was added

Before the agent executes any `write_file` call, it now pauses and asks the user
for confirmation using LangGraph's `interrupt()` mechanism.

### How it works

1. A new `approve_node` runs between `think` and `act` on every step.
2. The node probes the LLM (with tools bound) to predict what tool it will call.
3. If `write_file` is detected, `interrupt()` is called — LangGraph pauses the graph.
4. `main.py` catches the interrupt, shows the file path and a content preview to
   the user, and asks: **"Approve this file write?"**
5. The user types `y` or `n`.
6. The graph resumes via `Command(resume=decision)`.
7. If rejected, an error is recorded and the agent replans. If approved, `act_node`
   runs as normal and writes the file.

### Graph topology change

```
Before:  think → act → observe
After:   think → approve → act → observe
                    ↑
              interrupt() here if write_file detected
```

### State change

`AgentState.pending_approval` field added to carry approval metadata between nodes.

---

## Issue 1: Agent performs no-op tool calls instead of real actions

**Status:** Fixed  
**File:** `nexora/agent/runtime.py`  
**Discovered:** Phase 2 live run against `example/calculator.py`

### What happened

The `ACT_SYSTEM_PROMPT` explicitly instructed the LLM:

> "If no tool is needed (pure reasoning step), call `run_command` with `command='echo done'`"

This caused the agent to use `echo done` as a substitute for real work. On the step
"Add input validation to calculator.py", the LLM called `read_file` instead of
`write_file`, then on other steps called `run_command echo done` as a no-op.
The plan advanced regardless, and the file was never modified.

### Root cause

- The prompt gave the LLM an escape hatch (`echo done`) for any step it didn't know how to handle.
- `observe_node` blindly advanced the plan step regardless of whether the tool call made real progress.
- No check existed to detect no-op or irrelevant tool calls.

### Fix applied

1. **`ACT_SYSTEM_PROMPT`** — Removed the `echo done` escape hatch. Added explicit rules:
   - If the step requires writing a file → use `write_file`
   - If the step requires running tests → use `run_tests` or `run_command`
   - If the step requires reading a file → use `read_file`
   - Never use echo or run_command as a substitute for real action

2. **`observe_node`** — Added no-op detection. If the last action used `echo done`,
   an error is recorded on the state so the router can consider replanning.

3. **`THINK_SYSTEM_PROMPT`** — Made reasoning more specific: the agent must name
   the exact tool and arguments it will use, not just vaguely reason about the step.

---

## Issue 2: Finalise node hallucinates success

**Status:** Fixed  
**File:** `nexora/agent/runtime.py`  
**Discovered:** Phase 2 live run against `example/calculator.py`

### What happened

After the agent completed all plan steps (including steps that did nothing real),
the `finalise_node` generated a summary claiming:

> "After identifying these issues, input validation was added to the calculator.py
> file to address the bugs. The tests were then re-run, confirming that all nine
> tests passed successfully."

This was entirely fabricated. The file was never written. The tests still had 3
failures. The agent reported `Status: COMPLETED`.

### Root cause

- `finalise_node` passed observation content truncated to 500 characters, losing
  the actual pytest failure output.
- The system prompt said "write a summary of what was actually done" but gave the
  LLM no instruction to be honest about failures.
- The LLM inferred from the plan descriptions (which sounded successful) that the
  task must have succeeded, rather than grounding its answer in real tool output.

### Fix applied

1. **`finalise_node`** — Increased observation content limit from 500 to 2000
   characters so full tool output (including test failures) is visible to the LLM.

2. **`finalise_node` system prompt** — Added explicit instructions:
   - "If a step failed or produced no meaningful output, say so explicitly."
   - "Do NOT invent results that did not happen."

3. **`finalise_node`** — Errors recorded on state are now passed into the
   finalise prompt under a "Problems encountered" section, making failures
   impossible for the LLM to miss.

---

## Issue 3: Wrong working directory causes silent tool failures

**Status:** Known / Not yet fixed  
**File:** `nexora/tools/implementations.py`, `nexora/agent/runtime.py`

### What happened

Running `python -m nexora.main "..."` from `Nexora/` root instead of `Nexora/example/`
caused `read_file calculator.py` to fail silently. The agent observed the failure,
logged it, but still advanced the plan. The final result claimed the file was not found
and nothing was done — which was correct — but the agent still reported `COMPLETED`.

### Root cause

- Tools resolve paths relative to the current working directory of the process.
- There is no concept of a "working directory" for the agent — it inherits the shell's cwd.
- `observe_node` (before the fix in Issue 1) did not distinguish between a failed
  tool call and a successful one when advancing the plan.

### Planned fix (Phase 3)

Phase 3 will introduce a `DockerEnvironment` with an explicit working directory
concept. The agent will be given a target repository path and all tool calls will
be scoped to that path, eliminating this class of error entirely.

---

## Lessons

| # | Lesson |
|---|---|
| 1 | Never give the LLM a no-op escape hatch in the action prompt. |
| 2 | Observe node must validate that the tool call was relevant to the step goal. |
| 3 | Finalise must be grounded in real tool outputs, not plan descriptions. |
| 4 | A `COMPLETED` status means the graph finished, not that the task succeeded. A separate `task_succeeded` signal is needed. |
| 5 | Tool failures must surface loudly — silent failures that advance the plan are worse than crashes. |

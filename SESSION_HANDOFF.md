# Nexora — Session Handoff

## Project
Nexora is a research-oriented autonomous agent runtime for investigating self-improving agents.
Full design spec: `AGENTS.md`

---

## Current State

### Phases Completed
| Phase | Name | Status |
|---|---|---|
| Phase 1 | Basic Agent Runtime | Done |
| Phase 2 | Tool Runtime | Done |
| Phase 3 | Environment (Docker sandbox) | Done |
| Phase 4 | Episode / Trace System | Not started |
| Phase 5 | Evaluator | Not started |
| Phase 6 | Reward | Not started |
| Phase 7+ | Learning Engine, Memory, Skills... | Not started |

---

## Repository Structure

```
Nexora/
  AGENTS.md                     # Full project spec (31 sections)
  SESSION_HANDOFF.md            # This file
  issues.md                     # Known issues and fixes log
  pyproject.toml                # Python package config, dependencies
  .env.example                  # Environment variable template

  nexora/
    main.py                     # CLI entry point — supports --repo flag
    agent/
      state.py                  # AgentState + all supporting types
      planner.py                # Planner node — task → structured plan
      llm.py                    # LLM factory (OpenAI / OpenRouter)
      runtime.py                # LangGraph graph definition
    tools/
      base.py                   # BaseTool abstract interface + ToolEvent
      implementations.py        # 7 core tools (env-aware for Phase 3)
      registry.py               # ToolRegistry
      executor.py               # ToolExecutor — injects Environment if present
    environment/                # Phase 3 — Docker sandbox
      base.py                   # Environment abstract interface
      docker.py                 # DockerEnvironment implementation
      repository.py             # Repository loader (local path mount)
      sandbox.py                # Command allowlist + safety rules

  tests/
    test_state.py               # 11 tests — AgentState schema
    test_planner.py             # 4 tests  — Planner node (mocked LLM)
    test_llm.py                 # 5 tests  — LLM factory config
    test_tools.py               # 18 tests — tools, registry, executor
    test_environment.py         # 20 tests — repository, sandbox, docker (mocked)
```

**Total: 58 tests, all passing.**

---

## Phase 3 — Environment

### Architecture

```
Agent Runtime
    ↓
ToolExecutor (injects Environment)
    ↓
Environment interface
    ↓
DockerEnvironment
    ↓
Docker container (repo mounted at /workspace/<name>)
```

### Key components

| File | Responsibility |
|---|---|
| `base.py` | `Environment` ABC — `start`, `stop`, `run_command`, `read_file`, `write_file` |
| `docker.py` | `DockerEnvironment` — spins up `python:3.11-slim` container with repo mounted |
| `repository.py` | `Repository` — validates and wraps a local directory for mounting |
| `sandbox.py` | `Sandbox` — blocked patterns + allowlist, raises `SandboxViolation` |

### Environment-aware tools

`read_file`, `write_file`, `run_command`, `run_tests` all accept an optional
`_environment` argument. When present, execution is delegated to the container.
When absent, they fall back to host execution (used in tests).

### Container configuration

- Image: `python:3.11-slim`
- Memory: 512MB
- CPU: 50% of one core
- Network: `none` (no internet access by default)
- Capabilities: all dropped (`cap_drop=ALL`)
- Security: `no-new-privileges:true`

---

## How to Run

```bash
# Without Docker (host execution — same as Phase 1/2)
python -m nexora.main "Run the tests and fix any failures"

# With Docker sandbox (Phase 3)
python -m nexora.main --repo /path/to/project "Run the tests and fix any failures"

# Run tests
.venv/bin/pytest tests/ -v
```

---

## Known Issues

See `issues.md` for the full log. Key items:

- Phase 3 `write_file` inside Docker uses base64 encoding for safe content transfer.
  This may fail for very large files. A proper archive-based transfer is planned.
- No episode recording yet — runs are not persisted after completion (Phase 4).
- No tracing yet — tool events exist on state but are not emitted externally (Phase 4).

---

## Next Step: Phase 4 — Episode / Trace System

Every run must produce a structured, immutable `Episode` saved to PostgreSQL.

What needs to be built:
1. `Episode` schema — task, plan, actions, tool_events, errors, result, timestamps
2. PostgreSQL setup — schema migrations
3. `EpisodeRecorder` — writes episode at end of each run
4. Basic tracing — emit `tool.executed` events observable outside the process
5. Wire into `finalise_node` — save episode after every run completes


---

## Repository Structure

```
Nexora/
  AGENTS.md                     # Full project spec (31 sections)
  SESSION_HANDOFF.md            # This file
  pyproject.toml                # Python package config, dependencies
  .env.example                  # Environment variable template
  .gitignore

  nexora/
    main.py                     # CLI entry point
    agent/
      state.py                  # AgentState + all supporting types
      planner.py                # Planner node — task → structured plan
      llm.py                    # LLM factory (OpenAI / OpenRouter)
      runtime.py                # LangGraph graph definition
    tools/
      base.py                   # BaseTool abstract interface + ToolEvent
      implementations.py        # 7 core tools
      registry.py               # ToolRegistry
      executor.py               # ToolExecutor with timeout enforcement

  tests/
    test_state.py               # 11 tests — AgentState schema
    test_planner.py             # 4 tests  — Planner node (mocked LLM)
    test_llm.py                 # 5 tests  — LLM factory config
    test_tools.py               # 18 tests — tools, registry, executor
```

**Total: 38 tests, all passing.**

---

## Key Design Decisions

### Provider
- LLM provider is configured via `NEXORA_PROVIDER` env var
- Supports `openai` and `openrouter`
- OpenRouter is the current default — set `OPENROUTER_API_KEY` in `.env`
- Model is configured via `NEXORA_MODEL` (default: `openai/gpt-4o-mini`)

### Agent Graph (LangGraph)
```
START → plan → think → act → observe → route
                  ↑________________________|
                                          → finalise → END
                                          → plan (replan, max 3x)
                                          → __end__ (on failure)
```

### Phase 2 Tool Dispatch
- `act_node` in `runtime.py` uses LLM function-calling (OpenAI tool schema format)
- LLM picks a tool, `ToolExecutor` runs it with timeout enforcement
- Real output stored as `ToolEvent` on `AgentState.tool_events`
- Every tool call is observable — `ToolEvent` has: tool, input, output, success, duration_ms, error

### AgentState fields (all typed, no raw dicts)
```python
task, plan, current_step_index,
actions, observations, hypotheses,
tool_events,                        # added Phase 2
messages,
retrieved_experiences, retrieved_skills, retrieved_failures,  # Phase 7+ slots
errors, status, result,
replan_count, max_replans
```

---

## Available Tools

| Tool | File | What it does |
|---|---|---|
| `read_file` | implementations.py | Read file from disk, numbered lines |
| `write_file` | implementations.py | Write/create file on disk |
| `run_command` | implementations.py | Run shell command with timeout |
| `search_code` | implementations.py | Regex search across source files |
| `run_tests` | implementations.py | Run pytest, return real results |
| `git_diff` | implementations.py | Show git diff |
| `git_status` | implementations.py | Show git status |

All tools extend `BaseTool` (`tools/base.py`):
- Must define `name`, `description`, `permissions`, `InputSchema`, `_run()`
- `execute()` wraps `_run()` and always returns a `ToolEvent` — never raises

---

## How to Run

```bash
# Setup (first time)
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env
# fill in OPENROUTER_API_KEY and set NEXORA_PROVIDER=openrouter

# Run the agent
python -m nexora.main "Fix the failing authentication test"

# Run tests
.venv/bin/pytest tests/ -v
```

---

## Known Issues / Observations

- **Too many plan steps**: The planner tends to generate 7 steps for simple tasks.
  The planner prompt in `planner.py:PLANNER_SYSTEM_PROMPT` caps at 10 but targets 3–8.
  Consider tightening to 3–5 for investigation tasks.

- **Phase 2 not end-to-end tested with live LLM**: The tool dispatch logic is unit-tested
  with mocks but has not been run end-to-end yet with a real OpenRouter call.
  First live run should be tested before moving to Phase 3.

- **No Docker sandbox yet**: Tools run directly on the host machine.
  `run_command` and `write_file` have no sandboxing — this is a known Phase 3 concern.
  Do not point the agent at production code until Phase 3 is complete.

---

## Next Step: Phase 3 — Environment

Phase 3 wraps the agent in a **Docker sandbox** so tools run in isolation.

What needs to be built:
1. `DockerEnvironment` — spins up a container with a target repository mounted
2. Sandbox-aware versions of `run_command`, `write_file`, `run_tests`
3. Repository loader — clone/mount a git repo into the sandbox
4. Environment interface — clean boundary between agent and execution context
5. Safety allowlists — restrict what commands can run inside the container

Acceptance criteria for Phase 3:
- Agent can be pointed at a real Git repository inside Docker
- `run_tests` runs pytest inside the container, not on the host
- Container is torn down after the episode completes
- Host filesystem is never written to directly by the agent

---

## Planned but Not Yet Built (from AGENTS.md §31)

- **Voice I/O layer** (Phase 6.5): STT → agent → TTS pipeline.
  Sarvam AI is the candidate provider for Indic language support.
  Must be a swappable module — runtime must never depend on voice provider directly.
  Voice sessions must still produce episodes and be traceable.

---
title: DebugEnvironment
emoji: 🐞
sdk: docker
pinned: false
app_port: 8000
base_path: /web
tags:
  - openenv
---

# DebugEnvironment

`DebugEnvironment` is a breakpoint-driven OpenEnv environment for debugging Python
programs. The agent receives local function context, stdout/stderr, a reset-time
actual-output preview, an optional expected-output hint, and debugger feedback
while interacting through PDB-like commands such as `step`, `continue`, `break
<line>`, `print <var>`, and `submit <function | line>`.

## Why This Is an RL Debugging Environment

This environment is designed around a sequential debugging loop instead of a
single-shot code understanding task. The agent does not get the whole answer up
front. It has to choose actions, observe the consequences, update its working
theory, and keep doing that until it is confident enough to submit the bug
location.

That makes it a natural RL-style setting:

- The state changes after every debugger action.
- The agent has to trade off exploration and commitment.
- Rewards encourage productive debugger behavior rather than static code reading.
- Episodes terminate when the agent submits, the program finishes, or the
  maximum step budget is reached.

## Human-Like Debugging Focus

The environment is intentionally scoped to feel closer to how a human debugs in
practice.

Instead of exposing the full source file as the main observation, the agent is
shown the currently active function:

- `current_function.name`
- `current_function.numbered_source`
- `current_function.docstring`
- `current_function.start_line` / `current_function.end_line`

It also gets a little bit of nearby structure without revealing the full
program all at once:

- docstrings for functions called by the current function
- the current absolute line number
- active breakpoints
- stdout and stderr so far
- debugger feedback from the last action
- an `actual_output` preview captured at reset
- an optional `expected_output` hint

This means the agent has to debug incrementally. To reach a bug hidden deep in a
call chain, it must step into functions, continue to breakpoints, inspect local
state, and use the changing observation to build a hypothesis. That mirrors how
a human usually works with a debugger: local context first, then deeper
inspection only when the current evidence suggests it.

## Preset Task Types

The built-in `grader` presets provide three debugging tasks with increasing
difficulty:

- `DebugTaskType.EASY` in [tasks/files/easy.py]
  is a relatively shallow pricing bug. The bad behavior comes from discount
  parsing in `compute_discount`, so the symptom and the faulty line are still
  fairly close together. A short debugging trace is often enough to isolate it.
- `DebugTaskType.MEDIUM` in [tasks/files/medium.py]
  is more indirect. The visible problem is corrupted audit state at the end of a
  task pipeline, but the root cause is a mutable default argument buried inside
  `create_execution_context`. The agent usually has to follow a deeper execution
  path and explain why state from one task leaks into another.
- `DebugTaskType.HARD` in [tasks/files/hard.py]
  is the most distributed. The final checkout value is wrong only after several
  pricing stages interact, so the agent has to reason across a longer chain of
  helper functions before the real fault becomes clear. The bug sits deeper in
  the logic, and the explanation usually has to connect more steps between the
  observed output and the underlying mistake. The bug comes from Python's
  `round`, which uses banker's rounding (round half to even).

In other words, the tasks do not just get harder because the files are longer.
They get harder because the causal distance between symptom and bug grows. As
that distance increases, both humans and agents need a richer explanation of how
execution flowed from the entry point to the final failure.

## Quick Start

Use the async client and pass the program inputs through `reset()`:

```python
import asyncio

from dbg_env import DebugEnvironmentAction, DebugEnvironmentClient, DebugTaskType


async def main() -> None:
    async with DebugEnvironmentClient(base_url="http://localhost:8000") as env:
        reset_result = await env.reset(
            grader=DebugTaskType.EASY,
        )
        print(reset_result.observation.current_function.numbered_source)
        print(reset_result.observation.actual_output)

        step_result = await env.step(DebugEnvironmentAction(command="break 14"))
        print(step_result.observation.last_action_output)

        continue_result = await env.step(DebugEnvironmentAction(command="continue"))
        print(continue_result.observation.current_line_number)
        print(continue_result.observation.stderr)

asyncio.run(main())
```

## Building the Docker Image

Before using the environment, you need to build the Docker image:

```bash
docker build -t debug-environment-env:latest -f Dockerfile .
```

Or use the OpenEnv CLI from the environment root:

```bash
openenv build -t debug-environment-env
```

## Local Setup With UV

Install the package and local dependencies into the managed virtual environment:

```bash
uv sync --extra dev
```

## Running Locally

```bash
ENABLE_WEB_INTERFACE=true uv run uvicorn dbg_env.server.app:app --reload --host 0.0.0.0 --port 8000
```

Or use the helper script:

```bash
./run_ui.sh
```

## Running Inference Locally

Start the environment locally or point at a running container, then run:

```bash
DISABLE_LLM=1 ENV_BASE_URL=http://127.0.0.1:8000 uv run python inference.py
```

The package also exposes a console entrypoint:

```bash
DISABLE_LLM=1 ENV_BASE_URL=http://127.0.0.1:8000 uv run dbg-env-inference
```

To test with a real model instead, pass your model settings and disable the
heuristic-only mode:

```bash
DISABLE_LLM=0 \
API_BASE_URL=https://router.huggingface.co/v1 \
MODEL_NAME=Qwen/Qwen2.5-72B-Instruct \
HF_TOKEN=... \
ENV_BASE_URL=http://127.0.0.1:8000 \
uv run dbg-env-inference
```

The custom Gradio tab at `/web` includes:

- A preset-task dropdown for `easy`, `medium`, and `hard`
- File-path loading into a code editor
- Inputs for entry point and hidden bug location
- An optional expected-output box and an auto-generated actual-output preview
- A line-by-line execution view with breakpoint dots and current-line highlighting
- Observation, reward, status, and action controls

## Environment Inputs

`reset()` accepts:

- `grader`: optional preset task identifier such as `DebugTaskType.EASY`,
  `DebugTaskType.MEDIUM`, or `DebugTaskType.HARD`
- `file_path`: Python file to debug
- `entry_point`: function name where execution starts
- `bug_location`: hidden buggy line number
- `source_code`: optional code-editor override; when provided, the environment
  executes a temporary copy without mutating the original file
- `expected_output`: optional description of the correct output/behavior; this is
  surfaced to the agent in the observation

If `grader` is provided, the environment fills in the preset task's file path,
source code, entry point, bug location, and expected output for you. Any explicit
reset arguments you pass still override the preset values.

After `reset()`, the observation also includes:

- `actual_output`: a reset-time preview of the current program's stdout, stderr,
  return value, and exception (if any)
- `expected_output`: the optional expected-output hint passed to `reset()`

The observation is intentionally local. The main code view is the currently
active function rather than the entire file, which is what makes stepping and
breakpoint placement important parts of solving the task.

## Reward Summary

- `+0.1` when `step` enters a function on the propagated error trace
- `+10.0` for a correct submission
- `0.0` for `remove_break`
- `-0.1` for valid actions without special reward
- `-0.2` for invalid actions
- `-5.0` for an incorrect submission
- `-10.0` if the program finishes before the bug is submitted

## Tests and Validation

```bash
uv run pytest
uv run openenv validate
```

## Project Structure

The code is split into managers for actions, state, observations, rewards, AST
analysis, runtime debugging, and UI, so the environment is easy to extend.

```
openenv_debug/            # installed as the `dbg_env` package
├── Dockerfile            # Container image (OpenEnv base image)
├── openenv.yaml          # OpenEnv manifest
├── pyproject.toml        # Package metadata and dependencies
├── __init__.py           # Package exports
├── client.py             # Async WebSocket client
├── models.py             # Action, Observation and State models
├── debug_tasks.py        # Preset task definitions
├── inference.py          # LLM / heuristic agent runner
├── core/                 # Action, state, observation, reward managers,
│                         # AST analyzer and bdb-based debugger runtime
├── server/
│   ├── app.py            # FastAPI app (HTTP + WebSocket)
│   └── debug_environment.py  # OpenEnv environment class
├── tasks/files/          # easy.py, medium.py, hard.py buggy programs
├── ui/gradio_ui.py       # Custom Gradio tab at /web
└── tests/                # pytest tests
```

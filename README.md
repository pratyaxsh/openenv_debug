---
title: DebugEnviornment
emoji: 🐞
colorFrom: orange
colorTo: red
sdk: docker
pinned: false
app_port: 8000
base_path: /web
tags:
  - openenv
---

# DebugEnviornment

`DebugEnviornment` is a breakpoint-driven OpenEnv environment for debugging Python
programs. The agent receives local function context, stdout/stderr, a reset-time
actual-output preview, an optional expected-output hint, and debugger feedback
while interacting through PDB-like commands such as `step`, `continue`, `break
<line>`, `print <var>`, and `submit <function | line>`.

## Quick Start

Use the async client and pass the program inputs through `reset()`:

```python
import asyncio

from dbg_env import DebugEnviornmentAction, DebugEnviornmentClient, DebugTaskType


async def main() -> None:
    async with DebugEnviornmentClient(base_url="http://localhost:8000") as env:
        reset_result = await env.reset(
            grader=DebugTaskType.EASY,
        )
        print(reset_result.observation.current_function.numbered_source)
        print(reset_result.observation.actual_output)

        step_result = await env.step(DebugEnviornmentAction(command="break 14"))
        print(step_result.observation.last_action_output)

        continue_result = await env.step(DebugEnviornmentAction(command="continue"))
        print(continue_result.observation.current_line_number)
        print(continue_result.observation.stderr)

asyncio.run(main())
```

## Building the Docker Image

Before using the environment, you need to build the Docker image:

```bash
docker build -t debug-enviornment-env:latest -f Dockerfile .
```

Or use the local helper script:

```bash
./build_local_image.sh
```

Or use the OpenEnv CLI from the environment root:

```bash
openenv build -t debug-enviornment-env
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

The repository is organized around separate managers for actions, state,
observations, rewards, AST analysis, runtime debugging, and UI helpers so the
environment is easy to extend.
dbg_env/
├── .dockerignore         # Docker build exclusions
├── Dockerfile            # Container image definition
├── __init__.py            # Module exports
├── README.md              # This file
├── openenv.yaml           # OpenEnv manifest
├── pyproject.toml         # Project metadata and dependencies
├── uv.lock                # Locked dependencies (generated)
├── client.py              # DbgEnv client
├── models.py              # Action and Observation models
└── server/
    ├── __init__.py        # Server module exports
    ├── dbg_env_environment.py  # Core environment logic
    └── app.py             # FastAPI application (HTTP + WebSocket endpoints)
```

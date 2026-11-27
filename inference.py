"""
Inference script for DebugEnvironment.

MANDATORY
- Configure model access with:
    API_BASE_URL   The OpenAI-compatible endpoint for the LLM.
    MODEL_NAME     The model identifier to use for inference.
    HF_TOKEN       Hugging Face / API key (or API_KEY).
- Configure environment access with either:
    ENV_BASE_URL      Base URL of a running env server, or
    LOCAL_IMAGE_NAME  Local Docker image name, or
    IMAGE_NAME        Docker image name.

- The inference script must be named `inference.py` and placed at the repo root.
- OpenAI Client must be used for all LLM calls.

STDOUT FORMAT
- Emit exactly these line types:

    [START] task=<task_name> env=<benchmark> model=<model_name>
    [STEP]  step=<n> action=<action_str> reward=<0.00> done=<true|false> error=<msg|null>
    [END]   success=<true|false> steps=<n> score=<score> rewards=<r1,r2,...,rn>

- `reward` and every item in `rewards` use 2 decimal places.
- `score` must be in [0, 1].
- `done` and `success` are lowercase booleans.
- `error` is `null` when no action error is apparent.
"""

from __future__ import annotations

import asyncio
import os
import random
import re
import textwrap
from typing import Optional

from openai import OpenAI

from dbg_env import (
    DebugEnvironmentAction,
    DebugEnvironmentClient,
    DebugEnvironmentObservation,
    DebugTaskType,
)
from dbg_env.core.action_manager import DebugEnvironmentActionManager


def load_env_file(env_path: str = ".env") -> None:
    """Load simple KEY=VALUE pairs from a local .env file if present."""
    if not os.path.exists(env_path):
        return

    with open(env_path, "r", encoding="utf-8") as env_file:
        for raw_line in env_file:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            normalized_value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key.strip(), normalized_value)


load_env_file()

EXPLICIT_ENV_BASE_URL = os.getenv("ENV_BASE_URL")
IMAGE_NAME = os.getenv("LOCAL_IMAGE_NAME") or os.getenv("IMAGE_NAME") or "pratyax/openenv-debug-env:latest"
API_KEY = os.getenv("HF_TOKEN") or os.getenv("API_KEY")

API_BASE_URL = os.getenv("API_BASE_URL") or "https://router.huggingface.co/v1"
MODEL_NAME = os.getenv("MODEL_NAME") or "Qwen/Qwen2.5-72B-Instruct"
BENCHMARK = os.getenv("DEBUG_BENCHMARK") or "debug_environment"
EPISODE_MAX_STEPS = max(1, int(os.getenv("MAX_STEPS", "15")))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.1"))
DISABLE_LLM = os.getenv("DISABLE_LLM", "0").strip().lower() in {"1", "true", "yes"}
FORCED_GRADER = os.getenv("TASK_NAME")

_ACTION_MANAGER = DebugEnvironmentActionManager()
_RNG = random.SystemRandom()
_NUMBERED_LINE_PATTERN = re.compile(r"^\s*(\d+)\.\s?(.*)$")
_JSON_ACTION_PATTERN = re.compile(
    r'"(?:action|command)"\s*:\s*"([^"]+)"',
    flags=re.IGNORECASE,
)
TASKS = ["easy", "medium", "hard"]

SYSTEM_PROMPT = textwrap.dedent(
    """
    You are controlling a Python debugger in a breakpoint-driven environment.

    Your goal is to identify the buggy function or buggy line and reply with exactly
    one valid debugger command.

    Observation schema:
    - current_function: object with name, numbered_source, docstring, start_line, end_line
    - current_line_number: current absolute line number
    - called_functions_docstrings: docstrings for functions called by the current function
    - current_breakpoints: list of active breakpoint line numbers
    - last_action_output: debugger feedback from the previous command
    - stdout / stderr: program output so far
    - expected_output: description of the desired behavior
    - actual_output: preview of the program's current buggy behavior
    - execution_status: high-level debugger state
    - done_reason: why the episode ended, if it ended

    Allowed commands:
    - step: execute the next step, including entering a called function
    - next: execute the next line in the current frame
    - continue: resume until a breakpoint or program termination
    - break <line_number>: add a breakpoint at an absolute line number
    - remove_break <line_numbers>: remove one or more breakpoints
    - print <variable_name>: inspect a variable while paused
    - return: run until the current function returns
    - restart: restart the program from the entry point
    - submit <line_number>: make your final bug-location guess with the exact line number of the bug

    Termination rules:
    - submit ends the episode immediately
    - if the program finishes or crashes before a correct submit, the episode also ends

    Use expected_output, actual_output, debugger feedback, and numbered_source to reason.
    Do not include explanations, markdown, or extra text.
    ONLY ANSWER WITH THE ALLOWED COMMANDS DON'T RETURN ANYTHING ELSE. DON'T USE ANY TOOL. NEVER HAVE python IN YOUR OUTPUT ONLY REPLY WITH THE ALLOWED COMMAND IN THE SPECIFIED FORMAT
    """
).strip()


def log_start(task: str, env: str, model: str) -> None:
    print(f"[START] task={task} env={env} model={model}", flush=True)


def log_step(
    step: int,
    action: str,
    reward: float,
    done: bool,
    error: Optional[str],
) -> None:
    error_value = _single_line(error) if error else "null"
    print(
        f"[STEP] step={step} action={_single_line(action)} reward={reward:.2f} "
        f"done={str(done).lower()} error={error_value}",
        flush=True,
    )


def log_end(success: bool, steps: int, score: float, rewards: list[float]) -> None:
    rewards_text = ",".join(f"{reward:.2f}" for reward in rewards)
    print(
        f"[END] success={str(success).lower()} steps={steps} "
        f"score={score:.3f} rewards={rewards_text}",
        flush=True,
    )


def select_task_type(task_type=None) -> DebugTaskType:
    if task_type:
        return DebugTaskType(task_type)
    if FORCED_GRADER and FORCED_GRADER.strip():
        return DebugTaskType(FORCED_GRADER.strip().lower())
    return _RNG.choice(list(DebugTaskType))


async def create_env_client() -> DebugEnvironmentClient:
    if EXPLICIT_ENV_BASE_URL:
        client = DebugEnvironmentClient(base_url=EXPLICIT_ENV_BASE_URL)
        await client.connect()
        return client
    if IMAGE_NAME:
        return await DebugEnvironmentClient.from_docker_image(IMAGE_NAME)

    default_base_url = "http://127.0.0.1:8000"
    client = DebugEnvironmentClient(base_url=default_base_url)
    await client.connect()
    return client


def create_llm_client() -> OpenAI | None:
    if DISABLE_LLM or not API_KEY:
        return None
    return OpenAI(base_url=API_BASE_URL, api_key=API_KEY)


def build_user_prompt(
    *,
    task_name: str,
    step: int,
    observation: DebugEnvironmentObservation,
    history: list[str],
) -> str:
    history_block = "\n".join(history[-4:]) if history else "None"
    called_docs = (
        "\n".join(
            f"- {name}: {doc or '<empty>'}"
            for name, doc in sorted(observation.called_functions_docstrings.items())
        )
        or "None"
    )
    return textwrap.dedent(
        f"""
        Task preset: {task_name}
        Step: {step}
        execution_status: {observation.execution_status}
        current_function: {observation.current_function.name or "<none>"}
        current_line_number: {observation.current_line_number}
        current_breakpoints: {observation.current_breakpoints or []}

        expected_output:
        {observation.expected_output or "<empty>"}

        actual_output:
        {observation.actual_output or "<empty>"}

        stdout:
        {observation.stdout or "<empty>"}

        stderr:
        {observation.stderr or "<empty>"}

        last_action_output:
        {observation.last_action_output or "<empty>"}

        called_functions_docstrings:
        {called_docs}

        current_function.numbered_source:
        {observation.current_function.numbered_source or "<empty>"}

        recent_history:
        {history_block}

        Return exactly one valid debugger command.
        """
    ).strip()


def get_model_action(
    client: OpenAI | None,
    *,
    task_name: str,
    step: int,
    observation: DebugEnvironmentObservation,
    history: list[str],
) -> str | None:
    if client is None:
        return None

    user_prompt = build_user_prompt(
        task_name=task_name,
        step=step,
        observation=observation,
        history=history,
    )
    try:
        completion = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=TEMPERATURE,
            stream=False,
        )
    except Exception as exc:
        print(f"[DEBUG] Model request failed: {exc}", flush=True)
        return None

    response_text = (completion.choices[0].message.content or "").strip()
    return extract_valid_action(response_text)


def extract_valid_action(response_text: str) -> str | None:
    if not response_text.strip():
        return None

    candidates: list[str] = []
    json_match = _JSON_ACTION_PATTERN.search(response_text)
    if json_match:
        candidates.append(json_match.group(1))

    stripped = _strip_code_fences(response_text)
    candidates.append(stripped)
    lines = [line.strip().strip("`") for line in stripped.splitlines() if line.strip()]
    candidates.extend(lines)

    seen: set[str] = set()
    for candidate in candidates:
        normalized = _normalize_candidate_action(candidate)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        parsed = _ACTION_MANAGER.parse(normalized)
        if parsed.normalized_command != "invalid":
            return parsed.normalized_command
    return None


def choose_fallback_action(
    observation: DebugEnvironmentObservation,
) -> str:
    if observation.execution_status in {"completed", "exception"}:
        return "restart"
    actions = ["step", "next"]
    lines = _extract_line_numbers(
        observation.current_function.numbered_source,
        observation.current_breakpoints,
    )
    if lines:
        actions.append(f"break {_RNG.choice(lines)}")
    return _RNG.choice(actions)


def _extract_line_numbers(
    numbered_source: str,
    breakpoints: list[int],
) -> list[int]:
    active_breakpoints = set(breakpoints)
    line_numbers: list[int] = []
    for raw_line in numbered_source.splitlines():
        match = _NUMBERED_LINE_PATTERN.match(raw_line)
        if not match:
            continue
        line_number = int(match.group(1))
        if line_number in active_breakpoints:
            continue
        line_numbers.append(line_number)
    return line_numbers


def _normalize_candidate_action(candidate: str) -> str:
    normalized = candidate.strip().strip('"').strip("'")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def _strip_code_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[A-Za-z0-9_-]*\n?", "", stripped)
        stripped = re.sub(r"\n?```$", "", stripped)
    return stripped.strip()


def _extract_error(
    observation: DebugEnvironmentObservation,
    reward: float,
) -> str | None:
    message = (observation.last_action_output or "").strip()
    return message if message and reward <= -0.2 else None


def _single_line(value: str) -> str:
    return " ".join(value.split())

def compute_score(value, min_val, max_val):
    # 1. Standard Min-Max Normalization to get 0.0 to 1.0
    normalized = (value - min_val) / (max_val - min_val)
    
    # 2. Use max() to ensure it isn't lower than 0.01
    # 3. Use min() to ensure it isn't higher than 0.99
    clamped_score = min(0.98, max(0.02, normalized))
    
    return clamped_score

async def main(task_type=None) -> None:
    env: DebugEnvironmentClient | None = None
    model_client = create_llm_client()
    task_type = select_task_type(task_type)
    task_name = task_type.value
    model_name = MODEL_NAME if model_client is not None else "heuristic"

    rewards: list[float] = []
    history: list[str] = []
    steps_taken = 0
    success = False
    score = 0.0

    log_start(task=task_name, env=BENCHMARK, model=model_name)

    try:
        env = await create_env_client()
        result = await env.reset(grader=task_name, max_steps=EPISODE_MAX_STEPS)
        observation = result.observation

        while True:
            if result.done:
                break

            step = steps_taken + 1

            action = get_model_action(
                model_client,
                task_name=task_name,
                step=step,
                observation=observation,
                history=history,
            )
            if action is None:
                action = choose_fallback_action(observation)

            result = await env.step(DebugEnvironmentAction(command=action))
            observation = result.observation
            reward = float(result.reward or 0.0)
            done = bool(result.done)
            error = _extract_error(observation, reward)

            rewards.append(reward)
            steps_taken = step
            history.append(
                f"step={step} action={action} reward={reward:.2f} "
                f"status={observation.execution_status} line={observation.current_line_number}"
            )
            log_step(step=step, action=action, reward=reward, done=done, error=error)

            if done:
                if reward > 9:
                    success = True
                break
        min_score = -10
        max_score = 10
        score = compute_score(sum(rewards), min_score, max_score)
    except Exception as exc:
        print(f"[DEBUG] Inference failed: {exc}", flush=True)
    finally:
        if env is not None:
            try:
                await env.close()
            except Exception as exc:
                print(f"[DEBUG] env.close() error: {exc}", flush=True)
        log_end(success=success, steps=steps_taken, score=score, rewards=rewards)


def cli() -> None:
    for task_type in TASKS:
        asyncio.run(main(task_type))


if __name__ == "__main__":
    cli()

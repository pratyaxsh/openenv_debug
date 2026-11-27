"""Async client for interacting with DebugEnvironment servers."""

from typing import Any

from openenv.core import EnvClient
from openenv.core.client_types import StepResult

from dbg_env.models import (
    DebugEnvironmentAction,
    DebugEnvironmentObservation,
    DebugEnvironmentState,
)


class DebugEnvironmentClient(
    EnvClient[
        DebugEnvironmentAction,
        DebugEnvironmentObservation,
        DebugEnvironmentState,
    ]
):
    """WebSocket client for the DebugEnvironment OpenEnv server."""

    def _step_payload(self, action: DebugEnvironmentAction) -> dict[str, Any]:
        return action.model_dump(exclude={"metadata"})

    def _parse_result(
        self,
        payload: dict[str, Any],
    ) -> StepResult[DebugEnvironmentObservation]:
        obs_data = payload.get("observation", {})
        observation = DebugEnvironmentObservation(
            current_function=obs_data.get("current_function", {}),
            current_line_number=obs_data.get("current_line_number", 0),
            called_functions_docstrings=obs_data.get(
                "called_functions_docstrings",
                {},
            ),
            current_breakpoints=obs_data.get("current_breakpoints", []),
            last_action_output=obs_data.get("last_action_output", ""),
            stdout=obs_data.get("stdout", ""),
            stderr=obs_data.get("stderr", ""),
            expected_output=obs_data.get("expected_output", ""),
            actual_output=obs_data.get("actual_output", ""),
            execution_status=obs_data.get("execution_status", "ready"),
            step_count=obs_data.get("step_count", 0),
            done_reason=obs_data.get("done_reason", ""),
            reward=payload.get("reward"),
            done=payload.get("done", False),
        )
        return StepResult(
            observation=observation,
            reward=payload.get("reward"),
            done=payload.get("done", False),
        )

    def _parse_state(self, payload: dict[str, Any]) -> DebugEnvironmentState:
        return DebugEnvironmentState(**payload)

"""OpenEnv environment implementation for DebugEnviornment."""

from __future__ import annotations

from openenv.core.env_server.interfaces import Environment
from openenv.core.env_server.types import EnvironmentMetadata

try:
    from ..debug_tasks import DebugTaskType
    from ..core import (
        DEFAULT_DEBUG_ENVIORNMENT_CONFIG,
        DebugEnviornmentActionManager,
        DebugEnviornmentConfig,
        DebugEnviornmentObservationManager,
        DebugEnviornmentRewardManager,
        DebugEnviornmentStateManager,
    )
    from ..models import (
        DebugEnviornmentAction,
        DebugEnviornmentObservation,
        DebugEnviornmentState,
    )
except ImportError:  # pragma: no cover
    from debug_tasks import DebugTaskType
    from core import (
        DEFAULT_DEBUG_ENVIORNMENT_CONFIG,
        DebugEnviornmentActionManager,
        DebugEnviornmentConfig,
        DebugEnviornmentObservationManager,
        DebugEnviornmentRewardManager,
        DebugEnviornmentStateManager,
    )
    from models import (
        DebugEnviornmentAction,
        DebugEnviornmentObservation,
        DebugEnviornmentState,
    )


class DebugEnviornment(
    Environment[
        DebugEnviornmentAction,
        DebugEnviornmentObservation,
        DebugEnviornmentState,
    ]
):
    """Breakpoint-driven Python debugging environment."""

    SUPPORTS_CONCURRENT_SESSIONS = False

    def __init__(self, config: DebugEnviornmentConfig | None = None):
        super().__init__()
        self._config = config or DEFAULT_DEBUG_ENVIORNMENT_CONFIG
        self._action_manager = DebugEnviornmentActionManager()
        self._state_manager = DebugEnviornmentStateManager(self._config)
        self._reward_manager = DebugEnviornmentRewardManager(self._config.reward)
        self._observation_manager = DebugEnviornmentObservationManager()

    def reset(
        self,
        seed: int | None = None,
        episode_id: str | None = None,
        *,
        file_path: str | None = None,
        entry_point: str | None = None,
        bug_location: int | None = None,
        source_code: str | None = None,
        expected_output: str | None = None,
        grader: str | DebugTaskType | None = None,
        **_: object,
    ) -> DebugEnviornmentObservation:
        del seed
        self._state_manager.reset(
            file_path=file_path,
            entry_point=entry_point,
            bug_location=bug_location,
            source_code=source_code,
            expected_output=expected_output,
            grader=grader,
            episode_id=episode_id,
        )
        return self._observation_manager.build(
            self._state_manager,
            reward=0.0,
            done=False,
        )

    def step(
        self,
        action: DebugEnviornmentAction,
        timeout_s: float | None = None,
        **_: object,
    ) -> DebugEnviornmentObservation:
        del timeout_s
        parsed_action = self._action_manager.parse(action.command)
        result = self._state_manager.apply_action(parsed_action)
        reward = self._reward_manager.compute_reward(
            self._state_manager.analysis,
            result,
        )

        done = result.done
        if (
            not done
            and self._state_manager.step_count >= self._config.execution.max_steps
        ):
            self._state_manager.mark_max_steps_reached()
            done = True

        return self._observation_manager.build(
            self._state_manager,
            reward=reward,
            done=done,
        )

    @property
    def state(self) -> DebugEnviornmentState:
        return self._state_manager.build_state()

    def get_metadata(self) -> EnvironmentMetadata:
        return EnvironmentMetadata(
            name="DebugEnviornment",
            description=(
                "A breakpoint-driven debugging environment where an agent navigates "
                "Python execution and submits the hidden bug location."
            ),
            version="0.1.0",
            author="OpenAI Codex",
        )

    def close(self) -> None:
        self._state_manager.close()

"""Reward generation for DebugEnviornment."""

from __future__ import annotations

try:
    from .config import RewardConfig
    from .internal_models import (
        ActionExecutionResult,
        ActionType,
        ProgramAnalysisData,
    )
except ImportError:  # pragma: no cover
    from core.config import RewardConfig
    from core.internal_models import ActionExecutionResult, ActionType, ProgramAnalysisData


class DebugEnviornmentRewardManager:
    """Calculates rewards based on transition outcomes."""

    def __init__(self, reward_config: RewardConfig):
        self._reward_config = reward_config

    def compute_reward(
        self,
        analysis: ProgramAnalysisData | None,
        result: ActionExecutionResult,
    ) -> float:
        """Return the scalar reward for a processed action."""
        if not result.valid or result.parsed_action.action_type == ActionType.INVALID:
            return self._reward_config.invalid_action_penalty

        if result.correct_submission is True:
            return self._reward_config.correct_submission

        if result.correct_submission is False:
            return self._reward_config.incorrect_submission

        if result.done_reason == "program_completed_without_submission":
            return self._reward_config.program_completed_without_submission

        if result.parsed_action.action_type == ActionType.REMOVE_BREAK:
            return self._reward_config.remove_breakpoint

        if (
            result.parsed_action.action_type == ActionType.STEP
            and analysis is not None
            and self._entered_error_trace(analysis, result)
        ):
            return self._reward_config.enter_error_trace_via_step

        return self._reward_config.default_action_penalty

    def _entered_error_trace(
        self,
        analysis: ProgramAnalysisData,
        result: ActionExecutionResult,
    ) -> bool:
        before_pause = result.before_snapshot.pause_snapshot if result.before_snapshot else None
        after_pause = result.after_snapshot.pause_snapshot if result.after_snapshot else None
        if before_pause is None or after_pause is None:
            return False

        if len(after_pause.call_stack) <= len(before_pause.call_stack):
            return False

        if after_pause.function_name is None:
            return False

        function_node = analysis.functions.get(after_pause.function_name)
        return bool(function_node and function_node.in_error_trace)

"""Observation construction for DebugEnviornment."""

from __future__ import annotations

from typing import TYPE_CHECKING

try:
    from ..models import DebugEnviornmentObservation, DebugFunctionObservation
except ImportError:  # pragma: no cover
    from models import DebugEnviornmentObservation, DebugFunctionObservation

if TYPE_CHECKING:
    try:
        from .state_manager import DebugEnviornmentStateManager
    except ImportError:  # pragma: no cover
        from core.state_manager import DebugEnviornmentStateManager


class DebugEnviornmentObservationManager:
    """Builds public observations from internal state."""

    def build(
        self,
        state_manager: "DebugEnviornmentStateManager",
        *,
        reward: float | None,
        done: bool,
    ) -> DebugEnviornmentObservation:
        """Create the current public observation."""
        analysis = state_manager.analysis
        snapshot = state_manager.current_session_snapshot
        pause = snapshot.pause_snapshot if snapshot else None

        if analysis is None:
            current_function = DebugFunctionObservation()
            called_docstrings: dict[str, str] = {}
            current_line = 0
        else:
            function_name = (
                pause.function_name
                if pause and pause.function_name in analysis.functions
                else analysis.entry_point
            )
            function_node = analysis.functions[function_name]
            current_function = DebugFunctionObservation(
                name=function_node.name,
                numbered_source=self._number_function_source(function_node),
                docstring=function_node.docstring,
                start_line=function_node.start_line,
                end_line=function_node.end_line,
            )
            called_docstrings = {
                callee: analysis.functions[callee].docstring
                for callee in function_node.calls
                if callee in analysis.functions
            }
            current_line = pause.line_number or 0 if pause else 0

        stdout = snapshot.stdout if snapshot else ""
        stderr = snapshot.stderr if snapshot else ""
        observation = DebugEnviornmentObservation(
            current_function=current_function,
            current_line_number=current_line,
            called_functions_docstrings=called_docstrings,
            current_breakpoints=sorted(state_manager.breakpoints),
            last_action_output=state_manager.last_action_output,
            stdout=stdout,
            stderr=stderr,
            expected_output=state_manager.expected_output,
            actual_output=state_manager.actual_output,
            execution_status=state_manager.execution_status,
            step_count=state_manager.step_count,
            done_reason=state_manager.done_reason or "",
            reward=reward,
            done=done,
            metadata={
                "step_count": state_manager.step_count,
                "done_reason": state_manager.done_reason or "",
            },
        )
        return observation

    def _number_function_source(self, function_node) -> str:
        return "\n".join(
            f"{line_number}. {line}"
            for line_number, line in enumerate(
                function_node.source.splitlines(),
                start=function_node.start_line,
            )
        )

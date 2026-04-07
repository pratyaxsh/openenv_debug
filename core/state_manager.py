"""State orchestration for DebugEnviornment."""

from __future__ import annotations

from uuid import uuid4

try:
    from ..debug_tasks import DebugTaskType, get_debug_task_preset
    from ..models import DebugEnviornmentState, DebugFunctionNode, DebugRuntimeState
    from .config import DebugEnviornmentConfig
    from .debug_state_handler import DebugEnviornmentDebugStateHandler
    from .internal_models import (
        ActionExecutionResult,
        ActionType,
        ExecutionStatus,
        ParsedAction,
        ProgramAnalysisData,
        RuntimeCommand,
        RuntimeInputData,
    )
    from .output_preview import DebugEnviornmentOutputPreviewRunner
    from .program_analyzer import DebugEnviornmentProgramAnalyzer
    from .source_manager import DebugEnviornmentSourceManager
except ImportError:  # pragma: no cover
    from debug_tasks import DebugTaskType, get_debug_task_preset
    from models import DebugEnviornmentState, DebugFunctionNode, DebugRuntimeState
    from core.config import DebugEnviornmentConfig
    from core.debug_state_handler import DebugEnviornmentDebugStateHandler
    from core.internal_models import (
        ActionExecutionResult,
        ActionType,
        ExecutionStatus,
        ParsedAction,
        ProgramAnalysisData,
        RuntimeCommand,
        RuntimeInputData,
    )
    from core.output_preview import DebugEnviornmentOutputPreviewRunner
    from core.program_analyzer import DebugEnviornmentProgramAnalyzer
    from core.source_manager import DebugEnviornmentSourceManager


class DebugEnviornmentStateManager:
    """Keeps hidden state, runtime state, and lifecycle transitions."""

    def __init__(self, config: DebugEnviornmentConfig):
        self._config = config
        self._source_manager = DebugEnviornmentSourceManager(config.execution)
        self._program_analyzer = DebugEnviornmentProgramAnalyzer()
        self._output_preview_runner = DebugEnviornmentOutputPreviewRunner(
            timeout_seconds=config.execution.command_timeout_seconds,
            max_output_characters=config.execution.max_output_characters,
        )

        self.episode_id: str | None = None
        self.step_count = 0
        self.breakpoints: set[int] = set()
        self.last_action = ""
        self.last_action_output = ""
        self.done_reason: str | None = None
        self.expected_output = ""
        self.actual_output = ""

        self._analysis: ProgramAnalysisData | None = None
        self._runtime_input: RuntimeInputData | None = None
        self._session: DebugEnviornmentDebugStateHandler | None = None

    @property
    def analysis(self) -> ProgramAnalysisData | None:
        return self._analysis

    @property
    def execution_status(self) -> str:
        if self.done_reason == "submitted":
            return ExecutionStatus.SUBMITTED.value
        if self.done_reason == "max_steps_reached":
            return ExecutionStatus.MAX_STEPS.value
        snapshot = self.current_session_snapshot
        return snapshot.status.value if snapshot else ExecutionStatus.READY.value

    @property
    def current_session_snapshot(self):
        return self._session.snapshot() if self._session is not None else None

    @property
    def is_done(self) -> bool:
        return self.done_reason is not None

    def reset(
        self,
        *,
        file_path: str | None,
        entry_point: str | None,
        bug_location: int | None,
        source_code: str | None,
        expected_output: str | None = None,
        grader: str | DebugTaskType | None = None,
        episode_id: str | None = None,
    ) -> None:
        """Reset the environment for a new episode."""
        if grader is not None:
            task_preset = get_debug_task_preset(grader)
            file_path = file_path or task_preset.file_path
            entry_point = entry_point or task_preset.entry_point
            bug_location = bug_location if bug_location is not None else task_preset.bug_location
            source_code = source_code or task_preset.source_code
            expected_output = expected_output or task_preset.expected_output

        if not entry_point or not entry_point.strip():
            raise ValueError("entry_point is required.")
        if bug_location is None:
            raise ValueError("bug_location is required.")

        self._dispose_current_session(cleanup_runtime_input=True)

        self._runtime_input = self._source_manager.prepare_runtime_input(
            file_path=file_path,
            entry_point=entry_point.strip(),
            bug_location=bug_location,
            source_code=source_code,
        )
        self._analysis = self._program_analyzer.analyze(
            file_path=self._runtime_input.runtime_file_path,
            source_code=self._runtime_input.source_code,
            entry_point=self._runtime_input.entry_point,
            bug_location=self._runtime_input.bug_location,
        )
        self.episode_id = episode_id or str(uuid4())
        self.step_count = 0
        self.breakpoints.clear()
        self.last_action = ""
        self.done_reason = None
        self.expected_output = (expected_output or "").strip()
        self.actual_output = self._output_preview_runner.build_actual_output(
            target_file=self._runtime_input.runtime_file_path,
            entry_point=self._runtime_input.entry_point,
        )
        self._session = self._build_session(self._runtime_input)
        self._session.start()
        self.last_action_output = "Debugger ready at the entry point."

    def apply_action(self, parsed_action: ParsedAction) -> ActionExecutionResult:
        """Apply a parsed action and return the transition result."""
        self.step_count += 1
        self.last_action = parsed_action.raw_command

        before_snapshot = self.current_session_snapshot
        if self.is_done:
            message = "The episode is already complete. Reset to start a new one."
            self.last_action_output = message
            return ActionExecutionResult(
                parsed_action=parsed_action,
                valid=False,
                message=message,
                before_snapshot=before_snapshot,
                after_snapshot=before_snapshot,
                done=True,
                done_reason=self.done_reason,
            )

        if parsed_action.action_type == ActionType.INVALID:
            message = parsed_action.error_message or "Invalid action."
            self.last_action_output = message
            return ActionExecutionResult(
                parsed_action=parsed_action,
                valid=False,
                message=message,
                before_snapshot=before_snapshot,
                after_snapshot=before_snapshot,
            )

        if self._session is None or self._analysis is None or self._runtime_input is None:
            raise RuntimeError("The environment must be reset before stepping.")

        handler = {
            ActionType.BREAK: self._handle_break,
            ActionType.REMOVE_BREAK: self._handle_remove_break,
            ActionType.PRINT: self._handle_print,
            ActionType.STEP: self._handle_runtime_command,
            ActionType.NEXT: self._handle_runtime_command,
            ActionType.CONTINUE: self._handle_runtime_command,
            ActionType.RETURN: self._handle_runtime_command,
            ActionType.RESTART: self._handle_restart,
            ActionType.SUBMIT: self._handle_submit,
        }[parsed_action.action_type]

        result = handler(parsed_action, before_snapshot)
        self.last_action_output = result.message
        return result

    def mark_max_steps_reached(self) -> None:
        """Mark the current episode as terminated because the step budget is exhausted."""
        self.done_reason = "max_steps_reached"
        self.last_action_output = "Maximum number of steps reached."

    def build_state(self) -> DebugEnviornmentState:
        """Create the serializable state model."""
        runtime_snapshot = self.current_session_snapshot
        pause = runtime_snapshot.pause_snapshot if runtime_snapshot else None

        functions = {
            name: DebugFunctionNode(
                name=node.name,
                source=node.source,
                docstring=node.docstring,
                calls=node.calls,
                callers=node.callers,
                start_line=node.start_line,
                end_line=node.end_line,
                in_error_trace=node.in_error_trace,
            )
            for name, node in (self._analysis.functions.items() if self._analysis else [])
        }

        runtime_state = DebugRuntimeState(
            current_function=pause.function_name or "" if pause else "",
            current_line=pause.line_number or 0 if pause else 0,
            call_stack=pause.call_stack if pause else [],
            locals=pause.locals_repr if pause else {},
            globals=pause.globals_repr if pause else {},
            stdout=runtime_snapshot.stdout if runtime_snapshot else "",
            stderr=runtime_snapshot.stderr if runtime_snapshot else "",
            status=self.execution_status,
        )

        return DebugEnviornmentState(
            episode_id=self.episode_id,
            step_count=self.step_count,
            file_path=self._runtime_input.original_file_path if self._runtime_input else "",
            runtime_file_path=self._runtime_input.runtime_file_path if self._runtime_input else "",
            entry_point=self._runtime_input.entry_point if self._runtime_input else "",
            bug_location=self._analysis.bug_location if self._analysis else 0,
            bug_function=self._analysis.bug_function if self._analysis else "",
            source_code=self._runtime_input.source_code if self._runtime_input else "",
            breakpoints=sorted(self.breakpoints),
            functions=functions,
            runtime=runtime_state,
            expected_output=self.expected_output,
            actual_output=self.actual_output,
            last_action=self.last_action,
            last_action_output=self.last_action_output,
            execution_status=self.execution_status,
            done_reason=self.done_reason or "",
        )

    def close(self) -> None:
        """Clean up the active session and any temporary files."""
        self._dispose_current_session(cleanup_runtime_input=True)

    def _handle_break(
        self,
        parsed_action: ParsedAction,
        before_snapshot,
    ) -> ActionExecutionResult:
        line_number = parsed_action.line_number or 0
        validation_error = self._validate_line_number(line_number)
        if validation_error:
            return self._invalid_result(parsed_action, before_snapshot, validation_error)

        self.breakpoints.add(line_number)
        self._session.set_breakpoint(line_number)
        after_snapshot = self.current_session_snapshot
        message = f"Breakpoint set at line {line_number}."
        return ActionExecutionResult(
            parsed_action=parsed_action,
            valid=True,
            message=message,
            before_snapshot=before_snapshot,
            after_snapshot=after_snapshot,
        )

    def _handle_remove_break(
        self,
        parsed_action: ParsedAction,
        before_snapshot,
    ) -> ActionExecutionResult:
        for line_number in parsed_action.line_numbers:
            validation_error = self._validate_line_number(line_number)
            if validation_error:
                return self._invalid_result(parsed_action, before_snapshot, validation_error)

        removed = [line for line in parsed_action.line_numbers if line in self.breakpoints]
        for line_number in removed:
            self.breakpoints.discard(line_number)
            self._session.remove_breakpoint(line_number)

        message = (
            f"Removed breakpoints at lines {', '.join(str(line) for line in removed)}."
            if removed
            else "No matching breakpoints were removed."
        )
        return ActionExecutionResult(
            parsed_action=parsed_action,
            valid=True,
            message=message,
            before_snapshot=before_snapshot,
            after_snapshot=self.current_session_snapshot,
        )

    def _handle_print(
        self,
        parsed_action: ParsedAction,
        before_snapshot,
    ) -> ActionExecutionResult:
        if before_snapshot is None or before_snapshot.status != ExecutionStatus.PAUSED:
            return self._invalid_result(
                parsed_action,
                before_snapshot,
                "print can only be used while execution is paused.",
            )

        variable_value = self._session.inspect_variable(parsed_action.argument or "")
        if variable_value is None:
            return self._invalid_result(
                parsed_action,
                before_snapshot,
                f"Variable '{parsed_action.argument}' is not available in the current scope.",
            )

        message = f"{parsed_action.argument} = {variable_value}"
        return ActionExecutionResult(
            parsed_action=parsed_action,
            valid=True,
            message=message,
            before_snapshot=before_snapshot,
            after_snapshot=before_snapshot,
        )

    def _handle_runtime_command(
        self,
        parsed_action: ParsedAction,
        before_snapshot,
    ) -> ActionExecutionResult:
        if before_snapshot is None or before_snapshot.status != ExecutionStatus.PAUSED:
            return self._invalid_result(
                parsed_action,
                before_snapshot,
                f"{parsed_action.action_type.value} can only be used while execution is paused.",
            )

        command = {
            ActionType.STEP: RuntimeCommand.STEP,
            ActionType.NEXT: RuntimeCommand.NEXT,
            ActionType.CONTINUE: RuntimeCommand.CONTINUE,
            ActionType.RETURN: RuntimeCommand.RETURN,
        }[parsed_action.action_type]
        after_snapshot = self._session.resume(command)

        done = False
        done_reason = None
        if after_snapshot.status in {ExecutionStatus.COMPLETED, ExecutionStatus.EXCEPTION}:
            done = True
            done_reason = "program_completed_without_submission"
            self.done_reason = done_reason
            if after_snapshot.status == ExecutionStatus.EXCEPTION:
                message = (
                    "Program terminated with an exception before the bug was submitted."
                )
            else:
                message = "Program completed before the bug was submitted."
        else:
            pause = after_snapshot.pause_snapshot
            assert pause is not None  # for mypy and logical completeness
            message = (
                f"Paused in {pause.function_name} at line {pause.line_number} "
                f"after {parsed_action.action_type.value}."
            )

        return ActionExecutionResult(
            parsed_action=parsed_action,
            valid=True,
            message=message,
            before_snapshot=before_snapshot,
            after_snapshot=after_snapshot,
            done=done,
            done_reason=done_reason,
        )

    def _handle_restart(
        self,
        parsed_action: ParsedAction,
        before_snapshot,
    ) -> ActionExecutionResult:
        if self._runtime_input is None:
            return self._invalid_result(
                parsed_action,
                before_snapshot,
                "restart is unavailable before reset.",
            )

        self._dispose_current_session(cleanup_runtime_input=False)
        self._session = self._build_session(self._runtime_input)
        for line_number in sorted(self.breakpoints):
            self._session.set_breakpoint(line_number)
        after_snapshot = self._session.start()
        message = "Program restarted. Existing breakpoints were preserved."
        return ActionExecutionResult(
            parsed_action=parsed_action,
            valid=True,
            message=message,
            before_snapshot=before_snapshot,
            after_snapshot=after_snapshot,
        )

    def _handle_submit(
        self,
        parsed_action: ParsedAction,
        before_snapshot,
    ) -> ActionExecutionResult:
        assert self._analysis is not None
        submit_target = parsed_action.submit_target
        is_correct = submit_target in {
            self._analysis.bug_location,
            self._analysis.bug_function,
        }
        self.done_reason = "submitted"
        if is_correct:
            message = f"Correct bug submission: {submit_target}"
        else:
            message = (
                f"Incorrect bug submission: {submit_target}. "
                f"The bug was not accepted."
            )
        return ActionExecutionResult(
            parsed_action=parsed_action,
            valid=True,
            message=message,
            before_snapshot=before_snapshot,
            after_snapshot=before_snapshot,
            done=True,
            done_reason="submitted",
            correct_submission=is_correct,
        )

    def _invalid_result(
        self,
        parsed_action: ParsedAction,
        before_snapshot,
        message: str,
    ) -> ActionExecutionResult:
        return ActionExecutionResult(
            parsed_action=parsed_action,
            valid=False,
            message=message,
            before_snapshot=before_snapshot,
            after_snapshot=before_snapshot,
            done=self.is_done,
            done_reason=self.done_reason,
        )

    def _build_session(
        self,
        runtime_input: RuntimeInputData,
    ) -> DebugEnviornmentDebugStateHandler:
        return DebugEnviornmentDebugStateHandler(
            target_file=runtime_input.runtime_file_path,
            entry_point=runtime_input.entry_point,
            execution_config=self._config.execution,
        )

    def _dispose_current_session(self, *, cleanup_runtime_input: bool) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None
        if cleanup_runtime_input:
            self._source_manager.cleanup_temporary_file(self._runtime_input)
            self._runtime_input = None
            self._analysis = None

    def _validate_line_number(self, line_number: int) -> str | None:
        if self._analysis is None:
            return "The environment has not been initialized."
        if line_number <= 0:
            return "Line numbers must be positive integers."
        if line_number > self._analysis.total_lines:
            return (
                f"Line {line_number} is outside the available source range "
                f"(1-{self._analysis.total_lines})."
            )
        return None

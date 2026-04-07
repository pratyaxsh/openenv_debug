"""Live debugger runtime for DebugEnviornment."""

from __future__ import annotations

import bdb
import copy
import importlib.util
import io
import sys
import threading
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import FrameType
from typing import Any
from uuid import uuid4

try:
    from .config import ExecutionConfig
    from .internal_models import (
        DebugSessionSnapshot,
        ExecutionStatus,
        PauseSnapshot,
        RuntimeCommand,
    )
except ImportError:  # pragma: no cover
    from core.config import ExecutionConfig
    from core.internal_models import (
        DebugSessionSnapshot,
        ExecutionStatus,
        PauseSnapshot,
        RuntimeCommand,
    )


def _safe_repr(value: Any, max_length: int) -> str:
    try:
        rendered = repr(value)
    except Exception:  # pragma: no cover
        rendered = f"<unrepresentable {type(value).__name__}>"
    if len(rendered) > max_length:
        return f"{rendered[: max_length - 3]}..."
    return rendered


def _sanitize_namespace(
    namespace: dict[str, Any],
    *,
    limit: int,
    max_repr_characters: int,
) -> dict[str, str]:
    result: dict[str, str] = {}
    for index, key in enumerate(sorted(namespace)):
        if index >= limit:
            result["..."] = f"{len(namespace) - limit} more entries"
            break
        if key.startswith("__"):
            continue
        result[key] = _safe_repr(namespace[key], max_repr_characters)
    return result


class _TargetFileDebugger(bdb.Bdb):
    """Bdb wrapper that only pauses inside the target file."""

    def __init__(
        self,
        target_file: str,
        execution_config: ExecutionConfig,
        pause_callback,
    ):
        super().__init__()
        self._target_file = self.canonic(target_file)
        self._execution_config = execution_config
        self._pause_callback = pause_callback
        self._active_resume_command: RuntimeCommand | None = None
        self._initial_break_pending = True
        self._last_return_value: str | None = None

    def stop_here(self, frame: FrameType) -> bool:
        if self.canonic(frame.f_code.co_filename) != self._target_file:
            return False
        return super().stop_here(frame)

    def user_line(self, frame: FrameType) -> None:
        if self._initial_break_pending:
            reason = "start"
            self._initial_break_pending = False
        elif self._has_breakpoint(frame) and self._active_resume_command == RuntimeCommand.CONTINUE:
            reason = "breakpoint"
        else:
            reason = self._active_resume_command.value if self._active_resume_command else "pause"

        self._pause_callback(
            frame=frame,
            event="line",
            reason=reason,
            return_value_repr=self._last_return_value,
        )
        self._last_return_value = None

    def user_call(self, frame: FrameType, argument_list: list[str]) -> None:
        # We pause on the first executable line of the callee instead.
        return None

    def user_return(self, frame: FrameType, return_value: Any) -> None:
        self._last_return_value = _safe_repr(
            return_value,
            self._execution_config.max_repr_characters,
        )
        if self._active_resume_command == RuntimeCommand.RETURN:
            self.set_step()

    def user_exception(self, frame: FrameType, exc_info) -> None:
        exc_type, exc_value, _ = exc_info
        self._last_return_value = f"{exc_type.__name__}: {exc_value}"

    def _has_breakpoint(self, frame: FrameType) -> bool:
        filename = self.canonic(frame.f_code.co_filename)
        return frame.f_lineno in self.breaks.get(filename, [])


class DebugEnviornmentDebugStateHandler:
    """Owns the traced debugging session for one episode."""

    def __init__(
        self,
        *,
        target_file: str,
        entry_point: str,
        execution_config: ExecutionConfig,
    ):
        self._target_file = str(Path(target_file).expanduser().resolve())
        self._entry_point = entry_point
        self._execution_config = execution_config

        self._stdout_buffer = io.StringIO()
        self._stderr_buffer = io.StringIO()
        self._condition = threading.Condition()
        self._thread: threading.Thread | None = None
        self._paused_frame: FrameType | None = None
        self._pause_snapshot: PauseSnapshot | None = None
        self._pending_command: RuntimeCommand | None = None
        self._status = ExecutionStatus.READY
        self._done_reason: str | None = None
        self._exception_text: str | None = None
        self._breakpoints: set[int] = set()
        self._abort_requested = False
        self._module_name = f"_debug_enviornment_runtime_{uuid4().hex}"
        self._debugger = _TargetFileDebugger(
            target_file=self._target_file,
            execution_config=execution_config,
            pause_callback=self._handle_pause,
        )

    def start(self) -> DebugSessionSnapshot:
        """Start the target program and pause at the entry point."""
        with self._condition:
            self._status = ExecutionStatus.RUNNING

        self._thread = threading.Thread(
            target=self._run_target_program,
            name="debug-enviornment-runtime",
            daemon=True,
        )
        self._thread.start()
        self._wait_for_stop("start")
        return self.snapshot()

    def resume(self, command: RuntimeCommand) -> DebugSessionSnapshot:
        """Resume execution until the next debugger stop or termination."""
        with self._condition:
            if self._status != ExecutionStatus.PAUSED:
                raise RuntimeError("The program is not paused.")
            self._pending_command = command
            self._debugger._active_resume_command = command
            self._status = ExecutionStatus.RUNNING
            self._condition.notify_all()

        self._wait_for_stop(command.value)
        return self.snapshot()

    def set_breakpoint(self, line_number: int) -> None:
        """Register a new breakpoint."""
        self._debugger.set_break(self._target_file, line_number)
        with self._condition:
            self._breakpoints.add(line_number)

    def remove_breakpoint(self, line_number: int) -> None:
        """Remove a breakpoint if it exists."""
        if line_number in self._breakpoints:
            self._debugger.clear_break(self._target_file, line_number)
        with self._condition:
            self._breakpoints.discard(line_number)

    def inspect_variable(self, variable_name: str) -> str | None:
        """Return a stringified variable value from the paused frame."""
        with self._condition:
            if self._status != ExecutionStatus.PAUSED or self._paused_frame is None:
                return None
            if variable_name in self._paused_frame.f_locals:
                return _safe_repr(
                    self._paused_frame.f_locals[variable_name],
                    self._execution_config.max_repr_characters,
                )
            if variable_name in self._paused_frame.f_globals:
                return _safe_repr(
                    self._paused_frame.f_globals[variable_name],
                    self._execution_config.max_repr_characters,
                )
        return None

    def snapshot(self) -> DebugSessionSnapshot:
        """Return a serializable snapshot of the debugger session."""
        with self._condition:
            return DebugSessionSnapshot(
                status=self._status,
                pause_snapshot=copy.deepcopy(self._pause_snapshot),
                stdout=self._trim_output(self._stdout_buffer.getvalue()),
                stderr=self._trim_output(self._stderr_buffer.getvalue()),
                breakpoints=set(self._breakpoints),
                done_reason=self._done_reason,
                exception_text=self._exception_text,
            )

    def close(self) -> None:
        """Stop the debugging thread and clear any breakpoints."""
        with self._condition:
            if self._status == ExecutionStatus.PAUSED:
                self._abort_requested = True
                self._pending_command = RuntimeCommand.ABORT
                self._condition.notify_all()
        if self._thread is not None:
            self._thread.join(timeout=self._execution_config.command_timeout_seconds)
        self._debugger.clear_all_file_breaks(self._target_file)

    def _run_target_program(self) -> None:
        module_dir = str(Path(self._target_file).parent)
        sys_path_added = False
        if module_dir not in sys.path:
            sys.path.insert(0, module_dir)
            sys_path_added = True

        try:
            with redirect_stdout(self._stdout_buffer), redirect_stderr(self._stderr_buffer):
                module = self._load_module()
                entry_point = getattr(module, self._entry_point, None)
                if not callable(entry_point):
                    raise ValueError(
                        f"Entry point '{self._entry_point}' is not defined or not callable.",
                    )
                self._debugger.reset()
                self._debugger.set_step()
                self._debugger.runcall(entry_point)
            self._mark_finished(
                status=ExecutionStatus.COMPLETED,
                done_reason="program_completed",
            )
        except bdb.BdbQuit:
            self._mark_finished(
                status=ExecutionStatus.COMPLETED,
                done_reason="program_aborted" if self._abort_requested else "program_completed",
            )
        except BaseException as exc:
            traceback_text = traceback.format_exc()
            self._stderr_buffer.write(traceback_text)
            self._mark_finished(
                status=ExecutionStatus.EXCEPTION,
                done_reason="program_completed_with_exception",
                exception_text=f"{type(exc).__name__}: {exc}",
            )
        finally:
            sys.modules.pop(self._module_name, None)
            if sys_path_added and module_dir in sys.path:
                sys.path.remove(module_dir)

    def _load_module(self):
        spec = importlib.util.spec_from_file_location(self._module_name, self._target_file)
        if spec is None or spec.loader is None:
            raise ImportError(f"Could not load module from {self._target_file}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[self._module_name] = module
        spec.loader.exec_module(module)
        return module

    def _handle_pause(
        self,
        *,
        frame: FrameType,
        event: str,
        reason: str,
        return_value_repr: str | None,
    ) -> None:
        with self._condition:
            self._paused_frame = frame
            self._pause_snapshot = self._build_pause_snapshot(
                frame,
                event=event,
                reason=reason,
                return_value_repr=return_value_repr,
            )
            self._status = ExecutionStatus.PAUSED
            self._done_reason = None
            self._condition.notify_all()

            while self._pending_command is None and not self._abort_requested:
                self._condition.wait()

            if self._abort_requested:
                self._pending_command = None
                self._status = ExecutionStatus.RUNNING
                self._debugger.set_quit()
                return

            command = self._pending_command
            self._pending_command = None
            self._status = ExecutionStatus.RUNNING

        if command == RuntimeCommand.STEP:
            self._debugger.set_step()
        elif command == RuntimeCommand.NEXT:
            self._debugger.set_next(frame)
        elif command == RuntimeCommand.CONTINUE:
            self._debugger.set_continue()
        elif command == RuntimeCommand.RETURN:
            self._debugger.set_return(frame)
        else:
            self._debugger.set_quit()

    def _build_pause_snapshot(
        self,
        frame: FrameType,
        *,
        event: str,
        reason: str,
        return_value_repr: str | None,
    ) -> PauseSnapshot:
        call_stack = self._build_call_stack(frame)
        return PauseSnapshot(
            function_name=frame.f_code.co_name,
            line_number=frame.f_lineno,
            call_stack=call_stack,
            locals_repr=_sanitize_namespace(
                frame.f_locals,
                limit=self._execution_config.namespace_item_limit,
                max_repr_characters=self._execution_config.max_repr_characters,
            ),
            globals_repr=_sanitize_namespace(
                frame.f_globals,
                limit=self._execution_config.namespace_item_limit,
                max_repr_characters=self._execution_config.max_repr_characters,
            ),
            event=event,
            reason=reason,
            return_value_repr=return_value_repr,
        )

    def _build_call_stack(self, frame: FrameType) -> list[str]:
        call_stack: list[str] = []
        current = frame
        while current is not None:
            if self._debugger.canonic(current.f_code.co_filename) == self._target_file:
                call_stack.append(current.f_code.co_name)
            current = current.f_back
        call_stack.reverse()
        return call_stack

    def _mark_finished(
        self,
        *,
        status: ExecutionStatus,
        done_reason: str,
        exception_text: str | None = None,
    ) -> None:
        with self._condition:
            self._status = status
            self._done_reason = done_reason
            self._exception_text = exception_text
            self._paused_frame = None
            self._pending_command = None
            self._condition.notify_all()

    def _wait_for_stop(self, operation_name: str) -> None:
        with self._condition:
            did_stop = self._condition.wait_for(
                lambda: self._status
                in {
                    ExecutionStatus.PAUSED,
                    ExecutionStatus.COMPLETED,
                    ExecutionStatus.EXCEPTION,
                },
                timeout=self._execution_config.command_timeout_seconds,
            )
            if not did_stop:
                raise TimeoutError(
                    f"Timed out while waiting for debugger operation '{operation_name}' to finish.",
                )

    def _trim_output(self, output: str) -> str:
        if len(output) <= self._execution_config.max_output_characters:
            return output
        return output[-self._execution_config.max_output_characters :]

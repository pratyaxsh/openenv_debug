"""Internal dataclasses and enums used by the DebugEnvironment core."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ActionType(str, Enum):
    """Supported action categories."""

    STEP = "step"
    NEXT = "next"
    CONTINUE = "continue"
    BREAK = "break"
    REMOVE_BREAK = "remove_break"
    PRINT = "print"
    RETURN = "return"
    RESTART = "restart"
    SUBMIT = "submit"
    INVALID = "invalid"


class RuntimeCommand(str, Enum):
    """Debugger commands that resume execution."""

    STEP = "step"
    NEXT = "next"
    CONTINUE = "continue"
    RETURN = "return"
    ABORT = "abort"


class ExecutionStatus(str, Enum):
    """High-level runtime status."""

    READY = "ready"
    PAUSED = "paused"
    RUNNING = "running"
    COMPLETED = "completed"
    EXCEPTION = "exception"
    SUBMITTED = "submitted"
    MAX_STEPS = "max_steps"


@dataclass
class FunctionNodeData:
    """Structured function description derived from AST."""

    name: str
    source: str
    docstring: str
    calls: list[str]
    callers: list[str]
    start_line: int
    end_line: int
    in_error_trace: bool = False


@dataclass
class ProgramAnalysisData:
    """Program analysis used for hidden state and observations."""

    file_path: str
    source_code: str
    numbered_lines: list[str]
    functions: dict[str, FunctionNodeData]
    entry_point: str
    bug_location: int
    bug_function: str

    @property
    def total_lines(self) -> int:
        return len(self.numbered_lines)


@dataclass
class PauseSnapshot:
    """A debugger pause point."""

    function_name: str | None
    line_number: int | None
    call_stack: list[str]
    locals_repr: dict[str, str]
    globals_repr: dict[str, str]
    event: str
    reason: str
    return_value_repr: str | None = None


@dataclass
class DebugSessionSnapshot:
    """Serializable snapshot of the active debugger session."""

    status: ExecutionStatus
    pause_snapshot: PauseSnapshot | None
    stdout: str
    stderr: str
    breakpoints: set[int]
    done_reason: str | None = None
    exception_text: str | None = None


@dataclass
class ParsedAction:
    """Parsed action command."""

    action_type: ActionType
    raw_command: str
    normalized_command: str
    argument: str | None = None
    line_number: int | None = None
    line_numbers: tuple[int, ...] = field(default_factory=tuple)
    submit_target: str | int | None = None
    error_message: str | None = None


@dataclass
class ActionExecutionResult:
    """Outcome of applying an action inside the state manager."""

    parsed_action: ParsedAction
    valid: bool
    message: str
    before_snapshot: DebugSessionSnapshot | None = None
    after_snapshot: DebugSessionSnapshot | None = None
    done: bool = False
    done_reason: str | None = None
    correct_submission: bool | None = None


@dataclass
class RuntimeInputData:
    """Normalized program input for a running episode."""

    original_file_path: str
    runtime_file_path: str
    entry_point: str
    bug_location: int
    source_code: str
    temporary_file_path: str | None = None

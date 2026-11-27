"""Public Pydantic models for the DebugEnvironment environment."""

from pydantic import BaseModel, Field

from openenv.core.env_server.types import Action, Observation, State


class DebugFunctionObservation(BaseModel):
    """Function context exposed to the agent."""

    name: str = Field(default="", description="Name of the current function")
    numbered_source: str = Field(
        default="",
        description="Current function source with absolute line numbers",
    )
    docstring: str = Field(
        default="",
        description="Docstring for the current function",
    )
    start_line: int = Field(default=0, ge=0, description="First line of the function")
    end_line: int = Field(default=0, ge=0, description="Last line of the function")


class DebugFunctionNode(BaseModel):
    """Structured function node used in hidden state."""

    name: str = Field(..., description="Function name")
    source: str = Field(default="", description="Raw function source")
    docstring: str = Field(default="", description="Function docstring")
    calls: list[str] = Field(default_factory=list, description="Functions called here")
    callers: list[str] = Field(
        default_factory=list,
        description="Functions that call this function",
    )
    start_line: int = Field(..., ge=0, description="Function start line")
    end_line: int = Field(..., ge=0, description="Function end line")
    in_error_trace: bool = Field(
        default=False,
        description="Whether this function is on the propagated bug trace",
    )


class DebugRuntimeState(BaseModel):
    """Runtime debugger state."""

    current_function: str = Field(default="", description="Active function name")
    current_line: int = Field(default=0, ge=0, description="Current line number")
    call_stack: list[str] = Field(default_factory=list, description="Current call stack")
    locals: dict[str, str] = Field(
        default_factory=dict,
        description="Stringified local variables",
    )
    globals: dict[str, str] = Field(
        default_factory=dict,
        description="Stringified global variables",
    )
    stdout: str = Field(default="", description="Captured stdout")
    stderr: str = Field(default="", description="Captured stderr")
    status: str = Field(default="ready", description="Debugger execution status")


class DebugEnvironmentAction(Action):
    """PDB-like action command."""

    command: str = Field(
        ...,
        min_length=1,
        description=(
            "Debugger command such as 'step', 'next', 'continue', "
            "'break 12', 'print x', or 'submit foo'."
        ),
    )


class DebugEnvironmentObservation(Observation):
    """Observation returned to the agent after each action."""

    current_function: DebugFunctionObservation = Field(
        default_factory=DebugFunctionObservation,
        description="Current function context",
    )
    current_line_number: int = Field(
        default=0,
        ge=0,
        description="Current absolute line number",
    )
    called_functions_docstrings: dict[str, str] = Field(
        default_factory=dict,
        description="Docstrings for functions called by the current function",
    )
    current_breakpoints: list[int] = Field(
        default_factory=list,
        description="Active breakpoints",
    )
    last_action_output: str = Field(
        default="",
        description="Debugger feedback from the most recent action",
    )
    stdout: str = Field(default="", description="Captured stdout so far")
    stderr: str = Field(default="", description="Captured stderr so far")
    expected_output: str = Field(
        default="",
        description="Optional user-provided expected program output summary",
    )
    actual_output: str = Field(
        default="",
        description="Reset-time preview of the current program's actual behavior",
    )
    execution_status: str = Field(
        default="ready",
        description="High-level execution status",
    )
    step_count: int = Field(default=0, ge=0, description="Number of actions taken")
    done_reason: str = Field(
        default="",
        description="Why the episode ended, if it has ended",
    )


class DebugEnvironmentState(State):
    """Internal environment state."""

    file_path: str = Field(default="", description="Original file path provided to reset")
    runtime_file_path: str = Field(
        default="",
        description="File path actually executed by the debugger",
    )
    entry_point: str = Field(default="", description="Entry-point function name")
    bug_location: int = Field(default=0, ge=0, description="Hidden bug line number")
    bug_function: str = Field(default="", description="Hidden buggy function name")
    source_code: str = Field(default="", description="Source code under analysis")
    breakpoints: list[int] = Field(default_factory=list, description="Active breakpoints")
    functions: dict[str, DebugFunctionNode] = Field(
        default_factory=dict,
        description="Structured function graph",
    )
    runtime: DebugRuntimeState = Field(
        default_factory=DebugRuntimeState,
        description="Runtime debugger state",
    )
    expected_output: str = Field(
        default="",
        description="Optional expected program output summary shown to the agent",
    )
    actual_output: str = Field(
        default="",
        description="Reset-time preview of the program's actual behavior",
    )
    last_action: str = Field(default="", description="Most recent raw action command")
    last_action_output: str = Field(
        default="",
        description="Most recent debugger feedback",
    )
    execution_status: str = Field(
        default="ready",
        description="Current execution status",
    )
    done_reason: str = Field(
        default="",
        description="Termination reason when the episode is done",
    )

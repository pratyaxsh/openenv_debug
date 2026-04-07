"""Config objects for the DebugEnviornment environment."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RewardConfig:
    """Reward values used by the reward manager."""

    enter_error_trace_via_step: float = 0.1
    correct_submission: float = 10.0
    remove_breakpoint: float = 0.0
    default_action_penalty: float = -0.1
    invalid_action_penalty: float = -0.2
    incorrect_submission: float = -5.0
    program_completed_without_submission: float = -10.0


@dataclass(frozen=True)
class ExecutionConfig:
    """Execution knobs used by the debugger runtime."""

    max_steps: int = 100
    command_timeout_seconds: float = 5.0
    temp_source_prefix: str = "debug_enviornment_"
    temp_source_suffix: str = ".py"
    max_output_characters: int = 12000
    namespace_item_limit: int = 50
    max_repr_characters: int = 240


@dataclass(frozen=True)
class UiConfig:
    """UI-facing config used by the custom Gradio tab."""

    available_actions: tuple[str, ...] = (
        "step",
        "next",
        "continue",
        "break <line_number>",
        "remove_break <line_numbers>",
        "print <var>",
        "return",
        "restart",
        "submit <function | line>",
    )
    code_editor_lines: int = 24
    observation_panel_height: int = 320
    default_sample_file_relative_path: str = "resources/default_debug_program.py"
    default_sample_entry_point: str = "main"
    default_sample_bug_line: int = 12


@dataclass(frozen=True)
class DebugEnviornmentConfig:
    """Top-level environment config."""

    reward: RewardConfig = RewardConfig()
    execution: ExecutionConfig = ExecutionConfig()
    ui: UiConfig = UiConfig()


DEFAULT_DEBUG_ENVIORNMENT_CONFIG = DebugEnviornmentConfig()

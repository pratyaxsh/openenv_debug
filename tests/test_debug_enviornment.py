"""Tests for the DebugEnviornment environment."""

from __future__ import annotations

import textwrap

import pytest

from core.config import DebugEnviornmentConfig, ExecutionConfig
from models import DebugEnviornmentAction
from server.debug_enviornment import DebugEnviornment
from ui.gradio_ui import render_code_view


def _line_number(source_code: str, snippet: str) -> int:
    for line_number, line in enumerate(source_code.splitlines(), start=1):
        if snippet in line:
            return line_number
    raise AssertionError(f"Snippet not found in source: {snippet}")


@pytest.fixture
def sample_program():
    source_code = textwrap.dedent(
        """\
        def helper(value):
            \"\"\"Subtract one from the input.\"\"\"
            return value - 1

        def buggy_divide(value):
            \"\"\"Divide by zero by mistake.\"\"\"
            denominator = value - value
            return 10 / denominator

        def main():
            \"\"\"Entry point.\"\"\"
            start = helper(3)
            result = buggy_divide(start)
            return result
        """
    )
    return {
        "source_code": source_code,
        "bug_line": _line_number(source_code, "return 10 / denominator"),
        "call_line": _line_number(source_code, "result = buggy_divide(start)"),
    }


def _create_env(sample_program, config: DebugEnviornmentConfig | None = None):
    env = DebugEnviornment(config=config)
    initial_observation = env.reset(
        entry_point="main",
        bug_location=sample_program["bug_line"],
        source_code=sample_program["source_code"],
    )
    return env, initial_observation


def test_reset_builds_hidden_state_and_initial_observation(sample_program):
    env, observation = _create_env(sample_program)
    try:
        state = env.state
        assert observation.current_function.name == "main"
        assert observation.reward == 0.0
        assert observation.done is False
        assert state.functions["buggy_divide"].in_error_trace is True
        assert state.functions["main"].in_error_trace is True
        assert state.functions["helper"].in_error_trace is False
        assert state.bug_location == sample_program["bug_line"]
        assert state.runtime.status == "paused"
    finally:
        env.close()


def test_reset_exposes_expected_and_actual_output(sample_program):
    env = DebugEnviornment()
    try:
        observation = env.reset(
            entry_point="main",
            bug_location=sample_program["bug_line"],
            source_code=sample_program["source_code"],
            expected_output="The program should return a numeric result without crashing.",
        )
        assert (
            observation.expected_output
            == "The program should return a numeric result without crashing."
        )
        assert "ZeroDivisionError" in observation.actual_output
        assert "exception:" in observation.actual_output
        assert env.state.expected_output == observation.expected_output
        assert env.state.actual_output == observation.actual_output
    finally:
        env.close()


def test_break_continue_print_and_remove_break_work(sample_program):
    env, _ = _create_env(sample_program)
    try:
        break_result = env.step(
            DebugEnviornmentAction(command=f"break {sample_program['bug_line']}")
        )
        assert break_result.reward == -0.1
        assert env.state.breakpoints == [sample_program["bug_line"]]

        continue_result = env.step(DebugEnviornmentAction(command="continue"))
        assert continue_result.reward == -0.1
        assert continue_result.current_line_number == sample_program["bug_line"]
        assert continue_result.current_function.name == "buggy_divide"

        print_result = env.step(DebugEnviornmentAction(command="print denominator"))
        assert print_result.reward == -0.1
        assert "denominator = 0" in print_result.last_action_output

        remove_result = env.step(
            DebugEnviornmentAction(command=f"remove_break {sample_program['bug_line']}")
        )
        assert remove_result.reward == 0.0
        assert remove_result.current_breakpoints == []
        assert env.state.breakpoints == []
    finally:
        env.close()


def test_step_into_error_trace_is_rewarded_but_return_is_not(sample_program):
    safe_program = textwrap.dedent(
        """\
        def child(value):
            \"\"\"Multiply the input.\"\"\"
            doubled = value * 2
            return doubled

        def main():
            \"\"\"Entry point.\"\"\"
            number = 3
            result = child(number)
            return result
        """
    )
    call_line = _line_number(safe_program, "result = child(number)")
    bug_line = _line_number(safe_program, "return doubled")
    env = DebugEnviornment()
    try:
        env.reset(
            entry_point="main",
            bug_location=bug_line,
            source_code=safe_program,
        )
        env.step(DebugEnviornmentAction(command=f"break {call_line}"))
        env.step(DebugEnviornmentAction(command="continue"))

        step_result = env.step(DebugEnviornmentAction(command="step"))
        assert step_result.reward == 0.1
        assert step_result.current_function.name == "child"

        return_result = env.step(DebugEnviornmentAction(command="return"))
        assert return_result.reward == -0.1
        assert return_result.current_function.name == "main"
        assert return_result.done is False
    finally:
        env.close()


def test_restart_preserves_breakpoints(sample_program):
    env, _ = _create_env(sample_program)
    try:
        env.step(DebugEnviornmentAction(command=f"break {sample_program['bug_line']}"))
        env.step(DebugEnviornmentAction(command="continue"))

        restart_result = env.step(DebugEnviornmentAction(command="restart"))
        assert restart_result.reward == -0.1
        assert restart_result.current_breakpoints == [sample_program["bug_line"]]
        assert env.state.breakpoints == [sample_program["bug_line"]]

        continue_result = env.step(DebugEnviornmentAction(command="continue"))
        assert continue_result.current_line_number == sample_program["bug_line"]
    finally:
        env.close()


@pytest.mark.parametrize(
    ("command", "expected_message"),
    [
        ("dance", "Unknown action"),
        ("break 999", "outside the available source range"),
        ("print missing_value", "not available in the current scope"),
    ],
)
def test_invalid_actions_are_penalized(sample_program, command, expected_message):
    env, _ = _create_env(sample_program)
    try:
        result = env.step(DebugEnviornmentAction(command=command))
        assert result.reward == -0.2
        assert result.done is False
        assert expected_message in result.last_action_output
    finally:
        env.close()


@pytest.mark.parametrize("target_kind", ["function", "line"])
def test_correct_submission_succeeds(sample_program, target_kind):
    env, _ = _create_env(sample_program)
    try:
        target = (
            "buggy_divide"
            if target_kind == "function"
            else str(sample_program["bug_line"])
        )
        result = env.step(DebugEnviornmentAction(command=f"submit {target}"))
        assert result.reward == 10.0
        assert result.done is True
        assert result.done_reason == "submitted"
    finally:
        env.close()


def test_incorrect_submission_fails(sample_program):
    env, _ = _create_env(sample_program)
    try:
        result = env.step(DebugEnviornmentAction(command="submit helper"))
        assert result.reward == -5.0
        assert result.done is True
        assert result.done_reason == "submitted"
    finally:
        env.close()


def test_program_completion_without_submission_returns_penalty_and_stderr(sample_program):
    env, _ = _create_env(sample_program)
    try:
        env.step(DebugEnviornmentAction(command=f"break {sample_program['bug_line']}"))
        env.step(DebugEnviornmentAction(command="continue"))

        result = env.step(DebugEnviornmentAction(command="next"))
        assert result.reward == -10.0
        assert result.done is True
        assert result.execution_status == "exception"
        assert "ZeroDivisionError" in result.stderr
        assert result.done_reason == "program_completed_without_submission"
    finally:
        env.close()


def test_max_steps_terminates_episode(sample_program):
    config = DebugEnviornmentConfig(
        execution=ExecutionConfig(max_steps=1),
    )
    env, _ = _create_env(sample_program, config=config)
    try:
        result = env.step(
            DebugEnviornmentAction(command=f"break {sample_program['bug_line']}")
        )
        assert result.done is True
        assert result.done_reason == "max_steps_reached"
        assert result.execution_status == "max_steps"
    finally:
        env.close()


def test_render_code_view_highlights_current_line_and_breakpoint(sample_program):
    html_output = render_code_view(
        sample_program["source_code"],
        current_line=sample_program["bug_line"],
        breakpoints=[sample_program["bug_line"]],
        current_function_start=sample_program["bug_line"] - 1,
        current_function_end=sample_program["bug_line"],
    )
    assert "current" in html_output
    assert "●" in html_output
    assert str(sample_program["bug_line"]) in html_output

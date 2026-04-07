"""Custom Gradio tab for DebugEnviornment."""

from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Sequence

import gradio as gr

try:
    from ..core import DEFAULT_DEBUG_ENVIORNMENT_CONFIG
    from ..debug_tasks import get_debug_task_preset, list_debug_task_types
    from ..models import DebugEnviornmentAction, DebugEnviornmentObservation
except ImportError:  # pragma: no cover
    from core import DEFAULT_DEBUG_ENVIORNMENT_CONFIG
    from debug_tasks import get_debug_task_preset, list_debug_task_types
    from models import DebugEnviornmentAction, DebugEnviornmentObservation


_CODE_VIEW_STYLE = """
<style>
.debug-viewer {
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 18px;
    overflow: hidden;
    background:
        radial-gradient(circle at top right, rgba(59, 130, 246, 0.18), transparent 34%),
        linear-gradient(180deg, #020617 0%, #0f172a 100%);
    box-shadow: 0 14px 40px rgba(2, 6, 23, 0.45);
}
.debug-viewer table {
    width: 100%;
    border-collapse: collapse;
    font-family: "Fira Code", "JetBrains Mono", monospace;
    font-size: 0.92rem;
}
.debug-viewer td {
    padding: 0.28rem 0.45rem;
    vertical-align: top;
}
.debug-viewer .bp {
    width: 2rem;
    text-align: center;
    color: #fbbf24;
}
.debug-viewer .line {
    width: 4rem;
    color: #67e8f9;
    text-align: right;
    border-right: 1px solid rgba(103, 232, 249, 0.14);
}
.debug-viewer .code {
    white-space: pre-wrap;
    word-break: break-word;
    color: #dbeafe;
}
.debug-viewer tr.context {
    background: rgba(15, 23, 42, 0.78);
}
.debug-viewer tr.current {
    background: rgba(37, 99, 235, 0.28);
}
.debug-viewer .empty {
    padding: 1rem 1.25rem;
    color: #cbd5e1;
    font-family: "IBM Plex Sans", sans-serif;
}
</style>
"""

_NUMBERED_LINE_PATTERN = re.compile(r"^\s*(\d+)\.\s?(.*)$")
_CUSTOM_PRESET_TASK = "custom"


def render_code_view(
    source_code: str,
    current_line: int,
    breakpoints: Sequence[int],
    current_function_start: int = 0,
    current_function_end: int = 0,
) -> str:
    """Render a code block with breakpoint dots and line highlighting."""
    if not source_code.strip():
        return (
            _CODE_VIEW_STYLE
            + "<div class='debug-viewer'><div class='empty'>Reset or step the environment to view the current observation source.</div></div>"
        )

    breakpoint_set = set(breakpoints)
    lines = source_code.splitlines()
    rows: list[str] = []
    for fallback_line_number, line in enumerate(lines, start=1):
        line_number, code_text = _parse_display_line(line, fallback_line_number)
        classes: list[str] = []
        in_current_context = (
            current_function_start <= line_number <= current_function_end
            if current_function_start and current_function_end
            else False
        )
        if (current_function_start and current_function_end) and not in_current_context:
            continue
        if in_current_context:
            classes.append("context")
        if line_number == current_line:
            classes.append("current")
        dot = "●" if line_number in breakpoint_set else ""
        class_attr = f" class='{' '.join(classes)}'" if classes else ""
        code_html = html.escape(code_text) if code_text else "&nbsp;"
        rows.append(
            f"<tr{class_attr}>"
            f"<td class='bp'>{dot}</td>"
            f"<td class='line'>{line_number}</td>"
            f"<td class='code'>{code_html}</td>"
            "</tr>"
        )

    return _CODE_VIEW_STYLE + "<div class='debug-viewer'><table>" + "".join(rows) + "</table></div>"


def _parse_display_line(raw_line: str, fallback_line_number: int) -> tuple[int, str]:
    match = _NUMBERED_LINE_PATTERN.match(raw_line)
    if match:
        return int(match.group(1)), match.group(2)
    return fallback_line_number, raw_line


def resolve_preset_task_inputs(
    grader: str | None,
    current_file_path: str,
    current_source_code: str,
    current_entry_point: str,
    current_bug_location: float | None,
    current_expected_output: str,
) -> tuple[str, str, str, float | None, str]:
    """Populate UI inputs from a preset task without disturbing manual mode."""
    normalized_grader = _normalize_preset_task(grader)
    if normalized_grader is None:
        return (
            current_file_path,
            current_source_code,
            current_entry_point,
            current_bug_location,
            current_expected_output,
        )

    preset = get_debug_task_preset(normalized_grader)
    return (
        preset.file_path,
        preset.source_code,
        preset.entry_point,
        preset.bug_location,
        preset.expected_output,
    )


def build_debug_enviornment_ui(
    web_manager,
    action_fields,
    metadata,
    is_chat_env,
    title,
    quick_start_md,
):
    """Build the custom Gradio tab mounted by OpenEnv."""
    del action_fields, is_chat_env, title, quick_start_md

    ui_config = DEFAULT_DEBUG_ENVIORNMENT_CONFIG.ui
    env = web_manager.env
    action_help = "\n".join(f"- `{action}`" for action in ui_config.available_actions)
    default_file_path, default_source_code, default_entry_point, default_bug_line = (
        _get_default_program_inputs(ui_config)
    )
    preset_task_choices = [_CUSTOM_PRESET_TASK] + [
        task_type.value for task_type in list_debug_task_types()
    ]

    def load_source_from_path(file_path: str) -> str:
        if not file_path.strip():
            return ""
        with open(file_path.strip(), "r", encoding="utf-8") as source_file:
            return source_file.read()

    def reset_environment(
        grader: str | None,
        file_path: str,
        source_code: str,
        entry_point: str,
        bug_location: float | None,
        expected_output: str,
    ):
        try:
            observation = env.reset(
                file_path=file_path.strip() or None,
                source_code=source_code,
                entry_point=entry_point.strip() or None,
                bug_location=int(bug_location) if bug_location is not None else None,
                expected_output=expected_output,
                grader=_normalize_preset_task(grader),
            )
            return _build_ui_outputs(env, observation)
        except Exception as exc:  # pragma: no cover - exercised through integration
            return _build_error_outputs(source_code, f"Reset failed: {exc}")

    def run_action(action_text: str):
        try:
            observation = env.step(DebugEnviornmentAction(command=action_text))
            observation_payload, code_html, reward_text, done_text, last_action_text, actual_output_text, status_md = _build_ui_outputs(
                env,
                observation,
            )
            return (
                observation_payload,
                code_html,
                reward_text,
                done_text,
                last_action_text,
                actual_output_text,
                status_md,
                "",
            )
        except Exception as exc:  # pragma: no cover - exercised through integration
            observation_payload, code_html, reward_text, done_text, last_action_text, actual_output_text, status_md = _build_error_outputs(
                "",
                f"Action failed: {exc}",
            )
            return (
                observation_payload,
                code_html,
                reward_text,
                done_text,
                last_action_text,
                actual_output_text,
                status_md,
                action_text,
            )

    with gr.Blocks() as blocks:
        gr.Markdown(
            f"## {metadata.name}\n"
            "Load Python code, inspect the current observation, and drive the debugger "
            "with PDB-like commands."
        )
        with gr.Row():
            with gr.Column(scale=3):
                gr.Markdown("### Available Actions\n" + action_help)

        with gr.Row():
            with gr.Column(scale=2):
                preset_task_dropdown = gr.Dropdown(
                    label="Preset Task",
                    choices=preset_task_choices,
                    value=_CUSTOM_PRESET_TASK,
                )
                file_path_box = gr.Textbox(
                    label="Python File Path",
                    placeholder="/path/to/program.py",
                    value=default_file_path,
                )
                entry_point_box = gr.Textbox(
                    label="Entry Point",
                    placeholder="main",
                    value=default_entry_point,
                )
                bug_location_box = gr.Number(
                    label="Hidden Bug Line",
                    precision=0,
                    minimum=1,
                    value=default_bug_line,
                )
                expected_output_box = gr.Textbox(
                    label="Expected Output (Optional)",
                    placeholder="Describe the expected stdout / return value / behavior",
                    lines=4,
                    value="",
                )
                with gr.Row():
                    load_button = gr.Button("Load File")
                    reset_button = gr.Button("Reset Environment", variant="primary")
            with gr.Column(scale=3):
                code_editor = gr.Code(
                    label="Code Editor",
                    language="python",
                    lines=ui_config.code_editor_lines,
                    max_lines=ui_config.code_editor_lines,
                    value=default_source_code,
                )

        with gr.Row():
            action_input = gr.Textbox(
                label="Action Command",
                placeholder="break 12",
                scale=5,
            )
            action_button = gr.Button("Send Action", variant="primary", scale=1)

        with gr.Row():
            reward_box = gr.Textbox(label="Reward", interactive=False, value="")
            done_box = gr.Textbox(label="Done", interactive=False, value="False")
            last_action_output_box = gr.Textbox(
                label="Last Action Output",
                interactive=False,
                value="Debugger not started yet.",
                lines=2,
            )
        actual_output_box = gr.Textbox(
            label="Actual Output Preview",
            interactive=False,
            value="Reset the environment to preview the current program output.",
            lines=8,
        )

        gr.Markdown("### Current Observation Code")
        code_view = gr.HTML(
            label="Execution View",
            value=render_code_view("", 0, []),
        )
        status_markdown = gr.Markdown(
            "### Session Status\n"
            "- Status: `ready`\n"
            "- Message: Default sample program loaded. Press `Reset Environment` to begin."
        )
        observation_box = gr.JSON(
            label="Current Observation",
            value={
                "info": "Default sample loaded. Reset the environment to start debugging."
            },
        )

        file_path_box.change(
            load_source_from_path,
            inputs=file_path_box,
            outputs=code_editor,
        )
        preset_task_dropdown.change(
            resolve_preset_task_inputs,
            inputs=[
                preset_task_dropdown,
                file_path_box,
                code_editor,
                entry_point_box,
                bug_location_box,
                expected_output_box,
            ],
            outputs=[
                file_path_box,
                code_editor,
                entry_point_box,
                bug_location_box,
                expected_output_box,
            ],
        )
        load_button.click(
            load_source_from_path,
            inputs=file_path_box,
            outputs=code_editor,
        )
        reset_button.click(
            reset_environment,
            inputs=[
                preset_task_dropdown,
                file_path_box,
                code_editor,
                entry_point_box,
                bug_location_box,
                expected_output_box,
            ],
            outputs=[
                observation_box,
                code_view,
                reward_box,
                done_box,
                last_action_output_box,
                actual_output_box,
                status_markdown,
            ],
        )
        action_button.click(
            run_action,
            inputs=action_input,
            outputs=[
                observation_box,
                code_view,
                reward_box,
                done_box,
                last_action_output_box,
                actual_output_box,
                status_markdown,
                action_input,
            ],
        )
        action_input.submit(
            run_action,
            inputs=action_input,
            outputs=[
                observation_box,
                code_view,
                reward_box,
                done_box,
                last_action_output_box,
                actual_output_box,
                status_markdown,
                action_input,
            ],
        )

    return blocks


def _get_default_program_inputs(ui_config):
    repo_root = Path(__file__).resolve().parents[1]
    default_path = (
        repo_root / ui_config.default_sample_file_relative_path
    ).resolve()
    if not default_path.exists():
        return "", "", ui_config.default_sample_entry_point, ui_config.default_sample_bug_line
    source_code = default_path.read_text(encoding="utf-8")
    return (
        str(default_path),
        source_code,
        ui_config.default_sample_entry_point,
        ui_config.default_sample_bug_line,
    )


def _normalize_preset_task(grader: str | None) -> str | None:
    normalized = (grader or "").strip().lower()
    if not normalized or normalized == _CUSTOM_PRESET_TASK:
        return None
    return normalized


def _build_ui_outputs(env, observation: DebugEnviornmentObservation):
    state = env.state
    observation_payload = {
        "observation": observation.model_dump(
            exclude={"reward", "done", "metadata"},
        ),
        "reward": observation.reward,
        "done": observation.done,
    }
    code_html = render_code_view(
        observation.current_function.numbered_source,
        observation.current_line_number,
        observation.current_breakpoints,
        observation.current_function.start_line,
        observation.current_function.end_line,
    )
    status_markdown = (
        "### Session Status\n"
        f"- Status: `{state.execution_status}`\n"
        f"- Step Count: `{state.step_count}`\n"
        f"- Entry Point: `{state.entry_point}`\n"
        f"- Runtime File: `{state.runtime_file_path}`\n"
        f"- Current Function: `{observation.current_function.name or 'n/a'}`\n"
        f"- Current Line: `{observation.current_line_number}`\n"
        f"- Expected Output Provided: `{'yes' if observation.expected_output else 'no'}`\n"
        f"- Done Reason: `{observation.done_reason or 'n/a'}`"
    )
    reward_text = "" if observation.reward is None else str(observation.reward)
    done_text = str(observation.done)
    last_action_text = observation.last_action_output
    actual_output_text = observation.actual_output or "No preview output available."
    return (
        observation_payload,
        code_html,
        reward_text,
        done_text,
        last_action_text,
        actual_output_text,
        status_markdown,
    )


def _build_error_outputs(source_code: str, message: str):
    del source_code
    observation_payload = {"error": message}
    code_html = render_code_view("", 0, [])
    status_markdown = f"### Session Status\n- Status: `error`\n- Message: {message}"
    return observation_payload, code_html, "", "False", message, "", status_markdown

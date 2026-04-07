"""Custom Gradio tab for DebugEnviornment."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Sequence

import gradio as gr

try:
    from ..core import DEFAULT_DEBUG_ENVIORNMENT_CONFIG
    from ..models import DebugEnviornmentAction, DebugEnviornmentObservation
except ImportError:  # pragma: no cover
    from core import DEFAULT_DEBUG_ENVIORNMENT_CONFIG
    from models import DebugEnviornmentAction, DebugEnviornmentObservation


_CODE_VIEW_STYLE = """
<style>
.debug-viewer {
    border: 1px solid rgba(17, 24, 39, 0.08);
    border-radius: 18px;
    overflow: hidden;
    background:
        radial-gradient(circle at top right, rgba(255, 238, 204, 0.7), transparent 34%),
        linear-gradient(180deg, #fffdfa 0%, #fff7ed 100%);
    box-shadow: 0 14px 40px rgba(194, 65, 12, 0.08);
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
    color: #b91c1c;
}
.debug-viewer .line {
    width: 4rem;
    color: #9a3412;
    text-align: right;
    border-right: 1px solid rgba(154, 52, 18, 0.12);
}
.debug-viewer .code {
    white-space: pre-wrap;
    word-break: break-word;
    color: #431407;
}
.debug-viewer tr.context {
    background: rgba(251, 191, 36, 0.08);
}
.debug-viewer tr.current {
    background: rgba(254, 226, 226, 0.95);
}
.debug-viewer .empty {
    padding: 1rem 1.25rem;
    color: #7c2d12;
    font-family: "IBM Plex Sans", sans-serif;
}
</style>
"""


def render_code_view(
    source_code: str,
    current_line: int,
    breakpoints: Sequence[int],
    current_function_start: int = 0,
    current_function_end: int = 0,
) -> str:
    """Render the full source file with breakpoint dots and line highlighting."""
    if not source_code.strip():
        return (
            _CODE_VIEW_STYLE
            + "<div class='debug-viewer'><div class='empty'>Load source code to see the execution view.</div></div>"
        )

    breakpoint_set = set(breakpoints)
    lines = source_code.splitlines()
    rows: list[str] = []
    for line_number, line in enumerate(lines, start=1):
        classes: list[str] = []
        in_current_context = (
            current_function_start <= line_number <= current_function_end
            if current_function_start and current_function_end
            else False
        )
        if in_current_context:
            classes.append("context")
        if line_number == current_line:
            classes.append("current")
        dot = "●" if line_number in breakpoint_set and in_current_context else ""
        class_attr = f" class='{' '.join(classes)}'" if classes else ""
        code_html = html.escape(line) if line else "&nbsp;"
        rows.append(
            f"<tr{class_attr}>"
            f"<td class='bp'>{dot}</td>"
            f"<td class='line'>{line_number}</td>"
            f"<td class='code'>{code_html}</td>"
            "</tr>"
        )

    return _CODE_VIEW_STYLE + "<div class='debug-viewer'><table>" + "".join(rows) + "</table></div>"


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

    def load_source_from_path(file_path: str) -> str:
        if not file_path.strip():
            return ""
        with open(file_path.strip(), "r", encoding="utf-8") as source_file:
            return source_file.read()

    def reset_environment(
        file_path: str,
        source_code: str,
        entry_point: str,
        bug_location: float | None,
    ):
        try:
            observation = env.reset(
                file_path=file_path.strip() or None,
                source_code=source_code,
                entry_point=entry_point.strip() or None,
                bug_location=int(bug_location) if bug_location is not None else None,
            )
            return _build_ui_outputs(env, observation)
        except Exception as exc:  # pragma: no cover - exercised through integration
            return _build_error_outputs(source_code, f"Reset failed: {exc}")

    def run_action(action_text: str):
        try:
            observation = env.step(DebugEnviornmentAction(command=action_text))
            observation_payload, code_html, status_md, reward_text, status_text, runtime_path = _build_ui_outputs(
                env,
                observation,
            )
            return (
                observation_payload,
                code_html,
                status_md,
                reward_text,
                status_text,
                runtime_path,
                "",
            )
        except Exception as exc:  # pragma: no cover - exercised through integration
            observation_payload, code_html, status_md, reward_text, status_text, runtime_path = _build_error_outputs(
                "",
                f"Action failed: {exc}",
            )
            return (
                observation_payload,
                code_html,
                status_md,
                reward_text,
                status_text,
                runtime_path,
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
            with gr.Column(scale=2):
                reward_box = gr.Textbox(label="Reward", interactive=False)
                status_box = gr.Textbox(label="Execution Status", interactive=False)
                runtime_file_box = gr.Textbox(label="Runtime File", interactive=False)

        with gr.Row():
            with gr.Column(scale=2):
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
                with gr.Row():
                    load_button = gr.Button("Load File")
                    reset_button = gr.Button("Reset Environment", variant="primary")
            with gr.Column(scale=3):
                code_editor = gr.Code(
                    label="Code Editor",
                    language="python",
                    lines=ui_config.code_editor_lines,
                    value=default_source_code,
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
        code_view = gr.HTML(
            label="Execution View",
            value=render_code_view(default_source_code, 0, []),
        )

        with gr.Row():
            action_input = gr.Textbox(
                label="Action Command",
                placeholder="break 12",
                scale=5,
            )
            action_button = gr.Button("Send Action", variant="primary", scale=1)

        file_path_box.change(
            load_source_from_path,
            inputs=file_path_box,
            outputs=code_editor,
        )
        load_button.click(
            load_source_from_path,
            inputs=file_path_box,
            outputs=code_editor,
        )
        reset_button.click(
            reset_environment,
            inputs=[file_path_box, code_editor, entry_point_box, bug_location_box],
            outputs=[
                observation_box,
                code_view,
                status_markdown,
                reward_box,
                status_box,
                runtime_file_box,
            ],
        )
        action_button.click(
            run_action,
            inputs=action_input,
            outputs=[
                observation_box,
                code_view,
                status_markdown,
                reward_box,
                status_box,
                runtime_file_box,
                action_input,
            ],
        )
        action_input.submit(
            run_action,
            inputs=action_input,
            outputs=[
                observation_box,
                code_view,
                status_markdown,
                reward_box,
                status_box,
                runtime_file_box,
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


def _build_ui_outputs(env, observation: DebugEnviornmentObservation):
    state = env.state
    current_function = state.functions.get(state.runtime.current_function)
    function_start = current_function.start_line if current_function else 0
    function_end = current_function.end_line if current_function else 0
    observation_payload = {
        "observation": observation.model_dump(
            exclude={"reward", "done", "metadata"},
        ),
        "reward": observation.reward,
        "done": observation.done,
    }
    code_html = render_code_view(
        state.source_code,
        observation.current_line_number,
        observation.current_breakpoints,
        function_start,
        function_end,
    )
    status_markdown = (
        "### Session Status\n"
        f"- Status: `{state.execution_status}`\n"
        f"- Done: `{observation.done}`\n"
        f"- Step Count: `{state.step_count}`\n"
        f"- Entry Point: `{state.entry_point}`\n"
        f"- Last Output: {state.last_action_output}"
    )
    reward_text = "" if observation.reward is None else str(observation.reward)
    status_text = state.execution_status
    runtime_path = state.runtime_file_path
    return (
        observation_payload,
        code_html,
        status_markdown,
        reward_text,
        status_text,
        runtime_path,
    )


def _build_error_outputs(source_code: str, message: str):
    observation_payload = {"error": message}
    code_html = render_code_view(source_code, 0, [])
    status_markdown = f"### Session Status\n- Status: `error`\n- Message: {message}"
    return observation_payload, code_html, status_markdown, "", "error", ""

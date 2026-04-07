"""Preset debugging tasks for DebugEnviornment."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class DebugTaskType(str, Enum):
    """Built-in preset task identifiers."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


@dataclass(frozen=True)
class DebugTaskPreset:
    """Resolved task inputs used by env.reset()."""

    grader: DebugTaskType
    file_path: str
    source_code: str
    entry_point: str
    bug_location: int
    expected_output: str


@dataclass(frozen=True)
class _DebugTaskSpec:
    """Static preset definition that is resolved at runtime."""

    file_name: str
    entry_point: str
    bug_snippet: str
    expected_stdout: str


_PRESET_SPECS: dict[DebugTaskType, _DebugTaskSpec] = {
    DebugTaskType.EASY: _DebugTaskSpec(
        file_name="easy.py",
        entry_point="main",
        bug_snippet='discount_pct = int(order["user"]["discount"])/100',
        expected_stdout="245.0",
    ),
    DebugTaskType.MEDIUM: _DebugTaskSpec(
        file_name="medium.py",
        entry_point="main",
        bug_snippet="denominator = 1 - (1 + annual_rate) ** (-months)",
        expected_stdout="1066.19",
    ),
    DebugTaskType.HARD: _DebugTaskSpec(
        file_name="hard.py",
        entry_point="main",
        bug_snippet="return round(sum(window) / len(values), 2)",
        expected_stdout="43.33",
    ),
}


def get_debug_task_preset(grader: str | DebugTaskType) -> DebugTaskPreset:
    """Resolve a preset task into concrete reset inputs."""
    task_type = parse_debug_task_type(grader)
    spec = _PRESET_SPECS[task_type]

    file_path = (_tasks_dir() / spec.file_name).resolve()
    if not file_path.exists():
        raise FileNotFoundError(f"Preset task file not found: {file_path}")

    source_code = file_path.read_text(encoding="utf-8")
    return DebugTaskPreset(
        grader=task_type,
        file_path=str(file_path),
        source_code=source_code,
        entry_point=spec.entry_point,
        bug_location=_find_line_number(source_code, spec.bug_snippet),
        expected_output=_format_expected_output(spec.expected_stdout),
    )


def list_debug_task_types() -> tuple[DebugTaskType, ...]:
    """Return the supported preset task identifiers."""
    return tuple(DebugTaskType)


def parse_debug_task_type(grader: str | DebugTaskType) -> DebugTaskType:
    """Parse a task type from user input."""
    if isinstance(grader, DebugTaskType):
        return grader

    normalized = grader.strip().lower()
    try:
        return DebugTaskType(normalized)
    except ValueError as exc:
        available = ", ".join(task_type.value for task_type in DebugTaskType)
        raise ValueError(
            f"Unknown grader '{grader}'. Expected one of: {available}."
        ) from exc


def _tasks_dir() -> Path:
    return Path(__file__).resolve().parent / "tasks" / "files"


def _find_line_number(source_code: str, snippet: str) -> int:
    for line_number, line in enumerate(source_code.splitlines(), start=1):
        if snippet in line:
            return line_number
    raise ValueError(f"Could not find bug snippet in preset task: {snippet!r}")


def _format_expected_output(stdout: str) -> str:
    return (
        f"stdout:\n{stdout}\n\n"
        "stderr:\n<empty>\n\n"
        "return_value:\n<empty>\n\n"
        "exception:\n<empty>"
    )

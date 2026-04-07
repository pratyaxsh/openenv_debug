"""Preview run helpers for reset-time program output summaries."""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path


class DebugEnviornmentOutputPreviewRunner:
    """Runs a target entry point once and summarizes its output."""

    _PREVIEW_SCRIPT = textwrap.dedent(
        """
        import contextlib
        import importlib.util
        import io
        import json
        import sys
        import traceback
        from pathlib import Path

        target_file = Path(sys.argv[1]).resolve()
        entry_point_name = sys.argv[2]
        module_name = "_debug_enviornment_preview"
        stdout_buffer = io.StringIO()
        stderr_buffer = io.StringIO()
        payload = {
            "stdout": "",
            "stderr": "",
            "return_value": None,
            "exception": None,
        }

        module_dir = str(target_file.parent)
        sys_path_added = False
        if module_dir not in sys.path:
            sys.path.insert(0, module_dir)
            sys_path_added = True

        try:
            with contextlib.redirect_stdout(stdout_buffer), contextlib.redirect_stderr(stderr_buffer):
                spec = importlib.util.spec_from_file_location(module_name, str(target_file))
                if spec is None or spec.loader is None:
                    raise ImportError(f"Could not load module from {target_file}")
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)

                entry_point = getattr(module, entry_point_name, None)
                if not callable(entry_point):
                    raise ValueError(
                        f"Entry point '{entry_point_name}' is not defined or not callable.",
                    )
                payload["return_value"] = repr(entry_point())
        except BaseException as exc:
            payload["exception"] = f"{type(exc).__name__}: {exc}"
            stderr_buffer.write(traceback.format_exc())
        finally:
            payload["stdout"] = stdout_buffer.getvalue()
            payload["stderr"] = stderr_buffer.getvalue()
            sys.modules.pop(module_name, None)
            if sys_path_added and module_dir in sys.path:
                sys.path.remove(module_dir)

        json.dump(payload, sys.stdout)
        """
    ).strip()

    def __init__(self, *, timeout_seconds: float, max_output_characters: int):
        self._timeout_seconds = timeout_seconds
        self._max_output_characters = max_output_characters

    def build_actual_output(self, *, target_file: str, entry_point: str) -> str:
        """Return a compact, human-readable preview of program behavior."""
        try:
            completed = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    self._PREVIEW_SCRIPT,
                    str(Path(target_file).expanduser().resolve()),
                    entry_point,
                ],
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return self._format_output(
                stdout="",
                stderr="",
                return_value=None,
                exception=(
                    f"Timed out after {self._timeout_seconds:.1f}s while previewing the entry point."
                ),
            )

        if completed.returncode != 0:
            return self._format_output(
                stdout="",
                stderr=self._trim(completed.stderr),
                return_value=None,
                exception=f"Preview runner failed with exit code {completed.returncode}.",
            )

        try:
            payload = json.loads(completed.stdout or "{}")
        except json.JSONDecodeError:
            return self._format_output(
                stdout="",
                stderr=self._trim(completed.stderr or completed.stdout),
                return_value=None,
                exception="Preview runner returned invalid JSON output.",
            )

        return self._format_output(
            stdout=payload.get("stdout", ""),
            stderr=payload.get("stderr", ""),
            return_value=payload.get("return_value"),
            exception=payload.get("exception"),
        )

    def _format_output(
        self,
        *,
        stdout: str,
        stderr: str,
        return_value: str | None,
        exception: str | None,
    ) -> str:
        parts = [
            f"stdout:\n{self._normalize(stdout)}",
            f"stderr:\n{self._normalize(stderr)}",
            f"return_value:\n{self._normalize(return_value)}",
            f"exception:\n{self._normalize(exception)}",
        ]
        return self._trim("\n\n".join(parts))

    def _normalize(self, value: str | None) -> str:
        if value is None or not value.strip():
            return "<empty>"
        return value.strip()

    def _trim(self, value: str) -> str:
        if len(value) <= self._max_output_characters:
            return value
        return value[: self._max_output_characters - 3] + "..."

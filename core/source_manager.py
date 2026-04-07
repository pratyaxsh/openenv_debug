"""Source loading and temporary file handling for DebugEnviornment."""

from __future__ import annotations

import tempfile
from pathlib import Path

try:
    from .config import ExecutionConfig
    from .internal_models import RuntimeInputData
except ImportError:  # pragma: no cover
    from core.config import ExecutionConfig
    from core.internal_models import RuntimeInputData


class DebugEnviornmentSourceManager:
    """Loads source code and creates runtime files when needed."""

    def __init__(self, execution_config: ExecutionConfig):
        self._execution_config = execution_config

    def prepare_runtime_input(
        self,
        *,
        file_path: str | None,
        entry_point: str,
        bug_location: int,
        source_code: str | None,
    ) -> RuntimeInputData:
        """Create a normalized runtime input record."""
        normalized_file_path = file_path.strip() if file_path else ""
        if source_code is not None:
            if not source_code.strip():
                raise ValueError("source_code was provided but is empty.")
            runtime_path = self._write_temporary_source(normalized_file_path, source_code)
            return RuntimeInputData(
                original_file_path=normalized_file_path or str(runtime_path),
                runtime_file_path=str(runtime_path),
                entry_point=entry_point,
                bug_location=bug_location,
                source_code=source_code,
                temporary_file_path=str(runtime_path),
            )

        if not normalized_file_path:
            raise ValueError("Either file_path or source_code must be provided.")

        source_path = Path(normalized_file_path).expanduser().resolve()
        if not source_path.exists():
            raise FileNotFoundError(f"File not found: {source_path}")
        source = source_path.read_text(encoding="utf-8")
        return RuntimeInputData(
            original_file_path=str(source_path),
            runtime_file_path=str(source_path),
            entry_point=entry_point,
            bug_location=bug_location,
            source_code=source,
        )

    def cleanup_temporary_file(self, runtime_input: RuntimeInputData | None) -> None:
        """Delete temporary files created for edited source content."""
        if runtime_input is None or not runtime_input.temporary_file_path:
            return

        temp_path = Path(runtime_input.temporary_file_path)
        if temp_path.exists():
            temp_path.unlink()

    @staticmethod
    def build_numbered_source(source_code: str, start_line: int = 1) -> str:
        """Convert plain source code into numbered source text."""
        lines = source_code.splitlines()
        return "\n".join(
            f"{line_number}. {line}"
            for line_number, line in enumerate(lines, start=start_line)
        )

    def _write_temporary_source(self, file_path: str, source_code: str) -> Path:
        file_stem = Path(file_path).stem if file_path else self._execution_config.temp_source_prefix
        prefix = f"{self._execution_config.temp_source_prefix}{file_stem}_"
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=self._execution_config.temp_source_suffix,
            prefix=prefix,
            delete=False,
        ) as temp_file:
            temp_file.write(source_code)
            return Path(temp_file.name).resolve()

"""AST analysis for DebugEnviornment."""

from __future__ import annotations

import ast

try:
    from .internal_models import FunctionNodeData, ProgramAnalysisData
    from .source_manager import DebugEnviornmentSourceManager
except ImportError:  # pragma: no cover
    from core.internal_models import FunctionNodeData, ProgramAnalysisData
    from core.source_manager import DebugEnviornmentSourceManager


class DebugEnviornmentProgramAnalyzer:
    """Builds function graphs and bug-trace annotations."""

    def analyze(
        self,
        *,
        file_path: str,
        source_code: str,
        entry_point: str,
        bug_location: int,
    ) -> ProgramAnalysisData:
        """Analyze a source file and construct function metadata."""
        module = ast.parse(source_code, filename=file_path)
        source_lines = source_code.splitlines()

        functions: dict[str, FunctionNodeData] = {}
        function_defs = [
            node
            for node in module.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]

        if not function_defs:
            raise ValueError("No top-level functions were found in the provided source.")

        function_names = {node.name for node in function_defs}
        for node in function_defs:
            start_line = node.lineno
            end_line = node.end_lineno or node.lineno
            function_source = "\n".join(source_lines[start_line - 1 : end_line])
            calls = sorted(self._extract_calls(node, function_names))
            functions[node.name] = FunctionNodeData(
                name=node.name,
                source=function_source,
                docstring=ast.get_docstring(node) or "",
                calls=calls,
                callers=[],
                start_line=start_line,
                end_line=end_line,
            )

        for function in functions.values():
            for callee in function.calls:
                functions[callee].callers.append(function.name)

        if entry_point not in functions:
            raise ValueError(f"Entry point '{entry_point}' was not found in the file.")

        bug_function = self._locate_bug_function(functions, bug_location)
        self._propagate_error_trace(functions, bug_function)

        return ProgramAnalysisData(
            file_path=file_path,
            source_code=source_code,
            numbered_lines=DebugEnviornmentSourceManager.build_numbered_source(
                source_code,
            ).splitlines(),
            functions=functions,
            entry_point=entry_point,
            bug_location=bug_location,
            bug_function=bug_function,
        )

    def _extract_calls(
        self,
        function_node: ast.FunctionDef | ast.AsyncFunctionDef,
        valid_function_names: set[str],
    ) -> set[str]:
        calls: set[str] = set()
        for call in ast.walk(function_node):
            if not isinstance(call, ast.Call):
                continue
            if isinstance(call.func, ast.Name) and call.func.id in valid_function_names:
                calls.add(call.func.id)
            elif (
                isinstance(call.func, ast.Attribute)
                and call.func.attr in valid_function_names
            ):
                calls.add(call.func.attr)
        return calls

    def _locate_bug_function(
        self,
        functions: dict[str, FunctionNodeData],
        bug_location: int,
    ) -> str:
        for function in functions.values():
            if function.start_line <= bug_location <= function.end_line:
                return function.name
        raise ValueError(
            f"Bug location {bug_location} does not fall inside any top-level function.",
        )

    def _propagate_error_trace(
        self,
        functions: dict[str, FunctionNodeData],
        bug_function: str,
    ) -> None:
        stack = [bug_function]
        visited: set[str] = set()
        while stack:
            current = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            functions[current].in_error_trace = True
            stack.extend(functions[current].callers)

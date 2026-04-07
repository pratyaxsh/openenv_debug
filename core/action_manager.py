"""Action parsing for DebugEnviornment."""

from __future__ import annotations

import re

try:
    from .internal_models import ActionType, ParsedAction
except ImportError:  # pragma: no cover
    from core.internal_models import ActionType, ParsedAction


class DebugEnviornmentActionManager:
    """Parses raw action strings into typed action records."""

    _INTEGER_PATTERN = re.compile(r"^[+-]?\d+$")
    _IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

    def parse(self, raw_command: str) -> ParsedAction:
        """Parse a raw action string."""
        normalized = raw_command.strip()
        if not normalized:
            return self._invalid(raw_command, "Action cannot be empty.")

        action_name, _, remainder = normalized.partition(" ")
        action_name = action_name.lower()
        argument = remainder.strip()

        if action_name in {ActionType.STEP.value, ActionType.NEXT.value, ActionType.CONTINUE.value, ActionType.RETURN.value, ActionType.RESTART.value}:
            if argument:
                return self._invalid(
                    raw_command,
                    f"Action '{action_name}' does not accept arguments.",
                )
            return ParsedAction(
                action_type=ActionType(action_name),
                raw_command=raw_command,
                normalized_command=action_name,
            )

        if action_name == ActionType.BREAK.value:
            if not self._INTEGER_PATTERN.match(argument):
                return self._invalid(raw_command, "break requires a single integer line number.")
            return ParsedAction(
                action_type=ActionType.BREAK,
                raw_command=raw_command,
                normalized_command=f"break {argument}",
                line_number=int(argument),
            )

        if action_name == ActionType.REMOVE_BREAK.value:
            if not argument:
                return self._invalid(
                    raw_command,
                    "remove_break requires one or more line numbers.",
                )
            parts = [part for part in re.split(r"[\s,]+", argument) if part]
            if not all(self._INTEGER_PATTERN.match(part) for part in parts):
                return self._invalid(
                    raw_command,
                    "remove_break accepts only integer line numbers.",
                )
            line_numbers = tuple(int(part) for part in parts)
            return ParsedAction(
                action_type=ActionType.REMOVE_BREAK,
                raw_command=raw_command,
                normalized_command="remove_break " + " ".join(str(line) for line in line_numbers),
                line_numbers=line_numbers,
            )

        if action_name == ActionType.PRINT.value:
            if not argument or not self._IDENTIFIER_PATTERN.match(argument):
                return self._invalid(
                    raw_command,
                    "print requires a single variable name.",
                )
            return ParsedAction(
                action_type=ActionType.PRINT,
                raw_command=raw_command,
                normalized_command=f"print {argument}",
                argument=argument,
            )

        if action_name == ActionType.SUBMIT.value:
            if not argument:
                return self._invalid(
                    raw_command,
                    "submit requires a function name or line number.",
                )
            if self._INTEGER_PATTERN.match(argument):
                submit_target: str | int = int(argument)
            elif self._IDENTIFIER_PATTERN.match(argument):
                submit_target = argument
            else:
                return self._invalid(
                    raw_command,
                    "submit accepts only a function name or integer line number.",
                )
            return ParsedAction(
                action_type=ActionType.SUBMIT,
                raw_command=raw_command,
                normalized_command=f"submit {argument}",
                submit_target=submit_target,
            )

        return self._invalid(raw_command, f"Unknown action '{action_name}'.")

    def _invalid(self, raw_command: str, message: str) -> ParsedAction:
        return ParsedAction(
            action_type=ActionType.INVALID,
            raw_command=raw_command,
            normalized_command="invalid",
            error_message=message,
        )

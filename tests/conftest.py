"""Pytest test bootstrap for local package imports."""

from __future__ import annotations

import sys
import types
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if "dbg_env" not in sys.modules:
    package = types.ModuleType("dbg_env")
    package.__file__ = str(PROJECT_ROOT / "__init__.py")
    package.__path__ = [str(PROJECT_ROOT)]
    sys.modules["dbg_env"] = package

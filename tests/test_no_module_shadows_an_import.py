"""A module that imports a name does not also declare it.

`tests/test_interpreter.py` imported three activity payload types and then
declared dataclasses of the same names further down. Python binds the later
statement, so every scripted activity used the local copies while the file read
as though it used the production types. A field added to the real type arrived
as an `AttributeError` inside a workflow run, never as a failed test.

Only a module-level `class` or `def` counts. Assigning an imported constant at
module level is how several factory modules re-export one, and that is deliberate.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SWEPT = ("factory", "scripts", "tests")


def _shadowed_imports(source: str) -> list[tuple[int, str]]:
    """`(line, name)` for each module-level class or def that rebinds an import."""
    body = ast.parse(source).body
    imported = {
        (alias.asname or alias.name).split(".")[0]
        for node in body
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    return [
        (node.lineno, node.name)
        for node in body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in imported
    ]


def test_no_module_declares_a_name_it_also_imports() -> None:
    paths = [path for top in SWEPT for path in sorted((REPO_ROOT / top).rglob("*.py"))]
    assert Path(__file__) in paths, "the sweep read nothing"

    offences = [
        f"{path.relative_to(REPO_ROOT)}:{line} {name}"
        for path in paths
        for line, name in _shadowed_imports(path.read_text(encoding="utf-8"))
    ]
    assert offences == [], "use the imported name, or give the local one its own"


def test_the_sweep_tells_a_shadow_from_a_re_export() -> None:
    """Positive and negative controls, so the sweep above is able to fail."""
    assert _shadowed_imports(
        "from payloads import Sent\n\nclass Sent:\n    pass\n"
    ) == [(3, "Sent")]
    assert _shadowed_imports(
        "from payloads import send as deliver\n\nasync def deliver():\n    pass\n"
    ) == [(3, "deliver")]

    assert _shadowed_imports(
        "from payloads import LIMIT as _LIMIT\nfrom payloads import Sent\n\n"
        "LIMIT = _LIMIT\nSent = Sent\n\nclass Received:\n    pass\n"
    ) == []

"""No file in the tree makes the compiler warn.

A `SyntaxWarning` is raised when a module is compiled, not when it runs, so it
appears with a cold `__pycache__` and vanishes with a warm one. The same tree
then reports two different warning counts, and the difference reads as something
the diff did. `compile()` never consults the bytecode cache, so this answer is
the same either way.
"""

from __future__ import annotations

import warnings
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SWEPT = ("factory", "operator", "scripts", "tests")


def _syntax_warnings(source: str, filename: str) -> list[str]:
    """`file:line: message` for each warning the compiler has about `source`."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        compile(source, filename, "exec", dont_inherit=True)
    return [f"{filename}:{warning.lineno}: {warning.message}" for warning in caught]


def test_no_file_in_the_tree_raises_a_syntax_warning() -> None:
    paths = [path for top in SWEPT for path in sorted((REPO_ROOT / top).rglob("*.py"))]
    assert Path(__file__) in paths, "the sweep read nothing"

    offences = [
        offence
        for path in paths
        for offence in _syntax_warnings(
            path.read_text(encoding="utf-8"), str(path.relative_to(REPO_ROOT))
        )
    ]
    assert offences == []


def test_the_sweep_names_the_line_the_compiler_warned_about() -> None:
    """A positive control: this is a file the compiler is known to warn about."""
    (offence,) = _syntax_warnings('value = "x"\nsame = value is "x"\n', "sample.py")
    assert offence.startswith("sample.py:2: ")
    assert _syntax_warnings('value = "x"\nsame = value == "x"\n', "sample.py") == []

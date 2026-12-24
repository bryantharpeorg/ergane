"""Every tracked Python file parses on the oldest Python that `requires-python` admits.

The suite runs on a newer interpreter, so a construct only that interpreter reads passes
everywhere until an environment resolves the floor and cannot collect at all.
`ast.parse(feature_version=...)` refuses newer statements but still accepts the f-strings
that PEP 701 opened up in 3.12, so those are read from the token stream.
"""

from __future__ import annotations

import ast
import io
import re
import subprocess
import sys
import tokenize
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PEP_701 = (3, 12)


def declared_floor() -> tuple[int, int]:
    declared = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["requires-python"]
    match = re.fullmatch(r">=\s*(\d+)\.(\d+)", declared)
    assert match, f"requires-python {declared!r} is not a plain floor this test can read"
    return int(match[1]), int(match[2])


def _pep_701_lines(source: bytes) -> list[int]:
    """Lines whose f-string expression 3.11 cannot read: before 3.12 the whole literal was one
    token, so an expression could hold neither its enclosing quote, a backslash, a comment,
    nor (in a one-line string) a newline."""
    found: list[int] = []
    enclosing: list[str] = []
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        if token.type == tokenize.FSTRING_END:
            enclosing.pop()
            continue
        # The innermost string's own text is ordinary text; everything else here is expression.
        outer = enclosing[:-1] if token.type == tokenize.FSTRING_MIDDLE else enclosing
        if outer and (
            "\\" in token.string
            or token.type == tokenize.COMMENT
            or any(quote in token.string for quote in outer)
            or ("\n" in token.string and any(len(quote) == 1 for quote in outer))
        ):
            found.append(token.start[0])
        if token.type == tokenize.FSTRING_START:
            enclosing.append(token.string.lstrip("fFrR"))
    return found


def unreadable(source: bytes, floor: tuple[int, int]) -> list[str]:
    try:
        ast.parse(source, feature_version=floor)
    except SyntaxError as error:
        return [f"{error.lineno}: {error.msg}"]
    # An interpreter without these tokens predates PEP 701, and has just refused it itself.
    if floor >= PEP_701 or not hasattr(tokenize, "FSTRING_START"):
        return []
    return [f"{line}: f-string syntax needs Python 3.12" for line in _pep_701_lines(source)]


@pytest.mark.parametrize("source", [
    "f'{value or 'none'}'\n",
    "f'{f'{value}'}'\n",
    "f\"{'\\n'.join(value)}\"\n",
    "f'''{\n    value  # why\n}'''\n",
    "f'{\n    value\n}'\n",
    "type Alias = int\n",
], ids=["reused-quote", "nested-f-string", "backslash", "comment", "newline", "type-statement"])
def test_syntax_newer_than_the_floor_is_reported(source: str) -> None:
    assert unreadable(source.encode(), (3, 11))
    if sys.version_info >= PEP_701:  # The control: the source itself is well formed.
        assert unreadable(source.encode(), PEP_701) == []


@pytest.mark.parametrize("source", [
    "f'{value or \"none\"}'\n",
    "f'''{value or 'none'} it's\\n'''\n",
    "f'''{\n    value\n}'''\n",
    "f'{value!r:>{width}}\\n' 'next'  # why\n",
    "f\"{value['#']}\"\n",
], ids=["other-quote", "triple-quoted", "triple-quoted-newline", "conversion-and-width", "quoted-hash"])
def test_syntax_the_floor_reads_is_not_reported(source: str) -> None:
    assert unreadable(source.encode(), (3, 11)) == []


@pytest.mark.filterwarnings("ignore:invalid escape sequence")  # Not this test's subject.
def test_every_tracked_python_file_parses_on_the_declared_floor() -> None:
    floor = declared_floor()
    listed = subprocess.run(["git", "ls-files", "-z", "*.py"], cwd=ROOT, capture_output=True, check=True)
    paths = [name for name in listed.stdout.decode().split("\0") if name]
    assert "scripts/ci_evidence/prepare_activation.py" in paths, "the sweep read no real files"
    problems = [f"{path}:{problem}" for path in paths if (ROOT / path).is_file()
                for problem in unreadable((ROOT / path).read_bytes(), floor)]
    assert problems == [], f"requires-python admits {floor[0]}.{floor[1]}, which cannot read these"

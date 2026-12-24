"""One command breaks the code, runs the named tests, and says what that proved."""

from __future__ import annotations

import os
import py_compile
import signal
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/mutation_check.py"
SOURCE = "def larger(a, b):\n    return a > b\n"
TESTS = """\
import os, signal, subprocess, sys, time
import pytest
from value import larger

def test_strong():
    assert larger(3, 1) and not larger(1, 3)

def test_weak():
    assert larger(3, 1)

@pytest.mark.skip(reason="never runs")
def test_skipped():
    pass

@pytest.fixture
def ordered():
    if larger(1, 3):
        raise RuntimeError("the fixture broke, so its test never ran")

def test_behind_a_fixture(ordered):
    pass

def test_that_the_change_skips():
    if larger(1, 3):
        pytest.skip("the change turned this test off")

def test_in_a_python_with_its_own_environment():
    with open("mtimes.txt", "a") as log:
        print(int(os.stat("value.py").st_mtime), file=log)
    assert subprocess.run(
        [sys.executable, "-c", "from value import larger; assert larger(3, 1)"], env={}).returncode == 0

@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP"])
def test_that_stops_the_tool(name):
    if larger(1, 3):
        os.kill(os.getppid(), getattr(signal, name))
        time.sleep(30)
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    (tmp_path / "value.py").write_text(SOURCE)
    (tmp_path / "test_value.py").write_text(TESTS)
    return tmp_path


def _environment() -> dict[str, str]:
    removed = ("PYTEST_ADDOPTS", "PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")
    return {name: value for name, value in os.environ.items() if name not in removed}


def _check(project: Path, old: str, new: str, *tests: str) -> tuple[int, str]:
    process = subprocess.run(
        [sys.executable, str(SCRIPT), "--file", "value.py", "--old", old, "--new", new, "--", "-q", *tests],
        cwd=project, env=_environment(), capture_output=True, text=True, timeout=120,
    )
    assert (project / "value.py").read_text() == SOURCE, "the original must come back byte for byte"
    lines = process.stdout.strip().splitlines()
    return process.returncode, lines[-1] if lines else process.stderr


def test_a_mutant_never_runs_bytecode_compiled_from_other_source(project: Path) -> None:
    """Python trusts a .pyc by mtime and size, so a same-size mutant can run the old code."""
    module = project / "value.py"
    py_compile.compile(str(module), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    module.write_text(SOURCE.replace("a > b", "a < b"))
    stale = subprocess.run([sys.executable, "-m", "pytest", "-q", "test_value.py::test_strong"],
                           cwd=project, env=_environment(), capture_output=True, text=True, timeout=120)
    assert stale.returncode == 0, "the control: a plain run executes the stale bytecode and passes"
    module.write_text(SOURCE)

    code, verdict = _check(project, "a > b", "a < b", "test_value.py::test_strong")
    assert code == 0 and verdict.startswith("KILLED")


def test_two_same_size_mutants_each_report_their_own_result(project: Path) -> None:
    killed, verdict = _check(project, "a > b", "a < b", "test_value.py::test_weak")
    assert killed == 0 and verdict.startswith("KILLED")
    survived, verdict = _check(project, "a > b", "a - b", "test_value.py::test_weak")
    assert survived == 1 and verdict.startswith("SURVIVED")


def test_a_test_that_starts_python_with_its_own_environment_never_runs_stale_bytecode(project: Path) -> None:
    """Such a child ignores the private directory, so the source mtime must tell sources apart."""
    module = project / "value.py"
    os.utime(module, (1_700_000_000, 1_700_000_000))
    test = "test_value.py::test_in_a_python_with_its_own_environment"
    for new, expected in (("a < b", "KILLED"), ("a - b", "SURVIVED"), ("a < b", "KILLED")):
        _, verdict = _check(project, "a > b", new, test)
        assert verdict.startswith(expected)
    before, first, again, second, last, repeat = (project / "mtimes.txt").read_text().split()
    assert before == again == last == str(int(module.stat().st_mtime)) == "1700000000"
    assert first == repeat and len({before, first, second}) == 3


@pytest.mark.parametrize("new,test,reason", [
    ("a < b", "test_value.py::test_no_such_test", "before the change"),
    ("a < b", "test_value.py::test_skipped", "before the change"),
    ("a <", "test_value.py::test_strong", "not a test failure"),
    ("a < b", "test_value.py::test_behind_a_fixture", "no test failed"),
    ("a < b", "test_value.py::test_that_the_change_skips", "0 of the 1 tests"),
], ids=["no-such-test", "nothing-but-skips", "mutant-does-not-import", "fixture-error", "mutant-skips-the-test"])
def test_a_run_that_tested_nothing_is_neither_killed_nor_survived(
    project: Path, new: str, test: str, reason: str
) -> None:
    code, verdict = _check(project, "a > b", new, test)
    assert code == 2 and verdict.startswith("INVALID") and reason in verdict


@pytest.mark.parametrize("old,new", [("a >= b", "a < b"), ("a", "c"), ("a > b", "a > b")],
                         ids=["no-match", "several-matches", "no-change"])
def test_an_ambiguous_change_is_refused(project: Path, old: str, new: str) -> None:
    code, verdict = _check(project, old, new, "test_value.py::test_strong")
    assert code == 2 and verdict.startswith("INVALID")


@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP"])  # A closed terminal sends HUP.
def test_the_original_comes_back_when_the_tool_is_stopped_mid_run(project: Path, name: str) -> None:
    code, _ = _check(project, "a > b", "a < b", f"test_value.py::test_that_stops_the_tool[{name}]")
    assert code == 128 + getattr(signal, name)

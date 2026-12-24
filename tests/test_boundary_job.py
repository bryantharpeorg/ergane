"""The required workflow really starts sandboxes, and a skipped sandbox test cannot pass it."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
import yaml

from scripts.ci_evidence import boundary

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/test.yml"


def _has_a_sandbox_skip_guard(source: str) -> bool:
    return any(
        isinstance(node, ast.Call)
        and ast.unparse(node.func).rsplit(".", 1)[-1] in ("skip", "skipif")
        and boundary.SANDBOX_SKIP.search(ast.unparse(node))
        for node in ast.walk(ast.parse(source))
    )


@pytest.mark.filterwarnings("ignore:invalid escape sequence")  # Not this test's subject.
def test_the_boundary_job_runs_every_module_that_can_skip_its_sandbox_tests() -> None:
    """A new sandbox module is otherwise skipped on every hosted run and nobody sees it."""
    guarded = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "tests").glob("test_*.py")
        if path.name != Path(__file__).name and _has_a_sandbox_skip_guard(path.read_text(encoding="utf-8"))
    }
    assert guarded == set(boundary.MODULES)


@pytest.mark.parametrize("skip,guards_a_sandbox", [
    ('pytest.skip("bwrap is not runnable on this host")', True),
    ('pytest.skip(f"{BWRAP_BACKEND_BINARY} not available on this host")', True),
    ('pytest.mark.skipif(True, reason="bwrap temporary overlay unavailable")', True),
    ('pytest.skip("no gh on this host to ask")', False),
    ('pytest.skip("docker is not running on this host")', False),
    ('print("bwrap not installed")', False),
], ids=["bwrap", "bwrap-constant", "overlay", "gh", "docker", "not-a-skip"])
def test_only_a_skip_that_names_the_sandbox_marks_a_sandbox_module(skip: str, guards_a_sandbox: bool) -> None:
    """Any other missing tool would put an unrelated module in the sandbox job and block its author."""
    assert _has_a_sandbox_skip_guard(skip) is guards_a_sandbox


def _module(tmp_path: Path, body: str) -> tuple[str, ...]:
    (tmp_path / "pytest.ini").write_text("[pytest]\n")
    module = tmp_path / "test_planted.py"
    module.write_text(f"import pytest\n\ndef test_it():\n    {body}\n")
    return (str(module),)


@pytest.mark.parametrize("reason", [
    "bwrap not installed",
    "/usr/bin/bwrap not available on this host",
    "bwrap (/usr/bin/bwrap) probe argv failed on this host: denied",
    "bwrap temporary overlay unavailable",
])
def test_a_skipped_sandbox_test_fails_the_job(tmp_path: Path, capfd, reason: str) -> None:
    assert boundary.run(tmp_path / "out/junit.xml", _module(tmp_path, f"pytest.skip({reason!r})")) == 1
    assert reason in capfd.readouterr().err


@pytest.mark.parametrize("body,passes", [
    ("pass", True),
    ("pytest.skip('agent runner not installed on this host')", True),
    ("pytest.skip('uv not on PATH')", True),
    ("assert False, 'a sandbox let a write through'", False),
], ids=["pass", "no-agent-runner", "no-uv", "failure"])
def test_other_outcomes_keep_pytests_own_answer(tmp_path: Path, body: str, passes: bool) -> None:
    assert (boundary.run(tmp_path / "junit.xml", _module(tmp_path, body)) == 0) is passes


@pytest.mark.parametrize("body,named", [
    ("assert False, 'a write got through'", "FAILED "),
    ("assert False, ('x' * 60 + chr(10)) * 100", "FAILED "),
    ("this is not valid python", "ERROR "),
], ids=["failure", "failure-with-a-long-message", "module-that-cannot-be-collected"])
def test_the_end_of_a_red_log_names_what_failed(
    tmp_path: Path, capfd, monkeypatch: pytest.MonkeyPatch, body: str, named: str
) -> None:
    """A repair agent is handed only the last 4096 bytes of this job's log."""
    monkeypatch.setenv("CI", "true")  # As on a hosted runner, where pytest prints whole messages.
    skip = "\n\ndef test_other():\n    pytest.skip('agent runner not installed on this host')"
    assert boundary.run(tmp_path / "junit.xml", _module(tmp_path, body + skip)) != 0
    tail = capfd.readouterr().out.encode()[-4096:].decode(errors="ignore")
    summary = [line for line in tail.splitlines() if line.startswith(("FAILED ", "ERROR ", "SKIPPED "))]
    assert summary, tail
    assert summary[-1].startswith(named) and "test_planted.py" in summary[-1]


def test_the_required_check_waits_for_a_job_that_starts_a_nested_sandbox() -> None:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    assert "boundary" in jobs["test"]["needs"]
    steps = {step["id"]: step["run"] for step in jobs["boundary"]["steps"] if "id" in step and "run" in step}
    # A gate launched by an agent's own sandbox nests, so one level working proves too little.
    launch = steps["sandbox"].strip().splitlines()[-1]
    assert launch.count("bwrap --ro-bind / /") == 2
    assert "container/ergane-bwrap.apparmor" in steps["sandbox"]
    assert steps["test"].startswith("uv run python -m scripts.ci_evidence.boundary ")
    # Partitions skip these modules, so the job may be absent only where the suite is.
    assert jobs["boundary"]["if"] == jobs["collect"]["if"]

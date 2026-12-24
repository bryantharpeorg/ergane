"""An attempt refused by the output check says why, wherever an operator reads it.

195-US5 failed with 66259 bytes against a 65536-byte limit. Its escalation said
`output check: FAILED`, and `build why` and `build attempts` printed the verdict
and nothing about the check. Only the agent's retry prompt carried the cause.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from factory.cli.nouns.build import render_attempts, render_why
from factory.notify.messages import render_history
from factory.verify.models import (
    DiffFileSize,
    DiffSizeRefusal,
    GateResult,
    GateStatus,
    HygieneViolation,
    OverallVerdict,
)
from tests.test_127_us3_build_why import EPIC_ID, NODE_ID, _passing_check, store_result

TOO_LARGE = DiffSizeRefusal(
    total_bytes=66259,
    limit_bytes=65536,
    largest_files=[
        DiffFileSize("tests/test_policy.py", 41000),
        DiffFileSize("factory/policy.py", 20000),
        DiffFileSize("docs/policy.md", 3000),
        DiffFileSize("factory/other.py", 1000),
    ],
)
SESSION_HOME = HygieneViolation(".ergane/homes/us5/history", "runtime root: .ergane/")

GREEN = GateResult(
    name="test",
    command="uv run pytest -q",
    status=GateStatus.PASS,
    exit_code=0,
    duration_s=1.0,
    output_tail="",
)


def refused(**check: Any) -> Any:
    """An attempt whose gates were green and whose output check refused it."""
    return replace(
        store_result(gates=[GREEN]),
        verdict=OverallVerdict.FAIL,
        output_check=replace(_passing_check(), passed=False, **check),
    )


def _why(result: Any, tmp_path: Any) -> str:
    return render_why(EPIC_ID, NODE_ID, [result], None, tmp_path / "evidence.db")


READERS = {
    "escalation": lambda result, tmp_path: render_history([result]),
    "why": _why,
    "attempts": lambda result, tmp_path: render_attempts(EPIC_ID, [result]),
}


@pytest.fixture(params=READERS.values(), ids=list(READERS))
def read(request: pytest.FixtureRequest, tmp_path: Any) -> Any:
    return lambda result: request.param(result, tmp_path)


def test_a_size_refusal_names_the_numbers_and_the_largest_files(read: Any) -> None:
    said = read(refused(size_refusal=TOO_LARGE))

    line = next(line for line in said.splitlines() if "output check: FAILED" in line)
    assert "66259 bytes against a 65536-byte limit (723 over)" in line
    assert "tests/test_policy.py (41000 bytes)" in line
    # Bounded, and the clip says it is one.
    assert "factory/other.py" not in line and "+1 more" in line


def test_a_hygiene_refusal_names_the_path_and_the_rule(read: Any) -> None:
    said = read(refused(hygiene_violations=[SESSION_HOME]))

    line = next(line for line in said.splitlines() if "output check: FAILED" in line)
    assert SESSION_HOME.path in line and SESSION_HOME.rule in line


def test_every_recorded_cause_is_named_and_not_only_the_first(read: Any) -> None:
    said = read(refused(hygiene_violations=[SESSION_HOME], size_refusal=TOO_LARGE))

    line = next(line for line in said.splitlines() if "output check: FAILED" in line)
    assert SESSION_HOME.path in line and "66259 bytes" in line


def test_an_empty_diff_is_named_too(read: Any) -> None:
    assert "the node produced nothing" in read(refused(has_diff=False))


def test_an_attempt_whose_output_check_passed_says_nothing_about_it(read: Any) -> None:
    assert "output check" not in read(store_result())

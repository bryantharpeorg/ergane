"""`ergane build`'s reading verbs say what they read, and miss nothing in it.

Each test here is one way an operator was told less than the factory knew: an
answer that depended on which spelling of the epic id was pasted, a store that
was not the worker's, a verdict that never reached the line. They share one
shape on purpose. The rows are written through the store's own functions, the
verb is driven through the installed entry point, and what is asserted on is
Ergane's own text.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from factory.cli.main import main as ergane_main
from factory.cli.nouns.build import render_attempts, render_status
from factory.config import WriteScope
from factory.verify.models import (
    GateResult,
    GateStatus,
    JudgeOutcome,
    JudgeVerdict,
    OutputCheck,
    VerificationForm,
    VerificationResult,
    compose_result,
)

EPIC_ID = "014-goto"


class Run(NamedTuple):
    code: int
    stdout: str
    stderr: str


@pytest.fixture
def run(capsys: pytest.CaptureFixture[str]) -> Callable[..., Run]:
    def invoke(*argv: str) -> Run:
        try:
            code = ergane_main(list(argv))
        except SystemExit as exit_request:
            code = exit_request.code
        captured = capsys.readouterr()
        return Run(0 if code is None else int(code), captured.out, captured.err)

    return invoke


def judged(outcome: JudgeOutcome, feedback: str = "") -> JudgeVerdict:
    return JudgeVerdict(
        outcome=outcome,
        findings=[],
        feedback=feedback,
        judge_attempt=1,
        truncated_input=False,
        model_alias="judge-alias",
    )


def result(
    *,
    epic_id: str = EPIC_ID,
    node_id: str = "us1",
    attempt: int = 1,
    gate: GateStatus = GateStatus.PASS,
    judge: JudgeVerdict | None = None,
    dispatch: str = "run-one",
    started_at: str = "2026-11-02T10:00:00Z",
    finished_at: str = "2026-11-02T10:03:00Z",
) -> VerificationResult:
    """The smallest complete evidence bundle; the verdict is composed, not set."""
    return compose_result(
        epic_id=epic_id,
        node_id=node_id,
        attempt=attempt,
        form=VerificationForm.PHASE,
        gate_results=[
            GateResult(
                name="test",
                command="uv run pytest -q",
                status=gate,
                exit_code=0 if gate is GateStatus.PASS else 1,
                duration_s=1.0,
                output_tail="gate output\n",
            )
        ],
        output_check=OutputCheck(
            write_scope=WriteScope.WORKTREE.value,
            has_diff=True,
            expected_artifacts=[],
            artifacts_present=None,
            passed=True,
        ),
        judge=judge,
        criteria_sha256="a" * 64,
        spec_ref=f"specs/{epic_id}/spec.md",
        started_at=started_at,
        finished_at=finished_at,
        dispatch=dispatch,
    )


# --- what the judge answered reaches the line ----------------------------------


def record(attempt: int, outcome: str | None) -> dict[str, Any]:
    """One entry of a node's history, as the `epic_status` document carries it."""
    return {
        "attempt": attempt,
        "persona": "implementer",
        "verdict": "PASS" if outcome == "PASS" else "FAIL",
        "judge_outcome": outcome,
    }


def node_line(state: str, attempt: int, history: list[dict[str, Any]] | None) -> str:
    node: dict[str, Any] = {
        "state": state,
        "attempt": attempt,
        "branch": f"factory/{EPIC_ID}/us1",
    }
    if history is not None:
        node["history"] = history
    document = {"epic_state": "RUNNING", "nodes": {"us1": node}}
    return render_status(EPIC_ID, document, "RUNNING").splitlines()[-1]


def test_status_prints_what_the_judge_answered_for_a_landed_story() -> None:
    history = [record(1, "RETRY"), record(2, "PASS")]

    assert "  judge PASS (attempt 2)" in node_line("MERGED", 2, history)


def test_status_names_the_attempt_the_judges_answer_belongs_to() -> None:
    """While attempt 2 runs, the newest answer on record is attempt 1's."""
    line = node_line("RUNNING", 2, [record(1, "RETRY")])

    assert "attempt 2" in line
    assert "  judge RETRY (attempt 1)" in line


def test_status_says_when_the_judge_did_not_run() -> None:
    assert "  judge not run (attempt 1)" in node_line("KILLED", 1, [record(1, None)])


@pytest.mark.parametrize("history", [None, []], ids=["older-worker", "no-attempt-yet"])
def test_status_prints_no_judge_token_with_nothing_on_record(
    history: list[dict[str, Any]] | None,
) -> None:
    assert "judge" not in node_line("RUNNING", 1, history)


def test_attempts_prints_what_the_judge_answered() -> None:
    rows = [
        result(attempt=1, gate=GateStatus.FAIL),
        result(attempt=2, judge=judged(JudgeOutcome.RETRY, "say why")),
        result(attempt=3, judge=judged(JudgeOutcome.PASS)),
    ]

    lines = render_attempts(EPIC_ID, rows).splitlines()[1:]

    assert "FAIL  judge not run  judge input:" in lines[0]
    assert "FAIL  judge RETRY  judge input:" in lines[1]
    assert "PASS  judge PASS  judge input:" in lines[2]

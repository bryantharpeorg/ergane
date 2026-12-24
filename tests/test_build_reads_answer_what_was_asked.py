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
from contextlib import closing
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from factory.cli.main import main as ergane_main
from factory.cli.nouns.build import render_attempts, render_status
from factory.config import WriteScope
from factory.env import (
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
)
from factory.verify.models import (
    EscalationChoice,
    EscalationRecord,
    GateResult,
    GateStatus,
    JudgeOutcome,
    JudgeVerdict,
    OutputCheck,
    QuestionRecord,
    VerificationForm,
    VerificationResult,
    compose_result,
)
from factory.verify.store import connect, insert_escalation, insert_question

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


@pytest.fixture
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An existing, empty verification store, named the way the worker's is."""
    path = tmp_path / "runtime" / "verification.db"
    connect(path).close()
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, str(path))
    monkeypatch.delenv(FACTORY_VERIFICATION_DB_PATH_ENV, raising=False)
    return path


SENT_AT = "2026-08-05T09:30:00Z"
EXPIRES_AT = "2026-08-05T17:30:00Z"


def ask(store: Path, epic_id: str, question_id: str) -> None:
    with closing(connect(store)) as conn:
        insert_question(
            conn,
            QuestionRecord(
                question_id=question_id,
                workflow_id=question_id,
                epic_id=epic_id,
                node_id="us2",
                attempt=1,
                question_text=f"what does {question_id} mean?",
                sent_at=SENT_AT,
                expires_at=EXPIRES_AT,
            ),
        )


def escalate(store: Path, epic_id: str, escalation_id: str) -> None:
    with closing(connect(store)) as conn:
        insert_escalation(
            conn,
            EscalationRecord(
                escalation_id=escalation_id,
                workflow_id=escalation_id,
                epic_id=epic_id,
                node_id="us2",
                choices=[EscalationChoice.RETRY, EscalationChoice.KILL],
                history_summary="gate failure",
                sent_at=SENT_AT,
                expires_at=EXPIRES_AT,
            ),
        )


#: The two verbs that list what is pending, each with the writer of its rows.
PENDING = pytest.mark.parametrize(
    ("verb", "raise_one"),
    [("answer", ask), ("resolve", escalate)],
    ids=["questions", "escalations"],
)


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


# --- a deadline says how much of it is left -------------------------------------


@PENDING
def test_a_pending_listing_says_whether_the_window_is_still_open(
    verb: str,
    raise_one: Callable[[Path, str, str], None],
    run: Callable[..., Run],
    store: Path,
) -> None:
    raise_one(store, EPIC_ID, "aaaa11112222")

    listed = run("build", verb, EPIC_ID)

    assert listed.code == 0, listed.stderr
    assert f"expires {EXPIRES_AT} (passed " in listed.stdout


# --- both spellings of an epic id read the same rows -----------------------------

PASTED_ID = f"epic-{EPIC_ID}"
BOTH_FORMS = pytest.mark.parametrize("epic_id", [EPIC_ID, PASTED_ID])


@PENDING
@BOTH_FORMS
def test_both_id_forms_list_what_is_pending(
    epic_id: str,
    verb: str,
    raise_one: Callable[[Path, str, str], None],
    run: Callable[..., Run],
    store: Path,
) -> None:
    """`build status` prints and takes the `epic-` form; the rows are keyed bare."""
    raise_one(store, EPIC_ID, "aaaa11112222")
    raise_one(store, "015-another", "bbbb33334444")

    listed = run("build", verb, epic_id)

    assert listed.code == 0, listed.stderr
    assert "aaaa11112222" in listed.stdout
    assert "bbbb33334444" not in listed.stdout


@PENDING
def test_an_empty_listing_names_the_epics_that_do_have_something_pending(
    verb: str,
    raise_one: Callable[[Path, str, str], None],
    run: Callable[..., Run],
    store: Path,
) -> None:
    """A mistyped id must not read as an all-clear."""
    raise_one(store, "100-a", "aaaa11112222")
    raise_one(store, "100-a", "bbbb33334444")
    raise_one(store, "101-b", "cccc55556666")

    listed = run("build", verb, "999-mistyped")

    assert listed.code == 0, listed.stderr
    assert "for epic '999-mistyped'" in listed.stdout
    assert "pending for other epics: 100-a (2), 101-b (1)" in listed.stdout


@PENDING
def test_an_empty_store_claims_no_other_epic(
    verb: str,
    raise_one: Callable[[Path, str, str], None],
    run: Callable[..., Run],
    store: Path,
) -> None:
    listed = run("build", verb, EPIC_ID)

    assert listed.code == 0, listed.stderr
    assert "no pending " in listed.stdout
    assert "other epics" not in listed.stdout

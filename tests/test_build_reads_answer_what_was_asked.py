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
import json
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from temporalio.service import RPCError, RPCStatusCode

import factory.cli.nouns as nouns
from factory.cli.main import main as ergane_main
from factory.cli.nouns.build import render_attempts, render_status
from factory.config import WriteScope
from factory.env import (
    ERGANE_ROOT_ENV,
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_ROOT_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
)
from factory.usage import ledger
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
from factory.verify.store import (
    connect,
    insert_escalation,
    insert_question,
    upsert_result,
)
from tests.test_attestation_lifecycle import seed_evidence, seed_launch
from tests.test_ledger_schema import make_record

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


def verified(store: Path, *results: VerificationResult) -> None:
    with closing(connect(store)) as conn:
        for row in results:
            upsert_result(conn, row)


class AbsentFromTemporal:
    """Every workflow has aged out, so only the store can answer."""

    def get_workflow_handle(self, workflow_id: str, **_kwargs: Any) -> Any:
        class Handle:
            async def query(self, *_args: Any, **_kwargs: Any) -> Any:
                raise RPCError(
                    f"{workflow_id} is gone", RPCStatusCode.NOT_FOUND, b""
                )

        return Handle()


@pytest.fixture
def aged_out(monkeypatch: pytest.MonkeyPatch) -> None:
    async def open_client() -> Any:
        return AbsentFromTemporal()

    monkeypatch.setattr(nouns, "_open_client", open_client)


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
        result(attempt=4, judge=judged(JudgeOutcome.UNAVAILABLE)),
    ]

    lines = render_attempts(EPIC_ID, rows).splitlines()[1:]

    assert lines[0].endswith("FAIL  judge not run")
    assert "FAIL  judge RETRY  judge input:" in lines[1]
    assert "PASS  judge PASS  judge input:" in lines[2]
    assert lines[3].endswith("  judge UNAVAILABLE"), "an unread diff was called read"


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


@BOTH_FORMS
def test_both_id_forms_read_the_same_attempts(
    epic_id: str, run: Callable[..., Run], store: Path
) -> None:
    verified(store, result(attempt=1, gate=GateStatus.FAIL), result(attempt=2))

    read = run("build", "attempts", epic_id, "--json")

    assert read.code == 0, read.stderr
    document = json.loads(read.stdout)
    assert [row["attempt"] for row in document["attempts"]] == [1, 2]
    assert document["epic_id"] == EPIC_ID


@BOTH_FORMS
def test_both_id_forms_explain_the_nodes_only_the_store_remembers(
    epic_id: str,
    run: Callable[..., Run],
    store: Path,
    aged_out: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The transcript path is composed from the stored id too: the directory is
    named after the spec, and `transcripts/epic-014-goto` does not exist."""
    root = tmp_path / "root"
    monkeypatch.setenv(ERGANE_ROOT_ENV, str(root))
    monkeypatch.delenv(FACTORY_ROOT_ENV, raising=False)
    verified(
        store,
        result(node_id="us1", gate=GateStatus.FAIL),
        result(node_id="us4", gate=GateStatus.FAIL),
    )

    whole = run("build", "why", epic_id)
    named = run("build", "why", epic_id, "us4")

    assert whole.code == 0, whole.stderr
    assert "us1:" in whole.stdout and "us4:" in whole.stdout
    assert named.code == 0, named.stderr
    assert str(root / "transcripts" / EPIC_ID / "us4" / "attempt-1") in named.stdout


def test_a_spec_literally_named_with_the_prefix_is_still_read(
    run: Callable[..., Run], store: Path, aged_out: None
) -> None:
    """The control: stripping the prefix must not hide a spec that owns it."""
    verified(store, result(epic_id="epic-foo", gate=GateStatus.FAIL))

    attempts = run("build", "attempts", "epic-foo", "--json")
    why = run("build", "why", "epic-foo")

    assert len(json.loads(attempts.stdout)["attempts"]) == 1
    assert why.code == 0, why.stderr
    assert "us1:" in why.stdout


def test_an_epic_with_no_attempts_names_every_id_it_looked_under(
    run: Callable[..., Run], store: Path
) -> None:
    pasted = run("build", "attempts", PASTED_ID)

    assert pasted.code == 0, pasted.stderr
    assert f"'{EPIC_ID}'" in pasted.stdout
    assert f"'{PASTED_ID}'" in pasted.stdout


def test_both_id_forms_roll_up_the_same_usage(
    run: Callable[..., Run], tmp_path: Path
) -> None:
    db = tmp_path / "ledger.db"
    with closing(ledger.connect(db)) as conn:
        ledger.upsert_record(conn, make_record(epic_id=EPIC_ID))
        ledger.upsert_record(conn, make_record(epic_id="epic-foo", key_alias="foo"))

    def rolled_up(epic_id: str) -> Any:
        read = run(
            "usage", "--by", "epic", "--epic", epic_id, "--db", str(db), "--json"
        )
        assert read.code == 0, read.stderr
        return json.loads(read.stdout)

    bare = rolled_up(EPIC_ID)
    assert [group["key"] for group in bare["groups"]] == [EPIC_ID]
    assert rolled_up(PASTED_ID) == bare
    assert [group["key"] for group in rolled_up("epic-foo")["groups"]] == ["epic-foo"]


@BOTH_FORMS
def test_both_id_forms_list_the_same_attestation_packets(
    epic_id: str, run: Callable[..., Run], tmp_path: Path
) -> None:
    from factory.attestation.journal import record_packet_intent
    from factory.attestation.models import PacketRecord

    journal = tmp_path / "attestation.db"
    seed_launch(journal, "example", EPIC_ID, "us1", "inv")
    seed_evidence(journal, "packet-one")
    record_packet_intent(
        journal,
        PacketRecord(
            "packet-one",
            "example",
            EPIC_ID,
            "us1",
            f"example:{EPIC_ID}/us1",
            "failed",
            "pending",
            "packet-one",
            "retained",
        ),
    )

    read = run(
        "attestation", "status",
        "--root", str(tmp_path), "--target", "example", "--epic", epic_id,
    )

    assert read.code == 0, read.stderr
    assert [packet["packet_id"] for packet in json.loads(read.stdout)] == ["packet-one"]


# --- an answer names the store it came from, and a read never makes one ----------
#
# With no variable set the store is `.factory/verification.db` under whatever
# directory the shell is in. From the wrong one, `build answer` created an empty
# store there, answered "no pending questions" out of it and exited 0; every later
# read then found that stale store and trusted it.


@pytest.fixture
def undeclared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working directory with no store variable set; the default's own path."""
    monkeypatch.delenv(ERGANE_VERIFICATION_DB_PATH_ENV, raising=False)
    monkeypatch.delenv(FACTORY_VERIFICATION_DB_PATH_ENV, raising=False)
    elsewhere = tmp_path / "some-worktree"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    return elsewhere / ".factory" / "verification.db"


#: The two reads that used to create the store they were asked about, and the
#: two that act on a row in it.
STORE_ARGV = [
    ("build", "answer", EPIC_ID),
    ("build", "resolve", EPIC_ID),
    ("build", "answer", EPIC_ID, "aaaa11112222", "yes"),
    ("build", "resolve", EPIC_ID, "aaaa11112222", "KILL"),
    ("answer", "aaaa11112222", "yes"),
]


@pytest.mark.parametrize(
    "argv", STORE_ARGV,
    ids=["list-questions", "list-escalations", "answer-one", "resolve-one", "answer"],
)
def test_a_store_that_is_not_there_is_refused_and_not_created(
    argv: tuple[str, ...], run: Callable[..., Run], undeclared: Path, aged_out: None
) -> None:
    refused = run(*argv)

    assert refused.code == 1, refused.stdout
    assert str(undeclared) in refused.stderr
    assert ERGANE_VERIFICATION_DB_PATH_ENV in refused.stderr
    assert not undeclared.parent.exists(), "asking about a store created it"


def test_a_declared_store_that_is_not_there_names_the_declaration(
    run: Callable[..., Run], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "typo" / "verification.db"
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, str(missing))

    refused = run("build", "answer", EPIC_ID)

    assert refused.code == 1
    assert f"{missing} (from {ERGANE_VERIFICATION_DB_PATH_ENV})" in refused.stderr
    assert not missing.parent.exists()


#: Every reading that can come back empty, and must then say where it looked.
EMPTY_ARGV = [
    ("build", "answer", EPIC_ID),
    ("build", "resolve", EPIC_ID),
    ("build", "attempts", EPIC_ID),
    ("build", "external-completion-count"),
]
EMPTY = pytest.mark.parametrize("argv", EMPTY_ARGV, ids=lambda argv: argv[1])


@EMPTY
def test_an_empty_answer_from_a_default_store_says_it_may_be_the_wrong_one(
    argv: tuple[str, ...], run: Callable[..., Run], undeclared: Path
) -> None:
    """The recorded recurrence: a stale store was already there, so nothing was
    missing and only the path could have given it away."""
    connect(undeclared).close()

    read = run(*argv)

    assert read.code == 0, read.stderr
    assert f"read {undeclared}" in read.stdout
    assert "may not be the store the worker writes" in read.stdout


@EMPTY
def test_an_empty_answer_from_a_declared_store_names_it_without_the_warning(
    argv: tuple[str, ...], run: Callable[..., Run], store: Path
) -> None:
    read = run(*argv)

    assert read.code == 0, read.stderr
    assert f"read {store}" in read.stdout
    assert "may not be" not in read.stdout


@pytest.mark.parametrize("argv", STORE_ARGV[2:], ids=lambda argv: " ".join(argv[:2]))
def test_an_id_that_is_not_on_record_names_the_store_it_was_not_in(
    argv: tuple[str, ...], run: Callable[..., Run], undeclared: Path, aged_out: None
) -> None:
    """The id came from a listing that read the right store. This read another one,
    and "names no question this factory ever asked" was false."""
    connect(undeclared).close()

    refused = run(*argv)

    assert refused.code == 1
    assert "aaaa11112222" in refused.stderr
    assert f"read {undeclared}" in refused.stderr
    assert "may not be the store the worker writes" in refused.stderr


def test_a_relative_declaration_is_printed_as_the_file_it_means(
    run: Callable[..., Run], undeclared: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connect(undeclared).close()
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, ".factory/verification.db")

    for argv in EMPTY_ARGV:
        assert f"read {undeclared}" in run(*argv).stdout


def test_the_completion_count_document_names_its_store(
    run: Callable[..., Run], store: Path, undeclared: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    absent = json.loads(run("build", "external-completion-count", "--json").stdout)
    monkeypatch.setenv(ERGANE_VERIFICATION_DB_PATH_ENV, str(store))
    present = json.loads(run("build", "external-completion-count", "--json").stdout)

    assert absent["evidence_store"] == {"state": "absent", "path": str(undeclared)}
    assert present["evidence_store"] == {"state": "available", "path": str(store)}
    assert not undeclared.parent.exists()

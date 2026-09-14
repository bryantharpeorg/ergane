"""Revision reads are confined to launches that actually match the revision."""

from __future__ import annotations

import gc
import json
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

from factory.cli.main import main

from factory.attestation.archive import PacketError, show_subject
from factory.attestation.journal import record_launch, record_scoring_evaluation
from factory.attestation.models import JudgeEvaluationRecord, LaunchRecord, RungSelection


SUBJECT = "org/repo:188/US1"
REQUESTED_REVISION = "requested-revision"


def _launch(invocation_id: str, ordinal: int, outcome: str) -> LaunchRecord:
    rung = RungSelection("judge", "test-runner", "gateway", ("test-model",), "test")
    return LaunchRecord(
        target="org/repo",
        spec_revision="188-spec",
        spec_fingerprint="f" * 64,
        epic_id="188",
        epic_workflow_id=f"workflow-{ordinal}",
        epic_run_id=f"run-{ordinal}",
        node_id="US1",
        invocation_id=invocation_id,
        ladder_ordinal=ordinal,
        launch_ordinal=ordinal,
        phase="verify",
        form="node",
        scoring_job_id="job",
        scoring_call_ordinal=ordinal,
        delivery_id=None,
        key_alias="shared-alias",
        usage_id=None,
        actual_rung=rung,
        ladder=(rung,),
        transition_reason="test",
        outcome=outcome,
    )


def _evaluation(invocation_id: str, ordinal: int, tested_revision: str) -> JudgeEvaluationRecord:
    return JudgeEvaluationRecord(
        evaluation_id=f"evaluation-{ordinal}",
        scoring_job_id="job",
        scoring_call_ordinal=ordinal,
        invocation_id=invocation_id,
        key_alias="shared-alias",
        criteria_fingerprint="c" * 64,
        tested_revision=tested_revision,
        status="valid",
        model_alias="judge",
        scenario_results=(("US1-S1", True, "covered"),),
        feedback=f"feedback-{ordinal}",
        prompt_tokens=12,
        completion_tokens=3,
        usage_status="complete",
    )


def _seed(journal: Path) -> None:
    launches = (
        _launch("launch-one", 1, REQUESTED_REVISION),
        _launch("launch-two", 2, "second-outcome"),
        _launch("launch-three", 3, "third-outcome"),
    )
    for launch in launches:
        record_launch(journal, launch)
    record_scoring_evaluation(journal, _evaluation("launch-one", 1, "first-revision"))
    record_scoring_evaluation(journal, _evaluation("launch-two", 2, REQUESTED_REVISION))
    record_scoring_evaluation(journal, _evaluation("launch-three", 3, "third-revision"))


def test_show_subject_returns_a_lone_outcome_match(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    launches = (
        _launch("outcome-before", 1, "unmatched-before"),
        _launch("outcome-match", 2, REQUESTED_REVISION),
        _launch("outcome-after", 3, "unmatched-after"),
    )
    for launch in launches:
        record_launch(journal, launch)
    record_scoring_evaluation(journal, _evaluation("outcome-before", 1, "before-revision"))
    record_scoring_evaluation(journal, _evaluation("outcome-match", 2, "match-revision"))
    record_scoring_evaluation(journal, _evaluation("outcome-after", 3, "after-revision"))

    shown = show_subject(root, SUBJECT, revision=REQUESTED_REVISION)

    assert [launch["invocation_id"] for launch in shown["launches"]] == ["outcome-match"]
    assert shown["latest_launch"]["invocation_id"] == "outcome-match"


def test_show_subject_filters_revisions_within_one_exact_subject(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    _seed(journal)
    gc.collect()

    shown = show_subject(root, SUBJECT, revision=REQUESTED_REVISION)

    assert [
        (launch["invocation_id"], launch["epic_run_id"])
        for launch in shown["launches"]
    ] == [("launch-one", "run-1"), ("launch-two", "run-2")]
    assert shown["latest_launch"]["invocation_id"] == "launch-two"


def test_show_subject_refuses_when_no_launch_matches_the_revision(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    record_launch(journal, _launch("launch-one", 1, "first-outcome"))
    record_scoring_evaluation(journal, _evaluation("launch-one", 1, "first-revision"))

    with pytest.raises(PacketError, match=f"revision absent-revision not found"):
        show_subject(root, SUBJECT, revision="absent-revision")


def test_cli_show_filters_revisions_and_reads_the_journal_read_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    _seed(journal)

    code = main([
        "attestation", "show", "--root", str(root), "--subject", SUBJECT,
        "--revision", "absent-revision",
    ])
    assert code == 1
    assert capsys.readouterr().err == "ergane: revision absent-revision not found\n"

    journal_bytes = journal.read_bytes()

    code = main([
        "attestation", "show", "--root", str(root), "--subject", SUBJECT,
        "--revision", REQUESTED_REVISION,
    ])
    document = json.loads(capsys.readouterr().out)

    assert code == 0
    assert [
        (launch["invocation_id"], launch["epic_run_id"])
        for launch in document["launches"]
    ] == [("launch-one", "run-1"), ("launch-two", "run-2")]
    assert document["latest_launch"]["invocation_id"] == "launch-two"
    assert journal.read_bytes() == journal_bytes

    code, error = _refusal(root, journal_bytes)
    assert code == 1
    assert "ambiguous subject; pass an explicit revision" in error
    assert journal.read_bytes() == journal_bytes

    code = main([
        "attestation", "show", "--root", str(root), "--subject", SUBJECT,
        "--revision", "absent-revision",
    ])
    error = capsys.readouterr().err

    assert code == 1
    assert error == "ergane: revision absent-revision not found\n"
    assert journal.read_bytes() == journal_bytes


def _refusal(root: Path, journal_bytes: bytes) -> tuple[int, str]:
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO

    stdout, stderr = StringIO(), StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = main(["attestation", "show", "--root", str(root), "--subject", SUBJECT])
    return code, stderr.getvalue()

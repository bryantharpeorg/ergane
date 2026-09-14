"""Revision reads are confined to launches that actually match the revision."""

from __future__ import annotations

from pathlib import Path

import pytest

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
        epic_workflow_id="workflow",
        epic_run_id="run",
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


def test_show_subject_filters_revisions_within_one_exact_subject(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    launch_one = _launch("launch-one", 1, REQUESTED_REVISION)
    launch_two = _launch("launch-two", 2, "second-outcome")
    launch_three = _launch("launch-three", 3, "third-outcome")
    for launch in (launch_one, launch_two, launch_three):
        record_launch(journal, launch)
    record_scoring_evaluation(journal, _evaluation("launch-one", 1, "first-revision"))
    record_scoring_evaluation(journal, _evaluation("launch-two", 2, REQUESTED_REVISION))
    record_scoring_evaluation(journal, _evaluation("launch-three", 3, "third-revision"))

    shown = show_subject(root, SUBJECT, revision=REQUESTED_REVISION)

    assert [launch["invocation_id"] for launch in shown["launches"]] == ["launch-one", "launch-two"]
    assert shown["latest_launch"]["invocation_id"] == "launch-two"


def test_show_subject_refuses_when_no_launch_matches_the_revision(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    record_launch(journal, _launch("launch-one", 1, "first-outcome"))
    record_scoring_evaluation(journal, _evaluation("launch-one", 1, "first-revision"))

    with pytest.raises(PacketError, match=f"revision absent-revision not found"):
        show_subject(root, SUBJECT, revision="absent-revision")

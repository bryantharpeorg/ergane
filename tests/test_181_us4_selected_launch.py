"""Story packet selection is qualified by exact raw target identity."""

from __future__ import annotations

import dataclasses
import json
import shutil
import socket
import zipfile
from dataclasses import dataclass
from pathlib import Path

import pytest

from factory.attestation.archive import PacketError, export_packet, show_subject, verify_packet
from factory.attestation.journal import record_launch, record_scoring_evaluation
from factory.attestation.models import JudgeDelivery, JudgeEvaluationRecord, LaunchRecord, RungSelection
from factory.usage.ledger import connect as connect_usage, upsert_record
from factory.usage.models import Termination, UsageRecord


@dataclass(frozen=True)
class SubjectFixture:
    target: str
    usage_alias: str
    judge_usage_alias: str
    builder_invocation: str
    judge_invocation: str
    evaluation_id: str
    feedback: str
    scenario: str
    delivery_id: str


FIRST = SubjectFixture(
    target="org/repo",
    usage_alias="usage-first",
    judge_usage_alias="usage-judge-first",
    builder_invocation="builder-first",
    judge_invocation="judge-first",
    evaluation_id="evaluation-first",
    feedback="feedback-first",
    scenario="scenario-first",
    delivery_id="delivery-first",
)
SECOND = SubjectFixture(
    target="org-repo",
    usage_alias="usage-second",
    judge_usage_alias="usage-judge-second",
    builder_invocation="builder-second",
    judge_invocation="judge-second",
    evaluation_id="evaluation-second",
    feedback="feedback-second",
    scenario="scenario-second",
    delivery_id="delivery-second",
)


def _blocked_socket(*args: object, **kwargs: object) -> None:
    pytest.fail("packet verification must not use a socket")


def _launch(fixture: SubjectFixture, *, persona: str, invocation: str, ordinal: int) -> LaunchRecord:
    rung = RungSelection(persona, "claude", "gateway", ("small",), "test")
    return LaunchRecord(
        target=fixture.target,
        spec_revision="181-spec",
        spec_fingerprint="f" * 64,
        epic_id="181",
        epic_workflow_id="workflow",
        epic_run_id="run",
        node_id="US4",
        invocation_id=invocation,
        ladder_ordinal=ordinal,
        launch_ordinal=ordinal,
        phase="build" if persona == "builder" else "verify",
        form="node",
        scoring_job_id=None if persona == "builder" else "job-1",
        scoring_call_ordinal=None if persona == "builder" else ordinal,
        delivery_id=fixture.delivery_id if persona == "builder" else None,
        key_alias=fixture.usage_alias if persona == "builder" else fixture.judge_usage_alias,
        usage_id=None,
        actual_rung=rung,
        ladder=(rung,),
        transition_reason="test",
        outcome="succeeded",
    )


def _evaluation(fixture: SubjectFixture, invocation: str, alias: str) -> JudgeEvaluationRecord:
    return JudgeEvaluationRecord(
        evaluation_id=fixture.evaluation_id,
        scoring_job_id="job-1",
        scoring_call_ordinal=1,
        invocation_id=invocation,
        key_alias=alias,
        criteria_fingerprint="c" * 64,
        tested_revision="181-attempt-1",
        status="valid",
        model_alias="judge",
        route="gateway",
        backend="litellm-chat-completions",
        scenario_results=((fixture.scenario, True, "covered"),),
        feedback=fixture.feedback,
        deliveries=(JudgeDelivery(1, "accepted", response_id=fixture.delivery_id),),
        prompt_tokens=12,
        completion_tokens=3,
        usage_status="complete",
    )


def _usage(path: Path, alias: str, spend: float) -> None:
    with connect_usage(path) as ledger:
        upsert_record(ledger, UsageRecord(
            epic_id="181",
            node_id="US4",
            attempt=1,
            persona="builder",
            spec_ref="181/US4",
            key_alias=alias,
            prompt_tokens=10,
            completion_tokens=2,
            cache_read_tokens=None,
            cache_write_tokens=None,
            request_count=1,
            spend_usd=spend,
            final_usage_confirmed=True,
            termination=Termination.COMPLETED,
            issued_at="2026-01-01T00:00:00Z",
            torn_down_at="2026-01-01T00:01:00Z",
            usage_source="gateway",
            usage_status="complete",
            cost_basis="gateway_usd",
        ))


def _one_launch(target: str, invocation: str, ordinal: int, *, persona: str) -> LaunchRecord:
    fixture = FIRST if target == FIRST.target else SECOND
    return _launch(fixture, persona=persona, invocation=invocation, ordinal=ordinal)


def _seed(root: Path) -> None:
    journal = root / "attestation.db"
    for fixture in (FIRST, SECOND):
        builder = _launch(fixture, persona="builder", invocation=fixture.builder_invocation, ordinal=1)
        judge = _launch(fixture, persona="judge", invocation=fixture.judge_invocation, ordinal=2)
        record_launch(journal, builder)
        record_launch(journal, judge)
        record_scoring_evaluation(journal, _evaluation(
            fixture, fixture.judge_invocation, fixture.judge_usage_alias
        ))
    ledger = root / "ledger.db"
    _usage(ledger, FIRST.usage_alias, 0.01)
    _usage(ledger, FIRST.judge_usage_alias, 0.02)
    _usage(ledger, SECOND.usage_alias, 0.04)
    _usage(ledger, SECOND.judge_usage_alias, 0.08)


@pytest.mark.parametrize("fixture,foreign", [(FIRST, SECOND), (SECOND, FIRST)])
def test_colliding_targets_export_and_verify_only_their_selected_launches(
    tmp_path: Path, fixture: SubjectFixture, foreign: SubjectFixture
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    _seed(root)
    subject = f"{fixture.target}:181/US4"
    archive = root / f"{fixture.usage_alias}.zip"
    export_packet(root, subject, output=archive)

    with zipfile.ZipFile(archive) as packet:
        names = packet.namelist()
        report = packet.read("report.md").decode()
        manifest = json.loads(packet.read("manifest.json"))
        raw = b"".join(packet.read(name) for name in names)

    assert names == ["manifest.json", "manifest.sha256", "report.md"]
    assert fixture.feedback in report
    assert fixture.scenario in report
    assert fixture.evaluation_id in report
    assert fixture.usage_alias in report
    assert fixture.judge_usage_alias in report
    foreign_values = (
        foreign.builder_invocation,
        foreign.judge_invocation,
        foreign.evaluation_id,
        foreign.feedback,
        foreign.scenario,
        foreign.delivery_id,
        foreign.usage_alias,
        foreign.judge_usage_alias,
    )
    assert all(value not in report for value in foreign_values)
    assert foreign.usage_alias not in json.dumps(manifest)
    assert foreign.delivery_id.encode() not in raw

    relocated = tmp_path / "elsewhere" / fixture.evaluation_id / "packet.zip"
    relocated.parent.mkdir(parents=True)
    shutil.move(archive, relocated)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket, "socket", _blocked_socket)
        verified = verify_packet(relocated, strict=True)
    assert verified["subject"] == subject


def test_orphan_evaluation_is_unattributed_and_selected_calls_remain_ordered(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    record_launch(journal, _one_launch(FIRST.target, "selected-builder", 1, persona="builder"))
    judge_alias = "181:US4:judge"
    record_launch(journal, _launch(FIRST, persona="judge", invocation="selected-judge", ordinal=2))
    record_scoring_evaluation(journal, dataclasses.replace(
        _evaluation(FIRST, "selected-judge", judge_alias), feedback="selected-first"
    ))
    repeated = dataclasses.replace(
        _evaluation(FIRST, "selected-judge", judge_alias),
        evaluation_id="selected-judge-2",
        scoring_call_ordinal=2,
        feedback="selected-second",
    )
    record_scoring_evaluation(journal, repeated)
    orphan = dataclasses.replace(
        _evaluation(FIRST, "no-selected-launch", judge_alias),
        evaluation_id="orphan-evaluation",
        scoring_call_ordinal=3,
        feedback="orphan-feedback",
    )
    record_scoring_evaluation(journal, orphan)
    _usage(root / "ledger.db", FIRST.usage_alias, 0.01)
    _usage(root / "ledger.db", FIRST.judge_usage_alias, 0.02)

    export_packet(root, f"{FIRST.target}:181/US4", output=root / "packet.zip")
    with zipfile.ZipFile(root / "packet.zip") as packet:
        report = packet.read("report.md").decode()
        manifest = json.loads(packet.read("manifest.json"))

    assert report.index("selected-first") < report.index("selected-second")
    assert "selected-first" in report and "selected-second" in report
    assert "orphan-feedback" not in report
    assert "unattributed evaluations: 1" in report
    assert manifest["completeness"]["evaluation|unattributed||1"] == {
        "status": "unattributed",
        "reason": "unattributed evaluations: 1",
    }


def test_show_subject_decides_only_from_selected_launches(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    record_launch(journal, _one_launch(FIRST.target, "selected-launch", 1, persona="builder"))
    record_launch(journal, _one_launch(SECOND.target, "foreign-launch", 2, persona="builder"))
    selected_alias = "181:US4:judge"
    record_scoring_evaluation(journal, _evaluation(FIRST, "selected-launch", selected_alias))
    record_scoring_evaluation(journal, _evaluation(SECOND, "foreign-launch", selected_alias))

    shown = show_subject(root, f"{FIRST.target}:181/US4")
    assert [launch["invocation_id"] for launch in shown["launches"]] == ["selected-launch"]
    assert shown["latest_launch"]["invocation_id"] == "selected-launch"

    revision = show_subject(root, f"{FIRST.target}:181/US4", revision="181-attempt-1")
    assert [launch["invocation_id"] for launch in revision["launches"]] == ["selected-launch"]


def test_show_subject_without_selected_launches_refuses_instead_of_indexing(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    record_launch(
        root / "attestation.db",
        _one_launch(SECOND.target, "foreign-launch", 1, persona="builder"),
    )
    with pytest.raises(PacketError, match="no subject org/repo:181/US4"):
        show_subject(root, f"{FIRST.target}:181/US4")


def test_unsafe_subjects_are_refused_before_store_access() -> None:
    with pytest.raises(PacketError, match="unsafe target"):
        show_subject(Path("unused"), "../repo:181/US4")
    with pytest.raises(PacketError, match="unsafe target"):
        show_subject(Path("unused"), "/../repo:181/US4")

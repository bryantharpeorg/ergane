"""US1-S3: every launch path leaves an attributable outcome behind."""

from __future__ import annotations

import sqlite3
from pathlib import Path
import zipfile
from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from factory.activities import usage_activities
from factory.activities.usage_activities import (
    ERGANE_LEDGER_PATH_ENV,
    KEY_ISSUANCE_FAILED,
    IssueKeyInput,
    TeardownInput,
    issue_attempt_key,
    teardown_attempt,
)
from factory.attestation import read_launches
from factory.usage.litellm_client import LiteLLMClient
from factory.usage.models import Termination
from tests.test_attestation_identity import identity_input, stores
from tests.test_usage_activities import ledger_rows


from factory.activities.attestation_activities import (
    CollectPacketEvidenceInput,
    FinalizeAttemptPacketInput,
    FinalizeEpicPacketInput,
    PacketNode,
    collect_packet_evidence,
    finalize_attempt_packet,
    finalize_epic_packet,
)
from factory.verify.models import PacketPolicy
from tests.test_interpreter import (
    ScriptedWorld,
    WorkGraph,
    make_graph,
    make_node,
    passing,
    failing,
    Attempt,
    run_epic,
    states,
)
from factory.workgraph.models import EpicState, NodeState
from factory.attestation.archive import read_manifest


def packet_report(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        return archive.read("report.md").decode()


@pytest.fixture
def evidence_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "evidence-root"
    root.mkdir()
    journal = root / "attestation.db"
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("FACTORY_ATTESTATION_DB", str(journal))
    return root


def lifecycle_activities(script: ScriptedWorld) -> list[Any]:
    script.extra_activities = [
        collect_packet_evidence,
        finalize_attempt_packet,
        finalize_epic_packet,
    ]
    return script.activities()


@pytest.mark.parametrize(
    ("outcome", "expected_state"),
    [
        ("merged", NodeState.MERGED),
        ("passed-without-landing", NodeState.PASSED),
        ("failed", NodeState.FAILED),
        ("killed", NodeState.KILLED),
    ],
)
async def test_terminal_lifecycle_captures_then_finalizes_the_node_packet(
    env: WorkflowEnvironment,
    evidence_root: Path,
    outcome: str,
    expected_state: NodeState,
) -> None:
    script = ScriptedWorld(
        {
            "us1": {
                "merged": [passing()],
                "passed-without-landing": [passing()],
                "failed": [failing(1), failing(2), failing(3)],
                "killed": [Attempt(termination=Termination.KILLED)],
            }[outcome],
        },
        client=env.client,
    )
    status = await run_epic(
        env,
        script,
        graph=make_graph([make_node("us1", "US1")]),
        halt_after_pass=outcome == "passed-without-landing",
        packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096),
    )

    assert states(status) == {"us1": expected_state}
    capture = script.sequence("us1", without=("poll_usage",))
    assert "collect_packet_evidence" in capture
    if expected_state is NodeState.MERGED:
        assert capture.index("collect_packet_evidence") < capture.index("remove_worktree")
    else:
        assert capture.index("collect_packet_evidence") < capture.index("remove_worktree")
    assert capture.index("teardown_attempt:implementer") < capture.index("finalize_packet")
from factory.attestation.models import PacketRecord
from factory.attestation.journal import read_packets
from factory.attestation.journal import (
    mark_packet_failed,
    read_packet,
    record_packet_intent,
)
from temporalio.worker import Worker
from temporalio.testing import Replayer
from temporalio.common import RetryPolicy
from factory.workgraph.workflow import EpicWorkflow, TASK_QUEUE, EpicInput
from temporalio.worker import UnsandboxedWorkflowRunner

    packets = [packet for packet in read_packets(evidence_root / "attestation.db") if packet.node_id == "us1"]
    assert [packet.status for packet in packets] == ["completed"]
    assert packets[0].outcome == ("merged" if expected_state is NodeState.MERGED else outcome)
    assert packets[0].revision
    assert packets[0].archive_path and (evidence_root / packets[0].archive_path).is_file()


async def test_epic_packet_lists_unlaunched_and_launched_nodes(
    env: WorkflowEnvironment,
    evidence_root: Path,
) -> None:
    graph = make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on=["us1"]),
        make_node("us3", "US3", depends_on_merged=["us1"]),
    ])
    script = ScriptedWorld({"us1": [failing(1), failing(2), failing(3)]}, client=env.client)
    status = await run_epic(
        env,
        script,
        graph=graph,
        packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096),
    )

    assert status.epic_state == EpicState.COMPLETED
    assert states(status)["us2"] == NodeState.KILLED
    assert states(status)["us3"] == NodeState.PENDING
    from factory.attestation.journal import read_packets

    epic = [packet for packet in read_packets(evidence_root / "attestation.db") if packet.node_id == "_epic"][-1]
    assert epic.status == "completed"
    manifest = read_manifest(evidence_root / epic.archive_path)
    report = packet_report(evidence_root / epic.archive_path)
    assert manifest["subject"] == "example:167/_epic"
    assert "us1 — failed" in report
    assert "us2 — killed" in report
    assert "us3 — not-run: merge dependency us1 did not merge" in report


async def test_retry_and_redelivery_use_one_stable_packet_revision(
    env: WorkflowEnvironment,
    evidence_root: Path,
) -> None:
    journal = evidence_root / "attestation.db"
    packet_id = "stable-packet"
    record_packet_intent(journal, PacketRecord(
        packet_id=packet_id, target="example", epic_id="167", node_id="US1",
        subject="example:167/US1", outcome="failed", status="pending",
        evidence_id="evidence", error=None, reason="retained",
    ))
    first = await ActivityEnvironment().run(finalize_attempt_packet, FinalizeAttemptPacketInput(
        packet_id=packet_id, target="example", epic_id="167", node_id="US1", attempt=1,
        outcome="failed", reason="retained",
    ))
    redelivered = await ActivityEnvironment().run(finalize_attempt_packet, FinalizeAttemptPacketInput(
        packet_id=packet_id, target="example", epic_id="167", node_id="US1", attempt=1,
        outcome="failed", reason="retained",
    ))
    assert first == redelivered
    assert first.status == "completed"
    assert read_packet(journal, packet_id).status == "completed"
    assert list((evidence_root / "attestation" / "packets" / "example" / "167" / "US1").glob("*.zip")) == [evidence_root / first.archive_path]


async def test_pending_and_failed_packets_are_visible_and_retryable(
    evidence_root: Path,
) -> None:
    journal = evidence_root / "attestation.db"
    record_packet_intent(journal, PacketRecord(
        packet_id="pending-packet", target="example", epic_id="167", node_id="US1",
        subject="example:167/US1", outcome="failed", status="pending",
        evidence_id="evidence", error=None, reason="retained",
    ))
    assert read_packet(journal, "pending-packet").status == "pending"
    mark_packet_failed(journal, "pending-packet", "journal unavailable")
    assert read_packet(journal, "pending-packet").status == "failed"


async def test_exhausted_finalization_preserves_outcome_and_explicit_retry_completes(
    env: WorkflowEnvironment,
    evidence_root: Path,
) -> None:
    journal = evidence_root / "attestation.db"
    calls = []
    script = ScriptedWorld({"us1": [failing(1), failing(2), failing(3)]}, client=env.client)

    @activity.defn(name="finalize_packet")
    async def failing_finalize(request: FinalizeAttemptPacketInput) -> PacketRecord:
        calls.append(request)
        mark_packet_failed(journal, request.packet_id, "planned publication failure")
        raise ApplicationError("planned publication failure", non_retryable=True)

    script.extra_activities = [collect_packet_evidence, failing_finalize]

    status = await run_epic(
        env,
        script,
        graph=make_graph([make_node("us1", "US1")]),
        packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096, max_attempts=1),
    )

    assert status.epic_state == EpicState.COMPLETED
    assert states(status) == {"us1": NodeState.FAILED}
    assert calls and read_packet(journal, calls[0].packet_id).status == "failed"
    script.extra_activities = []
    retried = await ActivityEnvironment().run(finalize_attempt_packet, FinalizeAttemptPacketInput(
        packet_id=calls[0].packet_id, target="example", epic_id="demo-loans", node_id="us1", attempt=3,
        outcome="failed", reason="retained",
    ))
    assert retried.status == "completed"
    assert script.calls.count("issue_attempt_key:implementer") == 3


async def test_workflow_replay_performs_no_activity_or_model_work(
    env: WorkflowEnvironment,
    evidence_root: Path,
) -> None:
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    lifecycle_activities(script)
    async with Worker(
        env.client,
        task_queue=TASK_QUEUE,
        workflows=[EpicWorkflow],
        activities=script.activities(),
        workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        handle = await env.client.start_workflow(
            EpicWorkflow.run,
            EpicInput(
                graph=make_graph([make_node("us1", "US1")]),
                proxy_url="http://unused.invalid",
                halt_after_pass=True,
                packet_policy=PacketPolicy(enabled=True, max_evidence_bytes=4096),
            ),
            id="replay-packet",
            task_queue=TASK_QUEUE,
        )
        await handle.result()
        history = await handle.fetch_history()

    before = len(script.calls)
    await Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    assert len(script.calls) == before


@pytest.mark.parametrize(
    ("termination", "outcome"),
    [
        (Termination.TIMEOUT, "timeout"),
        (Termination.KILLED, "cancelled"),
        (Termination.QUESTION, "question"),
        (Termination.PRE_AGENT_FAILURE, "pre_agent_failure"),
    ],
)
async def test_terminal_paths_without_verification_or_usage(
    stores: tuple[Any, Any, Any],
    termination: Termination,
    outcome: str,
) -> None:
    ledger, journal, proxy = stores
    environment = ActivityEnvironment()
    lease = await environment.run(issue_attempt_key, identity_input())
    record = await environment.run(
        teardown_attempt,
        TeardownInput(
            lease=lease,
            termination=termination,
            launch_outcome=outcome,
            launch_reason="no verification was reached",
        ),
    )
    stored = ledger_rows(ledger)[0]

    assert record.prompt_tokens is None
    assert record.completion_tokens is None
    assert record.request_count is None
    assert record.final_usage_confirmed is False
    assert stored["request_count"] is None
    launch = read_launches(journal)[0]
    assert launch.outcome == outcome
    assert launch.outcome_reason == "no verification was reached"
    assert launch.usage_id == record.id
    assert proxy.calls_to("/key/generate") == [proxy.calls_to("/key/generate")[0]]


async def test_question_reuse_is_recorded_without_spending_a_rung(
    stores: tuple[Any, Any, Any],
) -> None:
    ledger, journal, proxy = stores
    environment = ActivityEnvironment()
    question = await environment.run(
        issue_attempt_key,
        identity_input(
            invocation_id="run-one:question:1",
            launch_ordinal=2,
            ladder_ordinal=1,
        ),
    )
    record = await environment.run(
        teardown_attempt,
        TeardownInput(
            lease=question,
            termination=Termination.QUESTION,
            launch_outcome="question",
        ),
    )

    launch = read_launches(journal)[0]
    assert launch.ladder_ordinal == 1
    assert launch.launch_ordinal == 2
    assert launch.outcome == "question"
    assert record.request_count is None
    assert record.prompt_tokens is None
    assert len(proxy.calls_to("/key/generate")) == 1


async def test_failed_issuance_is_recorded_and_not_attributed_to_a_usage(
    stores: tuple[Any, Any, Any],
) -> None:
    ledger, journal, proxy = stores
    proxy.fail_next("/key/generate", status=503)
    environment = ActivityEnvironment()

    with pytest.raises(ApplicationError) as raised:
        await environment.run(issue_attempt_key, identity_input())

    assert raised.value.type == KEY_ISSUANCE_FAILED
    launches = read_launches(journal)
    assert len(launches) == 1
    assert launches[0].outcome == "issuance_failed"
    assert launches[0].usage_id is None
    assert launches[0].ladder_ordinal == 1
    assert not Path(ledger).is_file()

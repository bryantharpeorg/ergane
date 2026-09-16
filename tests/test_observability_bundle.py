from __future__ import annotations

import json
from pathlib import Path

import pytest
from temporalio.testing import ActivityEnvironment
from temporalio.testing import WorkflowEnvironment

from factory.activities.observability_activities import (
    FinalizeObservabilityInput,
    _aggregate_usage,
    _launch_evidence,
    finalize_observability_bundle,
)
from factory.attestation.models import LaunchRecord, RungSelection
from factory.attestation.usage import MetricEvidence, UsageEvidence
from factory.observability.bundle import (
    BundleEvent,
    BundleInput,
    BundleNode,
    redact_bundle_input,
    write_bundle,
)
from factory.cli.nouns.build import render_status
from factory.notify.redact import register_secret
from factory.workgraph.models import EpicState, NodeState
from tests.test_interpreter import (
    KILL_SIGNAL,
    PAUSE_SIGNAL,
    RESUME_SIGNAL,
    ScriptedWorld,
    failing,
    make_graph,
    make_node,
    merged_snapshot,
    passing,
    run_epic,
    start_epic,
    wait_for_status,
)


def test_bundle_is_offline_complete_and_keeps_unknown_usage_null(tmp_path: Path) -> None:
    registered_secret = "registered-observability-secret"
    register_secret(registered_secret)
    request = BundleInput(
        epic_id="003-pelican",
        run_id="run-1",
        target="/srv/paperpelican",
        outcome="completed",
        started_at="2026-09-16T10:00:00Z",
        completed_at="2026-09-16T10:04:00Z",
        worker_revision="abc1234",
        target_commit="deadbeef",
        config={
            "max_concurrent_nodes": 2,
            "ladder": {"max_attempts": 3},
            "api_key": registered_secret,
        },
        nodes=(
            BundleNode(
                node_id="us1",
                state="MERGED",
                attempt=1,
                persona="implementer",
                model_alias="glm-5.3-flash",
                base_ref="deadbeef",
                verified=True,
                usage={
                    "prompt_tokens": None,
                    "completion_tokens": None,
                    "spend_usd": None,
                    "status": "unavailable",
                },
                gates=({"name": "test", "status": "PASS", "duration_s": 4.2},),
                judge={"outcome": "PASS", "duration_s": None},
                pr_number=15,
                merged_at="2026-09-16T10:04:00Z",
                merge_commit_sha="merge-deadbeef",
            ),
        ),
        events=(
            BundleEvent(1, "2026-09-16T10:00:00Z", "epic", "started"),
            BundleEvent(
                2,
                "2026-09-16T10:04:00Z",
                "landing",
                "merged",
                node_id="us1",
                detail=(
                    "provider said sk-secret-value, bearer bearer-value, "
                    "123456789:abcdefghijklmnopqrstuvwxyzABCDE, "
                    "AKIAABCDEFGHIJKLMNOP and " + registered_secret
                ),
            ),
        ),
    )

    result = write_bundle(tmp_path, request)

    assert result.directory == tmp_path / "observability" / "paperpelican" / "003-pelican" / "run-1"
    assert {path.name for path in result.files} == {
        "run.json",
        "events.jsonl",
        "summary.md",
        "us1.json",
    }
    run = json.loads((result.directory / "run.json").read_text())
    node = json.loads((result.directory / "nodes" / "us1.json").read_text())
    events = [json.loads(line) for line in (result.directory / "events.jsonl").read_text().splitlines()]
    assert run["schema"] == "ergane-observability/v1"
    assert run["durations_s"]["total"] == 240.0
    assert run["config"]["api_key"] == "[REDACTED]"
    assert run["durations_s"]["phases"] == {}
    assert node["usage"]["prompt_tokens"] is None
    assert node["usage"]["status"] == "unavailable"
    assert node["merge_commit_sha"] == "merge-deadbeef"
    assert events[-1]["detail"].startswith("provider said [REDACTED]")
    exported = "".join(path.read_text() for path in result.files)
    for secret in (
        "sk-secret-value",
        "bearer-value",
        "123456789:abcdefghijklmnopqrstuvwxyzABCDE",
        "AKIAABCDEFGHIJKLMNOP",
        registered_secret,
    ):
        assert secret not in exported


def test_launch_usage_join_cannot_cross_independent_id_namespaces() -> None:
    launch = LaunchRecord(
        target="repo",
        spec_revision="abc",
        spec_fingerprint="fingerprint",
        epic_id="demo",
        epic_workflow_id="workflow",
        epic_run_id="run",
        node_id="us1",
        invocation_id="invocation",
        ladder_ordinal=2,
        launch_ordinal=3,
        phase="builder",
        form="agent",
        scoring_job_id=None,
        scoring_call_ordinal=None,
        delivery_id=None,
        key_alias="attempt-key",
        usage_id=7,
        actual_rung=RungSelection(persona="debugger"),
        ladder=(),
        transition_reason="retry",
    )
    metric = {name: MetricEvidence(None, False) for name in (
        "prompt_tokens", "completion_tokens", "cache_read_tokens",
        "cache_write_tokens", "request_count", "spend_usd",
    )}
    metric["prompt_tokens"] = MetricEvidence(10, True)
    authoritative = UsageEvidence(
        7, None, "attempt-key", "builder", "gateway", "complete",
        "proxy_estimate", True, metric, evidence_kind="usage", attempt=2,
    )
    colliding = UsageEvidence(
        7, None, "attempt-key", "builder", "codex_cli", "partial",
        "unknown", False, metric, evidence_kind="codex",
    )

    assert _launch_evidence(launch, (colliding, authoritative)) is authoritative
    aggregate = _aggregate_usage((authoritative,), expected_count=2)
    assert authoritative.attempt == 2
    assert aggregate["status"] == "partial"
    assert aggregate["matched_launches"] == 1
    assert aggregate["missing_launches"] == 1


def test_bundle_replaces_one_run_atomically_without_leaving_stale_nodes(tmp_path: Path) -> None:
    first = BundleInput(
        epic_id="demo",
        run_id="same-run",
        target="repo",
        outcome="completed",
        started_at="2026-09-16T10:00:00Z",
        completed_at="2026-09-16T10:00:01Z",
        nodes=(BundleNode("us1", "MERGED", 1), BundleNode("us2", "MERGED", 1)),
    )
    second = BundleInput(
        epic_id="demo",
        run_id="same-run",
        target="repo",
        outcome="killed",
        started_at="2026-09-16T10:00:00Z",
        completed_at="2026-09-16T10:00:02Z",
        nodes=(BundleNode("us1", "KILLED", 1),),
    )

    write_bundle(tmp_path, first)
    result = write_bundle(tmp_path, second)

    assert [path.name for path in (result.directory / "nodes").iterdir()] == ["us1.json"]
    assert json.loads((result.directory / "run.json").read_text())["outcome"] == "killed"


def test_activity_payload_is_redacted_before_temporal_persistence() -> None:
    secret = "sk-before-history-secret"
    request = BundleInput(
        epic_id="demo",
        run_id="run",
        target="repo",
        outcome="killed",
        started_at="2026-09-16T10:00:00Z",
        completed_at="2026-09-16T10:00:01Z",
        config={"authorization": f"Bearer {secret}"},
        nodes=(
            BundleNode(
                "us1",
                "KILLED",
                1,
                terminal_reason=f"provider refused {secret}",
                escalations=({"error": secret},),
            ),
        ),
        events=(
            BundleEvent(1, "2026-09-16T10:00:00Z", "gate", "ended", detail=secret),
        ),
    )

    redacted = redact_bundle_input(request)
    assert secret not in repr(redacted)
    assert redacted.config["authorization"] == "[REDACTED]"


def test_parallel_phase_totals_publish_a_wall_clock_union(tmp_path: Path) -> None:
    request = BundleInput(
        epic_id="parallel",
        run_id="run",
        target="repo",
        outcome="completed",
        started_at="2026-09-16T10:00:00Z",
        completed_at="2026-09-16T10:00:10Z",
        nodes=(
            BundleNode("us1", "MERGED", 2, usage={"spend_usd": 0.25}),
            BundleNode(
                "us2", "MERGED", 1, usage={"spend_usd": None},
                depends_on=("us1",),
            ),
        ),
        events=(
            BundleEvent(1, "2026-09-16T10:00:01Z", "agent", "started", node_id="us1", attempt=1, phase="builder"),
            BundleEvent(2, "2026-09-16T10:00:02Z", "agent", "started", node_id="us2", attempt=1, phase="builder"),
            BundleEvent(3, "2026-09-16T10:00:05Z", "agent", "ended", node_id="us1", attempt=1, phase="builder"),
            BundleEvent(4, "2026-09-16T10:00:06Z", "agent", "ended", node_id="us2", attempt=1, phase="builder"),
        ),
    )

    result = write_bundle(tmp_path, request)
    durations = json.loads((result.directory / "run.json").read_text())["durations_s"]
    summary = (result.directory / "summary.md").read_text()
    assert durations["phases"]["builder"] == 8.0
    assert durations["covered_union"] == 5.0
    assert durations["uncovered"] == 5.0
    assert "Throughput:" in summary
    assert "Retries: `1`" in summary
    assert "Known spend: `$0.250000`" in summary
    assert "DAG critical path: `us1 -> us2`" in summary


@pytest.mark.asyncio
async def test_finalize_activity_writes_bundle_when_evidence_stores_are_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ERGANE_ROOT", str(tmp_path))
    monkeypatch.setenv("FACTORY_ROOT", str(tmp_path))
    request = BundleInput(
        epic_id="demo",
        run_id="run-absent-stores",
        target="repo",
        outcome="completed",
        started_at="2026-09-16T10:00:00Z",
        completed_at="2026-09-16T10:00:01Z",
        nodes=(BundleNode("us1", "PASSED", 1),),
    )

    result = await ActivityEnvironment().run(
        finalize_observability_bundle, FinalizeObservabilityInput(request)
    )

    assert result.error is None
    assert Path(result.directory, "run.json").is_file()
    node = json.loads(Path(result.directory, "nodes", "us1.json").read_text())
    assert node["usage"] == {
        "cache_read_tokens": None,
        "cache_write_tokens": None,
        "completion_tokens": None,
        "cost_basis": [],
        "prompt_tokens": None,
        "provider_latency_ms": None,
        "request_count": None,
        "serving_models": [],
        "sources": [],
        "spend_usd": None,
        "status": "unavailable",
        "matched_launches": 0,
        "missing_launches": 0,
    }


@pytest.mark.asyncio
async def test_terminal_workflow_exports_phase_events_and_surfaces_bundle_error() -> None:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        script = ScriptedWorld({"us1": [passing()]}, client=environment.client)
        script.observability_error = "disk full"

        status = await run_epic(
            environment,
            script,
            graph=make_graph([make_node("us1", "US1")]),
            halt_after_pass=True,
        )
    finally:
        await environment.shutdown()

    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].state == NodeState.PASSED
    assert status.observability_bundle is not None
    assert status.observability_error == "disk full"
    [request] = script.observability_requests
    actions = [(event.category, event.action) for event in request.bundle.events]
    assert actions == [
        ("epic", "started"),
        ("dag", "ready"),
        ("scheduler", "dispatched"),
        ("ladder", "attempt_routed"),
        ("agent", "started"),
        ("agent", "ended"),
        ("verification", "started"),
        ("gate", "started"),
        ("gate", "ended"),
        ("verification", "ended"),
        ("epic", "finished"),
    ]


@pytest.mark.asyncio
async def test_bundle_events_cover_retry_concurrency_and_dependency_unblock() -> None:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        script = ScriptedWorld(
            {"us1": [failing(1), passing()], "us2": [passing()], "us3": [passing()]},
            client=environment.client,
            agent_sleep_s=0.1,
        )
        await run_epic(
            environment,
            script,
            graph=make_graph(
                [
                    make_node("us1", "US1"),
                    make_node("us2", "US2"),
                    make_node("us3", "US3", depends_on=["us1", "us2"]),
                ]
            ),
            max_concurrent_nodes=2,
            halt_after_pass=True,
        )
    finally:
        await environment.shutdown()

    [request] = script.observability_requests
    events = request.bundle.events
    routed = [event for event in events if event.action == "attempt_routed"]
    assert [(event.node_id, event.attempt) for event in routed].count(("us1", 1)) == 1
    assert [(event.node_id, event.attempt) for event in routed].count(("us1", 2)) == 1
    assert {event.node_id for event in events if event.category == "dag" and event.action == "blocked"} == {"us3"}
    assert {event.node_id for event in events if event.category == "dag" and event.action == "ready"} == {"us1", "us2", "us3"}
    first_us3_dispatch = next(event.sequence for event in events if event.node_id == "us3" and event.action == "dispatched")
    us1_verified = max(event.sequence for event in events if event.node_id == "us1" and event.category == "verification" and event.action == "ended")
    us2_verified = max(event.sequence for event in events if event.node_id == "us2" and event.category == "verification" and event.action == "ended")
    assert first_us3_dispatch > max(us1_verified, us2_verified)


@pytest.mark.asyncio
async def test_interrupted_epic_still_exports_terminal_bundle() -> None:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        script = ScriptedWorld(
            {"us1": [passing()]},
            client=environment.client,
            await_cancel=True,
            agent_sleep_s=30.0,
        )
        async with start_epic(
            environment, script, graph=make_graph([make_node("us1", "US1")])
        ) as handle:
            await wait_for_status(
                handle,
                lambda status: status.nodes.get("us1") is not None
                and status.nodes["us1"].state == NodeState.RUNNING,
                what="us1 to run",
            )
            await handle.signal(KILL_SIGNAL)
            status = await handle.result()
    finally:
        await environment.shutdown()

    assert status.epic_state == EpicState.KILLED
    [request] = script.observability_requests
    assert request.bundle.outcome == "killed"
    assert ("agent", "ended", "KILLED") in {
        (event.category, event.action, event.state) for event in request.bundle.events
    }


@pytest.mark.asyncio
async def test_completed_bundle_history_replays_as_one_recovered_export() -> None:
    from temporalio.worker import Replayer

    from factory.workgraph.workflow import EpicWorkflow

    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        script = ScriptedWorld({"us1": [passing()]}, client=environment.client)
        async with start_epic(
            environment,
            script,
            graph=make_graph([make_node("us1", "US1")]),
            halt_after_pass=True,
            workflow_id="observability-recovery-replay",
        ) as handle:
            status = await handle.result()
            history = await handle.fetch_history()
    finally:
        await environment.shutdown()

    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)
    assert status.epic_state == EpicState.COMPLETED
    assert len(script.observability_requests) == 1


@pytest.mark.asyncio
async def test_operator_pause_is_a_bounded_idle_interval() -> None:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        script = ScriptedWorld(
            {"us1": [passing()], "us2": [passing()]},
            client=environment.client,
            signal_during={"us1": PAUSE_SIGNAL},
        )
        async with start_epic(
            environment,
            script,
            graph=make_graph([make_node("us1", "US1"), make_node("us2", "US2")]),
            halt_after_pass=True,
            workflow_id="observability-pause-idle",
        ) as handle:
            await wait_for_status(
                handle,
                lambda status: status.epic_state == EpicState.PAUSED,
                what="epic to pause",
            )
            await handle.signal(RESUME_SIGNAL)
            await handle.result()
    finally:
        await environment.shutdown()

    [request] = script.observability_requests
    paused = [
        event
        for event in request.bundle.events
        if event.phase == "paused_idle"
    ]
    assert [(event.action, event.reason_class) for event in paused] == [
        ("started", "operator_pause"),
        ("ended", "operator_pause"),
    ]


@pytest.mark.asyncio
async def test_landing_exports_the_forge_merge_time_and_revision() -> None:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        script = ScriptedWorld({"us1": [passing()]}, client=environment.client)
        script.script_landing("us1", merged_snapshot())
        await run_epic(
            environment,
            script,
            graph=make_graph([make_node("us1", "US1")]),
        )
    finally:
        await environment.shutdown()

    [request] = script.observability_requests
    [node] = request.bundle.nodes
    assert node.merged_at == "2026-08-06T10:09:00Z"
    assert node.merge_commit_sha == "merge-commit-sha"


def test_human_status_names_bundle_and_export_failure() -> None:
    rendered = render_status(
        "demo",
        {
            "epic_state": "COMPLETED",
            "nodes": {},
            "observability_bundle": "/var/lib/ergane/observability/repo/demo/run-1",
            "observability_error": "previous export failed",
        },
        "COMPLETED",
    )

    assert "observability bundle  /var/lib/ergane/observability/repo/demo/run-1" in rendered
    assert "observability error  previous export failed" in rendered

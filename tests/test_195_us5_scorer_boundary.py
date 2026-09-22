from __future__ import annotations

import asyncio
import hashlib
import io
import json
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer
from temporalio.testing import ActivityEnvironment

from factory.activities.verify_activities import (
    SCORER_READINESS_UNAVAILABLE,
    RunJudgeInput,
    run_judge,
)
from factory.attestation.journal import (
    read_receipt_store,
    read_scoring_evaluations,
    record_readiness_receipt,
)
from factory.cli.main import main
from factory.supervision import readiness_receipt
from factory.supervision import worker_readiness
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import EpicWorkflow
from factory.usage.models import KeyLease
from factory.verify.judge import Completion
from factory.verify.models import (
    CriteriaSet,
    JudgeOutcome,
    JudgeScenarioFinding,
    JudgeVerdict,
    Requirement,
    RequirementKind,
    Scenario,
)
from tests.test_interpreter import (
    ScriptedWorld,
    judge_pass,
    make_graph,
    make_node,
    passing,
    run_epic,
    scored,
    start_epic,
)
from tests.test_codex_judge import fake_codex
from tests.test_subscription_judge_workflow import SubscriptionWorld
from tests.test_201_us2_receipt_fixtures import launch_record, record_launch


@pytest.fixture
async def env():
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        yield environment
    finally:
        await environment.shutdown()




DIFF = "diff --git a/file.py b/file.py\n+ready\n"


def criteria() -> CriteriaSet:
    scenario = Scenario(
        scenario_id="US5-S1",
        steps=["Given", "When", "Then"],
        raw_text="Given a candidate, when scoring runs, then the verdict is bound.",
    )
    requirement = Requirement(
        key="US5",
        kind=RequirementKind.STORY,
        title="Scoring is bound",
        priority="P1",
        body="Scoring checks its contract before execution.",
        scenarios=[scenario],
    )
    return CriteriaSet(
        feature="195",
        spec_ref="us5",
        requirements=[requirement],
        source_path="specs/195/spec.md",
        source_sha256="a" * 64,
        snapshotted_at="2026-09-21T00:00:00Z",
    )


def requirements(
    target: str,
    *,
    runner: str = "gateway",
    backend: str = "gateway",
    model: str = "declared-model",
    route: str = "gateway",
    reasoning_effort: str | None = None,
    required_tools: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "schema_version": worker_readiness.SCORER_REQUIREMENTS_VERSION,
        "target": target,
        "config_fingerprint": "b" * 64,
        "standards_fingerprint": "c" * 64,
        "policy_version": "195-scorer",
        "role": "judge",
        "runner": runner,
        "backend": backend,
        "model": model,
        "route": route,
        "reasoning_effort": reasoning_effort,
        "required_tools": required_tools,
    }


def input(
    *,
    target: str,
    backend: str = "gateway",
    route: str = "gateway",
    scoring_requirements: dict[str, Any] | None = None,
    **overrides: Any,
) -> RunJudgeInput:
    values: dict[str, Any] = {
        "criteria": criteria(),
        "diff_text": DIFF,
        "virtual_key": "" if backend == "codex-subscription" else "sk-virtual",
        "proxy_url": "http://proxy.invalid",
        "model_alias": "declared-model",
        "scoring_job_id": "us5:1:score",
        "invocation_id": "invocation-1",
        "tested_revision": "b" * 40,
        "key_alias": "key-alias",
        "route": route,
        "backend": backend,
        "reasoning_effort": None,
        "timeout_s": 1,
        "scoring_requirements": scoring_requirements,
        "target_repo": target,
    }
    values.update(overrides)
    return RunJudgeInput(**values)


def seed_launch(journal: Path, target: str, invocation_id: str = "invocation-1") -> None:
    record_launch(
        journal,
        replace(
            launch_record(target, invocation_id, invocation_id),
            epic_id="195",
            node_id="us5",
    ),
    )


def prepare(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[str, Path]:
    target = str(tmp_path / "target")
    journal = tmp_path / "attestation.db"
    seed_launch(journal, target)
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    return target, journal


def execution(invocation_id: str, delivery_id: str) -> worker_readiness.ExecutionIdentity:
    return worker_readiness.ExecutionIdentity(
        invocation_id=invocation_id,
        workflow_id="workflow",
        run_id="run",
        node_id="judge",
        activity_delivery_id=delivery_id,
    )


def subscription_requirements(tmp_path: Path, *, target: str | None = None):
    registry = tmp_path / "personas.yaml"
    registry.write_text(
        "judge:\n  agent: codex\n  route: subscription\n  model: synthetic-sol\n"
        "  fallback: null\n  write_scope: read\n  needs_worktree: false\n"
        "  timeout: 60\n  reasoning_effort: high\n",
        encoding="utf-8",
    )
    target = target or str(tmp_path / "private")
    frozen = requirements(
        target,
        runner="codex",
        backend="codex-subscription",
        model="synthetic-sol",
        route="subscription",
        reasoning_effort="high",
        required_tools=("codex",),
    )
    return registry, target, frozen, {"version": 1, "consume_unavailable": True}


def gateway_verdict() -> JudgeVerdict:
    return JudgeVerdict(
        outcome=JudgeOutcome.PASS,
        findings=[JudgeScenarioFinding("US5-S1", True, "bound")],
        feedback="ready",
        judge_attempt=1,
        truncated_input=False,
        model_alias="declared-model",
        gates_shown=True,
    )


async def test_gateway_guard_binds_exact_invocation_before_provider(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target, journal = prepare(monkeypatch, tmp_path)
    frozen = requirements(target)
    monkeypatch.setattr(
        worker_readiness,
        "current_worker_boot_identity",
        lambda: worker_readiness.WorkerBootIdentity(
            "host-a", "boot-a", "deployment-a"
        ),
    )
    calls: list[RunJudgeInput] = []

    async def fake_provider(
        parsed_criteria: CriteriaSet,
        diff_text: str,
        **kwargs: Any,
    ) -> JudgeVerdict:
        calls.append(diff_text)
        return gateway_verdict()

    monkeypatch.setattr("factory.verify.judge.run_judge", fake_provider)
    await ActivityEnvironment().run(
        run_judge,
        input(target=target, scoring_requirements=frozen),
    )

    assert len(calls) == 1
    [receipt] = read_receipt_store(journal, role="judge").receipts
    assert receipt.runner.role == "judge"
    assert receipt.runner.route == "gateway"
    assert receipt.judge is not None
    assert receipt.judge.scoring_job_id == "us5:1:score"
    assert receipt.judge.candidate_fingerprint == hashlib.sha256(
        DIFF.encode()
    ).hexdigest()
    assert receipt.judge.criteria_fingerprint == criteria().source_sha256
    assert receipt.execution is not None
    assert receipt.execution.invocation_id == "invocation-1"
    assert receipt.execution.workflow_id == "test"
    assert receipt.execution.run_id == "test-run"
    assert receipt.execution.activity_delivery_id == "test:1"
    assert all(check.status == "satisfied" for check in receipt.checks)


async def test_subscription_guard_binds_exact_candidate_and_host(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target, journal = prepare(monkeypatch, tmp_path)
    frozen = requirements(target, runner="codex", backend="codex-subscription",
        model="synthetic-sol", route="subscription", reasoning_effort="high",
        required_tools=("codex",))
    calls: list[dict[str, Any]] = []

    async def fake_provider(prompt: object, **kwargs: Any) -> Completion:
        calls.append(kwargs)
        return Completion(
            json.dumps(
                {
                    "verdict": "pass",
                    "scenarios": [
                        {"scenario": "US5-S1", "pass": True, "reasoning": "bound"}
                    ],
                    "feedback": "ready",
                }
            ),
            response_id="thread-1",
            prompt_tokens=1,
            completion_tokens=1,
            deliveries=(),
        )

    monkeypatch.setattr("factory.verify.codex_judge.complete", fake_provider)
    monkeypatch.setattr(worker_readiness, "local_executable_identity", lambda tool: (tool, Path(f"/fake/{tool}")))
    monkeypatch.setattr(
        worker_readiness,
        "current_worker_boot_identity",
        lambda: worker_readiness.WorkerBootIdentity(
            "host-b", "boot-b", "deployment-b"
        ),
    )
    verdict = await ActivityEnvironment().run(
        run_judge,
        input(
            target=target,
            backend="codex-subscription",
            route="subscription",
            virtual_key="",
            model_alias="synthetic-sol",
            reasoning_effort="high",
            scoring_requirements=frozen,
        ),
    )

    assert verdict.outcome is JudgeOutcome.PASS
    assert len(calls) == 1
    [receipt] = read_receipt_store(journal, role="judge").receipts
    assert receipt.host.observed_host_id == "host-b"
    assert receipt.host.boot_identity.value == "boot-b"
    assert receipt.runner.backend == "codex-subscription"
    assert receipt.runner.route == "subscription"
    assert receipt.execution.activity_delivery_id == "test:1"


async def test_candidate_mismatch_records_unavailable_and_never_calls_provider(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target, journal = prepare(monkeypatch, tmp_path)
    calls = 0

    async def fake_provider(
        parsed_criteria: CriteriaSet,
        diff_text: str,
        **kwargs: Any,
    ) -> JudgeVerdict:
        nonlocal calls
        calls += 1
        raise AssertionError("provider ran after readiness refusal")

    monkeypatch.setattr("factory.verify.judge.run_judge", fake_provider)
    with pytest.raises(ApplicationError) as raised:
        await ActivityEnvironment().run(
            run_judge,
            input(
                target=target,
                scoring_requirements=requirements(target),
                candidate_fingerprint="f" * 64,
            ),
        )

    assert raised.value.type == SCORER_READINESS_UNAVAILABLE
    assert raised.value.non_retryable is True
    assert calls == 0
    [evaluation] = read_scoring_evaluations(journal)
    assert evaluation.status == "unavailable"
    assert tuple(evaluation.scenario_results) == ()
    assert "candidate fingerprint mismatch" in evaluation.feedback


async def test_missing_capability_is_unavailable_not_approved(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target, journal = prepare(monkeypatch, tmp_path)
    calls = 0

    async def fake_provider(
        parsed_criteria: CriteriaSet,
        diff_text: str,
        **kwargs: Any,
    ) -> JudgeVerdict:
        nonlocal calls
        calls += 1
        raise AssertionError("provider ran after unavailable capability")

    monkeypatch.setattr("factory.verify.judge.run_judge", fake_provider)
    with pytest.raises(ApplicationError) as raised:
        await ActivityEnvironment().run(
            run_judge,
            input(
                target=target,
                scoring_requirements=requirements(
                    target,
                    required_tools=("missing-tool",),
                ),
            ),
        )

    assert raised.value.type == SCORER_READINESS_UNAVAILABLE
    assert calls == 0
    [evaluation] = read_scoring_evaluations(journal)
    assert evaluation.status == "unavailable"
    assert tuple(evaluation.scenario_results) == ()


def test_strict_activation_refuses_without_pending_review_contract(
    tmp_path: Path,
) -> None:
    target = str(tmp_path / "target")
    refusal = worker_readiness.scorer_activation_refusal(
        requirements(target),
        pending_review_policy=None,
    )
    assert "pending-review policy" in refusal
    assert worker_readiness.scorer_activation_refusal(
        requirements(target),
        pending_review_policy={"version": 1, "consume_unavailable": True},
    ) is None


def test_fake_pending_consumer_consumes_only_readiness_unavailability() -> None:
    verdict = JudgeVerdict(
        outcome=JudgeOutcome.UNAVAILABLE,
        findings=[],
        feedback="readiness",
        judge_attempt=1,
        truncated_input=False,
        model_alias="declared-model",
        readiness_unavailable=True,
    )
    policy = {"version": 1, "consume_unavailable": True}
    assert worker_readiness.pending_review_consumes_unavailable(verdict, policy)
    ordinary = replace(verdict, readiness_unavailable=False)
    assert not worker_readiness.pending_review_consumes_unavailable(ordinary, policy)
    assert not worker_readiness.pending_review_consumes_unavailable(
        verdict,
        {"version": 1, "consume_unavailable": False},
    )


async def test_real_workflow_refuses_strict_scorer_without_pending_contract(
    env,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_codex(tmp_path, monkeypatch)
    target = str(tmp_path / "target")
    graph = make_graph([make_node("us1", "US1")], target_repo=target)
    world = ScriptedWorld(
        {"us1": [passing()]}, client=env.client, scenarios=True
    )
    with pytest.raises(WorkflowFailureError) as failure:
        await run_epic(
            env,
            script=world,
            graph=graph,
            scorer_requirements=requirements(target),
        )
    assert "pending-review policy" in str(failure.value.cause)


async def test_real_pending_consumer_treats_readiness_refusal_as_unavailable(
    env,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    frozen_target = str(tmp_path / "frozen-target")
    delivered_target = str(tmp_path / "delivered-target")
    journal = tmp_path / "attestation.db"
    registry = tmp_path / "personas.yaml"
    registry.write_text(
        "judge:\n  agent: claude-code\n  route: gateway\n  model: declared-model\n"
        "  fallback: null\n  write_scope: read\n  needs_worktree: false\n"
        "  timeout: 60\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    world = SubscriptionWorld(
        {"us1": [scored(judge_pass())]}, client=env.client, scenarios=True
    )

    async def fake_issue_key(request: Any) -> KeyLease:
        return KeyLease(
            key="sk-test-judge",
            key_alias=f"{request.epic_id}:{request.node_id}:{request.attempt}:judge",
            node_id=request.node_id,
            epic_id=request.epic_id,
            attempt=request.attempt,
            persona=request.persona,
            spec_ref=request.spec_ref,
            issued_at="2026-09-21T00:00:00Z",
            invocation_id="invocation-1",
            scoring_job_id="us1:1:score",
        )

    monkeypatch.setattr(
        "tests.test_subscription_judge_workflow.issue_attempt_key",
        fake_issue_key,
    )
    status = await run_epic(
        env,
        script=world,
        graph=make_graph([make_node("us1", "US1")], target_repo=delivered_target),
        halt_after_pass=True,
        scorer_requirements=requirements(frozen_target),
        pending_review_policy={"version": 1, "consume_unavailable": True},
    )

    assert status.nodes["us1"].state == NodeState.PASSED
    assert world.records[0].judge_unavailable is True
    [evaluation] = read_scoring_evaluations(journal)
    assert evaluation.status == "unavailable"
    assert "target matched the dispatch-frozen target" in evaluation.feedback


async def test_real_subscription_workflow_propagates_binding_and_policy(
    env,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_codex(tmp_path, monkeypatch, exit_code=0)
    registry, target, frozen, policy = subscription_requirements(tmp_path)
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    monkeypatch.setattr(
        worker_readiness,
        "current_worker_boot_identity",
        lambda: worker_readiness.WorkerBootIdentity(
            "host-positive", "boot-positive", "deployment-positive"
        ),
    )
    world = SubscriptionWorld({"us1": [scored(judge_pass())]}, client=env.client,
                              scenarios=True, delivered=False)
    world.onboard_profile = replace(world.onboard_profile, visibility="PRIVATE")
    status = await run_epic(
        env,
        world,
        graph=make_graph([make_node("us1", "US1")], target_repo=target),
        halt_after_pass=True,
        scorer_requirements=frozen,
        pending_review_policy=policy,
    )

    assert status.nodes["us1"].state == NodeState.PASSED
    request, = world.judge_requests
    assert request.scoring_requirements == {
        **frozen,
        "required_tools": ["codex"],
    }
    assert request.pending_review_policy == policy
    assert request.target_repo == target
    assert request.candidate_fingerprint == hashlib.sha256(
        request.diff_text.encode()
    ).hexdigest()
    [receipt] = read_receipt_store(journal, role="judge").receipts
    assert receipt.target.target == target
    assert receipt.judge.candidate_fingerprint == hashlib.sha256(
        request.diff_text.encode()
    ).hexdigest()


async def test_real_subscription_cancellation_keeps_owner_fence_and_cleanup(
    env,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    scorer_pid = tmp_path / "scorer.pid"
    fake_codex(
        tmp_path,
        monkeypatch,
        extra_script=(
            f"Path({str(scorer_pid)!r}).write_text(str(os.getpid()))\n"
            "import time\ntime.sleep(2)\n"
        ),
    )
    registry, target, frozen, policy = subscription_requirements(tmp_path)
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    monkeypatch.setattr(
        worker_readiness,
        "current_worker_boot_identity",
        lambda: worker_readiness.WorkerBootIdentity(
            "host-cancel", "boot-cancel", "deployment-cancel"
        ),
    )
    world = SubscriptionWorld(
        {"us1": [scored(judge_pass())]},
        client=env.client,
        scenarios=True,
        delivered=False,
    )
    world.onboard_profile = replace(world.onboard_profile, visibility="PRIVATE")

    async with start_epic(
        env,
        world,
        graph=make_graph([make_node("us1", "US1")], target_repo=target),
        halt_after_pass=True,
        heartbeat_throttle_s=0.05,
        scorer_requirements=frozen,
        pending_review_policy=policy,
    ) as handle:
        async with asyncio.timeout(5):
            while not scorer_pid.exists():
                await asyncio.sleep(0.01)
        await handle.signal(EpicWorkflow.kill_epic)
        status = await handle.result()

    assert status.epic_state.value == "KILLED"
    assert world.teardowns
    assert any(request.lease.persona == "judge" for request in world.teardowns)
    [receipt] = read_receipt_store(journal, role="judge").receipts
    assert receipt.runner.backend == "codex-subscription"


def test_legacy_payload_does_not_guard_or_change_provider_binding(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    calls = 0

    def refuse(*args: object, **kwargs: object):
        raise AssertionError("legacy scoring invoked readiness")

    async def fake_provider(
        parsed_criteria: CriteriaSet,
        diff_text: str,
        **kwargs: Any,
    ) -> JudgeVerdict:
        nonlocal calls
        calls += 1
        return JudgeVerdict(
            outcome=JudgeOutcome.PASS,
            findings=[],
            feedback="legacy",
            judge_attempt=1,
            truncated_input=False,
            model_alias="declared-model",
        )

    monkeypatch.setattr(worker_readiness, "check_scorer_requirements", refuse)
    monkeypatch.setattr("factory.verify.judge.run_judge", fake_provider)
    verdict = asyncio.run(
        ActivityEnvironment().run(run_judge, input(target=str(tmp_path)))
    )

    assert calls == 1
    assert verdict.outcome is JudgeOutcome.PASS


def test_receipt_readback_is_exact_and_read_only(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    target_one = str(tmp_path / "target-one")
    target_two = str(tmp_path / "target-two")
    seed_launch(journal, target_one, "one")
    seed_launch(journal, target_two, "two")
    first = worker_readiness.make_scorer_receipt(
        requirements(target_one), input(target=target_one, invocation_id="one"),
        execution=execution("one", "delivery-one"),
    )
    second = worker_readiness.make_scorer_receipt(
        requirements(target_two), input(target=target_two, invocation_id="two"),
        receipt_id="two-receipt", execution=execution("two", "delivery-two"),
    )
    record_readiness_receipt(journal, first)
    record_readiness_receipt(journal, second)

    readout = read_receipt_store(
        journal,
        target=target_one,
        invocation_id="one",
        delivery_id="delivery-one",
        role="judge",
    )
    assert readout.receipts == (first,)
    before = journal.read_bytes()
    wal = journal.with_name(f"{journal.name}-wal")
    wal_before = wal.read_bytes() if wal.exists() else b""
    read_receipt_store(journal, target=target_two)
    assert journal.read_bytes() == before
    assert (wal.read_bytes() if wal.exists() else b"") == wal_before


async def test_legacy_replay_preserves_scorer_binding(
    env,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_codex(tmp_path, monkeypatch, exit_code=0)
    registry, target, frozen, policy = subscription_requirements(tmp_path)
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    monkeypatch.setattr(
        worker_readiness,
        "current_worker_boot_identity",
        lambda: worker_readiness.WorkerBootIdentity(
            "host-replay", "boot-replay", "deployment-replay"
        ),
    )
    world = SubscriptionWorld(
        {"us1": [scored(judge_pass())]},
        client=env.client,
        scenarios=True,
        delivered=False,
    )
    world.onboard_profile = replace(world.onboard_profile, visibility="PRIVATE")
    await run_epic(
        env,
        world,
        graph=make_graph([make_node("us1", "US1")], target_repo=target),
        halt_after_pass=True,
        scorer_requirements=frozen,
        pending_review_policy=policy,
    )
    history = await world.handle.fetch_history()
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)

    deliveries = [
        receipt.execution.activity_delivery_id
        for receipt in read_receipt_store(journal, role="judge").receipts
    ]
    assert len(deliveries) == 1
    assert deliveries[0]


def test_duplicate_delivery_receipts_do_not_collapse(tmp_path: Path) -> None:
    target = str(tmp_path / "target")
    journal = tmp_path / "attestation.db"
    seed_launch(journal, target)
    request = input(target=target)
    frozen = requirements(target)
    for delivery_id, receipt_id in (
        ("delivery-1", "receipt-1"),
        ("delivery-2", "receipt-2"),
    ):
        record_readiness_receipt(
            journal,
            worker_readiness.make_scorer_receipt(
                frozen,
                request,
                receipt_id=receipt_id,
                execution=execution(request.invocation_id, delivery_id),
            ),
        )

    first = read_receipt_store(
        journal, target=target, invocation_id=request.invocation_id,
        delivery_id="delivery-1", role="judge",
    ).receipts
    second = read_receipt_store(
        journal, target=target, invocation_id=request.invocation_id,
        delivery_id="delivery-2", role="judge",
    ).receipts
    assert len(first) == len(second) == 1
    assert first[0].receipt_id != second[0].receipt_id


def test_attestation_show_keeps_json_default_and_explicit_text(tmp_path: Path) -> None:
    target = str(tmp_path / "target")
    journal = tmp_path / "attestation.db"
    seed_launch(journal, target)
    frozen = requirements(target)
    request = input(target=target)
    receipt = worker_readiness.make_scorer_receipt(
        frozen,
        request,
        execution=execution(request.invocation_id, request.invocation_id),
    )
    record_readiness_receipt(journal, receipt)
    before = journal.read_bytes()

    stdout = io.StringIO()
    with redirect_stdout(stdout):
        exit_code = main([
            "attestation", "show", "--root", str(tmp_path),
            "--subject", f"{target}:195/us5",
        ])
    assert exit_code == 0
    document = json.loads(stdout.getvalue())
    assert document["readiness_receipts"]["available"] is True
    assert document["readiness_receipts"]["role"] == "judge"
    assert (
        readiness_receipt.receipt_from_json(
            json.dumps(document["readiness_receipts"]["receipts"][0])
        )
        == receipt
    )

    stdout = io.StringIO()
    with redirect_stdout(stdout):
        exit_code = main([
            "attestation", "show", "--root", str(tmp_path),
            "--subject", f"{target}:195/us5",
            "--receipt-role", "judge", "--format", "text",
        ])
    assert exit_code == 0
    text = stdout.getvalue()
    assert "receipts=unavailable" not in text
    assert f"target={target}" in text
    assert "delivery=invocation-1" in text
    assert "role=judge" in text
    assert "policy=195-scorer" in text
    assert journal.read_bytes() == before

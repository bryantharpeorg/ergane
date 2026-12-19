"""Actual scorer readiness, typed unavailability, and legacy replay boundaries."""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Mapping

import pytest
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment

from factory.activities.verify_activities import RunJudgeInput, run_judge
from factory.workgraph.workflow import EpicWorkflow
from factory.attestation import (
    read_launches,
    read_receipt_store,
    read_scoring_evaluations,
)
from factory.attestation.journal import record_launch
from factory.attestation.models import LaunchRecord, RungSelection
from factory.verify.codex_judge import complete as subscription_complete
from factory.verify.judge import Completion
from factory.verify.diffbounds import DIFF_INPUT_LIMIT
from factory.verify.models import JudgeOutcome
from factory.supervision import worker_readiness
from factory.supervision.readiness_receipt import JudgeIdentity
from tests.judge_proxy import FakeJudgeProxy, JUDGE_VIRTUAL_KEY, verdict_json
from tests.test_codex_judge import fake_codex
from tests.test_interpreter import (
    DIFF_TEXT,
    JUDGE_ALIAS,
    one_node,
    scored,
    judge_pass,
    run_epic,
    start_epic,
)
from factory.verify.models import VerificationConfig
from tests.test_subscription_judge_workflow import SubscriptionWorld
from tests.test_verify_activities import JUDGED_CRITERIA, judge_input


def _candidate(diff_text: str) -> str:
    return hashlib.sha256(diff_text.encode("utf-8")).hexdigest()


def _requirements(
    target: str,
    *,
    backend: str = "litellm-chat-completions",
    route: str = "gateway",
    strict_review: bool = True,
    pending_review_capability: bool = True,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "policy_version": "scorer-readiness-v1",
        "target": target,
        "manifest_fingerprint": "a" * 64,
        "standards_fingerprint": "b" * 64,
        "candidate_fingerprint": _candidate(DIFF_TEXT),
        "criteria_fingerprint": JUDGED_CRITERIA.source_sha256,
        "scoring_job_id": "job-1",
        "invocation_id": "invocation-1",
        "route": route,
        "backend": backend,
        "model_alias": JUDGE_ALIAS,
        "reasoning_effort": None,
        "strict_review": strict_review,
        "pending_review_capability": pending_review_capability,
        "diff_bound": DIFF_INPUT_LIMIT,
    }


def _journal(tmp_path: Path) -> Path:
    journal = tmp_path / "scoring.db"
    record_launch(
        journal,
        LaunchRecord(
            target=str(tmp_path),
            spec_revision="spec-revision",
            spec_fingerprint=JUDGED_CRITERIA.source_sha256,
            epic_id="epic-195",
            epic_workflow_id="workflow-195",
            epic_run_id="run-195",
            node_id="us1",
            invocation_id="invocation-1",
            ladder_ordinal=1,
            launch_ordinal=1,
            phase="judge",
            form="launch",
            scoring_job_id="job-1",
            scoring_call_ordinal=None,
            delivery_id="invocation-1",
            key_alias="key-1",
            usage_id=None,
            actual_rung=RungSelection(
                persona="judge", runner="codex", route="gateway",
                model_aliases=(JUDGE_ALIAS,), reason="judge scoring job",
            ),
            ladder=(),
            transition_reason="judge scoring job",
        ),
    )
    return journal


def _monkeypatch_boot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        worker_readiness,
        "current_worker_boot_identity",
        lambda: worker_readiness.WorkerBootIdentity(
            observed_host_id="scorer-host",
            boot_identity="boot-195",
            deployment_identity="deployment-195",
        ),
    )


@pytest.fixture
async def env() -> Any:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        yield environment
    finally:
        await environment.shutdown()


def _patched_input(
    *,
    target: str,
    backend: str = "litellm-chat-completions",
    route: str = "gateway",
    scoring_requirements: Mapping[str, Any] | None = None,
) -> RunJudgeInput:
    request = judge_input(
        model_alias=JUDGE_ALIAS,
        route=route,
        backend=backend,
        virtual_key="" if route == "subscription" else JUDGE_VIRTUAL_KEY,
        scoring_job_id="job-1",
        invocation_id="invocation-1",
        tested_revision="spec-revision",
    )
    return replace(
        request,
        target=target,
        candidate_fingerprint=_candidate(DIFF_TEXT),
        scoring_requirements=None if scoring_requirements is None else dict(scoring_requirements),
    )


async def test_gateway_readiness_binds_exact_invocation_before_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal = _journal(tmp_path)
    target = str(tmp_path)
    proxy = FakeJudgeProxy()
    proxy.reply(verdict_json(scenarios=(("US2-S1", True),)))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setattr(
        "factory.activities.verify_activities.judge_transport", lambda: proxy.transport
    )
    monkeypatch.setattr("factory.activities.verify_activities.JUDGE_RETRY_BACKOFF_S", 0.0)
    _monkeypatch_boot(monkeypatch)

    environment = ActivityEnvironment()
    result = await environment.run(
        run_judge,
        _patched_input(
            target=target,
            scoring_requirements=_requirements(target),
        ),
    )

    assert result.outcome.value == "PASS"
    assert len(proxy.calls) == 1
    receipts = read_receipt_store(journal).receipts
    receipt = receipts[-1]
    assert receipt.runner.role == "judge"
    assert receipt.runner.route == "gateway"
    assert receipt.target.target == target
    assert receipt.judge == JudgeIdentity(
        scoring_job_id="job-1",
        candidate_fingerprint=_candidate(DIFF_TEXT),
        criteria_fingerprint=JUDGED_CRITERIA.source_sha256,
    )
    assert receipt.execution == worker_readiness.ExecutionIdentity(
        invocation_id="invocation-1",
        workflow_id="test",
        run_id="test-run",
        node_id="test",
        activity_delivery_id="invocation-1",
    )
    assert all(
        check.status not in {"mismatch", "unavailable"}
        for check in receipt.checks
    )
    evaluation, = read_scoring_evaluations(journal)
    assert evaluation.status == "valid" and evaluation.scoring_job_id == "job-1"


async def test_subscription_readiness_binds_private_scorer_and_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal = _journal(tmp_path)
    target = str(tmp_path)
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    requests: list[str] = []

    async def fake_subscription_complete(prompt: object, **_kwargs: Any) -> Completion:
        requests.append(prompt.messages[-1]["content"])
        assert read_receipt_store(journal).receipts
        return Completion(
            verdict_json(scenarios=(("US2-S1", True),)),
            prompt_tokens=10,
            completion_tokens=20,
        )

    monkeypatch.setattr("factory.verify.codex_judge.complete", fake_subscription_complete)
    monkeypatch.setattr(
        worker_readiness,
        "builder_owner_provider",
        lambda: ("free", "admitted"),
    )
    _monkeypatch_boot(monkeypatch)

    environment = ActivityEnvironment()
    result = await environment.run(
        run_judge,
        _patched_input(
            target=target,
            backend="codex-subscription",
            route="subscription",
            scoring_requirements=_requirements(
                target,
                backend="codex-subscription",
                route="subscription",
            ),
        ),
    )

    assert result.outcome.value == "PASS"
    assert len(requests) == 1
    receipt = read_receipt_store(journal).receipts[-1]
    assert receipt.runner.route == "subscription"
    assert receipt.runner.backend == "codex-subscription"
    assert read_launches(journal)[-1].target == target


async def test_inactive_legacy_scoring_does_not_write_a_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal = _journal(tmp_path)
    target = str(tmp_path)
    proxy = FakeJudgeProxy()
    proxy.reply(verdict_json(scenarios=(("US2-S1", True),)), times=2)
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setattr(
        "factory.activities.verify_activities.judge_transport", lambda: proxy.transport
    )
    monkeypatch.setattr("factory.activities.verify_activities.JUDGE_RETRY_BACKOFF_S", 0.0)

    environment = ActivityEnvironment()
    for _ in range(2):
        result = await environment.run(run_judge, _patched_input(target=target))
        assert result.outcome.value == "PASS"

    assert len(proxy.calls) == 2
    assert read_receipt_store(journal).receipts == ()


async def test_duplicate_delivery_is_idempotent_and_rechecks_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    journal = _journal(tmp_path)
    target = str(tmp_path)
    provider_calls: list[str] = []

    async def fake_subscription_complete(prompt: object, **_kwargs: Any) -> Completion:
        provider_calls.append(prompt.messages[-1]["content"])
        return Completion(
            verdict_json(scenarios=(("US2-S1", True),)),
            prompt_tokens=10,
            completion_tokens=20,
        )

    monkeypatch.setattr(
        "factory.verify.codex_judge.complete", fake_subscription_complete
    )
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    _monkeypatch_boot(monkeypatch)
    owner_observations: list[tuple[str, str]] = []

    def observe_owner() -> tuple[str, str]:
        owner_state = ("free", "admitted")
        owner_observations.append(owner_state)
        return owner_state

    monkeypatch.setattr(worker_readiness, "builder_owner_provider", observe_owner)
    requirements = _requirements(
        target,
        backend="codex-subscription",
        route="subscription",
    )
    environment = ActivityEnvironment()

    for _ in range(2):
        result = await environment.run(
            run_judge,
            _patched_input(
                target=target,
                backend="codex-subscription",
                route="subscription",
                scoring_requirements=requirements,
            ),
        )
        assert result.outcome.value == "PASS"

    assert len(provider_calls) == 2
    assert owner_observations == [("free", "admitted"), ("free", "admitted")]
    assert len(read_receipt_store(journal).receipts) == 1
    assert len(read_launches(journal)) == 1
    assert len(read_scoring_evaluations(journal)) == 1


async def test_epic_kill_cancels_provider_and_retains_one_owner_fence(
    env: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scorer_pid = tmp_path / "scorer.pid"
    fake_codex(
        tmp_path,
        monkeypatch,
        extra_script=(
            f"Path({str(scorer_pid)!r}).write_text(str(os.getpid()))\n"
            "import time\ntime.sleep(10)\n"
        ),
    )
    registry = tmp_path / "personas.yaml"
    registry.write_text(
        "judge:\n"
        "  agent: codex\n"
        "  route: subscription\n"
        "  model: synthetic-sol\n"
        "  fallback: null\n"
        "  write_scope: read\n"
        "  needs_worktree: false\n"
        "  timeout: 5\n"
        "  reasoning_effort: high\n"
    )
    journal = tmp_path / "scoring.db"
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    _monkeypatch_boot(monkeypatch)
    monkeypatch.setattr(
        worker_readiness,
        "builder_owner_provider",
        lambda: ("free", "admitted"),
    )
    graph = one_node()
    world = SubscriptionWorld(
        {"us1": [scored(judge_pass())]}, client=env.client, scenarios=True, delivered=False
    )
    world.onboard_profile = replace(world.onboard_profile, visibility="PRIVATE")

    async with start_epic(
        env,
        world,
        graph=graph,
        halt_after_pass=True,
        config=VerificationConfig(max_attempts=1, debugger_cycles=0),
        scoring_requirements=_requirements(
            graph.target_repo,
            backend="codex-subscription",
            route="subscription",
        ),
        heartbeat_throttle_s=0.05,
    ) as handle:
        async with asyncio.timeout(5):
            while not scorer_pid.exists():
                await asyncio.sleep(0.01)
        started = asyncio.get_running_loop().time()
        await handle.signal(EpicWorkflow.kill_epic)
        status = await asyncio.wait_for(handle.result(), timeout=5)
        elapsed = asyncio.get_running_loop().time() - started

    # The provider sleeps 10 s and the judge times out at 5 s, so the kill has to end
    # the epic well before either. Hosted runners took 1.505 s and 2.175 s against the
    # old 1.5 s bound, which sat under the old 2 s sleep.
    assert elapsed < 4.0, f"provider survived kill for {elapsed:.3f}s"
    assert status.epic_state.value == "KILLED"
    assert status.nodes["us1"].state.value == "KILLED"
    receipt, = read_receipt_store(journal).receipts
    assert receipt.runner.role == "judge"
    assert receipt.runner.route == "subscription"
    judge_teardowns = [
        request for request in world.teardowns if request.lease.persona == "judge"
    ]
    assert len(judge_teardowns) == 1
    assert len(read_launches(journal)) >= 1


@pytest.mark.parametrize(
    ("field", "value"),
    (("strict_review", False), ("pending_review_capability", False)),
)
async def test_missing_required_capability_refuses_activation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: bool,
) -> None:
    journal = _journal(tmp_path)
    target = str(tmp_path)
    provider_calls = 0

    async def fake_provider(*_args: Any, **_kwargs: Any) -> Completion:
        nonlocal provider_calls
        provider_calls += 1
        raise AssertionError("provider must not be called without pending review")

    monkeypatch.setattr("factory.verify.codex_judge.complete", fake_provider)
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    _monkeypatch_boot(monkeypatch)

    requirements = _requirements(
        target,
        backend="codex-subscription",
        route="subscription",
        **{field: value},
    )
    environment = ActivityEnvironment()
    with pytest.raises(Exception, match="scorer readiness mismatch") as raised:
        await environment.run(
            run_judge,
            _patched_input(
                target=target,
                backend="codex-subscription",
                route="subscription",
                scoring_requirements=requirements,
            ),
        )

    assert getattr(raised.value, "type", "") == "JUDGE_UNAVAILABLE"
    assert provider_calls == 0
    receipt, = read_receipt_store(journal).receipts
    assert {check.check_id: check.status for check in receipt.checks}[
        "strict-scoring" if field == "strict_review" else "pending-review-capability"
    ] == "mismatch"
    evaluation, = read_scoring_evaluations(journal)
    assert evaluation.status == "readiness_unavailable"
    assert evaluation.scoring_job_id == "job-1"


class _PendingReviewConsumer:
    """The explicit shape 194 will own; 195 only supplies a distinct verdict."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def consume(self, verdict: Any) -> str:
        if verdict.outcome.value == "UNAVAILABLE":
            self.calls.append("pending")
            return "pending"
        self.calls.append(verdict.outcome.value)
        return verdict.outcome.value


def test_typed_unavailability_is_pending_not_approval() -> None:
    unavailable = replace(judge_pass(), outcome=JudgeOutcome.UNAVAILABLE)
    consumer = _PendingReviewConsumer()
    assert consumer.consume(unavailable) == "pending"
    assert consumer.calls == ["pending"]


async def test_workflow_refusal_returns_unavailable_and_teardown(
    env: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_codex(tmp_path, monkeypatch)
    registry = tmp_path / "personas.yaml"
    registry.write_text(
        "judge:\n"
        "  agent: codex\n"
        "  route: subscription\n"
        "  model: synthetic-sol\n"
        "  fallback: null\n"
        "  write_scope: read\n"
        "  needs_worktree: false\n"
        "  timeout: 5\n"
        "  reasoning_effort: high\n"
    )
    journal = tmp_path / "scoring.db"
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    _monkeypatch_boot(monkeypatch)
    monkeypatch.setattr(
        worker_readiness,
        "builder_owner_provider",
        lambda: ("free", "admitted"),
    )
    world = SubscriptionWorld(
        {"us1": [scored(judge_pass())]}, client=env.client, scenarios=True, delivered=True, press="KILL"
    )
    world.onboard_profile = replace(world.onboard_profile, visibility="PRIVATE")
    graph = one_node()
    scoring_requirements = _requirements(
        graph.target_repo,
        backend="codex-subscription",
        route="subscription",
        pending_review_capability=False,
    )
    started = asyncio.get_running_loop().time()
    status = await asyncio.wait_for(
        run_epic(
            env,
            world,
            graph=graph,
            halt_after_pass=True,
            config=VerificationConfig(max_attempts=1, debugger_cycles=0),
            scoring_requirements=scoring_requirements,
        ),
        timeout=5,
    )
    elapsed = asyncio.get_running_loop().time() - started

    assert elapsed < 4, f"pre-provider refusal took {elapsed:.3f}s"
    assert status.nodes["us1"].state.value == "KILLED"
    assert world.judge_requests[-1].target == graph.target_repo
    propagated = world.judge_requests[-1].scoring_requirements
    assert propagated is not None
    assert propagated["schema_version"] == _requirements(
        graph.target_repo,
        backend="codex-subscription",
        route="subscription",
    )["schema_version"]
    assert propagated["target"] == graph.target_repo
    assert propagated["strict_review"] is True
    assert propagated["pending_review_capability"] is False
    assert propagated["criteria_fingerprint"] == world.judge_requests[-1].criteria.source_sha256
    assert propagated["candidate_fingerprint"] == world.judge_requests[-1].candidate_fingerprint
    assert propagated["scoring_job_id"] == world.judge_requests[-1].scoring_job_id
    assert propagated["invocation_id"] == world.judge_requests[-1].invocation_id
    assert propagated["route"] == world.judge_requests[-1].route
    assert propagated["backend"] == world.judge_requests[-1].backend
    assert propagated["model_alias"] == world.judge_requests[-1].model_alias
    assert propagated["reasoning_effort"] == world.judge_requests[-1].reasoning_effort
    assert propagated["diff_bound"] == _requirements(
        graph.target_repo,
        backend="codex-subscription",
        route="subscription",
    )["diff_bound"]
    assert world.teardowns
    assert not any("open_landing_pr" in call for call in world.calls)
    evaluations = read_scoring_evaluations(journal)
    assert [evaluation.status for evaluation in evaluations] == ["readiness_unavailable"]

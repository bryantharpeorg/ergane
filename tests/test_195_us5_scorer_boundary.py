from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment
from temporalio.worker import Replayer

from factory.activities import verify_activities
from factory.activities import usage_activities
from factory.activities.usage_activities import IssueKeyInput, issue_attempt_key
from factory.activities.verify_activities import RunJudgeInput
from factory.attestation import read_scoring_evaluations, read_receipt_store, read_launches
from factory.supervision import scorer_readiness
from factory.usage.litellm_client import LiteLLMClient
from factory.verify.judge import JudgeOutcome
from factory.verify.models import VerificationConfig
from factory.verify.models import CriteriaSet, GateResult, GateStatus, Requirement, RequirementKind, Scenario
from factory.workgraph.workflow import EpicWorkflow
from tests.test_interpreter import (
    ScriptedWorld,
    env,
    judge_pass,
    make_graph,
    make_node,
    run_epic,
    scored,
)


FP = "1" * 64
JOB = "us1:1:score"
INV = "run:us1:judge:score:1"
MODEL = "judge-model"
KEY_ALIAS = "judge-key"
CRITERIA = CriteriaSet(
    "195",
    "195/spec.md",
    [
        Requirement(
            "US5",
            RequirementKind.STORY,
            "scorer readiness",
            "P1",
            "Scoring binds its own invocation.",
            [Scenario("US5-S1", ["Then the binding is exact"], "1. exact")],
        )
    ],
    "195/spec.md",
    FP,
    "now",
)


@dataclass
class FakeProvider:
    calls: int = 0

    async def run(self, *_args: Any, **_kwargs: Any) -> Any:
        self.calls += 1
        raise ApplicationError("fake provider must not execute in these boundary tests")


class ScorerWorld(ScriptedWorld):
    """The real workflow caller, with only the scoring provider replaced."""

    def activities(self):
        original = {
            activity_definition.__name__: activity_definition
            for activity_definition in super().activities()
        }

        @activity.defn(name="run_judge")
        async def score(request: RunJudgeInput):
            self.judge_requests.append(request)
            if self.scoring_unavailable:
                raise ApplicationError(
                    "scorer readiness unavailable",
                    type=verify_activities.SCORER_READINESS_UNAVAILABLE,
                    non_retryable=True,
                )
            return judge_pass(request.model_alias)

        original["run_judge"] = score
        return list(original.values())


def _diff() -> str:
    return "diff --git a/proof b/proof\n+exact evidence\n"


def _candidate(diff: str) -> str:
    return hashlib.sha256(diff.encode("utf-8")).hexdigest()


def _requirements(
    *,
    activation: str = "strict",
    pending_review: str | None = "1",
    target: str = "/org/repo",
    config_fingerprint: str | None = "2" * 64,
) -> dict[str, Any]:
    return {
        "schema_version": scorer_readiness.SCORER_REQUIREMENTS_VERSION,
        "policy_version": scorer_readiness.SCORER_POLICY_VERSION,
        "activation": activation,
        "pending_review_policy_version": pending_review,
        "target": target,
        "config_fingerprint": config_fingerprint,
        "candidate_fingerprint": _candidate(_diff()),
        "criteria_fingerprint": FP,
        "route": "gateway",
        "backend": "litellm-chat-completions",
        "model_alias": MODEL,
        "required_capabilities": ("pending_review_policy",),
    }


def _request(
    requirements: dict[str, Any] | None,
    *,
    backend: str = "litellm-chat-completions",
    route: str = "gateway",
    diff: str | None = None,
    candidate: str | None = None,
    target: str = "/org/repo",
) -> RunJudgeInput:
    selected_diff = _diff() if diff is None else diff
    return RunJudgeInput(
        criteria=CRITERIA,
        diff_text=selected_diff,
        virtual_key="" if backend == "codex-subscription" else "sk-virtual",
        proxy_url="http://proxy.invalid",
        model_alias=MODEL,
        scoring_job_id=JOB,
        invocation_id=INV,
        tested_revision="exact-tree",
        key_alias=KEY_ALIAS,
        route=route,
        backend=backend,
        reasoning_effort="high" if backend == "codex-subscription" else None,
        epic_id="epic",
        node_id="us1",
        target_repo=target,
        delivery_id="delivery-judge",
        candidate_fingerprint=_candidate(selected_diff) if candidate is None else candidate,
        criteria_fingerprint=FP,
        owner_admission=("free", "admitted") if backend == "codex-subscription" else None,
        scoring_requirements=requirements,
    )


async def _issue_key(tmp_path: Path, litellm_env: Any) -> None:
    environment = ActivityEnvironment()
    await environment.run(
        issue_attempt_key,
        IssueKeyInput(
            node_id="us1",
            epic_id="epic",
            attempt=1,
            persona="judge",
            spec_ref="195:US5",
            models=[MODEL],
            agent="litellm-chat-completions",
            route="gateway",
            scoring_backend="litellm-chat-completions",
            target="/org/repo",
            spec_revision="195/spec.md",
            spec_fingerprint=FP,
            epic_workflow_id="wf",
            epic_run_id="run",
            invocation_id=INV,
            launch_ordinal=1,
            ladder_ordinal=1,
            delivery_id="delivery-judge",
            scoring_job_id=JOB,
            transition_reason="judge scoring job",
        ),
    )


def _patch_activity(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    provider: FakeProvider,
    litellm_env: Any,
) -> None:
    journal = tmp_path / "attestation.db"
    monkeypatch.setattr(
        usage_activities,
        "open_client",
        lambda: LiteLLMClient.from_env(transport=litellm_env.transport),
    )
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setattr(verify_activities.judge, "run_judge", provider.run)
    monkeypatch.setattr(
        scorer_readiness,
        "current_worker_boot_identity",
        lambda: scorer_readiness.WorkerBootIdentity(
            observed_host_id="scorer-host",
            boot_identity="boot-195",
            deployment_identity="deploy-195",
        ),
    )
    monkeypatch.setattr(
        scorer_readiness,
        "observed_scorer_host",
        lambda _requirements, **_kwargs: scorer_readiness.ObservedScorerHost(
            config_fingerprint=_requirements["config_fingerprint"],
            capabilities={"pending_review_policy": "supported"},
        ),
    )


@pytest.mark.parametrize("backend,route", (("litellm-chat-completions", "gateway"), ("codex-subscription", "subscription")))
async def test_both_backends_record_exact_judge_readiness_before_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, litellm_env: Any, backend: str, route: str
) -> None:
    provider = FakeProvider()
    _patch_activity(monkeypatch, tmp_path, provider, litellm_env)
    await _issue_key(tmp_path, litellm_env)
    requirements = _requirements()
    requirements["route"] = route
    requirements["backend"] = backend
    request = _request(requirements, backend=backend, route=route)

    with pytest.raises(ApplicationError, match="fake provider must not execute"):
        await ActivityEnvironment().run(verify_activities.run_judge, request)

    assert provider.calls == 1
    journal = tmp_path / "attestation.db"
    readout = read_receipt_store(journal, role="judge")
    receipt, = readout.receipts
    assert receipt.runner.role == "judge"
    assert receipt.execution.activity_delivery_id == "delivery-judge"
    assert receipt.judge.scoring_job_id == JOB
    assert receipt.judge.candidate_fingerprint == _candidate(_diff())
    assert receipt.judge.criteria_fingerprint == FP
    assert receipt.runner.backend == backend
    assert receipt.runner.route == route
    assert receipt.host.observed_host_id == "scorer-host"
    assert not [
        check for check in receipt.checks
        if check.status in {"mismatch", "unavailable"}
    ]


async def test_candidate_or_criteria_drift_refuses_without_the_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, litellm_env: Any
) -> None:
    provider = FakeProvider()
    _patch_activity(monkeypatch, tmp_path, provider, litellm_env)
    await _issue_key(tmp_path, litellm_env)
    request = _request(_requirements(), candidate=_candidate("stale-diff"))

    with pytest.raises(ApplicationError, match="SCORER_READINESS_UNAVAILABLE"):
        await ActivityEnvironment().run(verify_activities.run_judge, request)

    assert provider.calls == 0
    journal = tmp_path / "attestation.db"
    record, = read_scoring_evaluations(journal)
    assert record.status == "unavailable"
    assert record.evaluation_id == f"{JOB}:readiness:1"
    assert len(record.scenario_results) == 0 and record.prompt_tokens is None
    receipt, = read_receipt_store(journal, role="judge").receipts
    assert any(
        check.check_id == "candidate" and check.status == "mismatch"
        for check in receipt.checks
    )


async def test_subscription_capability_refusal_records_unavailable_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, litellm_env: Any
) -> None:
    provider = FakeProvider()
    _patch_activity(monkeypatch, tmp_path, provider, litellm_env)
    await _issue_key(tmp_path, litellm_env)
    monkeypatch.setattr(
        scorer_readiness,
        "observed_scorer_host",
        lambda _requirements, **_kwargs: scorer_readiness.ObservedScorerHost(
            config_fingerprint=_requirements["config_fingerprint"],
            capabilities={"pending_review_policy": "unsupported"},
        ),
    )
    requirements = _requirements()
    requirements["route"] = "subscription"
    requirements["backend"] = "codex-subscription"
    request = _request(requirements, backend="codex-subscription", route="subscription")

    with pytest.raises(ApplicationError, match="SCORER_READINESS_UNAVAILABLE"):
        await ActivityEnvironment().run(verify_activities.run_judge, request)

    assert provider.calls == 0
    record, = read_scoring_evaluations(tmp_path / "attestation.db")
    assert record.status == "unavailable"
    assert record.feedback == "scorer readiness unavailable: capability=pending_review_policy=unsupported"
    assert record.usage_status == "unknown"


def test_requirements_refuse_strict_activation_without_pending_review() -> None:
    with pytest.raises(ValueError, match="pending-review"):
        scorer_readiness.normalize_requirements(
            _requirements(pending_review=None, target="/org/repo", config_fingerprint="2" * 64)
        )


async def test_duplicate_delivery_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, litellm_env: Any
) -> None:
    _patch_activity(monkeypatch, tmp_path, FakeProvider(), litellm_env)
    await _issue_key(tmp_path, litellm_env)
    receipt = scorer_readiness.check_scorer_requirements(
        _requirements(),
        _request(_requirements()),
        delivery_id="delivery-judge",
    )
    first = scorer_readiness.record_receipt(tmp_path / "attestation.db", receipt)
    second = scorer_readiness.record_receipt(tmp_path / "attestation.db", receipt)

    assert first.receipt_id == second.receipt_id == receipt.receipt_id


def test_builder_receipt_is_not_a_judge_receipt(tmp_path: Path) -> None:
    request = _request(_requirements())
    with pytest.raises(ValueError, match="judge receipt"):
        scorer_readiness.check_scorer_requirements(
            _requirements(),
            request,
            delivery_id="delivery-judge",
            receipt=FakeProvider(),
        )


async def test_legacy_payload_keeps_the_unwrapped_provider_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, litellm_env: Any
) -> None:
    provider = FakeProvider()
    _patch_activity(monkeypatch, tmp_path, provider, litellm_env)
    await _issue_key(tmp_path, litellm_env)

    with pytest.raises(ApplicationError, match="fake provider must not execute"):
        await ActivityEnvironment().run(verify_activities.run_judge, _request(None))

    assert provider.calls == 1
    assert read_receipt_store(tmp_path / "attestation.db", role="judge").receipts == ()


async def test_inactive_requirements_collect_no_receipt_and_change_no_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, litellm_env: Any
) -> None:
    provider = FakeProvider()
    _patch_activity(monkeypatch, tmp_path, provider, litellm_env)
    await _issue_key(tmp_path, litellm_env)
    request = _request(_requirements(activation="inactive"))

    with pytest.raises(ApplicationError, match="fake provider must not execute"):
        await ActivityEnvironment().run(verify_activities.run_judge, request)

    assert provider.calls == 1
    assert read_receipt_store(tmp_path / "attestation.db", role="judge").receipts == ()


async def test_workflow_propagates_legacy_scoring_binding(env: Any) -> None:
    world = ScorerWorld(
        {"us1": [scored(judge_pass())]}, client=env.client, scenarios=True
    )
    status = await run_epic(
        env,
        world,
        graph=make_graph([make_node("us1", "US1")]),
        scoring_readiness=None,
    )

    assert status.nodes["us1"].state.value == "PASSED"
    request, = world.judge_requests
    assert request.scoring_requirements is None
    assert request.target_repo == ""
    assert request.candidate_fingerprint == ""
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(
        await world.handle.fetch_history()
    )


async def test_workflow_refuses_strict_activation_without_pending_review(
    env: Any,
) -> None:
    world = ScorerWorld(
        {"us1": [scored(judge_pass())]}, client=env.client, scenarios=True
    )

    with pytest.raises(WorkflowFailureError, match="pending-review"):
        await run_epic(
            env,
            world,
            graph=make_graph([make_node("us1", "US1")]),
            scoring_readiness=_requirements(pending_review=None),
        )

    assert world.judge_requests == []


async def test_workflow_passes_the_frozen_scoring_binding_to_the_fake_consumer(
    env: Any,
) -> None:
    world = ScorerWorld(
        {"us1": [scored(judge_pass())]}, client=env.client, scenarios=True
    )
    requirements = _requirements()

    status = await run_epic(
        env,
        world,
        graph=make_graph([make_node("us1", "US1")]),
        scoring_readiness=requirements,
    )

    assert status.nodes["us1"].state.value == "PASSED"
    request, = world.judge_requests
    assert request.scoring_requirements == requirements
    assert request.target_repo
    assert request.node_id == "us1"
    assert request.candidate_fingerprint
    assert request.delivery_id
    assert request.criteria_fingerprint == request.criteria.source_sha256
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(
        await world.handle.fetch_history()
    )


async def test_workflow_consumes_typed_readiness_unavailability_as_pending(
    env: Any,
) -> None:
    world = ScorerWorld(
        {"us1": [scored(judge_pass())]},
        client=env.client,
        scenarios=True,
    )
    world.scoring_unavailable = True

    status = await run_epic(
        env,
        world,
        graph=make_graph([make_node("us1", "US1")]),
        scoring_readiness=_requirements(),
        config=VerificationConfig(max_attempts=1, debugger_cycles=0),
    )

    assert status.nodes["us1"].state.value == "FAILED"
    record, = world.records
    assert record.verdict.value == "FAIL"
    assert record.judge_unavailable is True
    assert [
        request.scoring_requirements["activation"]
        for request in world.judge_requests
    ] == ["strict"]
    assert [
        teardown.lease.persona
        for teardown in world.teardowns
        if teardown.lease.persona == "judge"
    ] == ["judge"]

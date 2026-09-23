from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from temporalio import activity
from temporalio.testing import ActivityEnvironment
from temporalio.worker import Replayer

from factory.activities import verify_activities
from factory.activities.verify_activities import RunJudgeInput, run_judge
from factory.attestation import read_scoring_evaluations
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.workflow import EpicWorkflow
from factory.supervision import scorer_readiness, worker_readiness
from factory.supervision.readiness_receipt import deserialize_receipt
from factory.verify.models import CriteriaSet, JudgeOutcome, JudgeVerdict, VerificationConfig
from tests.test_interpreter import (
    ScriptedWorld, env, judge_pass, one_node, run_epic, scored, start_epic,
)

CRITERIA = CriteriaSet(
    feature="195", spec_ref="195-US5", requirements=[], source_path="/tmp/spec.md",
    source_sha256="a" * 64, snapshotted_at="2026-09-22T00:00:00Z",
)
DIFF_TEXT = "+++ b/scoring.py\n+BOUNDARY\n"
CANDIDATE = hashlib.sha256(DIFF_TEXT.encode()).hexdigest()


def _requirements(**overrides: Any) -> dict[str, Any]:
    values = {
        "schema_version": 1, "policy_version": "scorer-readiness-v1",
        "target_repo": "/fixtures/target", "manifest_fingerprint": "b" * 64,
        "standards_fingerprint": "c" * 64, "diff_bound": 65536,
        "strict_scoring": True, "pending_review_capability": "pending-review-handling",
        "pending_review_policy": "pending-review-v1",
    }
    values.update(overrides)
    return values


def _input(**overrides: Any) -> RunJudgeInput:
    policy = {name: overrides.pop(name) for name in _requirements() if name in overrides}
    values = {
        "criteria": CRITERIA, "diff_text": DIFF_TEXT, "virtual_key": "sk-virtual",
        "proxy_url": "http://gateway", "model_alias": "gateway-judge",
        "scoring_job_id": "job-1", "invocation_id": "invocation-1",
        "tested_revision": "candidate-revision", "key_alias": "key-1", "route": "gateway",
        "backend": "litellm-chat-completions", "timeout_s": 3, "node_id": "us5",
        "scoring_requirements": _requirements(**policy),
    }
    values.update(overrides)
    return RunJudgeInput(**values)


class _Provider:
    def __init__(self) -> None:
        self.calls = []
        self.verdict = JudgeVerdict(
            outcome=JudgeOutcome.PASS, findings=[], feedback="actual verdict",
            judge_attempt=1, truncated_input=False, model_alias="gateway-judge",
        )

    async def __call__(self, *args: Any, **kwargs: Any) -> JudgeVerdict:
        self.calls.append((args, kwargs))
        return self.verdict


@pytest.fixture
def boundary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.setattr(verify_activities, "resolve_factory_root", lambda: (
        tmp_path, "ergane.yaml", "committed"
    ))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(tmp_path / "scoring.db"))
    monkeypatch.setattr(
        "factory.activities.verify_activities.default_journal_path",
        lambda: tmp_path / "scoring.db",
    )
    monkeypatch.setattr(worker_readiness, "worker_boot_provider", lambda:
        worker_readiness.WorkerBootIdentity("scorer-host", "boot-1", "deployment-1")
    )
    provider = _Provider()
    monkeypatch.setattr(verify_activities.judge, "run_judge", provider)
    return SimpleNamespace(monkeypatch=monkeypatch, tmp_path=tmp_path, provider=provider)


def _receipts(tmp_path: Path) -> list[Any]:
    root = tmp_path / "readiness-receipts"
    if not root.exists():
        return []
    return [deserialize_receipt(json.loads(path.read_text()))
            for path in sorted(root.rglob("*.json"))]


def _pending_review(verdict: JudgeVerdict) -> str:
    if verdict.readiness_unavailable:
        return "pending"
    return "approved" if verdict.outcome is JudgeOutcome.PASS else "failed"


class ScorerWorld(ScriptedWorld):
    def activities(self) -> list[Any]:
        original = {activity._Definition.must_from_callable(fn).name: fn
                    for fn in super().activities()}

        @activity.defn(name="run_judge")
        async def score(request: RunJudgeInput) -> JudgeVerdict:
            self.judge_requests.append(request)
            return await run_judge(request)

        return list(dict(original, run_judge=score).values())


@pytest.mark.parametrize(("route", "backend", "virtual_key"), [
    ("gateway", "litellm-chat-completions", "sk-virtual"),
    ("subscription", "codex-subscription", ""),
])
def test_both_backends_bind_before_provider_call(
    boundary: SimpleNamespace, route: str, backend: str, virtual_key: str,
):
    request = _input(
        route=route, backend=backend, virtual_key=virtual_key,
        reasoning_effort="high" if backend == "codex-subscription" else None,
    )
    verdict = asyncio.run(run_judge(request))

    assert verdict.outcome is JudgeOutcome.PASS and len(boundary.provider.calls) == 1
    call = boundary.provider.calls[0][1]
    assert (call["scoring_job_id"], call["invocation_id"]) == ("job-1", "invocation-1")
    assert (call["route"], call["backend"]) == (route, backend)
    receipt, = _receipts(boundary.tmp_path)
    assert (receipt.scope, receipt.runner.role) == ("execution", "judge")
    assert (receipt.runner.backend, receipt.runner.route) == (backend, route)
    assert receipt.host.observed_host_id == "scorer-host"
    assert (receipt.host.boot_identity.value, receipt.host.deployment_identity.value) == (
        "boot-1", "deployment-1"
    )
    assert (receipt.execution.invocation_id, receipt.execution.run_id) == (
        "invocation-1", "unit:invocation-1"
    )
    assert receipt.execution.activity_delivery_id == "1"
    assert receipt.judge.scoring_job_id == "job-1"
    assert (receipt.judge.criteria_fingerprint, receipt.judge.candidate_fingerprint) == (
        CRITERIA.source_sha256, CANDIDATE
    )
    assert [check.check_id for check in receipt.checks] == ["pending_review_capability"]


def test_builder_or_cli_receipt_is_not_enough_for_scorers(boundary: SimpleNamespace):
    stale = boundary.tmp_path / "readiness-receipts" / "builder.json"
    stale.parent.mkdir()
    stale.write_text("{}")

    verdict = asyncio.run(run_judge(_input(target_repo=str(boundary.tmp_path / "other-target"))))

    assert verdict.outcome is JudgeOutcome.PASS and len(boundary.provider.calls) == 1
    assert stale.read_text() == "{}"
    assert len(list((boundary.tmp_path / "readiness-receipts").rglob("*.json"))) == 2


def test_frozen_scoring_requirements_read_the_declared_target(tmp_path: Path):
    target = tmp_path / "target"
    target.mkdir()
    (target / "ergane.yaml").write_text(
        "version: 1\nruntime: none\nstandards: standards.md\ngates:\n  test: 'true'\n"
    )
    (target / "standards.md").write_text("# standards\n")
    frozen = scorer_readiness.freeze_scoring_requirements(
        SimpleNamespace(target_repo=str(target)), diff_refusal_bytes=100
    )
    assert frozen["target_repo"] == str(target.resolve(strict=False))
    assert (frozen["strict_scoring"], frozen["diff_bound"]) == (False, 100)
    for name, path in (("manifest_fingerprint", target / "ergane.yaml"),
                       ("standards_fingerprint", target / "standards.md")):
        assert frozen[name] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_legacy_payload_has_no_readiness_guard_or_receipt(boundary: SimpleNamespace):
    request = _input()
    object.__setattr__(request, "scoring_requirements", None)

    verdict = asyncio.run(run_judge(request))

    assert verdict.outcome is JudgeOutcome.PASS and len(boundary.provider.calls) == 1
    assert _receipts(boundary.tmp_path) == []


def test_missing_capability_records_typed_unavailable_and_pending(boundary: SimpleNamespace):
    verdict = asyncio.run(run_judge(_input(pending_review_capability="missing")))

    assert verdict.outcome is JudgeOutcome.UNAVAILABLE
    assert verdict.readiness_unavailable is True
    assert "pending-review policy capability unavailable" in verdict.feedback
    assert _pending_review(verdict) == "pending" and boundary.provider.calls == []
    record, = read_scoring_evaluations(boundary.tmp_path / "scoring.db")
    assert (record.status, record.invocation_id) == ("readiness_unavailable", "invocation-1")
    receipt, = _receipts(boundary.tmp_path)
    assert receipt.judge.candidate_fingerprint == CANDIDATE
    capability, = (c for c in receipt.checks if c.check_id == "pending_review_capability")
    assert capability.status == "unavailable"


@pytest.mark.parametrize("legacy", [True, False])
async def test_workflow_caller_and_legacy_replay(boundary, env, legacy):
    requirements = None if legacy else _requirements(target_repo=str(boundary.tmp_path / "target"))
    world = ScorerWorld({"us1": [scored(judge_pass())]}, client=env.client, scenarios=True)
    status = await run_epic(
        env, world, graph=one_node(), scoring_requirements=requirements,
        halt_after_pass=True,
        config=VerificationConfig(max_attempts=1, debugger_cycles=0),
    )
    await Replayer(workflows=[__import__(
        "factory.workgraph.workflow", fromlist=["EpicWorkflow"]
    ).EpicWorkflow]).replay_workflow(await world.handle.fetch_history())

    request, = world.judge_requests
    record, = world.records
    expected = (("", None), 0) if legacy else (("us1", requirements), 1)
    assert status.nodes["us1"].state.value == "PASSED"
    assert ((request.node_id, request.scoring_requirements),
            len(_receipts(boundary.tmp_path))) == expected
    assert request.invocation_id.endswith(":us1:judge:score:1")
    assert (request.scoring_job_id, len(boundary.provider.calls)) == ("demo-loans:us1:1:score", 1)
    assert record.judge.outcome is JudgeOutcome.PASS


def test_duplicate_delivery_persists_distinct_execution_identity(boundary: SimpleNamespace):
    base = ActivityEnvironment.default_info()
    verdicts = []
    for attempt in (1, 2):
        boundary.monkeypatch.setattr(activity, "in_activity", lambda: True)
        boundary.monkeypatch.setattr(activity, "info", lambda attempt=attempt: replace(
            base, attempt=attempt, workflow_id=f"workflow-{attempt}",
            workflow_run_id=f"run-{attempt}",
        ))
        verdicts.append(asyncio.run(run_judge(_input())))

    assert [verdict.outcome for verdict in verdicts] == [JudgeOutcome.PASS] * 2
    receipts = _receipts(boundary.tmp_path)
    assert [r.execution.activity_delivery_id for r in receipts] == ["1", "2"]
    assert [r.execution.run_id for r in receipts] == ["run-1", "run-2"]
    assert receipts[0].receipt_id != receipts[1].receipt_id and len(boundary.provider.calls) == 2


async def test_cancellation_retains_owner_fence_and_reaps_scorer(boundary: SimpleNamespace, env):
    requirements = _requirements(target_repo=str(boundary.tmp_path / "target"))
    world = ScorerWorld({"us1": [scored(judge_pass())]}, client=env.client, scenarios=True)
    calls = []

    async def blocked(*args: Any, **kwargs: Any) -> JudgeVerdict:
        calls.append((args, kwargs))
        await asyncio.Event().wait()

    boundary.monkeypatch.setattr(verify_activities.judge, "run_judge", blocked)
    async with start_epic(
        env, world, graph=one_node(),
        scoring_requirements=requirements, halt_after_pass=True,
        config=VerificationConfig(max_attempts=1, debugger_cycles=0),
    ) as handle:
        while not calls:
            await asyncio.sleep(0.01)
        await handle.signal(EpicWorkflow.kill_epic)
        status = await handle.result()

    teardowns = [request for request in world.teardowns if request.lease.persona == "judge"]
    assert (status.epic_state, status.nodes["us1"].state) == (
        EpicState.KILLED, EpicState.KILLED
    )
    assert status.nodes["us1"].state == EpicState.KILLED
    assert len(teardowns) == 1 and len(calls) == 1
    assert len(_receipts(boundary.tmp_path)) == 1
    assert not any("open_landing_pr" in call for call in world.calls)


def test_readiness_refusal_does_not_change_route_or_claim_owner(boundary: SimpleNamespace):
    request = _input(
        route="subscription", backend="codex-subscription", virtual_key="",
        pending_review_capability="missing",
    )

    verdict = asyncio.run(run_judge(request))

    assert verdict.readiness_unavailable is True
    assert (request.route, request.backend, request.virtual_key) == (
        "subscription", "codex-subscription", ""
    )
    assert boundary.provider.calls == []


def test_malformed_requirements_refuse_before_provider(boundary: SimpleNamespace):
    request = _input(schema_version=2)

    with pytest.raises(Exception, match="unsupported scoring requirements version") as raised:
        asyncio.run(run_judge(request))

    assert getattr(raised.value, "type", "") == "SCORER_READINESS_CONTRACT"
    assert boundary.provider.calls == [] and _receipts(boundary.tmp_path) == []

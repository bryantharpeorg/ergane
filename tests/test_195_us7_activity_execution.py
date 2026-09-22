from __future__ import annotations

import asyncio
from dataclasses import fields, replace
from types import SimpleNamespace
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import CancelledError
from temporalio.testing import ActivityEnvironment

from factory.activities.agent_activities import (
    BUILDER_READINESS_REFUSAL,
    derive_session_id,
    run_agent_attempt,
)
from factory.workgraph.models import AttemptContext
from factory.supervision import worker_readiness
from factory.usage.models import Termination
from factory.workgraph.models import AdapterResult
from tests.test_195_us4_builder_boundary import (
    _FakeAdapter,
    _boot,
    _context,
    _checked,
    _qualify_target,
)


def _sdk_info(attempt: int = 1, workflow_run_id: str = "run-123") -> activity.Info:
    """Return the concrete SDK 1.31 shape used by real Temporal activities."""
    info = ActivityEnvironment.default_info()
    assert isinstance(info, activity.Info)
    assert not hasattr(info, "run_id")
    return replace(
        info,
        attempt=attempt,
        activity_id="activity-1",
        workflow_id="workflow-1",
        workflow_run_id=workflow_run_id,
    )


def _activity_environment(info: activity.Info, monkeypatch) -> None:
    monkeypatch.setattr(activity, "in_activity", lambda: True)
    monkeypatch.setattr(activity, "info", lambda: info)


def _requirements(config_fingerprint: str = "a" * 64) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "policy_version": "builder-readiness-v1",
        "config_fingerprint": config_fingerprint,
        "standards_fingerprint": "b" * 64,
        "standards": "",
        "required_tools": ("codex",),
        "runners": {"us1": "codex"},
        "diff_bound": 100,
    }


def _ready_context(requirements: dict[str, Any]) -> SimpleNamespace:
    context = _context(requirements)
    context.owner_admission = ("free", "admitted")
    return context


def _ready_dataclass_context(
    requirements: dict[str, Any], attempt: int, target_repo: str
) -> AttemptContext:
    session_id = derive_session_id("session", attempt)
    return AttemptContext(
        epic_id="epic",
        node_id="us1",
        attempt=attempt,
        prompt="",
        worktree_path="/tmp/worktree",
        home_path="/tmp/home",
        proxy_url="http://proxy",
        virtual_key="sk-virtual",
        model_alias="model",
        session_id=session_id,
        timeout_s=1,
        target_repo=target_repo,
        agent="codex",
        route="gateway",
        invocation_id="invocation",
        readiness_requirements=requirements,
        owner_admission=("free", "admitted"),
    )


def _patch_builder(
    monkeypatch,
    config_fingerprint: str,
    adapter: _FakeAdapter,
) -> list[Any]:
    receipts: list[Any] = []
    monkeypatch.setattr(worker_readiness, "worker_boot_provider", lambda: _boot())
    monkeypatch.setattr(
        worker_readiness,
        "persist_builder_receipt",
        lambda _root, receipt: receipts.append(receipt),
    )
    monkeypatch.setattr(
        "factory.activities.agent_activities.adapter_for", lambda _agent: adapter
    )
    monkeypatch.setattr(
        worker_readiness,
        "observed_builder_host",
        lambda _requirements, **_kwargs: SimpleNamespace(
            config_fingerprint=config_fingerprint,
            executable_identities={"codex": "present"},
        ),
    )
    return receipts


def test_sdk_contract_has_only_workflow_run_provenance() -> None:
    info = _sdk_info()

    assert isinstance(info, activity.Info)
    assert "workflow_run_id" in {field.name for field in fields(info)}
    assert "run_id" not in {field.name for field in fields(info)}
    assert info.workflow_run_id == "run-123"


def test_non_activity_unit_test_fallback_is_retained(tmp_path, monkeypatch) -> None:
    target, _specs_root, _spec_dir, _graph, _ = _checked(tmp_path)
    requirements = _requirements()
    adapter = _FakeAdapter()
    receipts = _patch_builder(monkeypatch, requirements["config_fingerprint"], adapter)
    context = _ready_context(requirements)
    context.target_repo = str(target)

    result = asyncio.run(run_agent_attempt(context))

    assert adapter.calls == 1
    assert result.termination is Termination.COMPLETED
    assert receipts[0].execution == worker_readiness.ExecutionIdentity(
        invocation_id="invocation",
        workflow_id="activity",
        run_id="session",
        node_id="us1",
        activity_delivery_id="1",
    )


def test_activity_info_binds_receipt_and_reaches_adapter_once(
    tmp_path, monkeypatch
) -> None:
    target, _specs_root, _spec_dir, _graph, _ = _checked(tmp_path)
    requirements = _requirements()
    adapter = _FakeAdapter()
    receipts = _patch_builder(monkeypatch, requirements["config_fingerprint"], adapter)
    context = _ready_dataclass_context(requirements, attempt=2, target_repo=str(target))
    _activity_environment(_sdk_info(), monkeypatch)

    result = asyncio.run(run_agent_attempt(context))

    assert adapter.calls == 1
    assert result.termination is Termination.COMPLETED
    assert len(receipts) == 1
    execution = receipts[0].execution
    assert execution == worker_readiness.ExecutionIdentity(
        invocation_id="invocation",
        workflow_id="workflow-1",
        run_id="run-123",
        node_id="activity-1",
        activity_delivery_id="1",
    )


def test_activity_info_missing_workflow_run_id_refuses_before_adapter(
    tmp_path, monkeypatch
) -> None:
    target, _specs_root, _spec_dir, _graph, _ = _checked(tmp_path)
    requirements = _requirements()
    adapter = _FakeAdapter()
    receipts = _patch_builder(monkeypatch, requirements["config_fingerprint"], adapter)
    context = _ready_context(requirements)
    context.target_repo = str(target)
    _activity_environment(_sdk_info(workflow_run_id=None), monkeypatch)

    with pytest.raises(Exception, match="workflow run id is unavailable") as raised:
        asyncio.run(run_agent_attempt(context))

    assert getattr(raised.value, "type", "") == BUILDER_READINESS_REFUSAL
    assert "session" not in str(raised.value)
    assert adapter.calls == 0
    assert receipts == []


def test_activity_info_rejects_fictional_run_id_alias(tmp_path, monkeypatch) -> None:
    target, _specs_root, _spec_dir, _graph, _ = _checked(tmp_path)
    requirements = _requirements()
    adapter = _FakeAdapter()
    _patch_builder(monkeypatch, requirements["config_fingerprint"], adapter)
    context = _ready_context(requirements)
    context.target_repo = str(target)
    info = _sdk_info(workflow_run_id=None)
    assert not hasattr(info, "run_id")
    _activity_environment(info, monkeypatch)

    with pytest.raises(Exception, match="workflow run id is unavailable") as raised:
        asyncio.run(run_agent_attempt(context))

    assert getattr(raised.value, "type", "") == BUILDER_READINESS_REFUSAL
    assert adapter.calls == 0


def test_activity_info_mismatch_refuses_before_adapter(tmp_path, monkeypatch) -> None:
    target, _specs_root, _spec_dir, _graph, _ = _checked(tmp_path)
    requirements = _requirements(config_fingerprint="a" * 64)
    adapter = _FakeAdapter()
    receipts = _patch_builder(monkeypatch, "changed", adapter)
    context = _ready_dataclass_context(requirements, attempt=2, target_repo=str(target))
    _activity_environment(_sdk_info(attempt=2), monkeypatch)

    with pytest.raises(Exception, match="builder readiness mismatch") as raised:
        asyncio.run(run_agent_attempt(context))

    assert getattr(raised.value, "type", "") == BUILDER_READINESS_REFUSAL
    assert adapter.calls == 0
    assert len(receipts) == 1
    assert receipts[0].execution.activity_delivery_id == "2"


def test_activity_redelivery_uses_delivery_identity(tmp_path, monkeypatch) -> None:
    target, _specs_root, _spec_dir, _graph, _ = _checked(tmp_path)
    requirements = _requirements()
    adapter = _FakeAdapter()
    receipts = _patch_builder(monkeypatch, requirements["config_fingerprint"], adapter)
    context = _ready_context(requirements)
    context.target_repo = str(target)

    first = _sdk_info(attempt=1, workflow_run_id="run-first")
    _activity_environment(first, monkeypatch)
    first_result = asyncio.run(run_agent_attempt(context))
    second = _sdk_info(attempt=2, workflow_run_id="run-second")
    _activity_environment(second, monkeypatch)
    second_context = _ready_dataclass_context(
        requirements, attempt=2, target_repo=str(target)
    )
    second_result = asyncio.run(run_agent_attempt(second_context))

    assert adapter.calls == 2
    assert [receipt.execution.run_id for receipt in receipts] == ["run-first", "run-second"]
    assert [receipt.execution.activity_delivery_id for receipt in receipts] == ["1", "2"]
    assert receipts[0].receipt_id != receipts[1].receipt_id
    assert [result.termination for result in (first_result, second_result)] == [
        Termination.COMPLETED,
        Termination.COMPLETED,
    ]


def test_activity_cancellation_preserves_teardown_and_no_retry(
    tmp_path, monkeypatch
) -> None:
    class CancellingAdapter:
        def __init__(self) -> None:
            self.calls = 0

        async def run_attempt(self, context, **_kwargs):
            self.calls += 1
            raise asyncio.CancelledError()

    target, _specs_root, _spec_dir, _graph, _ = _checked(tmp_path)
    requirements = _requirements()
    adapter = CancellingAdapter()
    receipts = _patch_builder(monkeypatch, requirements["config_fingerprint"], adapter)
    context = _ready_context(requirements)
    context.target_repo = str(target)
    _activity_environment(_sdk_info(), monkeypatch)

    with pytest.raises(CancelledError) as raised:
        asyncio.run(run_agent_attempt(context))

    result = raised.value.details[0]
    assert isinstance(result, AdapterResult)
    assert result.termination is Termination.KILLED

    assert adapter.calls == 1
    assert len(receipts) == 1
    assert receipts[0].execution.run_id == "run-123"
    assert "was cancelled" in str(raised.value)

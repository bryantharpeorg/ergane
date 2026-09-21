"""Immutable fixtures shared by the US2 receipt tests."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from factory.attestation.journal import record_launch
from factory.attestation.models import LaunchRecord, RungSelection
from factory.supervision.readiness_receipt import (
    CheckRecord,
    ExecutionIdentity,
    HostIdentity,
    PolicyProvenance,
    Receipt,
    ReceiptValue,
    RunnerIdentity,
    TargetIdentity,
)


def launch_record(target: str, invocation_id: str, delivery_id: str) -> LaunchRecord:
    rung = RungSelection("builder", "claude-code", "gateway", ("small",), "dispatch")
    return LaunchRecord(
        target=target,
        spec_revision="spec-1",
        spec_fingerprint="f" * 64,
        epic_id="201",
        epic_workflow_id="workflow-201",
        epic_run_id="run-201",
        node_id="US2",
        invocation_id=invocation_id,
        ladder_ordinal=1,
        launch_ordinal=1,
        phase="verify",
        form="receipt",
        scoring_job_id=None,
        scoring_call_ordinal=None,
        delivery_id=delivery_id,
        key_alias="key-alias",
        usage_id=None,
        actual_rung=rung,
        ladder=(rung,),
        transition_reason="dispatch",
    )


def seed_launch(
    journal: Path,
    *,
    target: str,
    invocation_id: str,
    delivery_id: str,
) -> LaunchRecord:
    return record_launch(journal, launch_record(target, invocation_id, delivery_id))



def _known(value: object = "known", source: str = "declared") -> ReceiptValue:
    return ReceiptValue(value=value, source=source, reason=None)


def base_receipt() -> Receipt:
    return Receipt(
        receipt_id="receipt-1",
        schema_version=1,
        observation_time="2026-09-20T00:00:00Z",
        scope="preliminary",
        host=HostIdentity(
            observed_host_id="host-a",
            boot_identity=_known("boot-1", "worker"),
            deployment_identity=ReceiptValue(
                value=None, source=None, reason="deployment identity was not frozen"
            ),
        ),
        target=TargetIdentity(
            target="org/repo",
            base_revision=_known("base-1", "workflow"),
            spec_revision=_known("spec-1", "workflow"),
        ),
        runner=RunnerIdentity(
            role="builder",
            runner="claude-code",
            backend=None,
            model=None,
            route="gateway",
            reasoning_effort=None,
        ),
        execution=None,
        judge=None,
        bindings=(
            ("journal", "/tmp/journal"),
        ),
        policy=PolicyProvenance(
            policy_version=_known("1", "manifest"),
            manifest_fingerprint=_known("a" * 64, "manifest"),
            standards_fingerprint=_known("b" * 64, "standards"),
            resolved_values=(),
            common_uncertainty=ReceiptValue(
                value=None,
                source=None,
                reason="common uncertainty was not supplied",
            ),
        ),
        checks=(
            CheckRecord(
                check_id="tool-present",
                status="satisfied",
                reason="executable found",
            ),
        ),
        diff_bound=_known(65536, "factory.yaml"),
        refinement_estimate=None,
    )


def execution_receipt(
    *,
    receipt_id: str = "execution-1",
    target: str = "org/repo",
    invocation_id: str = "invocation-1",
    delivery_id: str = "delivery-1",
    role: str = "builder",
) -> Receipt:
    receipt = replace(
        base_receipt(),
        receipt_id=receipt_id,
        scope="execution",
        runner=replace(base_receipt().runner, role=role),
        execution=ExecutionIdentity(
            invocation_id=invocation_id,
            workflow_id="workflow-201",
            run_id="run-201",
            node_id="US2",
            activity_delivery_id=delivery_id,
        ),
    )
    return replace(receipt, target=replace(receipt.target, target=target))

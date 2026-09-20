"""Immutable fixtures shared by the US2 receipt tests."""

from __future__ import annotations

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

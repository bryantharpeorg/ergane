"""Versioned scorer readiness and its judge-scope execution receipt."""

from __future__ import annotations

import hashlib
import socket
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from factory.attestation.journal import record_readiness_receipt
from factory.supervision.readiness_receipt import (
    CheckRecord,
    ExecutionIdentity,
    HostIdentity,
    JudgeIdentity,
    PolicyProvenance,
    PolicyValue,
    Receipt,
    ReceiptValue,
    RunnerIdentity,
    TargetIdentity,
    unavailable,
)


SCORER_REQUIREMENTS_VERSION = 1
SCORER_POLICY_VERSION = "scorer-readiness-v1"
PENDING_REVIEW_POLICY_VERSION = "1"


@dataclass(frozen=True)
class WorkerBootIdentity:
    """The once-per-worker facts a scorer receipt must observe."""

    observed_host_id: str
    boot_identity: str | None
    deployment_identity: str | None


@dataclass(frozen=True)
class ObservedScorerHost:
    """Freshly-read scorer capability facts, never a cached permission."""

    config_fingerprint: str | None
    capabilities: Mapping[str, str]


def normalize_requirements(payload: Any) -> Mapping[str, Any]:
    """Validate a frozen scoring policy without inventing a legacy default."""

    if not isinstance(payload, Mapping):
        raise ValueError("scoring readiness requirements are absent")
    if payload.get("schema_version") != SCORER_REQUIREMENTS_VERSION:
        raise ValueError("scoring readiness requirements are unsupported")
    for name in ("policy_version", "activation", "target", "required_capabilities"):
        if name not in payload:
            raise ValueError(f"scoring readiness requirements omit {name}")
    if payload["policy_version"] != SCORER_POLICY_VERSION:
        raise ValueError("scoring readiness policy is unsupported")
    if payload["activation"] not in {"inactive", "strict"}:
        raise ValueError("scoring readiness activation is unsupported")
    if payload["activation"] == "strict":
        if payload.get("pending_review_policy_version") != PENDING_REVIEW_POLICY_VERSION:
            raise ValueError("strict scoring requires the pending-review policy")
    elif payload.get("pending_review_policy_version") is not None:
        raise ValueError("inactive scoring must not declare a pending-review policy")
    if not Path(str(payload["target"])).is_absolute():
        raise ValueError("scoring readiness target is not absolute")
    capabilities = payload["required_capabilities"]
    if not isinstance(capabilities, tuple) or not all(isinstance(item, str) for item in capabilities):
        raise ValueError("scoring readiness capabilities are unsupported")
    return payload


def current_worker_boot_identity() -> WorkerBootIdentity:
    """Resolve from the installed builder provider, or name the missing facts."""

    from factory.supervision.worker_readiness import (
        current_worker_boot_identity as installed,
    )

    try:
        return installed()
    except Exception:
        return WorkerBootIdentity(
            observed_host_id=socket.gethostname() or "unknown-host",
            boot_identity=None,
            deployment_identity=None,
        )


def observed_scorer_host(
    requirements: Mapping[str, Any],
    *,
    target_repo: str,
) -> ObservedScorerHost:
    """Observe the scoring host at the provider boundary, not the CLI caller."""

    del target_repo
    return ObservedScorerHost(
        config_fingerprint=None,
        capabilities={
            name: "unavailable"
            for name in requirements.get("required_capabilities", ())
        },
    )


def known(value: Any, source: str) -> ReceiptValue:
    return ReceiptValue(value=value, source=source, reason=None)


def _check(
    check_id: str,
    status: str,
    reason: str,
    observation_time: datetime,
) -> CheckRecord:
    return CheckRecord(
        check_id=check_id,
        status=status,
        reason=reason,
        observation_time=observation_time.isoformat(),
        expiry_time=None,
    )


def _same(observed: Any, frozen: Any) -> bool:
    return observed == frozen


def _receipt_id(request: Any, delivery_id: str, host_id: str) -> str:
    identity = ":".join(
        (
            str(getattr(request, "epic_id", "")),
            str(getattr(request, "node_id", "")),
            str(getattr(request, "invocation_id", "")),
            delivery_id,
            host_id,
        )
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def check_scorer_requirements(
    requirements_payload: Any,
    request: Any,
    *,
    delivery_id: str,
    boot: WorkerBootIdentity | None = None,
    observed: ObservedScorerHost | None = None,
    owner_state: tuple[str, str] | None = None,
    execution: ExecutionIdentity | None = None,
    receipt: Any = None,
) -> Receipt:
    """Bind one frozen scoring invocation to one delivery and actual host."""

    if receipt is not None:
        raise ValueError("a builder or CLI receipt is not a judge receipt")
    requirements = normalize_requirements(requirements_payload)
    boot = boot or current_worker_boot_identity()
    if observed is None:
        observed = observed_scorer_host(requirements, target_repo=request.target_repo)

    observation_time = datetime.now(timezone.utc)
    checks: list[CheckRecord] = []
    checks.append(
        _check(
            "delivery",
            "satisfied" if delivery_id else "unavailable",
            "delivery identity was observed" if delivery_id else "delivery identity is unavailable",
            observation_time,
        )
    )
    checks.append(
        _check(
            "boot",
            "satisfied" if boot.boot_identity else "unavailable",
            "worker boot identity was observed" if boot.boot_identity else "worker boot identity is unavailable",
            observation_time,
        )
    )
    checks.append(
        _check(
            "deployment",
            "satisfied" if boot.deployment_identity else "unavailable",
            "deployment identity was observed" if boot.deployment_identity else "deployment identity is unavailable",
            observation_time,
        )
    )

    frozen_fingerprint = requirements.get("config_fingerprint")
    if frozen_fingerprint is None:
        checks.append(_check("configuration", "not_applicable", "configuration is not frozen", observation_time))
    elif _same(observed.config_fingerprint, frozen_fingerprint):
        checks.append(_check("configuration", "satisfied", "target configuration matched dispatch", observation_time))
    else:
        checks.append(_check("configuration", "mismatch", "target configuration changed after dispatch", observation_time))

    for check_id, frozen_name in (
        ("candidate", "candidate_fingerprint"),
        ("criteria", "criteria_fingerprint"),
        ("route", "route"),
        ("backend", "backend"),
        ("model", "model_alias"),
    ):
        frozen = requirements.get(frozen_name)
        observed_value = getattr(request, frozen_name, None)
        if frozen is None:
            checks.append(_check(check_id, "mismatch", f"frozen {check_id} is absent", observation_time))
        elif _same(observed_value, frozen):
            checks.append(_check(check_id, "satisfied", f"{check_id} matched dispatch", observation_time))
        else:
            checks.append(_check(check_id, "mismatch", f"frozen {check_id} changed after dispatch", observation_time))

    capabilities = requirements.get("required_capabilities", ())
    missing_or_refused = [
        name for name in capabilities
        if observed.capabilities.get(name) != "supported"
    ]
    if missing_or_refused:
        checks.append(
            _check(
                "capability",
                "mismatch",
                ",".join(
                    f"{name}={observed.capabilities.get(name, 'unavailable')}"
                    for name in missing_or_refused
                ),
                observation_time,
            )
        )
    else:
        checks.append(_check("capability", "satisfied", "required capabilities were observed", observation_time))

    if request.backend == "codex-subscription":
        if owner_state in {("free", "admitted"), ("owned", "admitted")}:
            checks.append(_check("owner-admission", "satisfied", "owner was admitted", observation_time))
        elif owner_state is None:
            checks.append(_check("owner-admission", "unavailable", "owner is unavailable", observation_time))
        else:
            checks.append(_check("owner-admission", "mismatch", f"{owner_state[0]}/{owner_state[1]}", observation_time))
    else:
        checks.append(_check("owner-admission", "not_applicable", "gateway scoring has no durable owner", observation_time))

    target = Path(str(request.target_repo)).resolve(strict=False)
    candidate_fingerprint = str(getattr(request, "candidate_fingerprint", ""))
    criteria_fingerprint = str(getattr(request, "criteria_fingerprint", request.criteria.source_sha256))
    host = HostIdentity(
        observed_host_id=boot.observed_host_id,
        boot_identity=known(boot.boot_identity, "observed worker") if boot.boot_identity else unavailable("worker boot identity is unavailable"),
        deployment_identity=known(boot.deployment_identity, "observed worker") if boot.deployment_identity else unavailable("deployment identity is unavailable"),
    )
    base_revision = known(request.tested_revision, "frozen candidate") if request.tested_revision else unavailable("candidate revision is unavailable")
    receipt = Receipt(
        receipt_id=_receipt_id(request, delivery_id, host.observed_host_id),
        schema_version=1,
        observation_time=observation_time.isoformat(),
        scope="execution",
        host=host,
        target=TargetIdentity(
            target=str(target),
            base_revision=base_revision,
            spec_revision=known(criteria_fingerprint, "frozen criteria"),
        ),
        runner=RunnerIdentity(
            role="judge",
            runner="scorer",
            backend=request.backend,
            model=request.model_alias,
            route=request.route,
            reasoning_effort=request.reasoning_effort,
        ),
        execution=execution or ExecutionIdentity(
            invocation_id=request.invocation_id,
            workflow_id="activity",
            run_id=request.invocation_id,
            node_id=request.node_id,
            activity_delivery_id=delivery_id,
        ),
        judge=JudgeIdentity(
            scoring_job_id=request.scoring_job_id,
            candidate_fingerprint=candidate_fingerprint,
            criteria_fingerprint=criteria_fingerprint,
        ),
        bindings=(),
        policy=PolicyProvenance(
            policy_version=known(requirements["policy_version"], "frozen dispatch"),
            manifest_fingerprint=(
                known(frozen_fingerprint, "frozen dispatch") if frozen_fingerprint else unavailable("configuration fingerprint was not frozen")
            ),
            standards_fingerprint=known(criteria_fingerprint, "frozen criteria"),
            resolved_values=(
                PolicyValue("activation", requirements["activation"], "frozen dispatch"),
                *(
                    (PolicyValue("pending_review_policy_version", requirements["pending_review_policy_version"], "frozen dispatch"),)
                    if requirements["activation"] == "strict"
                    else ()
                ),
            ),
            common_uncertainty=unavailable("common policy uncertainty was not resolved"),
        ),
        checks=tuple(checks),
        diff_bound=known(requirements.get("diff_bound", 1), "frozen dispatch"),
        refinement_estimate=None,
    )
    from factory.supervision.readiness_receipt import normalized_receipt

    return normalized_receipt(receipt)


def readiness_refusal(receipt: Receipt) -> str | None:
    """Return a bounded typed-unavailability reason, or None for readiness."""

    blocking = tuple(
        check for check in receipt.checks if check.status in {"mismatch", "unavailable"}
    )
    if not blocking:
        return None
    return "scorer readiness unavailable: " + ", ".join(
        f"{check.check_id}={check.reason}" for check in blocking
    )


def record_receipt(path: Any, receipt: Receipt) -> Receipt:
    return record_readiness_receipt(path, receipt)

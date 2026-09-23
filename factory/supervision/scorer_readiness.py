"""Frozen scoring policy and the scorer's own readiness receipt."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import yaml
from temporalio import activity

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
    normalized_receipt,
    serialize_receipt,
    unavailable,
)
from factory.supervision.worker_readiness import current_worker_boot_identity
from factory.verify.diffbounds import DIFF_REFUSAL_THRESHOLD
from factory.verify.factory_yaml import resolve_manifest_path

SCORER_REQUIREMENTS_VERSION = 1
SCORER_POLICY_VERSION = "scorer-readiness-v1"
PENDING_REVIEW_CAPABILITY = "pending-review-handling"
PENDING_REVIEW_POLICY = "pending-review-v1"
SCORER_ROLE = "judge"
_NO_MANIFEST = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
_KEYS = (
    "schema_version", "policy_version", "target_repo", "manifest_fingerprint",
    "standards_fingerprint", "diff_bound", "strict_scoring",
    "pending_review_capability", "pending_review_policy",
)
_FINGERPRINTS = ("manifest_fingerprint", "standards_fingerprint")
_BACKEND_ROUTES = {"litellm-chat-completions": "gateway", "codex-subscription": "subscription"}


class ScorerReadinessUnavailable(Exception):
    def __init__(self, reasons: tuple[str, ...]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


class ScorerReadinessContractError(ValueError):
    pass


def known_value(value: Any, source: str) -> ReceiptValue:
    return ReceiptValue(value=value, source=source, reason=None)


def _sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def freeze_scoring_requirements(
    graph: Any,
    *,
    diff_refusal_bytes: int = DIFF_REFUSAL_THRESHOLD,
    strict_scoring: bool = False,
) -> dict[str, Any]:
    """Freeze target and scorer policy from the declared target manifest."""
    target = Path(getattr(graph, "target_repo", ""))
    manifest, _name = resolve_manifest_path(target)
    manifest_fingerprint = _sha256_file(manifest)
    if manifest_fingerprint is None:
        raise ScorerReadinessContractError(f"scoring cannot read manifest at {target}")
    document = yaml.safe_load(manifest.read_bytes()) or {}
    standards = document.get("standards") if isinstance(document, Mapping) else None
    standards_fingerprint = _NO_MANIFEST
    if standards is not None:
        observed = _sha256_file(target / str(standards))
        if observed is None:
            raise ScorerReadinessContractError(f"scoring cannot read standards {standards}")
        standards_fingerprint = observed
    return {
        "schema_version": SCORER_REQUIREMENTS_VERSION,
        "policy_version": SCORER_POLICY_VERSION,
        "target_repo": str(target.resolve(strict=False)),
        "manifest_fingerprint": manifest_fingerprint,
        "standards_fingerprint": standards_fingerprint,
        "diff_bound": int(diff_refusal_bytes),
        "strict_scoring": strict_scoring,
        "pending_review_capability": PENDING_REVIEW_CAPABILITY,
        "pending_review_policy": PENDING_REVIEW_POLICY,
    }


def validate_scoring_requirements(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise ScorerReadinessContractError("scoring requirements are absent or not a mapping")
    if unknown := sorted(set(payload) - set(_KEYS)):
        raise ScorerReadinessContractError(f"scoring requirements have unknown keys: {unknown}")
    if missing := sorted(set(_KEYS) - set(payload)):
        raise ScorerReadinessContractError(f"scoring requirements omit keys: {missing}")
    if payload["schema_version"] != SCORER_REQUIREMENTS_VERSION:
        raise ScorerReadinessContractError(
            f"unsupported scoring requirements version {payload['schema_version']!r}"
        )
    if payload["policy_version"] != SCORER_POLICY_VERSION:
        raise ScorerReadinessContractError(f"unsupported scoring policy {payload['policy_version']!r}")
    target = payload["target_repo"]
    if not isinstance(target, str) or not target or not Path(target).is_absolute():
        raise ScorerReadinessContractError("scoring requirements name no absolute target")
    for name in _FINGERPRINTS:
        value = payload[name]
        if not isinstance(value, str) or len(value) != 64:
            raise ScorerReadinessContractError(f"scoring requirements omit valid {name}")
        try:
            int(value, 16)
        except ValueError:
            raise ScorerReadinessContractError(f"scoring requirements omit valid {name}") from None
    bound = payload["diff_bound"]
    if not isinstance(bound, int) or isinstance(bound, bool) or bound <= 0:
        raise ScorerReadinessContractError("scoring requirements declare no positive diff bound")
    if type(payload["strict_scoring"]) is not bool:
        raise ScorerReadinessContractError("scoring requirements declare an unsupported flag")
    capability = payload["pending_review_capability"]
    if not isinstance(capability, str) or not capability:
        raise ScorerReadinessContractError("scoring requirements name no capability")
    if payload["pending_review_policy"] != PENDING_REVIEW_POLICY:
        raise ScorerReadinessContractError(
            f"unsupported pending-review policy {payload['pending_review_policy']!r}"
        )
    return dict(payload)


def _candidate_fingerprint(diff_text: str) -> str:
    return hashlib.sha256(diff_text.encode("utf-8")).hexdigest()


def _receipt_id(
    *, target: str, invocation_id: str, delivery_id: str, host_id: str,
    candidate_fingerprint: str, criteria_fingerprint: str,
) -> str:
    identity = "\0".join((target, invocation_id, delivery_id, host_id,
                          candidate_fingerprint, criteria_fingerprint))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _execution_identity(delivery_id: str, invocation_id: str, node_id: str) -> ExecutionIdentity:
    try:
        info = activity.info()
    except (RuntimeError, NotImplementedError):
        return ExecutionIdentity(
            invocation_id=invocation_id, workflow_id="activity", run_id=f"unit:{invocation_id}",
            node_id=node_id, activity_delivery_id=delivery_id,
        )
    run_id = getattr(info, "workflow_run_id", None)
    if not isinstance(run_id, str) or not run_id:
        raise ScorerReadinessUnavailable(
            ("actual activity workflow-run provenance is unavailable",)
        )
    return ExecutionIdentity(
        invocation_id=invocation_id, workflow_id=str(getattr(info, "workflow_id", "")),
        run_id=run_id, node_id=node_id, activity_delivery_id=delivery_id,
    )


def check_scorer_requirements(request: Any, *, delivery_id: int | str) -> Receipt:
    """Compare one frozen scoring request with one delivery's actual host."""
    requirements = validate_scoring_requirements(request.scoring_requirements)
    candidate = hashlib.sha256(request.diff_text.encode("utf-8")).hexdigest()
    criteria = request.criteria.source_sha256
    boot = current_worker_boot_identity()
    host_id = boot.observed_host_id
    delivery = str(delivery_id)
    invocation_id = str(request.invocation_id or "")
    node_id = str(getattr(request, "node_id", "") or "")
    for missing, reason in (
        (node_id, "scoring node identity is absent"),
        (invocation_id, "scoring invocation is absent"),
        (request.scoring_job_id, "scoring job is absent"),
        (request.tested_revision, "candidate revision is absent"),
    ):
        if not missing:
            raise ScorerReadinessUnavailable((reason,))

    reasons = []
    if request.backend in _BACKEND_ROUTES and request.route != _BACKEND_ROUTES[request.backend]:
        reasons.append(("route", "mismatch", f"{request.backend} names a foreign route"))
    if request.backend not in _BACKEND_ROUTES:
        reasons.append(("route", "mismatch", f"unsupported scorer backend {request.backend!r}"))
    if request.backend == "codex-subscription" and request.virtual_key:
        reasons.append(("route", "mismatch", "subscription scoring carries a gateway key"))
    strict = requirements["strict_scoring"]
    supported = (
        requirements["pending_review_capability"] == PENDING_REVIEW_CAPABILITY
        and requirements["pending_review_policy"] == PENDING_REVIEW_POLICY
    )
    if strict and not supported:
        reasons.append((
            "pending_review_capability", "unavailable",
            "pending-review policy capability unavailable; activation refused",
        ))
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    checks = [CheckRecord(check_id=name, status=status, reason=reason, observation_time=now)
              for name, status, reason in reasons]
    if not any(check.check_id == "pending_review_capability" for check in checks):
        checks.append(CheckRecord(
            check_id="pending_review_capability",
            status="satisfied" if strict else "not_applicable",
            reason=("pending-review policy handling is declared and supported" if strict
                    else "strict scoring is inactive"),
            observation_time=now,
        ))
    receipt = Receipt(
        receipt_id=_receipt_id(
            target=requirements["target_repo"], invocation_id=invocation_id,
            delivery_id=delivery, host_id=host_id, candidate_fingerprint=candidate,
            criteria_fingerprint=criteria,
        ),
        schema_version=1, observation_time=now, scope="execution",
        host=HostIdentity(
            observed_host_id=host_id,
            boot_identity=known_value(boot.boot_identity, "observed worker")
            if boot.boot_identity is not None else unavailable("worker boot identity unavailable"),
            deployment_identity=known_value(boot.deployment_identity, "observed worker")
            if boot.deployment_identity is not None else unavailable("deployment identity unavailable"),
        ),
        target=TargetIdentity(
            target=str(Path(requirements["target_repo"]).resolve(strict=False)),
            base_revision=unavailable("scoring policy does not declare a base revision"),
            spec_revision=known_value(str(request.tested_revision), "frozen dispatch"),
        ),
        runner=RunnerIdentity(
            role=SCORER_ROLE, runner=str(getattr(request, "runner_name", "") or request.backend),
            backend=str(request.backend), model=str(request.model_alias), route=str(request.route),
            reasoning_effort=request.reasoning_effort,
        ),
        execution=_execution_identity(delivery, invocation_id, node_id),
        judge=JudgeIdentity(
            scoring_job_id=str(request.scoring_job_id), candidate_fingerprint=candidate,
            criteria_fingerprint=criteria,
        ),
        bindings=(),
        policy=PolicyProvenance(
            policy_version=known_value(SCORER_POLICY_VERSION, "frozen dispatch"),
            manifest_fingerprint=known_value(requirements["manifest_fingerprint"], "frozen target"),
            standards_fingerprint=known_value(requirements["standards_fingerprint"], "frozen target"),
            resolved_values=(
                PolicyValue(name="pending_review_capability",
                            value=requirements["pending_review_capability"], source="frozen dispatch"),
                PolicyValue(name="pending_review_policy",
                            value=requirements["pending_review_policy"], source="frozen dispatch"),
            ),
            common_uncertainty=unavailable("scorer policy has no common uncertainty"),
        ),
        checks=tuple(checks),
        diff_bound=known_value(requirements["diff_bound"], "frozen dispatch"),
        refinement_estimate=None,
    )
    try:
        return normalized_receipt(receipt)
    except Exception as exc:
        raise ScorerReadinessContractError(f"scorer readiness receipt is invalid: {exc}") from exc


def scorer_readiness_refusal(receipt: Receipt) -> tuple[str, ...]:
    return tuple(f"{check.check_id}: {check.reason}" for check in receipt.checks
                 if check.status in {"mismatch", "unavailable"})


def persist_scorer_receipt(root: Path | str, receipt: Receipt) -> Path:
    target = hashlib.sha256(receipt.target.target.encode("utf-8")).hexdigest()
    directory = Path(root) / "readiness-receipts" / "scoring" / target
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / f"{receipt.receipt_id}.json"
    if path.exists():
        return path
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(
        json.dumps(serialize_receipt(receipt), sort_keys=True, separators=(",", ":")),
        encoding="utf-8",
    )
    temporary.replace(path)
    return path

"""Builder readiness requirements and actual worker observations."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import time
import yaml
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from factory.supervision.readiness_checks import (
    local_executable_identity,
)
from factory.supervision.readiness_receipt import (
    CHECK_STATUSES,
    CheckRecord,
    ExecutionIdentity,
    HostIdentity,
    JudgeIdentity,
    PolicyProvenance,
    Receipt,
    ReceiptValue,
    ReceiptValidationError,
    RECEIPT_SCHEMA_VERSION,
    RECEIPT_SIZE_LIMIT,
    RunnerIdentity,
    TargetIdentity,
    normalized_receipt,
    serialize_receipt,
    unavailable,
)
from factory.verify.diffbounds import DIFF_REFUSAL_THRESHOLD
from factory.config import load_personas
from factory.verify.factory_yaml import resolve_manifest_path
from factory.workgraph.models import WorkGraph


BUILDER_REQUIREMENTS_VERSION = 1
BOOT_PROVIDER_VERSION = 1
SCORER_REQUIREMENTS_VERSION = 1
SCORER_ACTIVATION_VERSION = 1
PENDING_REVIEW_POLICY_VERSION = 1
MANIFEST_FINGERPRINT = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


@dataclass(frozen=True)
class WorkerBootIdentity:
    """The once-per-worker-process facts a readiness check must observe."""

    observed_host_id: str
    boot_identity: str | None
    deployment_identity: str | None


@dataclass(frozen=True)
class ObservedBuilderHost:
    """Freshly-read host facts, not a cached permission."""

    config_fingerprint: str
    executable_identities: Mapping[str, str]


worker_boot_provider: Callable[[], WorkerBootIdentity] | None = None
builder_owner_provider: Callable[[], tuple[str, str] | None] | None = None


class ScorerReadinessUnavailable(ValueError):
    """A scorer cannot be called; it is not an independent model verdict."""

    def __init__(self, reason: str, receipt: Receipt | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.receipt = receipt


def set_worker_boot_provider(provider: Callable[[], WorkerBootIdentity]) -> None:
    """Install the one actual worker's boot facts at process construction."""
    global worker_boot_provider
    worker_boot_provider = provider


def set_builder_owner_provider(provider: Callable[[], tuple[str, str] | None]) -> None:
    """Install the activity-host's dynamic credential-owner observation."""
    global builder_owner_provider
    builder_owner_provider = provider


def current_worker_boot_identity() -> WorkerBootIdentity:
    """Resolve from the installed provider, or honestly unavailable facts."""
    if worker_boot_provider is None:
        return WorkerBootIdentity(
            observed_host_id=_host_id(),
            boot_identity=None,
            deployment_identity=None,
        )
    boot = worker_boot_provider()
    if boot is None:
        return WorkerBootIdentity(
            observed_host_id=_host_id(),
            boot_identity=None,
            deployment_identity=None,
        )
    return boot


def _host_id() -> str:
    return socket.gethostname() or "unknown-host"


def known_value(value: Any, source: str) -> ReceiptValue:
    return ReceiptValue(value=value, source=source, reason=None)


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str | None:
    try:
        return _sha256_bytes(path.read_bytes())
    except OSError:
        return None


def _manifest_path(target: Path) -> Path:
    return resolve_manifest_path(target)[0]


def freeze_builder_requirements(
    graph: WorkGraph,
    *,
    diff_refusal_bytes: int = DIFF_REFUSAL_THRESHOLD,
    registry: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Freeze the target's policy and executable requirements at dispatch.

    This is the common construction for direct and roadmap dispatch. It reads
    the target's actual committed declaration, not a CLI default or a path
    inferred from the process working directory.
    """
    target = Path(graph.target_repo)
    manifest = _manifest_path(target)
    manifest_fingerprint = _sha256_file(manifest)
    if manifest_fingerprint is None:
        raise ValueError(
            f"builder requirements cannot read {_manifest_path(target).name} at {target}"
        )
    document = yaml.safe_load(manifest.read_bytes()) or {}
    declared_standards = (
        document.get("standards") if isinstance(document, Mapping) else None
    )
    declared_readiness = (
        document.get("readiness") if isinstance(document, Mapping) else None
    )
    standards_fingerprint = MANIFEST_FINGERPRINT
    if declared_standards is not None:
        observed = _sha256_file(target / str(declared_standards))
        if observed is None:
            raise ValueError(
                f"builder requirements cannot read standards {declared_standards}"
            )
        standards_fingerprint = observed
    if registry is None:
        registry = load_personas()
    runners: dict[str, str] = {}
    for node in graph.nodes:
        persona = getattr(node, "persona", None)
        if isinstance(persona, str) and persona in registry:
            runners[getattr(node, "id")] = registry[persona].agent
    declared_tools = tuple(
        tool
        for tool in (
            declared_readiness.get("required_tools", ())
            if isinstance(declared_readiness, Mapping)
            else ()
        )
        if isinstance(tool, str)
    )
    required_tools = sorted({*declared_tools, *runners.values()})
    return {
        "schema_version": BUILDER_REQUIREMENTS_VERSION,
        "policy_version": f"builder-readiness-v{BUILDER_REQUIREMENTS_VERSION}",
        "config_fingerprint": manifest_fingerprint,
        "standards_fingerprint": standards_fingerprint,
        "standards": str(declared_standards or ""),
        "required_tools": required_tools,
        "runners": runners,
        "diff_bound": int(diff_refusal_bytes),
    }


def _as_requirements(payload: Any) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping) or payload.get("schema_version") != (
        BUILDER_REQUIREMENTS_VERSION
    ):
        raise ValueError("builder readiness requirements are absent or unsupported")
    for field in ("config_fingerprint", "standards_fingerprint", "required_tools", "runners"):
        if field not in payload:
            raise ValueError(f"builder readiness requirements omit {field}")
    return payload


def observed_builder_host(
    requirements: Mapping[str, Any],
    *,
    target_repo: str,
) -> ObservedBuilderHost:
    """Observe config and executable identity freshly on the executing host."""
    target = Path(target_repo) if target_repo else Path.cwd()
    manifest_fingerprint = _sha256_file(_manifest_path(target))
    if manifest_fingerprint is None:
        manifest_fingerprint = ""
    executable_identities = {
        tool: json.dumps(local_executable_identity(tool), sort_keys=True)
        for tool in requirements.get("required_tools", ())
        if local_executable_identity(tool) is not None
    }
    return ObservedBuilderHost(
        config_fingerprint=manifest_fingerprint,
        executable_identities=executable_identities,
    )


def _check(
    check_id: str,
    status: str,
    reason: str,
    observation_time: datetime,
) -> CheckRecord:
    if status not in CHECK_STATUSES:
        raise ValueError(f"invalid readiness status {status}")
    return CheckRecord(
        check_id=check_id,
        status=status,
        reason=reason,
        observation_time=observation_time.isoformat(),
        expiry_time=None,
    )


def _check_builder(
    requirements: Mapping[str, Any],
    *,
    context: Any,
    boot: WorkerBootIdentity,
    observed: ObservedBuilderHost,
    owner_state: tuple[str, str] | None,
    delivery_id: str,
) -> tuple[list[CheckRecord], ReceiptValidationError | None, HostIdentity]:
    observation_time = datetime.now(timezone.utc)
    checks: list[CheckRecord] = []
    if not delivery_id:
        checks.append(
            _check("delivery", "unavailable", "delivery identity is unavailable", observation_time)
        )
    else:
        checks.append(
            _check("delivery", "satisfied", "delivery identity was observed", observation_time)
        )

    if boot.boot_identity is None:
        checks.append(
            _check("boot", "unavailable", "worker boot identity is unavailable", observation_time)
        )
    else:
        checks.append(_check("boot", "satisfied", "worker boot identity was observed", observation_time))
    if boot.deployment_identity is None:
        checks.append(
            _check("deployment", "unavailable", "deployment identity is unavailable", observation_time)
        )
    else:
        checks.append(
            _check("deployment", "satisfied", "deployment identity was observed", observation_time)
        )

    if observed.config_fingerprint != requirements["config_fingerprint"]:
        checks.append(
            _check("configuration", "mismatch", "target manifest changed after dispatch", observation_time)
        )
    else:
        checks.append(_check("configuration", "satisfied", "target manifest matched dispatch", observation_time))

    required_tools = requirements.get("required_tools", ())
    missing = [tool for tool in required_tools if tool not in observed.executable_identities]
    if missing:
        checks.append(
            _check("required-tools", "mismatch", f"required executable is missing: {', '.join(missing)}", observation_time)
        )
    else:
        checks.append(
            _check("required-tools", "satisfied", "required executable identities were observed", observation_time)
        )

    runners = requirements.get("runners", {})
    selected = runners.get(getattr(context, "node_id", ""))
    if selected is not None and selected != getattr(context, "agent", ""):
        checks.append(
            _check("runner", "mismatch", "selected runner changed after dispatch", observation_time)
        )
    else:
        checks.append(_check("runner", "satisfied", "selected runner matched dispatch", observation_time))

    if owner_state is None and getattr(context, "route", "") == "gateway":
        checks.append(
            _check(
                "owner-admission",
                "not_applicable",
                "gateway route has no durable owner",
                observation_time,
            )
        )
    elif owner_state is None:
        checks.append(
            _check("owner-admission", "unavailable", "current credential owner is unavailable", observation_time)
        )
    elif owner_state == ("free", "admitted"):
        checks.append(_check("owner-admission", "satisfied", "free/admitted", observation_time))
    else:
        checks.append(_check("owner-admission", "mismatch", f"{owner_state[0]}/{owner_state[1]}", observation_time))
    return checks, None, HostIdentity(
        observed_host_id=boot.observed_host_id,
        boot_identity=known_value(boot.boot_identity, "observed worker")
        if boot.boot_identity is not None
        else unavailable("worker boot identity is unavailable"),
        deployment_identity=known_value(boot.deployment_identity, "observed worker")
        if boot.deployment_identity is not None
        else unavailable("deployment identity is unavailable"),
    )


def _receipt_id(context: Any, delivery_id: str, host_id: str) -> str:
    identity = f"{context.epic_id}:{context.node_id}:{context.invocation_id}:{delivery_id}:{host_id}"
    return _sha256_bytes(identity.encode("utf-8"))


def check_builder_requirements(
    requirements_payload: Any,
    context: Any,
    *,
    boot: WorkerBootIdentity | None = None,
    observed: ObservedBuilderHost | None = None,
    owner_state: tuple[str, str] | None = None,
    delivery_id: str,
    execution: ExecutionIdentity | None = None,
) -> Any:
    """Compare one frozen dispatch against one delivery's freshly observed host."""
    requirements = _as_requirements(requirements_payload)
    boot = boot or current_worker_boot_identity()
    if observed is None:
        observed = observed_builder_host(
            requirements, target_repo=getattr(context, "target_repo", "")
        )
    if owner_state is None:
        provider = builder_owner_provider
        owner_state = provider() if provider is not None else None

    checks, validation_error, host = _check_builder(
        requirements,
        context=context,
        boot=boot,
        observed=observed,
        owner_state=owner_state,
        delivery_id=delivery_id,
    )
    target = Path(getattr(context, "target_repo", ""))
    receipt = Receipt(
        receipt_id=_receipt_id(context, delivery_id, host.observed_host_id),
        schema_version=1,
        observation_time=datetime.now(timezone.utc).isoformat(),
        scope="execution",
        host=host,
        target=TargetIdentity(
            target=str(target.resolve(strict=False)),
            base_revision=known_value("", "dispatch"),
            spec_revision=known_value(requirements["standards_fingerprint"], "frozen standards"),
        ),
        runner=RunnerIdentity(
            role="builder",
            runner=str(getattr(context, "agent", "")),
            backend=None,
            model=str(getattr(context, "model_alias", "")),
            route=str(getattr(context, "route", "")),
            reasoning_effort=None,
        ),
        execution=execution
        or ExecutionIdentity(
            invocation_id=str(context.invocation_id),
            workflow_id="activity",
            run_id=str(context.session_id),
            node_id=str(context.node_id),
            activity_delivery_id=str(delivery_id),
        ),
        judge=None,
        bindings=(),
        policy=PolicyProvenance(
            policy_version=known_value(requirements["policy_version"], "frozen dispatch"),
            manifest_fingerprint=known_value(requirements["config_fingerprint"], "frozen dispatch"),
            standards_fingerprint=known_value(requirements["standards_fingerprint"], "frozen dispatch"),
            resolved_values=(),
            common_uncertainty=unavailable("common policy uncertainty was not resolved"),
        ),
        checks=tuple(checks),
        diff_bound=known_value(requirements["diff_bound"], "frozen dispatch"),
        refinement_estimate=None,
    )
    try:
        normalized = normalized_receipt(receipt)
    except ReceiptValidationError as error:
        raise ValueError(f"builder readiness receipt is invalid: {error}") from error
    if validation_error is not None:
        raise ValueError(f"builder readiness observation is invalid: {validation_error}")
    return normalized


def builder_readiness_refusal(receipt: Receipt) -> str | None:
    """Return one bounded refusal, or None when every required check passed."""
    blocking = tuple(
        check for check in receipt.checks if check.status in {"mismatch", "unavailable"}
    )
    if not blocking:
        return None
    reasons = ", ".join(
        f"{check.check_id}={check.reason}" for check in blocking
    )
    statuses = {check.status for check in blocking}
    if "mismatch" in statuses:
        return f"builder readiness mismatch: {reasons}"
    return f"builder readiness evidence unavailable: {reasons}"


def persist_builder_receipt(root: Path | str, receipt: Any) -> Path:
    """Write one bounded execution receipt without replacing an earlier one."""
    directory = Path(root) / "readiness-receipts"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / f"{receipt.receipt_id}.json"
    payload = serialize_receipt(receipt)
    if path.exists():
        return path
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(payload, sort_keys=True, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)
    return path


def _as_scorer_requirements(requirements_payload: Any) -> dict[str, Any]:
    if not isinstance(requirements_payload, Mapping):
        raise ScorerReadinessUnavailable("scorer requirements are not an object")
    required = {
        "schema_version", "target", "config_fingerprint", "standards_fingerprint",
        "policy_version", "role", "runner", "backend", "model", "route",
        "reasoning_effort", "required_tools",
    }
    missing = sorted(required - set(requirements_payload))
    if missing:
        raise ScorerReadinessUnavailable(
            f"scorer requirements are missing {missing[0]}"
        )
    if requirements_payload["schema_version"] != SCORER_REQUIREMENTS_VERSION:
        raise ScorerReadinessUnavailable(
            f"unsupported scorer requirements {requirements_payload['schema_version']}"
        )
    if requirements_payload["role"] != "judge":
        raise ScorerReadinessUnavailable("scorer requirements name another role")
    return dict(requirements_payload)


def scorer_activation_refusal(
    requirements_payload: Any,
    *,
    pending_review_policy: Any,
) -> str | None:
    """Refuse a strict activation whose pending-review consumer is absent."""
    try:
        requirements = _as_scorer_requirements(requirements_payload)
    except ScorerReadinessUnavailable as error:
        return str(error)
    if not isinstance(pending_review_policy, Mapping):
        return "scorer activation requires the 194 pending-review policy"
    if pending_review_policy.get("version") != PENDING_REVIEW_POLICY_VERSION:
        return "scorer activation requires pending-review policy version 1"
    if pending_review_policy.get("consume_unavailable") is not True:
        return "pending-review policy must consume scorer unavailability"
    return None


def pending_review_consumes_unavailable(
    verdict: Any,
    pending_review_policy: Any,
) -> bool:
    """The explicit 194 consumer seam: unavailable readiness, nothing else."""
    if (
        not isinstance(pending_review_policy, Mapping)
        or pending_review_policy.get("version") != PENDING_REVIEW_POLICY_VERSION
        or pending_review_policy.get("consume_unavailable") is not True
    ):
        return False
    return bool(
        getattr(verdict, "readiness_unavailable", False)
        and getattr(verdict, "outcome", None) is not None
        and getattr(verdict.outcome, "value", str(verdict.outcome)) == "UNAVAILABLE"
    )


def freeze_scorer_requirements(
    builder_requirements: Mapping[str, Any] | None,
    *,
    target_repo: str,
    model_alias: str,
    route: str,
    backend: str,
    reasoning_effort: str | None,
    required_tools: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Create the dispatch-frozen scorer policy from declared builder facts."""
    source = dict(builder_requirements or {})
    return {
        "schema_version": SCORER_REQUIREMENTS_VERSION,
        "target": str(Path(target_repo).resolve(strict=False)),
        "config_fingerprint": source.get("config_fingerprint", ""),
        "standards_fingerprint": source.get("standards_fingerprint", ""),
        "policy_version": source.get("policy_version", str(SCORER_REQUIREMENTS_VERSION)),
        "role": "judge",
        "runner": "codex" if backend == "codex-subscription" else "gateway",
        "backend": backend,
        "model": model_alias,
        "route": route,
        "reasoning_effort": reasoning_effort,
        "required_tools": required_tools,
    }


def _scorer_tool_identity(requirements: Mapping[str, Any]) -> str | None:
    tools = requirements.get("required_tools", ())
    if isinstance(tools, str) or not isinstance(tools, Sequence):
        return None
    if not tools:
        return "no-tool-required"
    for tool in tools:
        identity = local_executable_identity(str(tool))
        if identity is None:
            return None
    return identity[1].resolve().as_posix()


def make_scorer_receipt(
    requirements_payload: Any,
    request: Any,
    *,
    execution: ExecutionIdentity | None = None,
    boot: WorkerBootIdentity | None = None,
    tool_identity: str | None = None,
    receipt_id: str | None = None,
) -> Receipt:
    """Build a judge-scope receipt from one delivery's observed facts."""
    requirements = _as_scorer_requirements(requirements_payload)
    boot = boot or current_worker_boot_identity()
    if tool_identity is None:
        tool_identity = _scorer_tool_identity(requirements)
    invocation_id = str(getattr(request, "invocation_id", ""))
    scoring_job_id = str(getattr(request, "scoring_job_id", ""))
    candidate = _sha256_bytes(str(getattr(request, "diff_text", "")).encode("utf-8"))
    expected_candidate = str(
        getattr(request, "candidate_fingerprint", "") or candidate
    )
    criteria = getattr(request, "criteria", None)
    criteria_fingerprint = str(getattr(criteria, "source_sha256", ""))
    frozen_target = Path(str(requirements["target"]))
    request_target = str(
        Path(str(getattr(request, "target_repo", ""))).resolve(strict=False)
    )
    requirements_target = str(frozen_target.resolve(strict=False))
    execution = execution or ExecutionIdentity(
        invocation_id=invocation_id,
        workflow_id=str(getattr(request, "workflow_id", "activity")),
        run_id=str(getattr(request, "workflow_run_id", "")),
        node_id=str(getattr(request, "activity_id", scoring_job_id)),
        activity_delivery_id=str(getattr(request, "delivery_id", invocation_id)),
    )
    checks = (
        CheckRecord(
            check_id="binding",
            status="satisfied" if invocation_id == execution.invocation_id else "mismatch",
            reason="invocation and delivery identity were observed",
        ),
        CheckRecord(
            check_id="target",
            status="satisfied" if request_target == requirements_target else "mismatch",
            reason="target matched the dispatch-frozen target",
        ),
        CheckRecord(
            check_id="candidate",
            status="satisfied" if candidate == expected_candidate else "mismatch",
            reason=(
                "candidate fingerprint matched the diff read for this ask"
                if candidate == expected_candidate
                else "candidate fingerprint mismatch"
            ),
        ),
        CheckRecord(
            check_id="runner-identity",
            status=(
                "satisfied"
                if (
                    str(getattr(request, "backend", "")) == str(requirements["backend"])
                    and str(getattr(request, "route", "")) == str(requirements["route"])
                    and str(getattr(request, "model_alias", "")) == str(requirements["model"])
                    and getattr(request, "reasoning_effort", None)
                    == requirements["reasoning_effort"]
                )
                else "mismatch"
            ),
            reason="route, backend, model and effort matched frozen scoring policy",
        ),
        CheckRecord(
            check_id="criteria",
            status="satisfied" if criteria_fingerprint else "mismatch",
            reason="criteria fingerprint was supplied by the frozen snapshot",
        ),
        CheckRecord(
            check_id="host",
            status=(
                "satisfied"
                if boot.boot_identity is not None and boot.deployment_identity is not None
                else "unavailable"
            ),
            reason="observed worker boot and deployment identities were bound",
        ),
        CheckRecord(
            check_id="required-tools",
            status="satisfied" if tool_identity is not None else "unavailable",
            reason=(
                "required scorer executable was observed"
                if tool_identity is not None
                else "required scorer executable is unavailable"
            ),
        ),
    )
    host = HostIdentity(
        observed_host_id=boot.observed_host_id,
        boot_identity=known_value(boot.boot_identity, "observed worker")
        if boot.boot_identity is not None
        else unavailable("worker boot identity is unavailable"),
        deployment_identity=known_value(boot.deployment_identity, "observed worker")
        if boot.deployment_identity is not None
        else unavailable("deployment identity is unavailable"),
    )
    receipt = Receipt(
        receipt_id=receipt_id
        or _sha256_bytes(
            ":".join(
                (
                    requirements["policy_version"],
                    invocation_id,
                    execution.workflow_id,
                    execution.run_id,
                    execution.activity_delivery_id,
                    scoring_job_id,
                    host.observed_host_id,
                )
            ).encode("utf-8")
        ),
        schema_version=RECEIPT_SCHEMA_VERSION,
        observation_time=datetime.now(timezone.utc).isoformat(),
        scope="execution",
        host=host,
        target=TargetIdentity(
            target=requirements_target,
            base_revision=known_value("", "dispatch"),
            spec_revision=known_value(criteria_fingerprint, "frozen criteria"),
        ),
        runner=RunnerIdentity(
            role="judge",
            runner=str(requirements["runner"]),
            backend=str(requirements["backend"]),
            model=str(requirements["model"]),
            route=str(requirements["route"]),
            reasoning_effort=requirements["reasoning_effort"],
        ),
        execution=execution,
        judge=JudgeIdentity(
            scoring_job_id=scoring_job_id,
            candidate_fingerprint=candidate,
            criteria_fingerprint=criteria_fingerprint,
        ),
        bindings=(),
        policy=PolicyProvenance(
            policy_version=known_value(requirements["policy_version"], "frozen dispatch"),
            manifest_fingerprint=known_value(requirements["config_fingerprint"], "frozen manifest"),
            standards_fingerprint=known_value(requirements["standards_fingerprint"], "frozen standards"),
            resolved_values=(),
            common_uncertainty=unavailable("common policy uncertainty was not resolved"),
        ),
        checks=checks,
        diff_bound=known_value(RECEIPT_SIZE_LIMIT, "receipt contract"),
        refinement_estimate=None,
    )
    return normalized_receipt(receipt)


def check_scorer_requirements(
    requirements_payload: Any,
    request: Any,
    *,
    execution: ExecutionIdentity | None = None,
    boot: WorkerBootIdentity | None = None,
    tool_identity: str | None = None,
) -> Receipt:
    """Refuse before a provider call, recording the judge-scope observation."""
    receipt = make_scorer_receipt(
        requirements_payload,
        request,
        execution=execution,
        boot=boot,
        tool_identity=tool_identity,
    )
    if receipt.execution is not None and receipt.execution.activity_delivery_id != getattr(request, "delivery_id", ""):
        raise ScorerReadinessUnavailable(
            "delivery identity mismatch", receipt
        )
    blocking = tuple(
        check for check in receipt.checks if check.status != "satisfied"
    )
    if blocking:
        reason = "; ".join(
            f"{check.check_id}={check.reason}" for check in blocking
        )
        if any(check.status == "unavailable" for check in blocking):
            raise ScorerReadinessUnavailable(
                f"scorer readiness evidence unavailable: {reason}", receipt
            )
        raise ScorerReadinessUnavailable(
            f"scorer readiness mismatch: {reason}", receipt
        )
    return receipt

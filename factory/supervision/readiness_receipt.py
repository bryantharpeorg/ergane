"""Immutable readiness observations and their receipt contract."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any, Mapping

RECEIPT_SCHEMA_VERSION = 1
RECEIPT_SIZE_LIMIT = 128 * 1024
CHECK_COUNT_LIMIT = 128
REASON_LIMIT_BYTES = 1024
SCOPES = ("preliminary", "execution")
CHECK_STATUSES = ("satisfied", "mismatch", "unavailable", "not_applicable")
ROLES = ("builder", "judge", "operator agent", "supervisor")


class ReceiptValidationError(ValueError):
    """A receipt does not satisfy the immutable schema contract."""


@dataclass(frozen=True)
class ReceiptValue:
    """One known value with its source, or one unavailable value's reason."""

    value: str | int | float | bool | None
    source: str | None
    reason: str | None


@dataclass(frozen=True)
class PolicyValue:
    """A resolved policy value, deliberately separate from estimates."""

    name: str
    value: str | int | float | bool
    source: str


@dataclass(frozen=True)
class RefinementEstimate:
    """A separately labelled estimate; absence is a reason, not zero."""

    estimated_bytes: int | None
    source: str | None
    reason: str | None = None


@dataclass(frozen=True)
class HostIdentity:
    observed_host_id: str
    boot_identity: ReceiptValue
    deployment_identity: ReceiptValue


@dataclass(frozen=True)
class TargetIdentity:
    target: str
    base_revision: ReceiptValue
    spec_revision: ReceiptValue


@dataclass(frozen=True)
class RunnerIdentity:
    role: str
    runner: str
    backend: str | None
    model: str | None
    route: str
    reasoning_effort: str | None


@dataclass(frozen=True)
class ExecutionIdentity:
    invocation_id: str
    workflow_id: str
    run_id: str
    node_id: str
    activity_delivery_id: str


@dataclass(frozen=True)
class JudgeIdentity:
    scoring_job_id: str
    candidate_fingerprint: str
    criteria_fingerprint: str


@dataclass(frozen=True)
class PolicyProvenance:
    policy_version: ReceiptValue
    manifest_fingerprint: ReceiptValue
    standards_fingerprint: ReceiptValue
    resolved_values: tuple[PolicyValue, ...]
    common_uncertainty: ReceiptValue


@dataclass(frozen=True)
class CheckRecord:
    check_id: str
    status: str
    reason: str
    observation_time: str | None = None
    expiry_time: str | None = None


@dataclass(frozen=True)
class Receipt:
    """The complete version-1 readiness observation."""

    receipt_id: str
    schema_version: int
    observation_time: str
    scope: str
    host: HostIdentity
    target: TargetIdentity
    runner: RunnerIdentity
    execution: ExecutionIdentity | None
    judge: JudgeIdentity | None
    bindings: tuple[tuple[str, str], ...]
    policy: PolicyProvenance
    checks: tuple[CheckRecord, ...]
    diff_bound: ReceiptValue
    refinement_estimate: RefinementEstimate | None


_SECRET_HINT_RE = re.compile(
    r"(?i)\b(api[-_ ]?key|authorization|password|credential|bearer|token)\b"
)
_FINGERPRINT_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_PROMPT_RE = re.compile(r"(?i)\b(?:raw\s+)?prompt\b[^\n]*")


def unavailable(reason: str) -> ReceiptValue:
    return ReceiptValue(value=None, source=None, reason=reason)


def redact_reason(reason: str) -> str:
    """Remove credential, authentication, prompt, and command-argument content."""

    if _SECRET_HINT_RE.search(reason):
        return "[REDACTED CREDENTIAL EVIDENCE]"
    return _PROMPT_RE.sub("[REDACTED PROMPT]", reason)


def _project_value(name: str, value: ReceiptValue) -> dict[str, object]:
    projected: dict[str, object] = {
        "value": value.value,
        "source": value.source,
        "reason": None,
    }
    if value.value is None:
        reason = redact_reason(value.reason or "")
        projected["reason"] = reason if reason else "unavailable"
    return projected


def _require_text(name: str, value: object) -> str:
    if not isinstance(value, str) or not value:
        raise ReceiptValidationError(f"{name} is absent")
    return value


def project_receipt(receipt: Receipt) -> dict[str, object]:
    """Project a receipt to JSON-safe provenance without adding evidence."""

    projected = asdict(receipt)
    projected["host"]["boot_identity"] = _project_value(
        "boot identity", receipt.host.boot_identity
    )
    projected["host"]["deployment_identity"] = _project_value(
        "deployment identity", receipt.host.deployment_identity
    )
    projected["target"]["base_revision"] = _project_value(
        "base revision", receipt.target.base_revision
    )
    projected["target"]["spec_revision"] = _project_value(
        "spec revision", receipt.target.spec_revision
    )
    projected["policy"]["policy_version"] = _project_value(
        "policy version", receipt.policy.policy_version
    )
    projected["policy"]["manifest_fingerprint"] = _project_value(
        "manifest fingerprint", receipt.policy.manifest_fingerprint
    )
    projected["policy"]["standards_fingerprint"] = _project_value(
        "standards fingerprint", receipt.policy.standards_fingerprint
    )
    projected["policy"]["common_uncertainty"] = _project_value(
        "common uncertainty", receipt.policy.common_uncertainty
    )
    projected["checks"] = [
        {**check, "reason": redact_reason(check["reason"])}
        for check in projected["checks"]
    ]
    return projected


def render_receipt_text(receipt: Receipt | Mapping[str, object]) -> str:
    """Render one projected receipt as bounded plain text."""

    projected = project_receipt(receipt) if isinstance(receipt, Receipt) else receipt
    lines = [
        f"receipt {projected['receipt_id']}",
        f"schema_version: {projected['schema_version']}",
        f"observation_time: {projected['observation_time']}",
        f"scope: {projected['scope']}",
        f"target: {projected['target']['target']}",
        f"role: {projected['runner']['role']}",
        f"runner: {projected['runner']['runner']}",
        f"route: {projected['runner']['route']}",
    ]
    host = projected["host"]
    lines.append(_render_value("boot_identity", host["boot_identity"]))
    lines.append(_render_value("deployment_identity", host["deployment_identity"]))
    execution = projected["execution"]
    if execution is not None:
        lines.extend(
            [
                f"invocation_id: {execution['invocation_id']}",
                f"delivery_id: {execution['activity_delivery_id']}",
            ]
        )
    judge = projected["judge"]
    if judge is not None:
        lines.append(f"scoring_job_id: {judge['scoring_job_id']}")
    policy = projected["policy"]
    lines.append(_render_value("policy_version", policy["policy_version"]))
    lines.append(_render_value("manifest_fingerprint", policy["manifest_fingerprint"]))
    lines.append(_render_value("standards_fingerprint", policy["standards_fingerprint"]))
    for value in policy["resolved_values"]:
        rendered = f"{value['name']}: {value['value']} (source: {value['source']})"
        lines.append(rendered)
    lines.append(_render_value("common_uncertainty", policy["common_uncertainty"]))
    for check in projected["checks"]:
        lines.append(f"check {check['check_id']}: {check['status']} ({check['reason']})")
    lines.append(_render_value("diff_bound", projected["diff_bound"]))
    return "\n".join(lines) + "\n"


def _render_value(name: str, value: dict[str, object]) -> str:
    if value["value"] is None:
        return f"{name}: unavailable ({value['reason']})"
    source = value["source"]
    return f"{name}: {value['value']} (source: {source})"


def _reject_secret_text(name: str, value: str) -> str:
    if not isinstance(value, str):
        raise ReceiptValidationError(f"{name} is absent")
    if _SECRET_HINT_RE.search(value) or _PROMPT_RE.search(value):
        raise ReceiptValidationError(f"{name} contains credential or prompt evidence")
    return value


def _validate_value(name: str, value: ReceiptValue) -> ReceiptValue:
    if not isinstance(value, ReceiptValue):
        raise ReceiptValidationError(f"{name} is not a receipt value")
    if value.value is not None:
        if not isinstance(value.source, str) or not value.source:
            raise ReceiptValidationError(f"{name} has no source")
        if value.reason is not None:
            raise ReceiptValidationError(f"{name} mixes known and unavailable evidence")
        if not isinstance(value.value, (str, int, float, bool)):
            raise ReceiptValidationError(f"{name} has an unsupported value type")
        if isinstance(value.value, str):
            _reject_secret_text(f"{name} value", value.value)
        _reject_secret_text(f"{name} source", value.source)
        return value
    if value.source is not None or not isinstance(value.reason, str) or not value.reason:
        raise ReceiptValidationError(f"{name} unavailable value has no reason")
    return value


def _validate_policy_values(values: tuple[PolicyValue, ...]) -> tuple[PolicyValue, ...]:
    names: set[str] = set()
    for value in values:
        if not isinstance(value, PolicyValue):
            raise ReceiptValidationError("policy value is not a PolicyValue")
        _reject_secret_text(
            f"policy value {value.name} name",
            _require_text(f"policy value {value.name} name", value.name),
        )
        _reject_secret_text(
            f"policy value {value.name} source",
            _require_text(f"policy value {value.name} source", value.source),
        )
        if not isinstance(value.value, (str, int, float, bool)):
            raise ReceiptValidationError(
                f"policy value {value.name} has an unsupported value type"
            )
        if isinstance(value.value, str):
            _reject_secret_text(f"policy value {value.name} value", value.value)
        if value.name in names:
            raise ReceiptValidationError(f"duplicate policy value {value.name}")
        names.add(value.name)
    return values


def _validate_bindings(values: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
    names: set[str] = set()
    for name, value in values:
        _reject_secret_text(
            f"binding {name} name", _require_text(f"binding {name} name", name)
        )
        _reject_secret_text(
            f"binding {name} value", _require_text(f"binding {name} value", value)
        )
        if name in names:
            raise ReceiptValidationError(f"duplicate binding name {name}")
        names.add(name)
        if not Path(value).is_absolute():
            raise ReceiptValidationError(f"binding {name} is not absolute")
    return values


def _normalize_check(check: CheckRecord) -> CheckRecord:
    if not isinstance(check, CheckRecord):
        raise ReceiptValidationError("check is not a CheckRecord")
    reason = redact_reason(_require_text("check reason", check.reason))
    if len(reason.encode("utf-8")) > REASON_LIMIT_BYTES:
        return replace(
            check,
            status="unavailable",
            reason="reason is longer than the 1024-byte redaction bound",
        )
    if _SECRET_HINT_RE.search(check.reason):
        return replace(
            check,
            status="unavailable",
            reason="credential-bearing reason is unavailable",
        )
    return replace(check, reason=reason)


def _normalized_receipt(receipt: Receipt) -> Receipt:
    receipt = replace(
        receipt,
        host=replace(
            receipt.host,
            boot_identity=_clean_value(receipt.host.boot_identity),
            deployment_identity=_clean_value(receipt.host.deployment_identity),
        ),
        target=replace(
            receipt.target,
            base_revision=_clean_value(receipt.target.base_revision),
            spec_revision=_clean_value(receipt.target.spec_revision),
        ),
        policy=replace(
            receipt.policy,
            policy_version=_clean_value(receipt.policy.policy_version),
            manifest_fingerprint=_clean_value(receipt.policy.manifest_fingerprint),
            standards_fingerprint=_clean_value(receipt.policy.standards_fingerprint),
            common_uncertainty=_clean_value(receipt.policy.common_uncertainty),
        ),
        checks=tuple(_normalize_check(check) for check in receipt.checks),
        refinement_estimate=_clean_estimate(receipt.refinement_estimate),
    )
    return receipt


def _clean_value(value: ReceiptValue) -> ReceiptValue:
    if value.reason is None:
        return value
    reason = redact_reason(value.reason)
    if len(reason.encode("utf-8")) > REASON_LIMIT_BYTES:
        return unavailable("reason is longer than the 1024-byte redaction bound")
    return replace(value, reason=reason)


def _clean_estimate(value: RefinementEstimate | None) -> RefinementEstimate | None:
    if value is None or value.reason is None:
        return value
    reason = redact_reason(value.reason)
    if len(reason.encode("utf-8")) > REASON_LIMIT_BYTES:
        reason = "reason is longer than the 1024-byte redaction bound"
    return replace(value, reason=reason)


def _validate_receipt(receipt: Receipt, *, strict: bool = False) -> Receipt:
    normalized = _normalized_receipt(receipt)
    _reject_secret_text(
        "receipt id", _require_text("receipt id", normalized.receipt_id)
    )
    _reject_secret_text(
        "observation time",
        _require_text("observation time", normalized.observation_time),
    )
    if (
        not isinstance(normalized.schema_version, int)
        or isinstance(normalized.schema_version, bool)
        or normalized.schema_version != RECEIPT_SCHEMA_VERSION
    ):
        raise ReceiptValidationError(
            f"unsupported receipt schema {normalized.schema_version}; expected "
            f"{RECEIPT_SCHEMA_VERSION}"
        )
    if normalized.scope not in SCOPES:
        raise ReceiptValidationError(f"unknown receipt scope {normalized.scope}")
    _reject_secret_text(
        "observed host id",
        _require_text("observed host id", normalized.host.observed_host_id),
    )
    _validate_value("boot identity", normalized.host.boot_identity)
    _validate_value("deployment identity", normalized.host.deployment_identity)
    _reject_secret_text("target", _require_text("target", normalized.target.target))
    _validate_value("base revision", normalized.target.base_revision)
    _validate_value("spec revision", normalized.target.spec_revision)
    _validate_runner(normalized.runner)
    if normalized.scope == "execution":
        if normalized.execution is None:
            raise ReceiptValidationError("execution receipt has no execution identity")
        for field in fields(normalized.execution):
            _reject_secret_text(
                field.name,
                _require_text(
                    f"execution {field.name}", getattr(normalized.execution, field.name)
                ),
            )
    else:
        if normalized.execution is not None:
            raise ReceiptValidationError("preliminary receipt carries execution identity")
    if normalized.runner.role == "judge":
        if normalized.judge is None:
            raise ReceiptValidationError("judge receipt has no judge identity")
        for field_name in ("scoring_job_id", "candidate_fingerprint", "criteria_fingerprint"):
            _reject_secret_text(
                field_name,
                _require_text(field_name, getattr(normalized.judge, field_name)),
            )
    elif normalized.judge is not None:
        raise ReceiptValidationError("non-judge receipt carries judge identity")
    _validate_policy_values(normalized.policy.resolved_values)
    _validate_value("policy version", normalized.policy.policy_version)
    for fingerprint_name in ("manifest fingerprint", "standards fingerprint"):
        value = getattr(normalized.policy, fingerprint_name.replace(" ", "_"))
        _validate_value(fingerprint_name, value)
        if value.value is not None and not _FINGERPRINT_RE.fullmatch(str(value.value)):
            raise ReceiptValidationError(f"{fingerprint_name} is not a SHA-256 digest")
    _validate_value("common uncertainty", normalized.policy.common_uncertainty)
    _validate_bindings(normalized.bindings)
    if len(normalized.checks) > CHECK_COUNT_LIMIT:
        raise ReceiptValidationError(
            f"check count is larger than {CHECK_COUNT_LIMIT}: {len(normalized.checks)}"
        )
    check_ids: set[str] = set()
    for check in normalized.checks:
        _reject_secret_text("check id", _require_text("check id", check.check_id))
        if check.observation_time is not None:
            _reject_secret_text(
                "check observation time",
                _require_text("check observation time", check.observation_time),
            )
        if check.expiry_time is not None:
            _reject_secret_text(
                "check expiry time", _require_text("check expiry time", check.expiry_time)
            )
        if check.status not in CHECK_STATUSES:
            raise ReceiptValidationError(f"unknown check status {check.status}")
        if check.check_id in check_ids:
            raise ReceiptValidationError(f"duplicate check id {check.check_id}")
        check_ids.add(check.check_id)
    _validate_value("diff bound", normalized.diff_bound)
    if normalized.diff_bound.value is None or not isinstance(
        normalized.diff_bound.value, int
    ) or isinstance(normalized.diff_bound.value, bool):
        raise ReceiptValidationError("diff bound is unavailable")
    if normalized.diff_bound.value <= 0:
        raise ReceiptValidationError("diff bound is not positive")
    if normalized.refinement_estimate is not None:
        estimate = normalized.refinement_estimate
        if estimate.estimated_bytes is None:
            _require_text("estimate reason", estimate.reason)
            if estimate.source is not None:
                raise ReceiptValidationError("absent estimate has a source")
        else:
            _reject_secret_text(
                "estimate source",
                _require_text("estimate source", estimate.source),
            )
            if estimate.reason is not None:
                raise ReceiptValidationError("known estimate has a reason")
            if (
                not isinstance(estimate.estimated_bytes, int)
                or isinstance(estimate.estimated_bytes, bool)
                or estimate.estimated_bytes < 0
            ):
                raise ReceiptValidationError("estimate is not a byte count")
    if strict:
        if receipt != normalized:
            raise ReceiptValidationError(
                "receipt contains oversized or secret-bearing bounded evidence"
            )
    payload = json.dumps(asdict(normalized), sort_keys=True, separators=(",", ":"))
    if len(payload.encode("utf-8")) > RECEIPT_SIZE_LIMIT:
        raise ReceiptValidationError(
            f"serialized receipt is larger than {RECEIPT_SIZE_LIMIT} bytes"
        )
    return normalized


def _validate_runner(runner: RunnerIdentity) -> None:
    if not isinstance(runner, RunnerIdentity):
        raise ReceiptValidationError("runner is not a RunnerIdentity")
    _require_text("role", runner.role)
    if runner.role not in ROLES:
        raise ReceiptValidationError(f"unknown runner role {runner.role}")
    _require_text("runner", runner.runner)
    _reject_secret_text("runner", runner.runner)
    _require_text("route", runner.route)
    _reject_secret_text("route", runner.route)
    if runner.backend is not None:
        _reject_secret_text("backend", runner.backend)
    if runner.model is not None:
        _reject_secret_text("model", runner.model)
    if runner.reasoning_effort is not None:
        _reject_secret_text("reasoning effort", runner.reasoning_effort)


def normalized_receipt(receipt: Receipt) -> Receipt:
    return _validate_receipt(receipt)


def serialize_receipt(receipt: Receipt) -> dict[str, object]:
    """Serialize a receipt after validation and bounded redaction."""

    return asdict(_validate_receipt(receipt))


def receipt_payload_bytes(receipt: Receipt) -> bytes:
    payload = serialize_receipt(receipt)
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def deserialize_receipt(payload: dict[str, object]) -> Receipt:
    """Decode the canonical receipt payload with the same closed validation."""

    if not isinstance(payload, dict):
        raise ReceiptValidationError("receipt payload is not an object")
    version = payload.get("schema_version")
    if version != RECEIPT_SCHEMA_VERSION:
        raise ReceiptValidationError(f"unsupported receipt schema {version}")
    try:
        receipt = _decode_receipt(payload)
        return _validate_receipt(receipt, strict=True)
    except (KeyError, TypeError, ValueError) as error:
        raise ReceiptValidationError(f"invalid receipt payload: {error}") from error


def _mapping(data: object, name: str, field_names: tuple[str, ...]) -> dict[str, object]:
    if not isinstance(data, dict):
        raise ReceiptValidationError(f"{name} is not an object")
    keys = set(data)
    allowed = set(field_names)
    unknown = keys - allowed
    if unknown:
        raise ReceiptValidationError(f"{name} has unknown keys: {sorted(unknown)[0]}")
    missing = allowed - keys
    if missing:
        raise ReceiptValidationError(f"{name} is missing {sorted(missing)[0]}")
    return data


def _value(data: object) -> ReceiptValue:
    mapping = _mapping(data, "receipt value", ("value", "source", "reason"))
    return ReceiptValue(**mapping)


def _decode_receipt(payload: dict[str, object]) -> Receipt:
    top = _mapping(payload, "receipt", tuple(field.name for field in fields(Receipt)))
    host_data = _mapping(
        top["host"],
        "host",
        ("observed_host_id", "boot_identity", "deployment_identity"),
    )
    target_data = _mapping(top["target"], "target", ("target", "base_revision", "spec_revision"))
    runner = RunnerIdentity(
        **_mapping(top["runner"], "runner", tuple(field.name for field in fields(RunnerIdentity)))
    )
    execution = (
        ExecutionIdentity(
            **_mapping(
                top["execution"],
                "execution identity",
                tuple(field.name for field in fields(ExecutionIdentity)),
            )
        )
        if top["execution"] is not None
        else None
    )
    judge = (
        JudgeIdentity(
            **_mapping(
                top["judge"],
                "judge identity",
                tuple(field.name for field in fields(JudgeIdentity)),
            )
        )
        if top["judge"] is not None
        else None
    )
    binding_data = top["bindings"]
    if not isinstance(binding_data, list):
        raise ReceiptValidationError("bindings are not an array")
    bindings = []
    for entry in binding_data:
        if not isinstance(entry, list) or len(entry) != 2:
            raise ReceiptValidationError("binding is not a name-path pair")
        bindings.append((entry[0], entry[1]))
    policy_data = _mapping(
        top["policy"],
        "policy",
        (
            "policy_version",
            "manifest_fingerprint",
            "standards_fingerprint",
            "resolved_values",
            "common_uncertainty",
        ),
    )
    resolved_values = policy_data["resolved_values"]
    if not isinstance(resolved_values, list):
        raise ReceiptValidationError("policy values are not an array")
    check_data = top["checks"]
    if not isinstance(check_data, list):
        raise ReceiptValidationError("checks are not an array")
    check_names = tuple(field.name for field in fields(CheckRecord))
    checks = tuple(CheckRecord(**_mapping(check, "check", check_names)) for check in check_data)
    estimate = (
        RefinementEstimate(
            **_mapping(
                top["refinement_estimate"],
                "refinement estimate",
                tuple(field.name for field in fields(RefinementEstimate)),
            )
        )
        if top["refinement_estimate"] is not None
        else None
    )
    return Receipt(
        receipt_id=top["receipt_id"],
        schema_version=top["schema_version"],
        observation_time=top["observation_time"],
        scope=top["scope"],
        host=HostIdentity(
            observed_host_id=host_data["observed_host_id"],
            boot_identity=_value(host_data["boot_identity"]),
            deployment_identity=_value(host_data["deployment_identity"]),
        ),
        target=TargetIdentity(
            target=target_data["target"],
            base_revision=_value(target_data["base_revision"]),
            spec_revision=_value(target_data["spec_revision"]),
        ),
        runner=runner,
        execution=execution,
        judge=judge,
        bindings=tuple(bindings),
        policy=PolicyProvenance(
            policy_version=_value(policy_data["policy_version"]),
            manifest_fingerprint=_value(policy_data["manifest_fingerprint"]),
            standards_fingerprint=_value(policy_data["standards_fingerprint"]),
            resolved_values=tuple(
                PolicyValue(
                    **_mapping(value, "policy value", ("name", "value", "source"))
                )
                for value in resolved_values
            ),
            common_uncertainty=_value(policy_data["common_uncertainty"]),
        ),
        checks=checks,
        diff_bound=_value(top["diff_bound"]),
        refinement_estimate=estimate,
    )


def receipt_from_json(payload: str | bytes) -> Receipt:
    try:
        data = json.loads(payload)
    except (TypeError, json.JSONDecodeError) as error:
        raise ReceiptValidationError(f"invalid receipt JSON: {error}") from error
    return deserialize_receipt(data)

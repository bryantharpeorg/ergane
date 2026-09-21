"""Versioned batch policy requests and immutable authority projections."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from collections.abc import Sequence
from typing import Any

BATCH_SCHEMA_VERSION = 1
MAX_REQUEST_BYTES = 64 * 1024
MAX_SPEC_SELECTIONS = 256
MAX_TEXT_BYTES = 1024
MAX_REFERENCE_BYTES = 512
AUTHORITY_ACTIONS = ("dispatch", "amend", "stop")
ACTOR_KINDS = ("operator", "host_owner", "declared_config")
_FINGERPRINT_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class BatchValidationError(ValueError):
    """A batch request does not satisfy its bounded, versioned schema."""


@dataclass(frozen=True)
class TargetIdentity:
    host_id: str
    project_id: str


@dataclass(frozen=True)
class ActorIdentity:
    actor_kind: str
    actor_id: str


@dataclass(frozen=True)
class NotificationPolicy:
    policy_id: str
    channels: tuple[str, ...]


@dataclass(frozen=True)
class ApprovedSpecRevision:
    spec_id: str
    judgeable_fingerprint: str
    plan_scope_id: str
    story_fingerprints: tuple[str, ...]
    requirement_fingerprints: tuple[str, ...]
    workgraph_fingerprint: str
    content_provenance: str


@dataclass(frozen=True)
class BatchRequest:
    schema_version: int
    batch_id: str
    target: TargetIdentity
    mandate_generation: int
    approved_specs: tuple[ApprovedSpecRevision, ...]
    actor: ActorIdentity
    request_id: str
    notification_policy: NotificationPolicy
    deadline_utc: str | None


@dataclass(frozen=True)
class MembershipAmendment:
    schema_version: int
    target: TargetIdentity
    batch_id: str
    expected_membership_revision: int
    additions: tuple[ApprovedSpecRevision, ...]
    removals: tuple[str, ...]
    actor: ActorIdentity
    request_id: str


@dataclass(frozen=True)
class BatchRecord:
    schema_version: int
    batch_id: str
    target: TargetIdentity
    mandate_generation: int
    membership_revision: int
    approved_specs: tuple[ApprovedSpecRevision, ...]
    actor: ActorIdentity
    request_id: str
    notification_policy: NotificationPolicy
    deadline_utc: str | None
    accepted_at: str
    amended_at: str | None
    remainder: tuple[str, ...]


@dataclass(frozen=True)
class BatchOutcome:
    target: TargetIdentity
    batch_id: str
    mandate_generation: int
    spec_id: str
    work_id: str
    status: str
    evidence_references: tuple[str, ...]
    unavailable_reason: str | None


@dataclass(frozen=True)
class BatchWorkRecord:
    target: TargetIdentity
    batch_id: str
    mandate_generation: int
    spec_id: str
    work_id: str
    status: str
    recovery_history: tuple[str, ...]


@dataclass(frozen=True)
class AuthorityRequest:
    target: TargetIdentity
    batch_id: str
    mandate_generation: int
    spec_id: str
    judgeable_fingerprint: str
    action: str
    actor: ActorIdentity
    request_id: str
    authority_text: str | None = None


@dataclass(frozen=True)
class AuthorityDecision:
    allowed: bool
    reason: str | None


@dataclass(frozen=True)
class BatchStoreRead:
    available: bool
    unavailable_reason: str | None
    record: BatchRecord | None


@dataclass(frozen=True)
class BatchHistoryEntry:
    sequence: int
    event_type: str
    recorded_at: str
    payload: BatchRecord | BatchOutcome | BatchWorkRecord


@dataclass(frozen=True)
class BatchHistoryPage:
    available: bool
    unavailable_reason: str | None
    entries: tuple[BatchHistoryEntry, ...]
    next_cursor: str | None


def _text(name: str, value: object, *, limit: int = MAX_TEXT_BYTES) -> str:
    if not isinstance(value, str) or not value:
        raise BatchValidationError(f"{name} is absent")
    if len(value.encode("utf-8")) > limit:
        raise BatchValidationError(f"{name} exceeds {limit} bytes")
    if any(ord(character) < 32 for character in value):
        raise BatchValidationError(f"{name} contains control characters")
    return value


def _identifier(name: str, value: object) -> str:
    result = _text(name, value)
    if not _IDENTIFIER_RE.fullmatch(result):
        raise BatchValidationError(f"{name} is not a bounded identifier")
    return result


def _path_identity(name: str, value: object) -> str:
    result = _text(name, value)
    if result.startswith("/") or "\\" in result or "~" in result:
        raise BatchValidationError(f"{name} contains path traversal")
    if any(part in ("", ".", "..") for part in result.split("/")):
        raise BatchValidationError(f"{name} contains path traversal")
    return result


def _fingerprint(name: str, value: object) -> str:
    result = _text(name, value, limit=64)
    if not _FINGERPRINT_RE.fullmatch(result):
        raise BatchValidationError(f"{name} is not a SHA-256 fingerprint")
    return result


def _deadline(value: object) -> str | None:
    if value is None:
        return None
    result = _text("deadline_utc", value)
    try:
        parsed = datetime.fromisoformat(result.replace("Z", "+00:00"))
    except ValueError as error:
        raise BatchValidationError(f"deadline_utc is not a timestamp: {error}") from error
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise BatchValidationError("deadline_utc is not UTC")
    return result


def _target(name: str, data: object) -> TargetIdentity:
    _mapping(data, name, ("host_id", "project_id"))
    assert isinstance(data, dict)
    return TargetIdentity(
        host_id=_identifier(f"{name} host_id", data["host_id"]),
        project_id=_path_identity(f"{name} project_id", data["project_id"]),
    )


def _actor(name: str, data: object) -> ActorIdentity:
    _mapping(data, name, ("actor_kind", "actor_id"))
    assert isinstance(data, dict)
    kind = _identifier(f"{name} actor_kind", data["actor_kind"])
    if kind not in ACTOR_KINDS:
        raise BatchValidationError(f"{name} actor_kind is unsupported")
    return ActorIdentity(
        actor_kind=kind,
        actor_id=_identifier(f"{name} actor_id", data["actor_id"]),
    )


def _notification(name: str, data: object) -> NotificationPolicy:
    _mapping(data, name, ("policy_id", "channels"))
    assert isinstance(data, dict)
    channels = data["channels"]
    if not isinstance(channels, (list, tuple)) or not channels:
        raise BatchValidationError(f"{name} channels are absent")
    return NotificationPolicy(
        policy_id=_identifier(f"{name} policy_id", data["policy_id"]),
        channels=tuple(
            _identifier(f"{name} channel", channel) for channel in channels
        ),
    )


def _revision(name: str, data: object) -> ApprovedSpecRevision:
    field_names = tuple(field.name for field in fields(ApprovedSpecRevision))
    _mapping(data, name, field_names)
    assert isinstance(data, dict)
    spec_id = _path_identity(f"{name} spec_id", data["spec_id"])
    if spec_id.startswith("specs/") is False and "/" in spec_id:
        raise BatchValidationError(f"{name} spec_id is not a spec path")
    for key in ("story_fingerprints", "requirement_fingerprints"):
        values = data[key]
        if not isinstance(values, (list, tuple)) or not values:
            raise BatchValidationError(f"{name} {key} are absent")
    return ApprovedSpecRevision(
        spec_id=spec_id,
        judgeable_fingerprint=_fingerprint(f"{name} judgeable fingerprint", data["judgeable_fingerprint"]),
        plan_scope_id=_identifier(f"{name} plan_scope_id", data["plan_scope_id"]),
        story_fingerprints=tuple(_fingerprint(f"{name} story fingerprint", value) for value in data["story_fingerprints"]),
        requirement_fingerprints=tuple(_fingerprint(f"{name} requirement fingerprint", value) for value in data["requirement_fingerprints"]),
        workgraph_fingerprint=_fingerprint(f"{name} workgraph fingerprint", data["workgraph_fingerprint"]),
        content_provenance=_text(
            f"{name} content_provenance", data["content_provenance"], limit=MAX_REFERENCE_BYTES
        ),
    )


def _mapping(data: object, name: str, field_names: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise BatchValidationError(f"{name} is not an object")
    keys = set(data)
    allowed = set(field_names)
    unknown = keys - allowed
    if unknown:
        raise BatchValidationError(f"{name} has unknown key {sorted(unknown)[0]}")
    missing = allowed - keys
    if missing:
        raise BatchValidationError(f"{name} is missing {sorted(missing)[0]}")
    return data


def canonical_batch_json(value: object) -> bytes:
    """Return a stable serialization used for deduplication and storage."""

    return json.dumps(
        asdict(value) if hasattr(value, "__dataclass_fields__") else value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def validate_batch_request(value: BatchRequest) -> BatchRequest:
    _mapping(
        asdict(value),
        "batch request",
        tuple(field.name for field in fields(BatchRequest)),
    )
    if value.schema_version != BATCH_SCHEMA_VERSION:
        raise BatchValidationError(
            f"unsupported schema version {value.schema_version}; expected 1"
        )
    if not value.approved_specs:
        raise BatchValidationError("approved spec selection is absent")
    if len(value.approved_specs) > MAX_SPEC_SELECTIONS:
        raise BatchValidationError(
            f"batch request contains more than {MAX_SPEC_SELECTIONS} spec selections"
        )
    if len(canonical_batch_json(value)) > MAX_REQUEST_BYTES:
        raise BatchValidationError(f"batch request exceeds 64 KiB")
    seen: set[str] = set()
    for item in value.approved_specs:
        if item.spec_id in seen:
            raise BatchValidationError(f"duplicate spec identity {item.spec_id}")
        seen.add(item.spec_id)
    return BatchRequest(
        schema_version=value.schema_version,
        batch_id=_identifier("batch_id", value.batch_id),
        target=_target("target", asdict(value.target)),
        mandate_generation=value.mandate_generation,
        approved_specs=tuple(
            _revision("approved spec", asdict(item)) for item in value.approved_specs
        ),
        actor=_actor("actor", asdict(value.actor)),
        request_id=_identifier("request_id", value.request_id),
        notification_policy=_notification(
            "notification_policy", asdict(value.notification_policy)
        ),
        deadline_utc=_deadline(value.deadline_utc),
    )


def decode_batch_request(payload: bytes) -> BatchRequest:
    if not isinstance(payload, bytes):
        raise BatchValidationError("batch request is not bytes")
    if len(payload) > MAX_REQUEST_BYTES:
        raise BatchValidationError(f"batch request exceeds 64 KiB")
    try:
        data = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BatchValidationError(f"invalid batch request JSON: {error}") from error
    field_names = tuple(field.name for field in fields(BatchRequest))
    mapping = _mapping(data, "batch request", field_names)
    return validate_batch_request(
        BatchRequest(
            schema_version=mapping["schema_version"],
            batch_id=mapping["batch_id"],
            target=_target("target", mapping["target"]),
            mandate_generation=mapping["mandate_generation"],
            approved_specs=tuple(
                _revision("approved spec", item) for item in mapping["approved_specs"]
            ),
            actor=_actor("actor", mapping["actor"]),
            request_id=mapping["request_id"],
            notification_policy=_notification(
                "notification_policy", mapping["notification_policy"]
            ),
            deadline_utc=_deadline(mapping["deadline_utc"]),
        )
    )


def validate_membership_amendment(value: MembershipAmendment) -> MembershipAmendment:
    if value.schema_version != BATCH_SCHEMA_VERSION:
        raise BatchValidationError(
            f"unsupported schema version {value.schema_version}; expected 1"
        )
    if not value.additions and not value.removals:
        raise BatchValidationError("membership amendment is empty")
    if len(canonical_batch_json(value)) > MAX_REQUEST_BYTES:
        raise BatchValidationError("membership amendment exceeds 64 KiB")
    if len(value.additions) > MAX_SPEC_SELECTIONS:
        raise BatchValidationError("membership amendment exceeds the spec selection limit")
    additions = tuple(_revision("approved spec", asdict(item)) for item in value.additions)
    added = {item.spec_id for item in additions}
    removed = tuple(_path_identity("removed spec", item) for item in value.removals)
    if len(added) != len(additions) or len(set(removed)) != len(removed):
        raise BatchValidationError("membership conflict: duplicate spec identity")
    if added.intersection(removed):
        raise BatchValidationError("membership conflict: spec is added and removed")
    return MembershipAmendment(
        schema_version=value.schema_version,
        target=_target("target", asdict(value.target)),
        batch_id=_identifier("batch_id", value.batch_id),
        expected_membership_revision=value.expected_membership_revision,
        additions=additions,
        removals=removed,
        actor=_actor("actor", asdict(value.actor)),
        request_id=_identifier("request_id", value.request_id),
    )


def validate_authority(
    record: BatchRecord,
    request: AuthorityRequest,
    *,
    now_utc: str | None = None,
) -> AuthorityDecision:
    if len(canonical_batch_json(request)) > MAX_REQUEST_BYTES:
        return AuthorityDecision(False, "authority request exceeds 64 KiB")
    if request.action not in AUTHORITY_ACTIONS:
        return AuthorityDecision(False, "unsupported action")
    if request.authority_text:
        return AuthorityDecision(False, "prose authority text is not permission")
    if request.actor.actor_kind not in ACTOR_KINDS:
        return AuthorityDecision(False, "untrusted authority source")
    try:
        checked_target = TargetIdentity(
            host_id=_identifier("authority host_id", request.target.host_id),
            project_id=_path_identity(
                "authority project_id", request.target.project_id
            ),
        )
        checked = AuthorityRequest(
            target=checked_target,
            batch_id=_identifier("authority batch_id", request.batch_id),
            mandate_generation=request.mandate_generation,
            spec_id=_path_identity("authority spec_id", request.spec_id),
            judgeable_fingerprint=_fingerprint(
                "authority fingerprint", request.judgeable_fingerprint
            ),
            action=request.action,
            actor=ActorIdentity(
                actor_kind=_identifier(
                    "authority actor_kind", request.actor.actor_kind
                ),
                actor_id=_identifier("authority actor_id", request.actor.actor_id),
            ),
            request_id=_identifier("authority request_id", request.request_id),
            authority_text=request.authority_text,
        )
    except BatchValidationError as error:
        return AuthorityDecision(False, str(error))
    if checked.target != record.target:
        if checked.target.host_id != record.target.host_id:
            return AuthorityDecision(False, "cross-host authority is outside batch scope")
        return AuthorityDecision(False, "cross-project authority is outside batch scope")
    if checked.batch_id != record.batch_id:
        return AuthorityDecision(False, "batch identity is outside scope")
    if checked.mandate_generation != record.mandate_generation:
        return AuthorityDecision(False, "mandate generation is stale")
    approved = {
        item.spec_id: item.judgeable_fingerprint for item in record.approved_specs
    }
    if approved.get(checked.spec_id) != checked.judgeable_fingerprint:
        return AuthorityDecision(False, "spec or approved revision is outside scope")
    if record.deadline_utc is not None and request.action != "stop":
        try:
            deadline = datetime.fromisoformat(record.deadline_utc.replace("Z", "+00:00"))
            observed = datetime.fromisoformat((now_utc or _now()).replace("Z", "+00:00"))
        except ValueError as error:
            return AuthorityDecision(False, f"deadline evidence is invalid: {error}")
        if observed > deadline:
            return AuthorityDecision(False, "batch deadline has expired")
    return AuthorityDecision(True, None)

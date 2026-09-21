"""Explicit, additive storage for batch policy projections and history."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from factory.supervision.batch_models import (
    ActorIdentity,
    ApprovedSpecRevision,
    BATCH_SCHEMA_VERSION,
    AUTHORITY_ACTIONS,
    ACTOR_KINDS,
    BatchHistoryEntry,
    BatchHistoryPage,
    BatchOutcome,
    BatchRecord,
    BatchRequest,
    BatchStoreRead,
    BatchValidationError,
    BatchWorkRecord,
    MembershipAmendment,
    NotificationPolicy,
    TargetIdentity,
    canonical_batch_json,
    validate_authority,
    validate_batch_request,
    validate_membership_amendment,
)
from factory.supervision.runtime_bindings import RuntimeBinding

BATCH_HISTORY_LIMIT = 100
_STATUS_VALUES = {
    "started",
    "completed",
    "failed",
    "cancelled",
    "outcome_unknown",
}
_OUTCOME_VALUES = _STATUS_VALUES | {"unavailable"}


_SCHEMA = """
CREATE TABLE IF NOT EXISTS batch_records (
    host_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    mandate_generation INTEGER NOT NULL,
    membership_revision INTEGER NOT NULL,
    request_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (host_id, project_id, batch_id)
);
CREATE TABLE IF NOT EXISTS batch_requests (
    host_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    request_id TEXT NOT NULL,
    request_kind TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    result_payload TEXT NOT NULL,
    PRIMARY KEY (host_id, project_id, batch_id, request_id)
);
CREATE TABLE IF NOT EXISTS batch_work (
    host_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    work_id TEXT NOT NULL,
    spec_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (host_id, project_id, batch_id, work_id)
);
CREATE TABLE IF NOT EXISTS batch_outcomes (
    host_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    work_id TEXT NOT NULL,
    spec_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (host_id, project_id, batch_id, work_id)
);
CREATE TABLE IF NOT EXISTS batch_history (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    host_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS batch_schema_version (
    version INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS batch_history_batch_index
ON batch_history (host_id, project_id, batch_id, sequence);
"""


def _path(store: RuntimeBinding | Path | str) -> Path:
    if isinstance(store, RuntimeBinding):
        return store.path
    return Path(store)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def initialize_batch_store(store: RuntimeBinding | Path | str) -> None:
    """Create the additive batch tables; never called by a read path."""

    location = _path(store)
    location.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(location)
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.executescript(_SCHEMA)
        connection.execute("DELETE FROM batch_schema_version")
        connection.execute("INSERT INTO batch_schema_version (version) VALUES (?)", (BATCH_SCHEMA_VERSION,))
        connection.commit()
    finally:
        connection.close()


def _connect_write(location: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(location)
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _connect_readonly(location: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(
        f"{location.resolve().as_uri()}?mode=ro", uri=True
    )
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA query_only = ON")
    return connection


def _identity(target: TargetIdentity) -> tuple[str, str]:
    return target.host_id, target.project_id


def _decode_record(payload: str) -> BatchRecord:
    data = json.loads(payload)
    _payload(BatchRecord, data)
    return BatchRecord(
        schema_version=data["schema_version"],
        batch_id=data["batch_id"],
        target=TargetIdentity(**data["target"]),
        mandate_generation=data["mandate_generation"],
        membership_revision=data["membership_revision"],
        approved_specs=tuple(
            ApprovedSpecRevision(
                spec_id=item["spec_id"],
                judgeable_fingerprint=item["judgeable_fingerprint"],
                plan_scope_id=item["plan_scope_id"],
                story_fingerprints=tuple(item["story_fingerprints"]),
                requirement_fingerprints=tuple(item["requirement_fingerprints"]),
                workgraph_fingerprint=item["workgraph_fingerprint"],
                content_provenance=item["content_provenance"],
            )
            for item in data["approved_specs"]
        ),
        actor=ActorIdentity(**data["actor"]),
        request_id=data["request_id"],
        notification_policy=NotificationPolicy(
            policy_id=data["notification_policy"]["policy_id"],
            channels=tuple(data["notification_policy"]["channels"]),
        ),
        deadline_utc=data["deadline_utc"],
        accepted_at=data["accepted_at"],
        amended_at=data["amended_at"],
        remainder=tuple(data["remainder"]),
    )


def _decode_work(payload: str) -> BatchWorkRecord:
    data = json.loads(payload)
    _payload(BatchWorkRecord, data)
    return BatchWorkRecord(
        target=TargetIdentity(**data["target"]),
        batch_id=data["batch_id"],
        mandate_generation=data["mandate_generation"],
        spec_id=data["spec_id"],
        work_id=data["work_id"],
        status=data["status"],
        recovery_history=tuple(data["recovery_history"]),
    )


def _decode_outcome(payload: str) -> BatchOutcome:
    data = json.loads(payload)
    _payload(BatchOutcome, data)
    return BatchOutcome(
        target=TargetIdentity(**data["target"]),
        batch_id=data["batch_id"],
        mandate_generation=data["mandate_generation"],
        spec_id=data["spec_id"],
        work_id=data["work_id"],
        status=data["status"],
        evidence_references=tuple(data["evidence_references"]),
        unavailable_reason=data["unavailable_reason"],
    )


def _payload(model_type: type[Any], data: object) -> Any:
    field_names = tuple(field.name for field in fields(model_type))
    if not isinstance(data, dict) or set(data) != set(field_names):
        raise BatchValidationError(f"{model_type.__name__} payload is not closed")
    return model_type(**data)


def _unavailable(location: Path, reason: str) -> str:
    return reason if reason else f"batch store unavailable at {location}"


def _history_payload(event_type: str, data: object) -> Any:
    if event_type in ("batch_created", "membership_amended"):
        return _decode_record(json.dumps(data))
    if event_type == "work_recorded":
        return _decode_work(json.dumps(data))
    if event_type == "outcome_recorded":
        return _decode_outcome(json.dumps(data))
    raise BatchValidationError(f"unknown history event {event_type}")


def read_current_batch(
    store: RuntimeBinding | Path | str,
    batch_id: str,
    target: TargetIdentity,
) -> BatchStoreRead:
    """Read one current projection without creating or migrating the store."""

    location = _path(store)
    if not location.is_file():
        reason = f"no batch store at {location}"
        return BatchStoreRead(False, reason, None)
    host_id, project_id = _identity(target)
    try:
        with _connect_readonly(location) as connection:
            row = connection.execute(
                "SELECT payload FROM batch_records WHERE host_id = ? "
                "AND project_id = ? AND batch_id = ?",
                (host_id, project_id, batch_id),
            ).fetchone()
    except FileNotFoundError:
        return BatchStoreRead(False, f"no batch store at {location}", None)
    except sqlite3.OperationalError as error:
        if "no such table: batch_records" in str(error):
            return BatchStoreRead(
                False, "batch_records table is absent", None
            )
        raise
    if row is None:
        return BatchStoreRead(False, "batch projection is absent", None)
    return BatchStoreRead(True, None, _decode_record(row[0]))


def record_batch(store: RuntimeBinding | Path | str, request: BatchRequest) -> BatchRecord:
    """Record one accepted create request or return its immutable projection."""

    value = validate_batch_request(request)
    location = _path(store)
    initialize_batch_store(location)
    request_hash = hashlib.sha256(canonical_batch_json(value)).hexdigest()
    host_id, project_id = _identity(value.target)
    with _connect_write(location) as connection:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            "SELECT request_hash, result_payload FROM batch_requests "
            "WHERE host_id = ? AND project_id = ? AND batch_id = ? AND request_id = ?",
            (host_id, project_id, value.batch_id, value.request_id),
        ).fetchone()
        if existing is not None:
            if existing[0] != request_hash:
                raise ValueError(f"request identity conflict for {value.request_id}")
            return _decode_record(existing[1])
        record = connection.execute(
            "SELECT payload FROM batch_records WHERE host_id = ? "
            "AND project_id = ? AND batch_id = ?",
            (host_id, project_id, value.batch_id),
        ).fetchone()
        if record is not None:
            current = _decode_record(record[0])
            if current.mandate_generation != value.mandate_generation:
                raise ValueError(f"batch request conflict for {value.batch_id}")
            raise ValueError(f"batch request conflict for {value.batch_id}")
        accepted_at = _now()
        result = BatchRecord(
            schema_version=value.schema_version,
            batch_id=value.batch_id,
            target=value.target,
            mandate_generation=value.mandate_generation,
            membership_revision=0,
            approved_specs=value.approved_specs,
            actor=value.actor,
            request_id=value.request_id,
            notification_policy=value.notification_policy,
            deadline_utc=value.deadline_utc,
            accepted_at=accepted_at,
            amended_at=None,
            remainder=tuple(item.spec_id for item in value.approved_specs),
        )
        payload = canonical_batch_json(result).decode()
        connection.execute(
            "INSERT INTO batch_requests "
            "(host_id, project_id, batch_id, request_id, request_kind, "
            "request_hash, result_payload) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (host_id, project_id, value.batch_id, value.request_id, "create", request_hash, payload),
        )
        connection.execute(
            "INSERT INTO batch_records "
            "(host_id, project_id, batch_id, mandate_generation, "
            "membership_revision, request_id, payload) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                host_id,
                project_id,
                value.batch_id,
                value.mandate_generation,
                0,
                value.request_id,
                payload,
            ),
        )
        connection.execute(
            "INSERT INTO batch_history "
            "(event_type, host_id, project_id, batch_id, recorded_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("batch_created", host_id, project_id, value.batch_id, accepted_at, payload),
        )
        connection.commit()
        return result


def record_amendment(
    store: RuntimeBinding | Path | str, amendment: MembershipAmendment
) -> BatchRecord:
    """Apply a revisioned membership amendment under its expected revision."""

    value = validate_membership_amendment(amendment)
    location = _path(store)
    initialize_batch_store(location)
    request_hash = hashlib.sha256(canonical_batch_json(value)).hexdigest()
    host_id, project_id = _identity(value.target)
    with _connect_write(location) as connection:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            "SELECT request_hash, result_payload FROM batch_requests "
            "WHERE host_id = ? AND project_id = ? AND batch_id = ? AND request_id = ?",
            (host_id, project_id, value.batch_id, value.request_id),
        ).fetchone()
        if existing is not None:
            if existing[0] != request_hash:
                raise ValueError(f"request identity conflict for {value.request_id}")
            return _decode_record(existing[1])
        row = connection.execute(
            "SELECT payload FROM batch_records WHERE host_id = ? "
            "AND project_id = ? AND batch_id = ?",
            (host_id, project_id, value.batch_id),
        ).fetchone()
        if row is None:
            raise ValueError(f"batch projection is absent for {value.batch_id}")
        current = _decode_record(row[0])
        if value.expected_membership_revision < current.membership_revision:
            raise ValueError(
                "stale membership amendment: expected "
                f"{value.expected_membership_revision}, stored "
                f"{current.membership_revision}"
            )
        if value.expected_membership_revision != current.membership_revision:
            raise ValueError(
                "membership conflict: expected "
                f"{value.expected_membership_revision}, stored "
                f"{current.membership_revision}"
            )
        current_ids = {item.spec_id for item in current.approved_specs}
        added_ids = {item.spec_id for item in value.additions}
        overlap = added_ids & current_ids
        if overlap:
            raise ValueError(f"membership conflict: {sorted(overlap)[0]} already approved")
        missing = set(value.removals) - current_ids
        if missing:
            raise ValueError(f"membership conflict: {sorted(missing)[0]} is not approved")
        approved = tuple(
            item for item in current.approved_specs if item.spec_id not in set(value.removals)
        ) + value.additions
        amended_at = _now()
        result = BatchRecord(
            schema_version=current.schema_version,
            batch_id=current.batch_id,
            target=current.target,
            mandate_generation=current.mandate_generation,
            membership_revision=current.membership_revision + 1,
            approved_specs=approved,
            actor=value.actor,
            request_id=value.request_id,
            notification_policy=current.notification_policy,
            deadline_utc=current.deadline_utc,
            accepted_at=current.accepted_at,
            amended_at=amended_at,
            remainder=tuple(item.spec_id for item in approved),
        )
        payload = canonical_batch_json(result).decode()
        connection.execute(
            "INSERT INTO batch_requests "
            "(host_id, project_id, batch_id, request_id, request_kind, "
            "request_hash, result_payload) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (host_id, project_id, value.batch_id, value.request_id, "amend", request_hash, payload),
        )
        connection.execute(
            "UPDATE batch_records SET membership_revision = ?, request_id = ?, "
            "payload = ? WHERE host_id = ? AND project_id = ? AND batch_id = ?",
            (result.membership_revision, result.request_id, payload, host_id, project_id, value.batch_id),
        )
        connection.execute(
            "INSERT INTO batch_history "
            "(event_type, host_id, project_id, batch_id, recorded_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            ("membership_amended", host_id, project_id, value.batch_id, amended_at, payload),
        )
        connection.commit()
        return result


def record_batch_work(
    store: RuntimeBinding | Path | str, record: BatchWorkRecord
) -> BatchWorkRecord:
    """Append one immutable work identity and its recovery history."""

    value = _validate_work(record)
    location = _path(store)
    initialize_batch_store(location)
    return _record_typed_history(
        location,
        "work_recorded",
        value,
        ("batch_work", "work_id"),
    )


def record_batch_outcome(
    store: RuntimeBinding | Path | str, record: BatchOutcome
) -> BatchOutcome:
    """Append one immutable outcome and evidence references."""

    value = _validate_outcome(record)
    location = _path(store)
    initialize_batch_store(location)
    return _record_typed_history(
        location,
        "outcome_recorded",
        value,
        ("batch_outcomes", "work_id"),
    )


def _validate_work(value: BatchWorkRecord) -> BatchWorkRecord:
    _closed_payload(value, ("target", "batch_id", "mandate_generation", "spec_id", "work_id", "status", "recovery_history"))
    _validate_scope(value.target, value.batch_id, value.mandate_generation)
    if value.status not in _STATUS_VALUES:
        raise BatchValidationError("unsupported work status")
    return BatchWorkRecord(
        target=value.target,
        batch_id=value.batch_id,
        mandate_generation=value.mandate_generation,
        spec_id=value.spec_id,
        work_id=value.work_id,
        status=value.status,
        recovery_history=tuple(value.recovery_history),
    )


def _validate_outcome(value: BatchOutcome) -> BatchOutcome:
    _closed_payload(value, ("target", "batch_id", "mandate_generation", "spec_id", "work_id", "status", "evidence_references", "unavailable_reason"))
    _validate_scope(value.target, value.batch_id, value.mandate_generation)
    if value.status not in _OUTCOME_VALUES:
        raise BatchValidationError("unsupported outcome status")
    if value.status == "unavailable" and not value.unavailable_reason:
        raise BatchValidationError("unavailable outcome has no reason")
    if value.status != "unavailable" and value.unavailable_reason is not None:
        raise BatchValidationError("known outcome mixes unavailable evidence")
    return BatchOutcome(
        target=value.target,
        batch_id=value.batch_id,
        mandate_generation=value.mandate_generation,
        spec_id=value.spec_id,
        work_id=value.work_id,
        status=value.status,
        evidence_references=tuple(value.evidence_references),
        unavailable_reason=value.unavailable_reason,
    )


def _validate_scope(target: TargetIdentity, batch_id: str, mandate_generation: int) -> None:
    if not batch_id or mandate_generation < 0:
        raise BatchValidationError("batch scope is absent")
    if not isinstance(target, TargetIdentity):
        raise BatchValidationError("target is not a target identity")


def _closed_payload(value: object, field_names: tuple[str, ...]) -> None:
    if set(getattr(value, "__dataclass_fields__", {})) != set(field_names):
        raise BatchValidationError("payload schema does not match its event")


def _record_typed_history(
    location: Path,
    event_type: str,
    value: Any,
    table_identity: tuple[str, str],
) -> Any:
    table, work_column = table_identity
    host_id, project_id = _identity(value.target)
    payload = canonical_batch_json(value).decode()
    with _connect_write(location) as connection:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            f"SELECT payload FROM {table} WHERE host_id = ? AND project_id = ? "
            f"AND batch_id = ? AND {work_column} = ?",
            (host_id, project_id, value.batch_id, value.work_id),
        ).fetchone()
        if existing is not None:
            previous = _history_payload(event_type, json.loads(existing[0]))
            if previous != value:
                raise ValueError(
                    f"{event_type} identity conflict for {value.work_id}"
                )
            return previous
        parent = connection.execute(
            "SELECT 1 FROM batch_records WHERE host_id = ? AND project_id = ? "
            "AND batch_id = ?",
            (host_id, project_id, value.batch_id),
        ).fetchone()
        if parent is None:
            raise ValueError(f"batch projection is absent for {value.batch_id}")
        connection.execute(
            f"INSERT INTO {table} "
            f"(host_id, project_id, batch_id, {work_column}, spec_id, payload) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (host_id, project_id, value.batch_id, value.work_id, value.spec_id, payload),
        )
        recorded_at = _now()
        connection.execute(
            "INSERT INTO batch_history "
            "(event_type, host_id, project_id, batch_id, recorded_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (event_type, host_id, project_id, value.batch_id, recorded_at, payload),
        )
        connection.commit()
        return value


def read_batch_history(
    store: RuntimeBinding | Path | str,
    *,
    limit: int = BATCH_HISTORY_LIMIT,
    cursor: str | None = None,
) -> BatchHistoryPage:
    """Read a stable, bounded page from an existing store."""

    location = _path(store)
    if not location.is_file():
        return BatchHistoryPage(False, f"no batch store at {location}", (), None)
    if limit < 1 or limit > BATCH_HISTORY_LIMIT:
        raise ValueError(
            f"history limit must be between 1 and {BATCH_HISTORY_LIMIT}"
        )
    try:
        after = int(cursor) if cursor is not None else 0
    except ValueError as error:
        raise ValueError("history cursor is invalid") from error
    if after < 0:
        raise ValueError("history cursor is invalid")
    try:
        with _connect_readonly(location) as connection:
            rows = connection.execute(
                "SELECT sequence, event_type, recorded_at, payload FROM batch_history "
                "WHERE sequence > ? ORDER BY sequence LIMIT ?",
                (after, limit),
            ).fetchall()
    except sqlite3.OperationalError as error:
        if "no such table: batch_history" in str(error):
            return BatchHistoryPage(False, "batch_history table is absent", (), None)
        raise
    entries = tuple(
        BatchHistoryEntry(
            sequence=row[0],
            event_type=row[1],
            recorded_at=row[2],
            payload=_history_payload(row[1], json.loads(row[3])),
        )
        for row in rows
    )
    next_cursor = str(entries[-1].sequence) if len(entries) == limit else None
    return BatchHistoryPage(True, None, entries, next_cursor)

"""The SQLite journal for launch identity and lifecycle evidence."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from factory.attestation.models import (AttemptGitEvidence, GitFileChange, JudgeDelivery, JudgeEvaluationRecord,
    LaunchRecord, PacketEvidence, PacketFile, PacketRecord, RungSelection)
from factory.env import resolve_env_path
from factory.supervision.action_journal import ACTION_SCHEMA
from factory.attestation.usage import UsageObservation
from factory.supervision.readiness_receipt import (
    RECEIPT_SCHEMA_VERSION,
    Receipt,
    deserialize_receipt,
    receipt_payload_bytes,
)

SCHEMA_VERSION = 1
DEFAULT_JOURNAL_PATH = ".factory/attestation.db"
FACTORY_JOURNAL_PATH_ENV = "FACTORY_ATTESTATION_DB"
ERGANE_JOURNAL_PATH_ENV = "ERGANE_ATTESTATION_DB"

_FROZEN_LAUNCH_FIELDS = (
    "target",
    "spec_revision",
    "spec_fingerprint",
    "epic_id",
    "epic_workflow_id",
    "epic_run_id",
    "node_id",
    "ladder_ordinal",
    "launch_ordinal",
    "phase",
    "form",
    "scoring_job_id",
    "scoring_call_ordinal",
    "delivery_id",
    "key_alias",
    "actual_rung",
    "ladder",
    "transition_reason",
)

_OBSERVATION_FACTS = (
    "serving_model",
    "model_alias",
    "prompt_tokens",
    "completion_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "request_count",
    "spend_usd",
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS launches (
    invocation_id TEXT PRIMARY KEY,
    target TEXT NOT NULL,
    spec_revision TEXT NOT NULL,
    spec_fingerprint TEXT NOT NULL,
    epic_id TEXT NOT NULL,
    epic_workflow_id TEXT NOT NULL,
    epic_run_id TEXT NOT NULL,
    node_id TEXT NOT NULL,
    ladder_ordinal INTEGER NOT NULL,
    launch_ordinal INTEGER NOT NULL,
    phase TEXT NOT NULL,
    form TEXT NOT NULL,
    scoring_job_id TEXT,
    scoring_call_ordinal INTEGER,
    delivery_id TEXT,
    key_alias TEXT NOT NULL,
    usage_id INTEGER,
    actual_rung TEXT NOT NULL,
    ladder TEXT NOT NULL,
    transition_reason TEXT NOT NULL,
    outcome TEXT,
    outcome_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_launches_epic_node ON launches (epic_id, node_id);
CREATE TABLE IF NOT EXISTS usage_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invocation_id TEXT NOT NULL,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL UNIQUE,
    serving_model TEXT,
    model_alias TEXT,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    cache_read_tokens INTEGER,
    cache_write_tokens INTEGER,
    request_count INTEGER,
    spend_usd REAL
);
CREATE TABLE IF NOT EXISTS evidence_records (
    evidence_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(evidence_id)
);
CREATE TABLE IF NOT EXISTS packet_records (packet_id TEXT PRIMARY KEY, target TEXT NOT NULL,
    epic_id TEXT NOT NULL, node_id TEXT NOT NULL, subject TEXT NOT NULL, outcome TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending', 'failed', 'completed')), evidence_id TEXT NOT NULL,
    reason TEXT NOT NULL, revision TEXT, archive_path TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS attachment_events (
    ordinal INTEGER PRIMARY KEY AUTOINCREMENT,
    event_revision TEXT NOT NULL UNIQUE,
    predecessor_revision TEXT,
    subject TEXT NOT NULL,
    target TEXT NOT NULL,
    epic_id TEXT NOT NULL,
    node_id TEXT NOT NULL,
    subject_revision TEXT NOT NULL,
    tested_revision TEXT NOT NULL,
    run_id TEXT NOT NULL,
    delivery_id TEXT NOT NULL,
    producer TEXT NOT NULL,
    submitter TEXT NOT NULL,
    claimed_status TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    category TEXT NOT NULL,
    relationship TEXT NOT NULL,
    attempted_revision TEXT,
    landed_revision TEXT,
    size INTEGER NOT NULL,
    retention TEXT NOT NULL,
    content BLOB NOT NULL,
    UNIQUE(target, epic_id, node_id, delivery_id)
);
CREATE TABLE IF NOT EXISTS readiness_receipts (
    receipt_id TEXT PRIMARY KEY,
    schema_version INTEGER NOT NULL CHECK(schema_version = 1),
    payload TEXT NOT NULL,
    target TEXT NOT NULL,
    invocation_id TEXT NOT NULL,
    delivery_id TEXT NOT NULL,
    role TEXT NOT NULL,
    observed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS watch_cursors (
    consumer_id TEXT PRIMARY KEY,
    target TEXT NOT NULL,
    source_id TEXT NOT NULL,
    cursor TEXT NOT NULL,
    health TEXT NOT NULL,
    available INTEGER NOT NULL CHECK(available IN (0, 1)),
    semantic_fingerprint TEXT NOT NULL,
    gap_reason TEXT,
    ticks INTEGER NOT NULL,
    observed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS watch_events (
    event_id TEXT PRIMARY KEY,
    consumer_id TEXT NOT NULL,
    target TEXT NOT NULL,
    source_id TEXT NOT NULL,
    consumer_generation INTEGER NOT NULL,
    work_generation INTEGER NOT NULL,
    semantic_fingerprint TEXT NOT NULL,
    state TEXT NOT NULL,
    evidence_references TEXT NOT NULL,
    interpretation_state TEXT NOT NULL CHECK(interpretation_state IN
        ('requested', 'unavailable', 'failed')),
    created_at TEXT NOT NULL,
    UNIQUE(consumer_id, semantic_fingerprint)
);
CREATE TABLE IF NOT EXISTS watch_notification_intents (
    notification_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    target TEXT NOT NULL,
    source_id TEXT NOT NULL,
    consumer_id TEXT NOT NULL,
    work_generation INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('pending', 'delivered', 'failed',
        'unknown', 'unavailable')),
    message TEXT NOT NULL,
    attempts INTEGER NOT NULL,
    evidence TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
""" + ACTION_SCHEMA


@dataclass(frozen=True)
class ReceiptStoreRead:
    """A bounded read result that never rewrites or initializes a store."""

    available: bool
    unavailable_reason: str | None
    receipts: tuple[Receipt, ...]


def connect(path: str | Path) -> sqlite3.Connection:
    location = Path(path)
    parent = location.parent
    parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(location)
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.executescript(_SCHEMA)
    if connection.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 0:
        connection.execute("INSERT INTO schema_version (version) VALUES (?)", (SCHEMA_VERSION,))
    connection.commit()
    return connection


def connect_readonly(path: str | Path) -> sqlite3.Connection:
    """Open an existing journal without creating or migrating it."""
    location = Path(path)
    if not location.is_file():
        raise FileNotFoundError(f"no attestation journal at {location}")
    connection = sqlite3.connect(f"{location.resolve().as_uri()}?mode=ro", uri=True)
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA query_only = ON")
    return connection


def journal_path() -> Path:
    return resolve_env_path(ERGANE_JOURNAL_PATH_ENV, FACTORY_JOURNAL_PATH_ENV, DEFAULT_JOURNAL_PATH)


def _selection_json(value: RungSelection) -> str:
    return json.dumps(
        {
            "persona": value.persona,
            "runner": value.runner,
            "route": value.route,
            "model_aliases": list(value.model_aliases),
            "reason": value.reason,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _selection(value: str) -> RungSelection:
    data = json.loads(value)
    return RungSelection(
        persona=data["persona"],
        runner=data["runner"],
        route=data["route"],
        model_aliases=tuple(data["model_aliases"]),
        reason=data["reason"],
    )


def record_launch(path: str | Path, record: LaunchRecord) -> LaunchRecord:
    """Insert one invocation or refuse an identity conflict across retries."""
    if not record.invocation_id:
        raise ValueError("launch identity is absent")
    with closing(connect(path)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT * FROM launches WHERE invocation_id = ?",
            (record.invocation_id,),
        ).fetchone()
        if row is not None:
            previous = _launch_from_row(row)
            incoming = _launch_values(record)
            stored = _launch_values(previous)
            conflicts = [
                name
                for name in _FROZEN_LAUNCH_FIELDS
                if _canonical(incoming[name]) != _canonical(stored[name])
            ]
            if conflicts:
                raise ValueError(
                    "launch identity conflict for "
                    f"{record.invocation_id}: {', '.join(conflicts)}"
                )
            connection.commit()
            return previous
        values = {
            **{field.name: getattr(record, field.name) for field in record.__dataclass_fields__.values()},
            "actual_rung": _selection_json(record.actual_rung),
            "ladder": json.dumps([_selection_json(item) for item in record.ladder]),
        }
        columns = tuple(values)
        connection.execute(
            f"INSERT INTO launches ({', '.join(columns)}) VALUES "
            f"({', '.join(':' + name for name in columns)})",
            values,
        )
        connection.commit()
    return record


def _launch_values(record: LaunchRecord) -> dict[str, object]:
    return {
        **{field.name: getattr(record, field.name) for field in record.__dataclass_fields__.values()},
        "actual_rung": _selection_json(record.actual_rung),
        "ladder": json.dumps([_selection_json(item) for item in record.ladder]),
    }


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _launch_from_row(row: sqlite3.Row) -> LaunchRecord:
    return _launch_from_values(dict(row))


def _launch_from_values(data: dict[str, object]) -> LaunchRecord:
    data["actual_rung"] = _selection(data.pop("actual_rung"))
    data["ladder"] = tuple(_selection(item) for item in json.loads(data.pop("ladder")))
    return LaunchRecord(**data)


def link_usage(path: str | Path, invocation_id: str, usage_id: int | None) -> None:
    """Attach one usage to an existing launch; never erase or move its link."""
    with closing(connect(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        previous = connection.execute(
            "SELECT usage_id FROM launches WHERE invocation_id = ?",
            (invocation_id,),
        ).fetchone()
        if previous is None:
            connection.commit()
            return
        if previous[0] is not None:
            if usage_id is None or usage_id == previous[0]:
                connection.commit()
                return
            raise ValueError(
                f"usage link conflict for {invocation_id}: "
                f"{previous[0]} is already linked"
            )
        connection.execute(
            "UPDATE launches SET usage_id = ? WHERE invocation_id = ?",
            (usage_id, invocation_id),
        )
        connection.commit()


def set_launch_outcome(
    path: str | Path, invocation_id: str, outcome: str, reason: str | None
) -> None:
    """Record one ending and never erase an already known ending detail."""
    with closing(connect(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        previous = connection.execute(
            "SELECT outcome, outcome_reason FROM launches WHERE invocation_id = ?",
            (invocation_id,),
        ).fetchone()
        if previous is None:
            connection.commit()
            return
        if previous[0] is not None:
            if previous[0] != outcome:
                raise ValueError(
                    f"launch outcome conflict for {invocation_id}: "
                    f"{previous[0]} is already recorded"
                )
            if reason is None or previous[1] is not None:
                connection.commit()
                return
            connection.execute(
                "UPDATE launches SET outcome_reason = ? WHERE invocation_id = ?",
                (reason, invocation_id),
            )
            connection.commit()
            return
        connection.execute(
            "UPDATE launches SET outcome = ?, outcome_reason = ? WHERE invocation_id = ?",
            (outcome, reason, invocation_id),
        )
        connection.commit()


def read_launches(path: str | Path) -> tuple[LaunchRecord, ...]:
    try:
        with closing(connect_readonly(path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM launches ORDER BY launch_ordinal, invocation_id"
            ).fetchall()
            columns = [
                item[0]
                for item in connection.execute("SELECT * FROM launches LIMIT 0").description
            ]
    except FileNotFoundError:
        return ()
    records = [
        _launch_from_values(dict(zip(columns, values)))
        for values in rows
    ]
    return tuple(records)


def latest_launch(
    path: str | Path, target: str, epic_id: str, node_id: str
) -> LaunchRecord | None:
    """Return the subject's launch the journal recorded last, or None.

    `launch_ordinal` restarts in every epic run, so it cannot order a
    relaunched subject; journal row order can.
    """
    try:
        with closing(connect_readonly(path)) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT * FROM launches"
                " WHERE target = ? AND epic_id = ? AND node_id = ?"
                " ORDER BY rowid DESC LIMIT 1",
                (target, epic_id, node_id),
            ).fetchone()
    except FileNotFoundError:
        return None
    return None if row is None else _launch_from_row(row)


def record_readiness_receipt(path: str | Path, record: Receipt) -> Receipt:
    """Append one immutable execution receipt to the existing launch journal."""

    if record.scope != "execution" or record.execution is None:
        raise ValueError("only execution scope may be recorded to a launch journal")
    payload = receipt_payload_bytes(record).decode("utf-8")
    identity = (
        record.target.target,
        record.execution.invocation_id,
        record.execution.activity_delivery_id,
        record.runner.role,
    )
    with closing(connect(path)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            "SELECT payload, target, invocation_id, delivery_id, role "
            "FROM readiness_receipts WHERE receipt_id = ?",
            (record.receipt_id,),
        ).fetchone()
        if existing is not None:
            _check_receipt_identity(record.receipt_id, identity, existing)
            if existing["payload"] != payload:
                raise ValueError(f"receipt content conflict for {record.receipt_id}")
            connection.commit()
            return deserialize_receipt(json.loads(existing["payload"]))
        launch = connection.execute(
            "SELECT target, delivery_id FROM launches WHERE invocation_id = ?",
            (record.execution.invocation_id,),
        ).fetchone()
        if launch is None:
            raise ValueError(
                f"no launch invocation {record.execution.invocation_id} for "
                f"{record.receipt_id}"
            )
        if launch["target"] != record.target.target:
            raise ValueError(
                f"launch target conflict for {record.receipt_id}: "
                f"{launch['target']} is already linked"
            )
        if launch["delivery_id"] != record.execution.activity_delivery_id:
            raise ValueError(
                f"launch delivery conflict for {record.receipt_id}: "
                f"{launch['delivery_id']} is already linked"
            )
        connection.execute(
            "INSERT INTO readiness_receipts "
            "(receipt_id, schema_version, payload, target, invocation_id, "
            "delivery_id, role, observed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.receipt_id,
                RECEIPT_SCHEMA_VERSION,
                payload,
                record.target.target,
                record.execution.invocation_id,
                record.execution.activity_delivery_id,
                record.runner.role,
                record.observation_time,
            ),
        )
        connection.commit()
    return record


def _check_receipt_identity(
    receipt_id: str,
    identity: tuple[str, str, str, str],
    existing: sqlite3.Row,
) -> None:
    stored = (
        existing["target"],
        existing["invocation_id"],
        existing["delivery_id"],
        existing["role"],
    )
    if identity != stored:
        labels = ("target", "invocation", "delivery", "role")
        conflicts = [
            label
            for label, before, after in zip(labels, stored, identity)
            if before != after
        ]
        raise ValueError(
            f"receipt identity conflict for {receipt_id}: "
            + ", ".join(
                f"{label} identity conflicts with stored {before}"
                for label, before in zip(labels, stored)
                if label in conflicts
            )
        )


def read_receipt_store(
    path: str | Path,
    *,
    target: str | None = None,
    invocation_id: str | None = None,
    delivery_id: str | None = None,
    role: str | None = None,
) -> ReceiptStoreRead:
    """Read receipts from an existing journal; absent tables are unavailable."""

    location = Path(path)
    if not location.is_file():
        return ReceiptStoreRead(False, f"no attestation journal at {location}", ())
    clauses: list[str] = []
    parameters: list[object] = []
    for name, value in (
        ("target", target),
        ("invocation_id", invocation_id),
        ("delivery_id", delivery_id),
        ("role", role),
    ):
        if value is not None:
            clauses.append(f"{name} = ?")
            parameters.append(value)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    try:
        with closing(connect_readonly(path)) as connection:
            rows = connection.execute(
                "SELECT payload FROM readiness_receipts"
                f"{where} ORDER BY observed_at, receipt_id",
                tuple(parameters),
            ).fetchall()
    except FileNotFoundError:
        return ReceiptStoreRead(False, f"no attestation journal at {location}", ())
    except sqlite3.OperationalError as error:
        if "no such table: readiness_receipts" not in str(error):
            raise
        return ReceiptStoreRead(False, "readiness_receipts table is absent", ())
    receipts = tuple(deserialize_receipt(json.loads(row[0])) for row in rows)
    return ReceiptStoreRead(True, None, receipts)


def record_usage_observation(path: str | Path, record: UsageObservation) -> UsageObservation:
    """Persist one source row without moving its immutable identity."""
    with closing(connect(path)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE")
        values = {
            **{field.name: getattr(record, field.name) for field in record.__dataclass_fields__.values()}
        }
        row = connection.execute(
            "SELECT * FROM usage_observations WHERE source_id = ?",
            (record.source_id,),
        ).fetchone()
        if row is not None:
            previous = UsageObservation(**dict(row))
            if (
                previous.invocation_id != record.invocation_id
                or previous.source != record.source
            ):
                raise ValueError(
                    "usage observation ownership conflict for "
                    f"{record.source_id}"
                )
            conflicts = [
                name
                for name in _OBSERVATION_FACTS
                if getattr(previous, name) is not None
                and getattr(previous, name) != getattr(record, name)
            ]
            if conflicts:
                raise ValueError(
                    "usage observation fact conflict for "
                    f"{record.source_id}: {', '.join(conflicts)}"
                )
            enrichments = {
                name
                for name in _OBSERVATION_FACTS
                if getattr(previous, name) is None
                and getattr(record, name) is not None
            }
            if not enrichments:
                connection.commit()
                return previous
            columns = tuple(name for name in values if name != "id")
            connection.execute(
                f"INSERT INTO usage_observations ({', '.join(columns)}) VALUES "
                f"({', '.join(':' + name for name in columns)}) "
                "ON CONFLICT(source_id) DO UPDATE SET "
                + ", ".join(
                    f"{name} = excluded.{name}"
                    for name in columns
                    if name in enrichments
                ),
                values,
            )
            row = connection.execute(
                "SELECT * FROM usage_observations WHERE source_id = ?",
                (record.source_id,),
            ).fetchone()
            connection.commit()
            return UsageObservation(**dict(row))
        columns = tuple(name for name in values if name != "id")
        connection.execute(
            f"INSERT INTO usage_observations ({', '.join(columns)}) VALUES "
            f"({', '.join(':' + name for name in columns)})",
            values,
        )
        row = connection.execute(
            "SELECT * FROM usage_observations WHERE source_id = ?",
            (record.source_id,),
        ).fetchone()
        connection.commit()
    return UsageObservation(**{**values, "id": row[0]})


def read_usage_observations(path: str | Path) -> tuple[UsageObservation, ...]:
    try:
        with closing(connect_readonly(path)) as connection:
            rows = connection.execute("SELECT * FROM usage_observations ORDER BY id").fetchall()
            columns = [
                item[0]
                for item in connection.execute(
                    "SELECT * FROM usage_observations LIMIT 0"
                ).description
            ]
    except FileNotFoundError:
        return ()
    return tuple(UsageObservation(**dict(zip(columns, row))) for row in rows)


def _record(path: str | Path, record: object, evidence_id: str) -> None:
    with closing(connect(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "INSERT INTO evidence_records (evidence_id, payload) VALUES (?, ?)"
            " ON CONFLICT(evidence_id) DO UPDATE SET payload = excluded.payload",
            (evidence_id, json.dumps(asdict(record), sort_keys=True, separators=(",", ":"))),
        )
        connection.commit()


def _decode(payload: str, model: type[JudgeEvaluationRecord | AttemptGitEvidence]) -> JudgeEvaluationRecord | AttemptGitEvidence:
    data = json.loads(payload)
    nested_values = ("deliveries",) if model is JudgeEvaluationRecord else ("attempted_files", "verified_files")
    for nested in nested_values:
        model_item = JudgeDelivery if nested == "deliveries" else GitFileChange
        data[nested] = tuple(model_item(**item) for item in data[nested])
    if model is AttemptGitEvidence:
        data["tests_executed"] = tuple(data["tests_executed"])
    return model(**data)


def _read(path: str | Path, model: type[JudgeEvaluationRecord | AttemptGitEvidence]) -> tuple:
    try:
        with closing(connect_readonly(path)) as connection:
            rows = connection.execute("SELECT payload FROM evidence_records ORDER BY evidence_id")
            return tuple(
                _decode(row[0], model)
                for row in rows
                if (model is JudgeEvaluationRecord) == ('"deliveries"' in row[0])
            )
    except FileNotFoundError:
        return ()


def record_scoring_evaluation(
    path: str | Path, record: JudgeEvaluationRecord
) -> JudgeEvaluationRecord:
    _record(path, record, record.evaluation_id)
    return record


def read_scoring_evaluations(path: str | Path) -> tuple[JudgeEvaluationRecord, ...]:
    return tuple(sorted(_read(path, JudgeEvaluationRecord), key=lambda item: (item.scoring_call_ordinal, item.evaluation_id)))


def record_attempt_evidence(
    path: str | Path, record: AttemptGitEvidence
) -> AttemptGitEvidence:
    _record(path, record, record.evidence_id)
    return record


def read_attempt_evidence(path: str | Path) -> tuple[AttemptGitEvidence, ...]:
    return tuple(_read(path, AttemptGitEvidence))


def record_packet_evidence(path: str | Path, record: PacketEvidence) -> PacketEvidence:
    _record(path, record, record.evidence_id); return record


def read_packet_evidence(path: str | Path, evidence_id: str) -> PacketEvidence | None:
    with closing(connect_readonly(path)) as connection:
        row = connection.execute("SELECT payload FROM evidence_records WHERE evidence_id = ?", (evidence_id,)).fetchone()
    if row is None:
        return None
    data = json.loads(row[0])
    return PacketEvidence(**{**data, "files": tuple(PacketFile(**item) for item in data["files"])})


def record_packet_intent(path: str | Path, record: PacketRecord) -> PacketRecord:
    columns = tuple(field.name for field in fields(PacketRecord))
    values = tuple(getattr(record, column) for column in columns)
    with closing(connect(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        placeholders = ", ".join("?" for _ in columns)
        updates = ", ".join(f"{column} = excluded.{column}" for column in ("status", "reason", "error"))
        connection.execute(f"INSERT INTO packet_records ({', '.join(columns)}) VALUES ({placeholders}) ON CONFLICT(packet_id) DO UPDATE SET {updates} WHERE packet_records.status != 'completed'", values)
        connection.commit()
    return read_packet(path, record.packet_id)


def mark_packet_failed(path: str | Path, packet_id: str, error: str) -> PacketRecord | None:
    return _update_packet(path, packet_id, "UPDATE packet_records SET status = 'failed', error = ? WHERE packet_id = ? AND status != 'completed'", (error, packet_id))


def complete_packet(path: str | Path, packet_id: str, *, revision: str, archive_path: str) -> PacketRecord | None:
    return _update_packet(path, packet_id, "UPDATE packet_records SET status = 'completed', revision = ?, archive_path = ?, error = NULL WHERE packet_id = ? AND status != 'completed'", (revision, archive_path, packet_id))


def _update_packet(path: str | Path, packet_id: str, statement: str, parameters: tuple[object, ...]) -> PacketRecord | None:
    with closing(connect(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE"); connection.execute(statement, parameters); connection.commit()
    return read_packet(path, packet_id)


def read_packet(path: str | Path, packet_id: str) -> PacketRecord | None:
    return next((record for record in read_packets(path) if record.packet_id == packet_id), None)


def read_packets(path: str | Path) -> tuple[PacketRecord, ...]:
    try:
        with closing(connect_readonly(path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute("SELECT * FROM packet_records ORDER BY packet_id").fetchall()
    except FileNotFoundError:
        return ()
    return tuple(PacketRecord(**dict(row)) for row in rows)

"""The SQLite journal for launch identity and lifecycle evidence."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, fields
from pathlib import Path

from factory.attestation.models import (AttemptGitEvidence, GitFileChange, JudgeDelivery, JudgeEvaluationRecord,
    LaunchRecord, PacketEvidence, PacketRecord, RungSelection)
from factory.env import resolve_env_path
from factory.attestation.usage import UsageObservation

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
"""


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
    with connect(path) as connection:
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
    data = dict(row)
    data["actual_rung"] = _selection(data.pop("actual_rung"))
    data["ladder"] = tuple(_selection(item) for item in json.loads(data.pop("ladder")))
    return LaunchRecord(**data)


def link_usage(path: str | Path, invocation_id: str, usage_id: int | None) -> None:
    """Attach one usage to an existing launch; never erase or move its link."""
    with connect(path) as connection:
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
    with connect(path) as connection:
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
    records = []
    for values in rows:
        data = dict(zip(columns, values))
        data["actual_rung"] = _selection(data.pop("actual_rung"))
        data["ladder"] = tuple(_selection(item) for item in json.loads(data.pop("ladder")))
        records.append(LaunchRecord(**data))
    return tuple(records)


def record_usage_observation(path: str | Path, record: UsageObservation) -> UsageObservation:
    """Persist one source row without moving its immutable identity."""
    with connect(path) as connection:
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
    with connect(path) as connection:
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


def record_packet_intent(path: str | Path, record: PacketRecord) -> PacketRecord:
    columns = tuple(field.name for field in fields(PacketRecord))
    values = tuple(getattr(record, column) for column in columns)
    with connect(path) as connection:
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
    with connect(path) as connection:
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

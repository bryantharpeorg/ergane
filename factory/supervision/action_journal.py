"""Persistence for one durable, exact supervision action identity."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ACTION_SCHEMA_VERSION = 1
MAX_RECORD_BYTES = 64 * 1024
ACTION_STATES = frozenset(
    {
        "recorded",
        "authorized",
        "started",
        "completed",
        "failed",
        "outcome_unknown",
        "confirmed_not_started",
    }
)

_INTENT_FIELDS = (
    "effect_id",
    "target",
    "host_id",
    "batch_id",
    "mandate_generation",
    "owner_generation",
    "consumer_id",
    "consumer_generation",
    "work_generation",
    "request_id",
    "action_kind",
)
@dataclass(frozen=True)
class ActionIntent:
    """The exact effect requested; redacted typed parameters carry no code."""

    effect_id: str
    target: str
    host_id: str
    batch_id: str
    mandate_generation: int
    owner_generation: int
    consumer_id: str
    consumer_generation: int
    work_generation: int
    request_id: str
    action_kind: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ActionAuthorization:
    """The owner's current authorization for one exact effect identity."""

    authorization_id: str
    authorized: bool
    target: str
    host_id: str
    batch_id: str
    mandate_generation: int
    owner_generation: int
    consumer_id: str
    consumer_generation: int
    work_generation: int
    request_id: str
    action_kind: str


@dataclass(frozen=True)
class EffectResult:
    """One observed result; an uncertain provider answer is never completed."""

    effect_id: str
    state: str
    reason: str
    evidence: dict[str, Any]


@dataclass(frozen=True)
class StoredOutcome:
    """An immutable append-only outcome row."""

    effect_id: str
    ordinal: int
    state: str
    reason: str
    evidence: dict[str, Any]


@dataclass(frozen=True)
class ActionRecord:
    """The durable intent, authorization and evidence retained for one effect."""

    intent: ActionIntent
    authorization: ActionAuthorization
    outcomes: tuple[StoredOutcome, ...]


@dataclass(frozen=True)
class ActionJournalRead:
    """A non-creating status read; a gap is named rather than synthesized."""

    available: bool
    unavailable_reason: str | None
    intent: ActionIntent | None
    authorization: ActionAuthorization | None
    outcomes: tuple[StoredOutcome, ...]

    def assert_available(self) -> ActionRecord:
        if not self.available or self.intent is None or self.authorization is None:
            raise ValueError(self.unavailable_reason or "action journal read is unavailable")
        return ActionRecord(self.intent, self.authorization, self.outcomes)


ACTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS operator_intents (
    effect_id TEXT PRIMARY KEY,
    schema_version INTEGER NOT NULL CHECK(schema_version = 1),
    target TEXT NOT NULL,
    host_id TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    mandate_generation INTEGER NOT NULL,
    owner_generation INTEGER NOT NULL,
    consumer_id TEXT NOT NULL,
    consumer_generation INTEGER NOT NULL,
    work_generation INTEGER NOT NULL,
    request_id TEXT NOT NULL,
    action_kind TEXT NOT NULL,
    parameters_json TEXT NOT NULL,
    authorization_id TEXT NOT NULL,
    authorization_authorized INTEGER NOT NULL CHECK(authorization_authorized IN (0, 1)),
    UNIQUE(target, host_id, batch_id, mandate_generation, consumer_id,
        consumer_generation, work_generation, request_id)
);
CREATE TABLE IF NOT EXISTS operator_outcomes (
    effect_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('recorded', 'authorized', 'started',
        'completed', 'failed', 'outcome_unknown', 'confirmed_not_started')),
    reason TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    PRIMARY KEY(effect_id, ordinal)
);
CREATE INDEX IF NOT EXISTS idx_operator_outcomes_effect ON operator_outcomes (effect_id, ordinal);
"""


class ActionJournalConflict(Exception):
    """A durable action identity collided and cannot be mutated."""


def _check_item(item: object, name: str) -> None:
    if item is None or isinstance(item, (str, int, float, bool)):
        if isinstance(item, str):
            if "\x00" in item:
                raise ValueError(f"{name} contains an invalid string")
            lowered = item.lower()
            if any(marker in lowered for marker in ("bearer ", "sk-", "password=", "token=")):
                raise ValueError(f"{name} contains credential-bearing text")
        return
    if isinstance(item, list):
        if len(item) > 256:
            raise ValueError(f"{name} list exceeds 256 items")
        for child in item:
            _check_item(child, name)
        return
    if isinstance(item, dict):
        if len(item) > 256:
            raise ValueError(f"{name} mapping exceeds 256 entries")
        for child_key, child in item.items():
            if not isinstance(child_key, str):
                raise ValueError(f"{name} keys must be strings")
            _check_item(child, name)
        return
    raise ValueError(f"{name} has an unsupported type {type(item).__name__}")


def _redacted_mapping(value: object, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a redacted typed mapping")
    for key, item in value.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"{name} keys must be non-empty strings")
        lowered = key.lower()
        if any(marker in lowered for marker in ("authorization", "bearer", "password", "api_key", "apikey", "secret", "token")):
            raise ValueError(f"{name} key {key} is a credential field")
        _check_item(item, name)
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    if len(encoded) > MAX_RECORD_BYTES:
        raise ValueError(f"{name} exceeds the 64 KiB bound")
    return value


def _validate_text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be non-empty text")
    if "\x00" in value:
        raise ValueError(f"{name} contains an invalid character")
    return value


def _validate_effect_state(state: object, name: str = "state") -> str:
    if state not in ACTION_STATES:
        raise ValueError(f"unknown effect {name} {state!r}")
    return state


def _identity_matches(intent: ActionIntent, authorization: ActionAuthorization) -> bool:
    return all(getattr(intent, name) == getattr(authorization, name) for name in _INTENT_FIELDS[1:])


def _validate_intent(intent: ActionIntent) -> ActionIntent:
    if not isinstance(intent, ActionIntent):
        raise ValueError("intent is not an ActionIntent")
    for name in _INTENT_FIELDS:
        value = getattr(intent, name)
        if isinstance(value, int) and not isinstance(value, bool):
            if value < 0:
                raise ValueError(f"intent {name} must not be negative")
        else:
            _validate_text(value, f"intent {name}")
    return ActionIntent(
        effect_id=intent.effect_id,
        target=intent.target,
        host_id=intent.host_id,
        batch_id=intent.batch_id,
        mandate_generation=intent.mandate_generation,
        owner_generation=intent.owner_generation,
        consumer_id=intent.consumer_id,
        consumer_generation=intent.consumer_generation,
        work_generation=intent.work_generation,
        request_id=intent.request_id,
        action_kind=intent.action_kind,
        parameters=_redacted_mapping(intent.parameters, "intent parameters"),
    )


def _check_authorization(intent: ActionIntent, authorization: ActionAuthorization) -> None:
    if not isinstance(authorization, ActionAuthorization):
        raise ValueError("authorization is not an ActionAuthorization")
    if not authorization.authorized:
        raise ValueError("request is not authorized")
    if intent.target != authorization.target:
        raise ValueError("target identity does not match current authorization")
    if intent.host_id != authorization.host_id:
        raise ValueError("host identity does not match current authorization")
    if intent.batch_id != authorization.batch_id:
        raise ValueError("batch identity does not match current authorization")
    if intent.mandate_generation != authorization.mandate_generation:
        raise ValueError("stale authority: mandate generation does not match")
    if intent.owner_generation != authorization.owner_generation:
        raise ValueError("stale authority: owner generation does not match")
    if intent.consumer_id != authorization.consumer_id:
        raise ValueError("consumer identity does not match current authorization")
    if intent.consumer_generation != authorization.consumer_generation:
        raise ValueError("consumer generation does not match current authorization")
    if intent.work_generation != authorization.work_generation:
        raise ValueError("work generation does not match current authorization")
    if intent.request_id != authorization.request_id:
        raise ValueError("request identity does not match current authorization")
    if intent.action_kind != authorization.action_kind:
        raise ValueError("action kind does not match current authorization")


def record_intent(
    path: str | Path,
    intent: ActionIntent,
    authorization: ActionAuthorization,
) -> ActionRecord:
    """Durably record the exact intent before any effect is issued."""

    _validate_intent(intent)
    _check_authorization(intent, authorization)
    parameters_json = json.dumps(intent.parameters, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.executescript(ACTION_SCHEMA)
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute(
            "SELECT * FROM operator_intents WHERE effect_id = ?", (intent.effect_id,)
        ).fetchone()
        columns = [item[0] for item in connection.execute(
            "SELECT * FROM operator_intents LIMIT 0"
        ).description]
        if existing is not None:
            stored = _stored_intent(dict(zip(columns, existing)))
            if stored != intent or stored.effect_id != intent.effect_id:
                raise ActionJournalConflict(f"effect identity conflict for {intent.effect_id}")
            outcomes = _outcomes(connection, intent.effect_id)
            return ActionRecord(stored, _stored_authorization(dict(zip(columns, existing))), outcomes)
        request_existing = connection.execute(
            "SELECT effect_id FROM operator_intents WHERE target = ? AND host_id = ? AND "
            "batch_id = ? AND mandate_generation = ? AND consumer_id = ? AND "
            "consumer_generation = ? AND work_generation = ? AND request_id = ?",
            (
                intent.target,
                intent.host_id,
                intent.batch_id,
                intent.mandate_generation,
                intent.consumer_id,
                intent.consumer_generation,
                intent.work_generation,
                intent.request_id,
            ),
        ).fetchone()
        if request_existing is not None:
            raise ActionJournalConflict(
                f"effect identity conflict for {intent.effect_id}: request already "
                f"belongs to effect {request_existing[0]}"
            )
        connection.execute(
            "INSERT INTO operator_intents (effect_id, schema_version, target, host_id, "
            "batch_id, mandate_generation, owner_generation, consumer_id, "
            "consumer_generation, work_generation, request_id, action_kind, "
            "parameters_json, authorization_id, authorization_authorized) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                intent.effect_id,
                ACTION_SCHEMA_VERSION,
                intent.target,
                intent.host_id,
                intent.batch_id,
                intent.mandate_generation,
                intent.owner_generation,
                intent.consumer_id,
                intent.consumer_generation,
                intent.work_generation,
                intent.request_id,
                intent.action_kind,
                parameters_json,
                authorization.authorization_id,
                int(authorization.authorized),
            ),
        )
        _record_outcome_row(connection, EffectResult(intent.effect_id, "recorded", "intent durably recorded", {}))
        connection.commit()
    return read_effect(path, intent.effect_id).assert_available()


def record_outcome(path: str | Path, outcome: EffectResult) -> StoredOutcome:
    """Append one immutable result; never overwrite or invent an outcome."""

    if not outcome.effect_id:
        raise ValueError("outcome effect_id must be non-empty")
    _validate_effect_state(outcome.state)
    _validate_text(outcome.reason, "outcome reason")
    _redacted_mapping(outcome.evidence, "outcome evidence")
    with sqlite3.connect(path) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.executescript(ACTION_SCHEMA)
        connection.execute("BEGIN IMMEDIATE")
        return _record_outcome_row(connection, outcome, commit=True)


def _record_outcome_row(
    connection: sqlite3.Connection, outcome: EffectResult, *, commit: bool = False
) -> StoredOutcome:
    next_ordinal = connection.execute(
        "SELECT COALESCE(MAX(ordinal), 0) + 1 FROM operator_outcomes WHERE effect_id = ?",
        (outcome.effect_id,),
    ).fetchone()[0]
    evidence_json = json.dumps(outcome.evidence, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if len(evidence_json.encode()) > MAX_RECORD_BYTES:
        raise ValueError("outcome evidence exceeds the 64 KiB bound")
    connection.execute(
        "INSERT INTO operator_outcomes (effect_id, ordinal, state, reason, evidence_json) "
        "VALUES (?, ?, ?, ?, ?)",
        (outcome.effect_id, next_ordinal, outcome.state, outcome.reason, evidence_json),
    )
    if commit:
        connection.commit()
    return StoredOutcome(outcome.effect_id, next_ordinal, outcome.state, outcome.reason, outcome.evidence)


def _outcomes(connection: sqlite3.Connection, effect_id: str) -> tuple[StoredOutcome, ...]:
    rows = connection.execute(
        "SELECT effect_id, ordinal, state, reason, evidence_json FROM operator_outcomes "
        "WHERE effect_id = ? ORDER BY ordinal",
        (effect_id,),
    ).fetchall()
    return tuple(
        StoredOutcome(effect_id, ordinal, state, reason, json.loads(evidence_json))
        for effect_id, ordinal, state, reason, evidence_json in rows
    )


def _stored_intent(row: dict[str, Any]) -> ActionIntent:
    return ActionIntent(
        effect_id=row["effect_id"],
        target=row["target"],
        host_id=row["host_id"],
        batch_id=row["batch_id"],
        mandate_generation=row["mandate_generation"],
        owner_generation=row["owner_generation"],
        consumer_id=row["consumer_id"],
        consumer_generation=row["consumer_generation"],
        work_generation=row["work_generation"],
        request_id=row["request_id"],
        action_kind=row["action_kind"],
        parameters=json.loads(row["parameters_json"]),
    )


def _stored_authorization(row: dict[str, Any]) -> ActionAuthorization:
    return ActionAuthorization(
        authorization_id=row["authorization_id"],
        authorized=bool(row["authorization_authorized"]),
        target=row["target"],
        host_id=row["host_id"],
        batch_id=row["batch_id"],
        mandate_generation=row["mandate_generation"],
        owner_generation=row["owner_generation"],
        consumer_id=row["consumer_id"],
        consumer_generation=row["consumer_generation"],
        work_generation=row["work_generation"],
        request_id=row["request_id"],
        action_kind=row["action_kind"],
    )


def read_effect(path: str | Path, effect_id: str) -> ActionJournalRead:
    """Read one existing effect without creating or migrating the journal."""

    location = Path(path)
    if not location.is_file():
        return ActionJournalRead(False, f"no attestation journal at {location}", None, None, ())
    try:
        with closing(sqlite3.connect(f"{location.resolve().as_uri()}?mode=ro", uri=True)) as connection:
            connection.execute("PRAGMA query_only = ON")
            connection.execute("PRAGMA busy_timeout = 5000")
            for table in ("operator_intents", "operator_outcomes"):
                exists = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
                ).fetchone()
                if exists is None:
                    return ActionJournalRead(False, f"{table} table is absent", None, None, ())
            connection.row_factory = sqlite3.Row
            intent_row = connection.execute(
                "SELECT * FROM operator_intents WHERE effect_id = ?", (effect_id,)
            ).fetchone()
            if intent_row is None:
                return ActionJournalRead(
                    False, f"effect {effect_id} is absent", None, None, ()
                )
            columns = [item[0] for item in connection.execute(
                "SELECT * FROM operator_intents LIMIT 0"
            ).description]
            intent = _stored_intent(dict(zip(columns, intent_row)))
            authorization = _stored_authorization(dict(zip(columns, intent_row)))
            outcome_rows = connection.execute(
                "SELECT effect_id, ordinal, state, reason, evidence_json FROM operator_outcomes "
                "WHERE effect_id = ? ORDER BY ordinal",
                (effect_id,),
            ).fetchall()
            outcomes = tuple(
                StoredOutcome(effect_id, ordinal, state, reason, json.loads(evidence_json))
                for effect_id, ordinal, state, reason, evidence_json in outcome_rows
            )
            return ActionJournalRead(True, None, intent, authorization, outcomes)
    except FileNotFoundError as error:
        return ActionJournalRead(False, str(error), None, None, ())
    except sqlite3.OperationalError as error:
        return ActionJournalRead(False, f"action journal read failed: {error}", None, None, ())

"""Bounded, deterministic supervision observation and notification."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from abc import ABC, abstractmethod
from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

from factory.attestation.journal import connect, connect_readonly


WATCH_SCHEMA_VERSION = 1
MAX_OBSERVATION_ENVELOPES = 256
MAX_OBSERVATION_BYTES = 256 * 1024
MAX_READ_SECONDS = 5
DEFAULT_RECONCILIATION_INTERVAL_S = 30
MAX_TEXT_BYTES = 512
MAX_EVIDENCE_REFERENCES = 64
MAX_RECORD_BYTES = 64 * 1024
_STATE_KEYS = frozenset(
    {"status", "urgency", "decision", "failure", "completion", "health", "error"}
)
_STATE_VALUES = frozenset({"delivered", "failed", "unknown", "unavailable", "pending"})
_CREDENTIAL_MARKERS = (
    "authorization",
    "bearer",
    "password",
    "api_key",
    "apikey",
    "secret",
    "token",
    "prompt",
)


@dataclass(frozen=True)
class ObservationEnvelope:
    schema_version: int
    source_id: str
    cursor: str
    target: str
    consumer_id: str
    consumer_generation: int
    work_generation: int
    state: dict[str, Any]
    evidence_references: tuple[str, ...]
    available: bool = True
    gap_reason: str | None = None


@dataclass(frozen=True)
class ObservationRequest:
    source_id: str
    cursor: str
    max_envelopes: int = MAX_OBSERVATION_ENVELOPES
    max_bytes: int = MAX_OBSERVATION_BYTES
    deadline_seconds: int = MAX_READ_SECONDS


@dataclass(frozen=True)
class ObservationPage:
    envelopes: tuple[ObservationEnvelope, ...]
    next_cursor: str
    exhausted: bool
    available: bool = True
    gap_reason: str | None = None
    elapsed_seconds: int | None = None


class ObservationSource(ABC):
    source_id: str
    initial_cursor: str = ""
    target: str = "org/repo"

    @abstractmethod
    async def read(self, request: ObservationRequest) -> ObservationPage:
        raise NotImplementedError


@dataclass(frozen=True)
class CursorState:
    consumer_id: str
    target: str
    source_id: str
    cursor: str
    health: str
    available: bool
    semantic_fingerprint: str
    gap_reason: str | None
    ticks: int
    observed_at: str


@dataclass(frozen=True)
class StoredWatchEvent:
    event_id: str
    consumer_id: str
    target: str
    source_id: str
    consumer_generation: int
    work_generation: int
    semantic_fingerprint: str
    state: dict[str, Any]
    evidence_references: tuple[str, ...]
    interpretation_state: str
    created_at: str


@dataclass(frozen=True)
class NotificationIntent:
    notification_id: str
    event_id: str
    target: str
    source_id: str
    consumer_id: str
    work_generation: int
    state: str
    message: str
    attempts: int
    evidence: dict[str, Any]
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class CursorRead:
    available: bool
    unavailable_reason: str | None
    record: CursorState | None

    def assert_available(self) -> CursorState:
        if not self.available or self.record is None:
            raise ValueError(self.unavailable_reason or "watch cursor read is unavailable")
        return self.record


@dataclass(frozen=True)
class WatchEventRead:
    available: bool
    unavailable_reason: str | None
    event: StoredWatchEvent | None


@dataclass(frozen=True)
class NotificationIntentRead:
    available: bool
    unavailable_reason: str | None
    intent: NotificationIntent | None

    def assert_available(self) -> NotificationIntent:
        if not self.available or self.intent is None:
            raise ValueError(self.unavailable_reason or "notification intent read is unavailable")
        return self.intent


@dataclass(frozen=True)
class TickResult:
    cursor: CursorState
    health: str
    event_count: int
    interpretation_count: int
    notification_count: int
    duplicate_count: int


def initialize_watch_store(path: str | Path) -> None:
    location = Path(path)
    location.parent.mkdir(parents=True, exist_ok=True)
    with connect(location):
        pass


def _text(name: str, value: object) -> str:
    identifier = _identifier(name, value)
    if any(marker in identifier.lower() for marker in _CREDENTIAL_MARKERS):
        raise ValueError(f"{name} contains redacted or credential-bearing text")
    return identifier


def _identifier(name: str, value: object, limit: int = MAX_TEXT_BYTES) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be non-empty text")
    if len(value.encode("utf-8")) > limit or "\x00" in value:
        raise ValueError(f"{name} exceeds the {limit} byte bound")
    return value


def _cursor(name: str, value: object) -> str:
    if value in (None, ""):
        return ""
    return _identifier(name, value)


def _nonnegative(name: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")
    return value


def _compact(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(value: object) -> str:
    return hashlib.sha256(_compact(value).encode("utf-8")).hexdigest()


def _validate_state(state: object, name: str = "observation state") -> dict[str, Any]:
    if not isinstance(state, dict) or not state:
        raise ValueError(f"{name} must be a non-empty allowlisted mapping")
    unknown = set(state) - _STATE_KEYS
    if unknown:
        raise ValueError(f"{name} has keys outside the allowlist: {sorted(unknown)}")
    for key, value in state.items():
        if not isinstance(value, (str, int, bool)):
            raise ValueError(f"{name} key {key} has an unsupported value")
        if isinstance(value, str):
            _identifier(f"{name} key {key}", value)
    if len(_compact(state).encode("utf-8")) > MAX_OBSERVATION_BYTES:
        raise ValueError(f"{name} exceeds the {MAX_OBSERVATION_BYTES} byte bound")
    return dict(state)


def semantic_fingerprint(state: dict[str, Any]) -> str:
    """Fingerprint only semantic state; clocks and delivery attempts are excluded."""

    return _hash(state)


def _is_meaningful_transition(envelope: ObservationEnvelope, previous: CursorState | None) -> bool:
    state = envelope.state
    if state.get("status") not in (None, "", "running"):
        return True
    if state.get("urgency") == "high":
        return True
    if state.get("decision") not in (None, "", "none"):
        return True
    if state.get("failure") not in (None, "", "none", False):
        return True
    return state.get("completion") is True


def _validate_envelope(envelope: ObservationEnvelope) -> tuple[ObservationEnvelope, int]:
    if not isinstance(envelope, ObservationEnvelope):
        raise ValueError("observation is not an ObservationEnvelope")
    if envelope.schema_version != WATCH_SCHEMA_VERSION:
        raise ValueError(f"unsupported observation schema {envelope.schema_version}")
    if envelope.available:
        state = _validate_state(envelope.state)
        references = tuple(envelope.evidence_references)
        if len(references) > MAX_EVIDENCE_REFERENCES:
            raise ValueError("more than 64 evidence references")
        for reference in references:
            _text("evidence reference", reference)
    else:
        if not envelope.gap_reason:
            raise ValueError("unavailable observation must name its gap")
        state = {}
        references = ()
    identity = _text("envelope source id", envelope.source_id)
    cursor = _identifier("envelope cursor", envelope.cursor)
    target = _identifier("envelope target", envelope.target)
    consumer = _identifier("envelope consumer id", envelope.consumer_id)
    generation = _nonnegative("consumer generation", envelope.consumer_generation)
    work = _nonnegative("work generation", envelope.work_generation)
    payload = dict(state)
    payload["__identity"] = {
        "source_id": identity,
        "cursor": cursor,
        "target": target,
        "consumer_generation": generation,
        "work_generation": work,
    }
    size = len(_compact(payload).encode("utf-8"))
    if size > MAX_OBSERVATION_BYTES:
        raise ValueError("observation envelope exceeds the 256 KiB bound")
    return (
        replace(
            envelope,
            source_id=identity,
            cursor=cursor,
            target=target,
            consumer_id=consumer,
            consumer_generation=generation,
            work_generation=work,
            state=dict(state),
            evidence_references=references,
        ),
        size,
    )


def _validate_page(
    page: ObservationPage,
    *,
    source_id: str,
    target: str,
    consumer_id: str,
    consumer_generation: int,
    work_generation: int,
) -> tuple[ObservationPage, int]:
    envelopes: list[ObservationEnvelope] = []
    total = 0
    for value in page.envelopes:
        envelope = replace(
            value,
            source_id=source_id or value.source_id,
            target=target or value.target,
            consumer_id=consumer_id or value.consumer_id,
            consumer_generation=consumer_generation or value.consumer_generation,
            work_generation=work_generation or value.work_generation,
        )
        normalized, size = _validate_envelope(envelope)
        envelopes.append(normalized)
        total += size
        if len(envelopes) > MAX_OBSERVATION_ENVELOPES:
            raise ValueError("more than 256 observation envelopes in one read")
        if total > MAX_OBSERVATION_BYTES:
            raise ValueError("observation read exceeds the 256 KiB bound")
    return (
        replace(
            page,
            envelopes=tuple(envelopes),
            next_cursor=_cursor("page cursor", page.next_cursor),
        ),
        total,
    )


def _decode_cursor(row: sqlite3.Row) -> CursorState:
    cursor = CursorState(**row)
    return replace(cursor, available=bool(cursor.available))


def _decode_event(row: sqlite3.Row) -> StoredWatchEvent:
    event = dict(row)
    event["state"] = json.loads(event["state"])
    event["evidence_references"] = tuple(json.loads(event["evidence_references"]))
    return StoredWatchEvent(**event)


def _decode_intent(row: sqlite3.Row) -> NotificationIntent:
    intent = dict(row)
    intent["evidence"] = json.loads(intent["evidence"])
    return NotificationIntent(**intent)


def _read_one(
    path: str | Path,
    table: str,
    query: str,
    params: tuple[object, ...],
) -> tuple[sqlite3.Row | None, str | None]:
    try:
        with closing(connect_readonly(path)) as connection:
            connection.row_factory = sqlite3.Row
            return connection.execute(query, params).fetchone(), None
    except FileNotFoundError as error:
        return None, str(error)
    except sqlite3.OperationalError as error:
        if f"no such table: {table}" not in str(error):
            raise
        return None, f"{table} table is absent"
def read_watch_cursor(path: str | Path, consumer_id: str) -> CursorRead:
    row, unavailable = _read_one(
        path,
        "watch_cursors",
        "SELECT * FROM watch_cursors WHERE consumer_id = ?",
        (consumer_id,),
    )
    if unavailable is not None:
        return CursorRead(False, unavailable, None)
    if row is None:
        return CursorRead(False, f"no watch cursor for {consumer_id}", None)
    return CursorRead(True, None, _decode_cursor(row))


def read_watch_event(path: str | Path, consumer_id: str, event_id: str) -> WatchEventRead:
    row, unavailable = _read_one(
        path,
        "watch_events",
        "SELECT * FROM watch_events WHERE consumer_id = ? AND event_id = ?",
        (consumer_id, event_id),
    )
    if unavailable is not None:
        return WatchEventRead(False, unavailable, None)
    if row is None:
        return WatchEventRead(False, f"no watch event {event_id}", None)
    return WatchEventRead(True, None, _decode_event(row))


def read_watch_events(path: str | Path, consumer_id: str, *, limit: int = 100) -> tuple[StoredWatchEvent, ...]:
    if limit < 1 or limit > 100:
        raise ValueError("watch event page limit must be between 1 and 100")
    try:
        with closing(connect_readonly(path)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                "SELECT * FROM watch_events WHERE consumer_id = ? "
                "ORDER BY created_at, event_id LIMIT ?",
                (consumer_id, limit),
            ).fetchall()
    except FileNotFoundError as error:
        return ()
    except sqlite3.OperationalError as error:
        if "no such table: watch_events" not in str(error):
            raise
        return ()
    return tuple(_decode_event(row) for row in rows)


def read_notification_intent(path: str | Path, event_id: str) -> NotificationIntentRead:
    return _notification_intent_read(
        path,
        "SELECT * FROM watch_notification_intents WHERE event_id = ?",
        (event_id,),
    )


def read_notification_intent_by_id(path: str | Path, notification_id: str) -> NotificationIntentRead:
    return _notification_intent_read(
        path,
        "SELECT * FROM watch_notification_intents WHERE notification_id = ?",
        (notification_id,),
    )


def _notification_intent_read(
    path: str | Path,
    query: str,
    params: tuple[object, ...],
) -> NotificationIntentRead:
    row, unavailable = _read_one(path, "watch_notification_intents", query, params)
    if unavailable is not None:
        return NotificationIntentRead(False, unavailable, None)
    if row is None:
        return NotificationIntentRead(False, f"no notification intent for {params[0]}", None)
    return NotificationIntentRead(True, None, _decode_intent(row))


def _record_cursor(
    path: Path,
    cursor: CursorState,
) -> None:
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        values = asdict(cursor)
        values["available"] = int(cursor.available)
        columns = ", ".join(values)
        updates = ", ".join(f"{column} = excluded.{column}" for column in values if column != "consumer_id")
        connection.execute(
            f"INSERT INTO watch_cursors ({columns}) VALUES ({', '.join('?' for _ in values)}) "
            f"ON CONFLICT(consumer_id) DO UPDATE SET {updates}",
            tuple(values.values()),
        )
        connection.commit()


def _event_identity(
    *,
    target: str,
    source_id: str,
    consumer_id: str,
    consumer_generation: int,
    work_generation: int,
    fingerprint: str,
) -> str:
    identity = [target, source_id, consumer_id, consumer_generation, work_generation, fingerprint]
    return f"watch:event:{_hash(identity)}"


def _store_event(
    path: Path,
    *,
    envelope: ObservationEnvelope,
    fingerprint: str,
    interpretation_state: str,
    observed_at: str,
) -> tuple[StoredWatchEvent, bool]:
    event_id = _event_identity(
        target=envelope.target,
        source_id=envelope.source_id,
        consumer_id=envelope.consumer_id,
        consumer_generation=envelope.consumer_generation,
        work_generation=envelope.work_generation,
        fingerprint=fingerprint,
    )
    payload = json.dumps(asdict(envelope), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if len(payload.encode("utf-8")) > MAX_RECORD_BYTES:
        raise ValueError("redacted watch event exceeds the 64 KiB bound")
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT * FROM watch_events WHERE event_id = ?", (event_id,)).fetchone()
        if row is not None:
            connection.commit()
            return _decode_event(row), False
        try:
            connection.execute(
                "INSERT INTO watch_events (event_id, consumer_id, target, source_id, "
                "consumer_generation, work_generation, semantic_fingerprint, state, "
                "evidence_references, interpretation_state, created_at) VALUES "
                "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event_id,
                    envelope.consumer_id,
                    envelope.target,
                    envelope.source_id,
                    envelope.consumer_generation,
                    envelope.work_generation,
                    fingerprint,
                    _compact(envelope.state),
                    json.dumps(envelope.evidence_references),
                    interpretation_state,
                    observed_at,
                ),
            )
            connection.commit()
        except sqlite3.IntegrityError as error:
            connection.rollback()
            if "UNIQUE(consumer_id, semantic_fingerprint)" not in str(error):
                raise
            row = connection.execute(
                "SELECT * FROM watch_events WHERE consumer_id = ? AND semantic_fingerprint = ?",
                (envelope.consumer_id, fingerprint),
            ).fetchone()
            if row is None:
                raise
            return _decode_event(row), False
    return StoredWatchEvent(
        event_id,
        envelope.consumer_id,
        envelope.target,
        envelope.source_id,
        envelope.consumer_generation,
        envelope.work_generation,
        fingerprint,
        dict(envelope.state),
        envelope.evidence_references,
        interpretation_state,
        observed_at,
    ), True


def _notification_identity(event: StoredWatchEvent) -> str:
    return f"watch:notification:{event.event_id}"


def _record_notification_intent(path: Path, event: StoredWatchEvent) -> NotificationIntent:
    notification_id = _notification_identity(event)
    message = f"supervision transition for {event.consumer_id}: {event.semantic_fingerprint}"
    now = event.created_at
    with connect(path) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT * FROM watch_notification_intents WHERE notification_id = ?",
            (notification_id,),
        ).fetchone()
        if row is not None:
            connection.commit()
            return _decode_intent(row)
        connection.execute(
            "INSERT INTO watch_notification_intents (notification_id, event_id, target, "
            "source_id, consumer_id, work_generation, state, message, attempts, evidence, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, 0, ?, ?, ?)",
            (
                notification_id,
                event.event_id,
                event.target,
                event.source_id,
                event.consumer_id,
                event.work_generation,
                message,
                json.dumps({"reason": "intent persisted before delivery"}, sort_keys=True),
                now,
                now,
            ),
        )
        connection.commit()
        row = connection.execute(
            "SELECT * FROM watch_notification_intents WHERE notification_id = ?",
            (notification_id,),
        ).fetchone()
        return _decode_intent(row)


def _record_delivery(path: Path, intent: NotificationIntent, state: str, evidence: dict[str, Any]) -> NotificationIntent:
    if state not in _STATE_VALUES:
        raise ValueError(f"unknown delivery state {state!r}")
    encoded = json.dumps(evidence, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if len(encoded.encode("utf-8")) > MAX_RECORD_BYTES:
        raise ValueError("redacted delivery evidence exceeds the 64 KiB bound")
    with connect(path) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("BEGIN IMMEDIATE")
        query = "SELECT * FROM watch_notification_intents WHERE notification_id = ?"
        row = connection.execute(query, (intent.notification_id,)).fetchone()
        if row is None:
            raise ValueError(f"notification intent {intent.notification_id} is absent")
        attempts = int(row["attempts"]) + (0 if state == "unavailable" else 1)
        connection.execute(
            "UPDATE watch_notification_intents SET state = ?, attempts = ?, evidence = ?, "
            "updated_at = ? WHERE notification_id = ?",
            (state, attempts, encoded, intent.updated_at, intent.notification_id),
        )
        connection.commit()
        row = connection.execute(query, (intent.notification_id,)).fetchone()
        return _decode_intent(row)


async def reconcile_delivery(
    path: str | Path,
    notification_id: str,
    provider: Callable[[NotificationIntent], Any] | None,
) -> NotificationIntent:
    """Reconcile one exact notification; unproved acknowledgement stays unknown."""

    read = read_notification_intent_by_id(path, notification_id)
    intent = read.assert_available()
    if provider is None:
        return _record_delivery(path, intent, "unavailable", {"reason": "no operator provider available"})
    try:
        outcome = provider(intent)
        if isinstance(outcome, Awaitable):
            raise TypeError("synchronous provider returned a coroutine")
    except Exception as error:
        return _record_delivery(path, intent, "failed", {"provider": "test", "reason": str(error)})
    evidence = dict(outcome)
    delivered = outcome.get("delivered")
    state = "delivered" if delivered is True else "failed" if delivered is False else "unknown"
    evidence["reason"] = outcome.get("reason") or ("acknowledgement is not provable" if state == "unknown" else "")
    return _record_delivery(path, intent, state, evidence)


def _interpret_event(
    event: StoredWatchEvent,
    interpretation: Callable[[StoredWatchEvent], dict[str, Any] | None] | None,
) -> str:
    if interpretation is None:
        return "unavailable"
    try:
        result = interpretation(event)
    except Exception:
        return "failed"
    if result is None:
        return "unavailable"
    return "requested"


def _update_event_interpretation(
    path: Path,
    event: StoredWatchEvent,
    *,
    interpretation_state: str,
) -> StoredWatchEvent:
    if interpretation_state not in {"requested", "unavailable", "failed"}:
        raise ValueError(f"unknown interpretation state {interpretation_state!r}")
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(
            "UPDATE watch_events SET interpretation_state = ? WHERE event_id = ?",
            (interpretation_state, event.event_id),
        )
        connection.commit()
    return replace(event, interpretation_state=interpretation_state)


def _deliver_notification(
    intent: NotificationIntent,
    notifier: Callable[[NotificationIntent], Any],
    path: Path,
) -> NotificationIntent | None:
    try:
        outcome = notifier(intent)
        if isinstance(outcome, Awaitable):
            raise TypeError("synchronous notifier returned a coroutine")
        delivered = outcome.get("delivered")
        evidence = dict(outcome)
        evidence.setdefault("provider", "test")
        reason = outcome.get("reason")
        state = "delivered" if delivered is True else "failed" if delivered is False else "unknown"
        if state == "unknown":
            evidence["reason"] = reason or "acknowledgement is not provable"
        return _record_delivery(path, intent, state, evidence)
    except Exception as error:
        return _record_delivery(path, intent, "failed", {"provider": "test", "reason": str(error)})


async def run_watch_loop(
    *,
    path: str | Path,
    source: ObservationSource,
    consumer_id: str,
    consumer_generation: int,
    work_generation: int,
    now: datetime,
    clock: Callable[[], datetime] | None = None,
    interpretation: Callable[[StoredWatchEvent], dict[str, Any] | None] | None = None,
    notifier: Callable[[NotificationIntent], Any] | None = None,
) -> TickResult:
    """Run exactly one bounded consumer tick with its declared cursor state."""

    location = Path(path)
    observed_at = now.isoformat()
    previous_read = read_watch_cursor(location, consumer_id)
    previous = previous_read.record
    previous_ticks = previous.ticks if previous else 0
    source_id = source.source_id
    health = "observing"
    gap_reason: str | None = None
    page_available = True
    page: ObservationPage | None = None

    if previous and previous.source_id != source_id:
        gap_reason = f"source changed from {previous.source_id} to {source_id}"
        health = "source_rotated"
        page_available = False
        source.initial_cursor = ""
    else:
        request = ObservationRequest(
            source_id=source_id,
            cursor=previous.cursor if previous else source.initial_cursor,
        )
        started_at = clock() if clock is not None else now
        try:
            page = await source.read(request)
            normalized, size = _validate_page(
                page,
                source_id=source_id,
                target=source.target,
                consumer_id=consumer_id,
                consumer_generation=consumer_generation,
                work_generation=work_generation,
            )
            page = normalized
        except Exception as error:
            overflow = "more than 256 observation envelopes" in str(error) or "256 KiB bound" in str(error)
            page = ObservationPage(
                (),
                page.next_cursor if overflow else (previous.cursor if previous else source.initial_cursor),
                True,
                False,
                str(error),
            )
            normalized, size = _validate_page(page, source_id=source_id, target=source.target, consumer_id=consumer_id, consumer_generation=consumer_generation, work_generation=work_generation)
            page = normalized
            health = "overflow" if overflow else "source_gap"
        if page.available:
            elapsed = (
                page.elapsed_seconds
                if page.elapsed_seconds is not None
                else ((clock() if clock is not None else now) - started_at).total_seconds()
            )
            if elapsed > MAX_READ_SECONDS:
                page = ObservationPage(
                    (),
                    page.next_cursor,
                    page.exhausted,
                    False,
                    f"bounded read ran past {MAX_READ_SECONDS} seconds",
                )
                health = "read_timeout"
                gap_reason = page.gap_reason
                page_available = False
            elif size > MAX_OBSERVATION_BYTES:
                page = ObservationPage(
                    (),
                    page.next_cursor,
                    page.exhausted,
                    False,
                    "observation read exceeds the 256 KiB bound",
                )
                health = "overflow"
                gap_reason = page.gap_reason
                page_available = False
        if not page.available:
            if health in {"observing", "continuation"}:
                health = "source_gap"
            page_available = False
            cursor = page.next_cursor
        elif not page.exhausted:
            health = "continuation"
            page_available = True
    if page is None:
        page = ObservationPage((), previous.cursor if previous else source.initial_cursor, True, False, gap_reason)

    gap_reason = page.gap_reason
    fingerprint = previous.semantic_fingerprint if previous and previous.available else "empty"
    cursor = page.next_cursor if not page.available else source.initial_cursor
    event_count = 0
    interpretation_count = 0
    notification_count = 0
    duplicate_count = 0
    event: StoredWatchEvent | None = None
    if page.available and page.envelopes:
        envelope = page.envelopes[0]
        cursor = page.next_cursor
        fingerprint = semantic_fingerprint(envelope.state)
        previous_fingerprint = previous.semantic_fingerprint if previous and previous.available else "empty"
        if fingerprint != previous_fingerprint and _is_meaningful_transition(envelope, previous):
            event, stored_new = _store_event(
                location,
                envelope=envelope,
                fingerprint=fingerprint,
                interpretation_state="requested" if interpretation is not None else "unavailable",
                observed_at=observed_at,
            )
            if stored_new:
                event_count = 1
                interpretation_count = 1 if interpretation is not None else 0
                interpretation_state = _interpret_event(event, interpretation)
                event = _update_event_interpretation(location, event, interpretation_state=interpretation_state)
                if notifier is None:
                    intent = _record_notification_intent(location, event)
                    intent = _record_delivery(location, intent, "unavailable", {"reason": "no operator provider available"})
                else:
                    intent = _record_notification_intent(location, event)
                    delivery = _deliver_notification(intent, notifier, location)
                    if delivery is not None:
                        intent = delivery
                        notification_count = 1
            else:
                duplicate_count = 1
    elif page.available and page.exhausted and not page.envelopes:
        cursor = page.next_cursor
        fingerprint = previous.semantic_fingerprint if previous and previous.available else "empty"
        health = "observing"
        gap_reason = None

    if gap_reason is not None and not page_available and cursor == "":
        cursor = previous.cursor if previous else source.initial_cursor
    recorded_cursor = CursorState(
        consumer_id,
        source.target,
        source_id,
        cursor,
        health,
        page_available,
        fingerprint,
        gap_reason,
        previous_ticks + 1,
        observed_at,
    )
    _record_cursor(location, recorded_cursor)
    return TickResult(recorded_cursor, health, event_count, interpretation_count, notification_count, duplicate_count)

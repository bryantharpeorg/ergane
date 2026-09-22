"""Quiet-watch scenarios replay the real consumer on a controlled clock."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from factory.attestation.journal import connect_readonly
from factory.supervision.watch import (
    DEFAULT_RECONCILIATION_INTERVAL_S,
    MAX_OBSERVATION_BYTES,
    MAX_OBSERVATION_ENVELOPES,
    MAX_READ_SECONDS,
    ObservationEnvelope,
    ObservationRequest,
    ObservationSource,
    ObservationPage,
    initialize_watch_store,
    read_watch_cursor,
    read_watch_event,
    read_watch_events,
    read_notification_intent,
    reconcile_delivery,
    semantic_fingerprint,
    run_watch_loop,
)
from factory.supervision.watch_activities import (
    EpicStatusObservationSource,
    WatchTickInput,
    observe_watch_tick,
)


def now(seconds: int = 0) -> datetime:
    return datetime.fromtimestamp(1767225600 + seconds, timezone.utc)


class ControlledClock:
    def __init__(self) -> None:
        self.seconds = 0

    def now(self) -> datetime:
        return now(self.seconds)

    def advance(self, seconds: int) -> None:
        self.seconds += seconds


class FakeSource(ObservationSource):
    def __init__(
        self,
        source_id: str = "temporal-epic-1",
        pages: list[ObservationPage] | None = None,
        clock: ControlledClock | None = None,
    ) -> None:
        self.source_id = source_id
        self.initial_cursor = ""
        self.pages = pages or []
        self.clock = clock
        self.requests: list[ObservationRequest] = []

    async def read(self, request: ObservationRequest) -> ObservationPage:
        self.requests.append(request)
        if request.max_envelopes != MAX_OBSERVATION_ENVELOPES:
            raise AssertionError("consumer did not request the envelope bound")
        if request.max_bytes != MAX_OBSERVATION_BYTES:
            raise AssertionError("consumer did not request the byte bound")
        if request.deadline_seconds != MAX_READ_SECONDS:
            raise AssertionError("consumer did not request the read deadline")
        if self.clock is not None:
            self.clock.advance(1)
        if self.pages:
            return self.pages.pop(0)
        return ObservationPage(
            envelopes=(),
            next_cursor=request.cursor,
            exhausted=True,
            available=True,
            gap_reason=None,
        )


def envelope(
    *,
    source_id: str = "temporal-epic-1",
    cursor: str = "cursor-1",
    state: dict[str, Any] | None = None,
) -> ObservationEnvelope:
    semantic_state = state or {"status": "running", "urgency": "normal", "completion": False}
    return ObservationEnvelope(
        schema_version=1,
        source_id=source_id,
        cursor=cursor,
        target="org/repo",
        consumer_id="node-1",
        consumer_generation=2,
        work_generation=3,
        state=semantic_state,
        evidence_references=("status:epic-1",),
    )


@dataclass
class Interpreter:
    events: list[Any]

    def __call__(self, event: Any) -> dict[str, object] | None:
        self.events.append(event)
        return {"proposal": "operator should review"}


class Notifier:
    def __init__(self, delivery: dict[str, Any] | Exception | None = None) -> None:
        self.sent: list[Any] = []
        self.delivery = delivery

    def __call__(self, intent: Any) -> dict[str, Any]:
        self.sent.append(intent)
        if isinstance(self.delivery, Exception):
            raise self.delivery
        return self.delivery or {"delivered": True, "message_id": "telegram-1"}


class FailOnUnchanged:
    def __init__(self, label: str) -> None:
        self.label = label

    def __call__(self, _event: Any) -> None:
        raise AssertionError(f"unchanged observation called {self.label}")


async def tick(path: Path, source: FakeSource, clock: ControlledClock, **overrides: Any) -> Any:
    values: dict[str, Any] = {
        "path": path,
        "source": source,
        "consumer_id": "node-1",
        "consumer_generation": 2,
        "work_generation": 3,
        "now": clock.now(),
    }
    values.update(overrides)
    result = await run_watch_loop(**values)
    clock.advance(30)
    return result


async def quiet_loop(path: Path, clock: ControlledClock, source: FakeSource | None = None, **overrides: Any) -> None:
    for _ in range(276):
        await tick(path, source or FakeSource(), clock, **overrides)


@pytest.mark.asyncio
async def test_quiet_wait_updates_only_compact_cursor(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    cursor_before = read_watch_cursor(path, "node-1")
    clock = ControlledClock()
    interpreter = Interpreter([])
    notifier = Notifier()
    quiet_source = FakeSource()
    await quiet_loop(
        path,
        clock,
        quiet_source,
        interpretation=FailOnUnchanged("model"),
        notifier=FailOnUnchanged("notifier"),
    )

    cursor = read_watch_cursor(path, "node-1").assert_available()
    assert clock.seconds == 276 * 30 == 8280
    assert cursor.ticks == 276
    assert cursor.available is True
    assert cursor.gap_reason is None
    assert cursor.semantic_fingerprint == "empty"
    assert len(read_watch_events(path, "node-1")) == 0
    assert interpreter.events == []
    assert notifier.sent == []
    assert cursor_before.unavailable_reason == "no watch cursor for node-1"
    assert quiet_source.requests[0].cursor == ""
    assert quiet_source.requests[-1].cursor == ""


@pytest.mark.asyncio
async def test_changed_fact_creates_stable_event_once(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    interpreter = Interpreter([])
    notifier = Notifier()
    source = FakeSource(pages=[ObservationPage((envelope(state={"status": "awaiting_operator", "urgency": "high", "failure": "gate failed"}),), "cursor-1", True)])
    await tick(path, source, clock, interpretation=interpreter, notifier=notifier)
    duplicate = await tick(path, FakeSource(), clock)
    events = read_watch_events(path, "node-1")
    stored_read = read_watch_event(path, "node-1", events[0].event_id)
    assert stored_read.available is True
    stored = stored_read.event

    assert len(events) == 1
    assert events[0].state == {"status": "awaiting_operator", "urgency": "high", "failure": "gate failed"}
    assert events[0].evidence_references == ("status:epic-1",)
    assert events[0].event_id == stored.event_id
    assert len(interpreter.events) == 1
    assert stored.interpretation_state == "requested"
    assert duplicate.event_count == 0
    assert duplicate.interpretation_count == 0
    assert len(notifier.sent) == 1
    delivery = read_notification_intent(path, events[0].event_id).assert_available()
    assert delivery.state == "delivered"
    assert delivery.notification_id == f"watch:notification:{events[0].event_id}"


@pytest.mark.asyncio
async def test_duplicate_transition_does_not_reinterpret(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    interpreter = Interpreter([])
    page = ObservationPage((envelope(state={"status": "failed", "failure": "gate"}),), "cursor-1", True)
    await tick(path, FakeSource(pages=[page]), clock, interpretation=interpreter, notifier=Notifier())
    duplicate_page = ObservationPage(
        (replace(envelope(state={"status": "failed", "failure": "gate"}), cursor="cursor-2"),),
        "cursor-2",
        True,
    )
    await tick(path, FakeSource(pages=[duplicate_page]), clock, interpretation=interpreter, notifier=Notifier())

    assert len(read_watch_events(path, "node-1")) == 1
    assert len(interpreter.events) == 1


@pytest.mark.asyncio
async def test_source_gap_is_explicit_and_recovers_without_success(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    gap = ObservationPage((), "cursor-gap", True, available=False, gap_reason="event replay is unavailable")
    await tick(path, FakeSource(pages=[gap]), clock)
    cursor = read_watch_cursor(path, "node-1").assert_available()
    assert cursor.available is False
    assert cursor.health == "source_gap"
    assert cursor.gap_reason == "event replay is unavailable"
    assert read_watch_events(path, "node-1") == ()

    recovered = await tick(path, FakeSource(pages=[ObservationPage((envelope(state={"status": "failed"}),), "cursor-2", True)]), clock)
    cursor = read_watch_cursor(path, "node-1").assert_available()
    assert cursor.available is True
    assert cursor.health == "observing"
    assert recovered.event_count == 1
    assert len(read_watch_events(path, "node-1")) == 1


@pytest.mark.asyncio
async def test_rotated_source_is_not_completion(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    old = FakeSource(pages=[ObservationPage((envelope(cursor="cursor-old", state={"status": "running"}),), "cursor-old", True)])
    await tick(path, old, clock)
    rotated = FakeSource(source_id="temporal-epic-2")
    rotated.pages.append(ObservationPage((replace(envelope(source_id="temporal-epic-2", cursor="cursor-new", state={"status": "running"}),),), "cursor-new", True))
    await tick(path, rotated, clock)
    cursor = read_watch_cursor(path, "node-1").assert_available()
    assert cursor.source_id == "temporal-epic-2"
    assert cursor.health == "source_rotated"
    assert cursor.gap_reason == "source changed from temporal-epic-1 to temporal-epic-2"
    assert cursor.semantic_fingerprint == semantic_fingerprint(envelope(state={"status": "running"}).state)
    assert read_watch_events(path, "node-1") == ()


@pytest.mark.asyncio
async def test_pagination_and_bounds(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    first = FakeSource(pages=[ObservationPage(tuple(envelope(cursor=f"cursor-{index}") for index in range(2)), "cursor-1", False)])
    await tick(path, first, clock)
    second = FakeSource(pages=[ObservationPage(tuple(envelope(cursor=f"cursor-{index}") for index in range(2, 4)), "cursor-3", False)])
    await tick(path, second, clock)
    third = FakeSource(pages=[ObservationPage((envelope(cursor="cursor-4"),), "cursor-4", True)])
    await tick(path, third, clock)

    cursor = read_watch_cursor(path, "node-1").assert_available()
    assert cursor.cursor == "cursor-4"
    assert cursor.ticks == 3
    assert cursor.semantic_fingerprint == semantic_fingerprint({"status": "running", "urgency": "normal", "completion": False})
    assert not read_watch_events(path, "node-1")
    await tick(
        path,
        FakeSource(pages=[ObservationPage(tuple(envelope() for _ in range(257)), "cursor-overflow", True)]),
        clock,
    )
    cursor = read_watch_cursor(path, "node-1").assert_available()
    assert cursor.cursor == "cursor-overflow"
    assert cursor.health == "overflow"


@pytest.mark.asyncio
async def test_oversize_and_late_reads_are_gaps(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    oversized = ObservationPage(tuple(envelope() for _ in range(257)), "cursor-large", True)
    await tick(path, FakeSource(pages=[oversized]), clock)
    assert read_watch_cursor(path, "node-1").assert_available().health == "overflow"
    assert read_watch_cursor(path, "node-1").assert_available().cursor == "cursor-large"

    late_clock = ControlledClock()
    class LateSource(FakeSource):
        async def read(self, request: ObservationRequest) -> ObservationPage:
            self.requests.append(request)
            late_clock.advance(MAX_READ_SECONDS + 1)
            return ObservationPage((), "cursor-late", True, elapsed_seconds=MAX_READ_SECONDS + 1)

    late = LateSource(clock=late_clock)
    await tick(path, late, late_clock)
    cursor = read_watch_cursor(path, "node-1").assert_available()
    assert cursor.health == "read_timeout"
    assert cursor.available is False
    assert "ran past 5" in (cursor.gap_reason or "")


@pytest.mark.asyncio
async def test_delivery_failures_and_no_provider_are_honest(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    changed = ObservationPage((envelope(state={"status": "awaiting_operator", "urgency": "high"}),), "cursor-1", True)
    failed_notifier = Notifier({"delivered": False, "message_id": None})
    await tick(path, FakeSource(pages=[changed]), clock, notifier=failed_notifier)
    intent = read_notification_intent(path, read_watch_events(path, "node-1")[0].event_id).assert_available()
    assert intent.state == "failed"
    assert intent.attempts == 1
    assert intent.evidence == {"provider": "test", "delivered": False, "message_id": None}

    unknown_notifier = Notifier({"delivered": None, "message_id": None, "reason": "ack lost"})
    result = await reconcile_delivery(path, intent.notification_id, unknown_notifier)
    assert result.state == "unknown"
    assert result.attempts == 2
    assert result.evidence["reason"] == "ack lost"

    unavailable = await tick(path, FakeSource(pages=[ObservationPage((envelope(state={"status": "completion", "completion": True}),), "cursor-2", True)]), clock)
    assert unavailable.event_count == 1
    event_id = read_watch_events(path, "node-1")[-1].event_id
    provider_intent = read_notification_intent(path, event_id).assert_available()
    assert provider_intent.state == "unavailable"
    assert provider_intent.attempts == 0
    assert "no operator provider available" in (provider_intent.evidence["reason"] or "")


@pytest.mark.asyncio
async def test_activity_uses_explicit_target_and_bounded_request(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    source = FakeSource(pages=[ObservationPage((envelope(),), "cursor-1", True)])
    result = await observe_watch_tick(
        WatchTickInput(
            journal_path=str(path),
            epic_id="epic-1",
            node_id="node-1",
            target="org/repo",
            consumer_id="node-1",
            consumer_generation=2,
            work_generation=3,
            observed_at=clock.now().isoformat(),
        ),
        source=source,
    )
    assert result.cursor.cursor == "cursor-1"
    assert result.health == "observing"
    assert result.event_count == 0


@pytest.mark.asyncio
async def test_epic_status_query_is_bounded() -> None:
    class HangingClient:
        def get_workflow_handle(self, _epic_id: str) -> Any:
            class Handle:
                async def query(self, _name: str) -> None:
                    await asyncio.sleep(0.01)

            return Handle()

    page = await EpicStatusObservationSource(HangingClient(), epic_id="epic-1", node_id="node-1", target="org/repo").read(
        ObservationRequest("temporal:epic-1:node-1", "", deadline_seconds=0)
    )
    assert page.available is False


@pytest.mark.asyncio
async def test_unknown_cursor_is_not_success_and_reads_do_not_create(tmp_path: Path) -> None:
    path = tmp_path / "missing.db"
    clock = ControlledClock()
    absent = read_watch_cursor(path, "node-1")
    assert absent.available is False
    assert not path.exists()
    with pytest.raises(ValueError, match="no attestation journal"):
        absent.assert_available()
    initialized = tmp_path / "attestation.db"
    initialize_watch_store(initialized)
    assert read_notification_intent(initialized, "watch:notification:absent").available is False


def test_event_payload_is_redacted_json(tmp_path: Path) -> None:
    path = tmp_path / "attestation.db"
    initialize_watch_store(path)
    clock = ControlledClock()
    async def observe() -> None:
        source = FakeSource(pages=[ObservationPage((envelope(state={"status": "awaiting_operator", "decision": "operator review"}),), "cursor-1", True)])
        await run_watch_loop(path=path, source=source, consumer_id="node-1", consumer_generation=2, work_generation=3, now=clock.now(), clock=clock.now, notifier=None)
    asyncio.run(observe())
    with connect_readonly(path) as connection:
        row = connection.execute("SELECT state FROM watch_events LIMIT 1").fetchone()
    payload = json.loads(row[0])
    assert "raw_prompt" not in payload
    assert payload["status"] == "awaiting_operator"

"""Durable action-intent and outcome tests use an actual temporary journal."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from factory.attestation import read_launches, read_scoring_evaluations
from factory.attestation.journal import record_launch
from factory.supervision.action_journal import (
    ACTION_SCHEMA_VERSION,
    ActionAuthorization,
    ActionIntent,
    ActionJournalConflict,
    ActionJournalRead,
    EffectResult,
    read_effect,
    record_intent,
    record_outcome,
)
from factory.supervision.actions import ActionRegistry, execute_effect
from tests.test_201_us2_receipt_fixtures import launch_record


def authorization(request_id: str = "request-1") -> ActionAuthorization:
    return ActionAuthorization(
        authorization_id="authorization-1",
        authorized=True,
        target="org/repo",
        host_id="host-1",
        batch_id="batch-1",
        mandate_generation=3,
        owner_generation=7,
        consumer_id="consumer-1",
        consumer_generation=11,
        work_generation=13,
        request_id=request_id,
        action_kind="fake_consumer",
    )


def intent(request_id: str = "request-1") -> ActionIntent:
    return ActionIntent(
        effect_id="effect-1",
        target="org/repo",
        host_id="host-1",
        batch_id="batch-1",
        mandate_generation=3,
        owner_generation=7,
        consumer_id="consumer-1",
        consumer_generation=11,
        work_generation=13,
        request_id=request_id,
        action_kind="fake_consumer",
        parameters={"attempt": "first"},
    )


def result(
    state: str = "completed",
    evidence: dict[str, object] | None = None,
    reason: str = "provider reported the result",
) -> EffectResult:
    return EffectResult(
        effect_id="effect-1",
        state=state,
        reason=reason,
        evidence={"provider": "fake", **(evidence or {})},
    )


class FakeConsumer:
    def __init__(self, outcomes: list[EffectResult] | None = None) -> None:
        self.effects = 0
        self.reconciliations = 0
        self.outcomes = outcomes or []

    def execute(self, intent: ActionIntent) -> EffectResult:
        self.effects += 1
        if self.outcomes:
            return self.outcomes.pop(0)
        return result(evidence={"effects": self.effects})

    def reconcile(self, intent: ActionIntent) -> EffectResult:
        self.reconciliations += 1
        return result(state="outcome_unknown", reason="provider could not prove the result")


class ConfirmedConsumer(FakeConsumer):
    def reconcile(self, intent: ActionIntent) -> EffectResult:
        self.reconciliations += 1
        return result(
            state="confirmed_not_started",
            reason="provider proved the effect never started",
        )


def registry(consumer: FakeConsumer | None = None) -> ActionRegistry:
    consumer = consumer or FakeConsumer()
    register = ActionRegistry()
    register.register(
        "fake_consumer",
        consumer.execute,
        consumer.reconcile,
        precondition=lambda item: _require_redacted_parameter(item),
        evidence=lambda item, physical: dict(physical.evidence),
    )
    return register


def _require_redacted_parameter(record: ActionIntent) -> None:
    if not isinstance(record.parameters.get("attempt"), str):
        raise ValueError("attempt must be typed text")


def confirmed_registry() -> tuple[ActionRegistry, ConfirmedConsumer]:
    consumer = ConfirmedConsumer()
    action_registry = ActionRegistry()
    action_registry.register("fake_consumer", consumer.execute, consumer.reconcile)
    return action_registry, consumer


def seeded_intent(path: Path, action_kind: str = "fake_consumer") -> ActionIntent:
    record = replace(intent(), action_kind=action_kind)
    record_intent(path, record, authorization())
    return record


def test_intent_is_durable_before_effect_and_outcome_appends_identity(
    tmp_path: Path,
) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(journal, launch_record("org/repo", "invocation-1", "delivery-1"))
    before_launches = read_launches(journal)
    consumer = FakeConsumer()
    action_registry = registry(consumer)

    outcome = execute_effect(journal, action_registry, intent(), authorization())

    stored = read_effect(journal, "effect-1")
    assert outcome is not None and outcome.state == "completed"
    assert stored.available
    assert stored.intent.request_id == "request-1"
    assert stored.intent.mandate_generation == 3
    assert stored.intent.work_generation == 13
    assert stored.authorization.authorization_id == "authorization-1"
    assert [item.state for item in stored.outcomes] == ["recorded", "authorized", "started", "completed"]
    assert stored.outcomes[-1].evidence == {"provider": "fake", "effects": 1}
    assert consumer.effects == 1
    assert consumer.reconciliations == 0
    assert read_launches(journal) == before_launches


def test_lost_acknowledgement_stays_in_doubt_and_recovery_reconciles_once(
    tmp_path: Path,
) -> None:
    journal = tmp_path / "attestation.db"
    consumer = FakeConsumer(outcomes=[result(state="outcome_unknown", reason="ack lost")])
    action_registry = registry(consumer)
    record = intent()
    execute_effect(journal, action_registry, record, authorization())

    recovered = execute_effect(journal, action_registry, record, authorization())

    assert recovered is not None and recovered.state == "outcome_unknown"
    assert [item.state for item in read_effect(journal, "effect-1").outcomes] == [
        "recorded", "authorized", "started", "outcome_unknown", "outcome_unknown"
    ]
    assert consumer.effects == 1
    assert consumer.reconciliations == 1
    with pytest.raises(ActionJournalConflict, match="effect identity conflict"):
        record_intent(journal, replace(intent(), effect_id="effect-2"), authorization())


def test_confirmed_not_started_reconciles_before_retry(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    first_consumer = FakeConsumer(
        outcomes=[result(state="outcome_unknown", reason="ack lost")]
    )
    first_registry = registry(first_consumer)
    action_registry, consumer = confirmed_registry()
    record = intent()

    execute_effect(journal, first_registry, record, authorization())
    outcome = execute_effect(journal, action_registry, record, authorization())

    assert outcome is not None and outcome.state == "completed"
    assert [item.state for item in read_effect(journal, "effect-1").outcomes] == [
        "recorded", "authorized", "started", "outcome_unknown",
        "confirmed_not_started", "completed",
    ]
    assert first_consumer.effects == 1
    assert consumer.effects == 1
    assert consumer.reconciliations == 1


def test_crash_after_effect_records_unknown_and_never_executes_again(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    consumer = FakeConsumer()
    action_registry = registry(consumer)
    record = intent()

    def fail_completed_outcome(path: Path, outcome: EffectResult) -> object:
        if outcome.state == "completed":
            raise sqlite3.OperationalError("observer write failed")
        return record_outcome(path, outcome)

    with pytest.MonkeyPatch.context() as patch:
        # The started marker commits, the provider acts, and the completed
        # outcome write is lost. Recovery must reconcile before another effect.
        patch.setattr(
            "factory.supervision.action_journal.record_outcome",
            fail_completed_outcome,
        )
        with pytest.raises(sqlite3.OperationalError):
            execute_effect(journal, action_registry, record, authorization())

    recovered = execute_effect(journal, action_registry, record, authorization())

    assert recovered is not None and recovered.state == "outcome_unknown"
    assert consumer.effects == 1
    assert consumer.reconciliations == 1


def test_duplicate_request_returns_existing_outcome_without_new_effect(
    tmp_path: Path,
) -> None:
    journal = tmp_path / "attestation.db"
    consumer = FakeConsumer()
    action_registry = registry(consumer)
    record = intent()
    first = execute_effect(journal, action_registry, record, authorization())

    duplicate = execute_effect(journal, action_registry, record, authorization())

    assert first is not None and duplicate is not None
    assert duplicate.effect_id == first.effect_id
    assert duplicate.state == "completed"
    assert duplicate.evidence == first.evidence
    assert consumer.effects == 1
    assert consumer.reconciliations == 0


def test_same_effect_id_with_conflicting_identity_refuses(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_intent(journal, intent(), authorization())

    with pytest.raises(ActionJournalConflict, match="effect identity conflict"):
        record_intent(
            journal,
            replace(intent(), work_generation=14),
            replace(authorization(), work_generation=14),
        )

    with pytest.raises(ActionJournalConflict, match="effect identity conflict"):
        record_intent(journal, replace(intent(), effect_id="effect-2"), authorization())

    stored = read_effect(journal, "effect-1")
    assert stored.available
    assert [item.state for item in stored.outcomes] == ["recorded"]


def test_stale_or_wrong_target_authority_refuses_without_effect(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    consumer = FakeConsumer()
    action_registry = registry(consumer)

    stale = replace(authorization(), mandate_generation=2)
    with pytest.raises(ValueError, match="stale authority"):
        execute_effect(journal, action_registry, intent(), stale)

    wrong_target = replace(authorization(), target="other/repo")
    with pytest.raises(ValueError, match="target identity"):
        execute_effect(journal, action_registry, intent(), wrong_target)

    denied = replace(authorization(), authorized=False)
    with pytest.raises(ValueError, match="not authorized"):
        execute_effect(journal, action_registry, intent(), denied)

    wrong_kind = replace(authorization(), action_kind="other_action")
    with pytest.raises(ValueError, match="action kind"):
        execute_effect(journal, action_registry, intent(), wrong_kind)

    changed_client = replace(
        authorization(),
        consumer_id="consumer-2",
        consumer_generation=12,
        request_id="request-1",
    )
    with pytest.raises(ValueError, match="consumer identity"):
        execute_effect(journal, action_registry, intent(), changed_client)

    assert consumer.effects == 0
    assert read_effect(journal, "effect-1").available is False


def test_unknown_action_kind_refuses_and_registry_is_closed(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    consumer = FakeConsumer()
    action_registry = registry(consumer)

    with pytest.raises(ValueError, match="unknown action kind"):
        execute_effect(
            journal,
            action_registry,
            replace(intent(), action_kind="future_recovery"),
            authorization(),
        )

    assert consumer.effects == 0
    assert read_effect(journal, "effect-1").available is False


def test_oversized_intent_refuses(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    oversized = replace(intent(), parameters={"payload": "x" * 70_000})

    with pytest.raises(ValueError, match="exceeds the 64 KiB bound"):
        record_intent(journal, oversized, authorization())

    assert not journal.exists()


def test_precondition_refuses_untyped_parameters_without_intent(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    action_registry = registry()

    with pytest.raises(ValueError, match="attempt must be typed text"):
        execute_effect(
            journal,
            action_registry,
            replace(intent(), parameters={}),
            authorization(),
        )

    assert not journal.exists()


def test_read_only_access_reports_gap_without_creating_tables(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    seeded_intent(journal)
    with sqlite3.connect(journal) as connection:
        connection.execute("DROP TABLE operator_outcomes")
    before_tables = {
        row[0]
        for row in sqlite3.connect(journal).execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }

    readout = read_effect(journal, "effect-1")

    after_tables = {
        row[0]
        for row in sqlite3.connect(journal).execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    assert readout.available is False
    assert readout.unavailable_reason == "operator_outcomes table is absent"
    assert readout.outcomes == ()
    assert after_tables == before_tables


def test_status_failure_preserves_work_and_does_not_synthesize_outcome(
    tmp_path: Path,
) -> None:
    journal = tmp_path / "attestation.db"
    consumer = FakeConsumer()
    execute_effect(journal, registry(consumer), intent(), authorization())

    with sqlite3.connect(journal) as connection:
        connection.execute("DROP TABLE operator_intents")

    readout = read_effect(journal, "effect-1")

    assert readout.available is False
    assert readout.unavailable_reason == "operator_intents table is absent"
    assert readout.outcomes == ()
    with sqlite3.connect(journal) as connection:
        [state] = connection.execute(
            "SELECT state FROM operator_outcomes ORDER BY ordinal DESC LIMIT 1"
        ).fetchone()
    assert state == "completed"
    assert consumer.effects == 1


def test_additive_journal_does_not_corrupt_existing_tables(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(journal, launch_record("org/repo", "invocation-1", "delivery-1"))
    before_evaluations = read_scoring_evaluations(journal)
    seeded_intent(journal)

    assert read_launches(journal)
    assert read_scoring_evaluations(journal) == before_evaluations
    assert ACTION_SCHEMA_VERSION == 1

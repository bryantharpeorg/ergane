"""A closed registry and guarded caller for durable supervision effects."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from factory.supervision import action_journal
from factory.supervision.action_journal import (
    ActionAuthorization,
    ActionIntent,
    EffectResult,
)


@dataclass(frozen=True)
class ActionAdapter:
    execute: Callable[[ActionIntent], EffectResult]
    reconcile: Callable[[ActionIntent], EffectResult]
    precondition: Callable[[ActionIntent], None] | None = None
    evidence: Callable[[ActionIntent, EffectResult], dict] | None = None


class ActionRegistry:
    """The closed mechanism; kinds exist only when an owner registers them."""

    def __init__(self) -> None:
        self._adapters: dict[str, ActionAdapter] = {}

    def register(
        self,
        action_kind: str,
        execute: Callable[[ActionIntent], EffectResult],
        reconcile: Callable[[ActionIntent], EffectResult],
        precondition: Callable[[ActionIntent], None] | None = None,
        evidence: Callable[[ActionIntent, EffectResult], dict] | None = None,
    ) -> None:
        if action_kind in self._adapters:
            raise ValueError(f"action kind {action_kind!r} is already registered")
        self._adapters[action_kind] = ActionAdapter(execute, reconcile, precondition, evidence)

    def adapter(self, action_kind: str) -> ActionAdapter:
        try:
            return self._adapters[action_kind]
        except KeyError as error:
            raise ValueError(f"unknown action kind {action_kind!r}") from error


def execute_effect(
    path: str | Path,
    registry: ActionRegistry,
    intent: ActionIntent,
    authorization: ActionAuthorization,
) -> EffectResult | None:
    """Issue an effect only after durable intent and before durable result."""

    adapter = registry.adapter(intent.action_kind)
    if adapter.precondition is not None:
        adapter.precondition(intent)
    record = action_journal.record_intent(path, intent, authorization)
    intent = record.intent
    outcomes = record.outcomes

    if outcomes and outcomes[-1].state == "completed":
        latest = outcomes[-1]
        return EffectResult(intent.effect_id, latest.state, latest.reason, latest.evidence)

    if not outcomes or outcomes[-1].state == "recorded":
        action_journal.record_outcome(
            path,
            EffectResult(intent.effect_id, "authorized", "authorization checked", {}),
        )
    if not outcomes or outcomes[-1].state in {"recorded", "authorized"}:
        action_journal.record_outcome(
            path,
            EffectResult(intent.effect_id, "started", "effect issued to adapter", {}),
        )

    latest_state = None if not outcomes else outcomes[-1].state
    if latest_state in {"started", "outcome_unknown", "failed"}:
        reconciliation = adapter.reconcile(intent)
        reconciliation = EffectResult(
            intent.effect_id,
            reconciliation.state,
            reconciliation.reason,
            reconciliation.evidence,
        )
        action_journal.record_outcome(path, reconciliation)
        if reconciliation.state != "confirmed_not_started":
            return reconciliation

    physical = adapter.execute(intent)
    evidence = adapter.evidence(intent, physical) if adapter.evidence else physical.evidence
    physical = EffectResult(intent.effect_id, physical.state, physical.reason, physical.evidence)
    physical = EffectResult(intent.effect_id, physical.state, physical.reason, evidence)
    action_journal.record_outcome(path, physical)
    return physical

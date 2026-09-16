"""Read-only packet projections of source-specific usage evidence."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class MetricEvidence:
    """One dimension with its availability, never a fabricated zero."""

    value: int | float | None
    complete: bool
    unavailable_reason: str | None = None


@dataclass(frozen=True)
class UsageEvidence:
    """A single source's view of one invocation's usage."""

    usage_id: int | None
    invocation_id: str | None
    key_alias: str | None
    builder_or_judge: str
    usage_source: str
    usage_status: str
    cost_basis: str
    final_usage_confirmed: bool
    metrics: dict[str, MetricEvidence]
    source_is_current: bool = False
    # `usage_records.id` and `codex_usage_evidence.id` are independent
    # namespaces. Consumers that join a launch's `usage_id` must use only the
    # primary row rather than whichever table happened to reuse the integer.
    evidence_kind: str = "usage"
    attempt: int | None = None

    @property
    def complete_token_total(self) -> int | None:
        prompt = self.metrics["prompt_tokens"]
        completion = self.metrics["completion_tokens"]
        if not (prompt.complete and completion.complete):
            return None
        return int(prompt.value) + int(completion.value)

    @property
    def complete_total(self) -> float | None:
        spend = self.metrics["spend_usd"]
        if (
            spend.value is None
            or not self.metrics["prompt_tokens"].complete
            or not self.metrics["completion_tokens"].complete
            or self.usage_status != "complete"
            or not self.source_is_current
        ):
            return None
        return float(spend.value)


@dataclass(frozen=True)
class UsageObservation:
    """A copied authoritative source row, not an accounting aggregate."""

    invocation_id: str
    source: str
    source_id: str
    serving_model: str | None
    model_alias: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    request_count: int | None = None
    spend_usd: float | None = None
    id: int | None = None


METRICS = (
    "prompt_tokens",
    "completion_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "request_count",
    "spend_usd",
)


def read_usage_evidence(path: str | Path) -> tuple[UsageEvidence, ...]:
    """Read a ledger without migration, rewriting, or guessing a legacy join."""
    location = Path(path)
    if not location.is_file():
        return ()
    connection = sqlite3.connect(f"file:{location}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(usage_records)")
        }
        rows = connection.execute("SELECT * FROM usage_records").fetchall()
        codex = _codex_by_alias(connection)
    finally:
        connection.close()

    evidence_by_identity: dict[tuple[str, int], UsageEvidence] = {}
    for row in rows:
        source = row["usage_source"] if "usage_source" in columns else "legacy"
        status = row["usage_status"] if "usage_status" in columns else "legacy"
        basis = row["cost_basis"] if "cost_basis" in columns else "unknown"
        evidence_by_identity[("usage", row["id"])] = (
            UsageEvidence(
                usage_id=row["id"],
                invocation_id=None,
                key_alias=row["key_alias"] if "key_alias" in columns else None,
                builder_or_judge=(
                    "judge" if str(row["persona"]).startswith("judge") else "builder"
                ),
                usage_source=source,
                usage_status=status,
                cost_basis=basis,
                final_usage_confirmed=bool(row["final_usage_confirmed"]),
                metrics=_metrics(row, status=status),
                source_is_current=status != "legacy",
                attempt=row["attempt"] if "attempt" in columns else None,
            )
        )
    for codex_evidence in codex:
        evidence_by_identity[
            ("codex", codex_evidence.usage_id if codex_evidence.usage_id is not None else -1)
        ] = codex_evidence
    return tuple(evidence_by_identity.values())


def _codex_by_alias(connection: sqlite3.Connection) -> tuple[UsageEvidence, ...]:
    tables = {
        row[0]
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if "codex_usage_evidence" not in tables:
        return []
    result: dict[int, UsageEvidence] = {}
    for row in connection.execute("SELECT * FROM codex_usage_evidence").fetchall():
        metrics = {
            "prompt_tokens": MetricEvidence(
                row["input_tokens"],
                bool(row["complete"]) and row["input_tokens"] is not None,
            ),
            "completion_tokens": MetricEvidence(
                row["output_tokens"],
                bool(row["complete"]) and row["output_tokens"] is not None,
            ),
            "cache_read_tokens": MetricEvidence(
                row["cached_input_tokens"],
                bool(row["complete"]) and row["cached_input_tokens"] is not None,
            ),
            "cache_write_tokens": MetricEvidence(None, False, "unavailable"),
            "request_count": MetricEvidence(None, False, "unavailable"),
            "spend_usd": MetricEvidence(None, False, "unavailable"),
        }
        result[row["id"]] = (
            UsageEvidence(
                usage_id=row["id"],
                invocation_id=None,
                key_alias=row["key_alias"],
                builder_or_judge="builder",
                usage_source=row["source"],
                usage_status="complete" if row["complete"] else "partial",
                cost_basis="unknown",
                final_usage_confirmed=bool(row["complete"]),
                metrics=metrics,
                source_is_current=True,
                evidence_kind="codex",
                attempt=None,
            )
        )
    return tuple(result.values())


def _metrics(row: sqlite3.Row, *, status: str) -> dict[str, MetricEvidence]:
    values: dict[str, MetricEvidence] = {}
    for name in METRICS:
        value = row[name]
        is_legacy_metric = status == "legacy" and name == "completion_tokens"
        values[name] = MetricEvidence(
            value,
            value is not None and (is_legacy_metric or status == "complete"),
            None if value is not None else "unavailable",
        )
    return values

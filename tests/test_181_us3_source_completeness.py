"""US3: a source's status governs every projected dimension's completeness."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from factory.attestation import read_usage_evidence
from factory.usage.ledger import connect, upsert_codex_usage, upsert_record
from factory.usage.models import CodexUsageRecord, Termination, UsageRecord


def usage_record(**overrides: Any) -> UsageRecord:
    defaults = {
        "epic_id": "epic-181",
        "node_id": "us3",
        "attempt": 1,
        "persona": "implementer",
        "spec_ref": "181:US3",
        "key_alias": "epic-181:us3:1:implementer",
        "prompt_tokens": None,
        "completion_tokens": None,
        "cache_read_tokens": None,
        "cache_write_tokens": None,
        "request_count": None,
        "spend_usd": None,
        "final_usage_confirmed": True,
        "termination": Termination.COMPLETED,
        "issued_at": "2026-09-14T00:00:00Z",
        "torn_down_at": "2026-09-14T00:01:00Z",
        "usage_source": "gateway",
        "usage_status": "complete",
        "cost_basis": "proxy_estimate",
    }
    return UsageRecord(**{**defaults, **overrides})


def write_gateway_rows(path: Path) -> tuple[UsageRecord, UsageRecord]:
    partial = usage_record(
        key_alias="epic-181:us3:partial:gateway",
        usage_status="partial",
        final_usage_confirmed=False,
        prompt_tokens=100,
        completion_tokens=50,
    )
    complete = usage_record(
        key_alias="epic-181:us3:complete:gateway",
        prompt_tokens=100,
        completion_tokens=50,
    )
    with connect(path) as connection:
        upsert_record(connection, partial)
        upsert_record(connection, complete)
    return partial, complete


def test_partial_gateway_values_are_known_subtotals_not_complete_dimensions(
    tmp_path: Path,
) -> None:
    path = tmp_path / "gateway.db"
    _, complete = write_gateway_rows(path)

    evidence = {item.key_alias: item for item in read_usage_evidence(path)}
    partial = evidence["epic-181:us3:partial:gateway"]
    complete = evidence[complete.key_alias]

    assert partial.metrics["prompt_tokens"].value == 100
    assert partial.metrics["completion_tokens"].value == 50
    assert partial.metrics["prompt_tokens"].complete is False
    assert partial.metrics["completion_tokens"].complete is False
    assert partial.complete_token_total is None
    assert complete.complete_token_total == 150
    assert complete.metrics["prompt_tokens"].complete is True
    assert complete.metrics["completion_tokens"].complete is True
    assert complete.metrics["cache_read_tokens"].value is None
    assert complete.metrics["cache_read_tokens"].complete is False
    assert complete.metrics["cache_read_tokens"].unavailable_reason == "unavailable"
    assert complete.metrics["request_count"].value is None
    assert complete.metrics["request_count"].complete is False
    assert complete.metrics["request_count"].unavailable_reason == "unavailable"
    assert complete.metrics["spend_usd"].value is None
    assert complete.metrics["spend_usd"].complete is False
    assert complete.metrics["spend_usd"].unavailable_reason == "unavailable"


def test_partial_and_complete_codex_rows_stay_separate_from_gateway(tmp_path: Path) -> None:
    path = tmp_path / "gateway-and-codex.db"
    gateway = usage_record(
        key_alias="epic-181:us3:gateway",
        prompt_tokens=100,
        completion_tokens=50,
        request_count=2,
        spend_usd=0.2,
    )
    partial = CodexUsageRecord(
        key_alias="epic-181:us3:codex:partial",
        input_tokens=100,
        cached_input_tokens=None,
        output_tokens=50,
        reasoning_output_tokens=10,
        source="codex_cli",
        complete=False,
    )
    complete = CodexUsageRecord(
        key_alias="epic-181:us3:codex:complete",
        input_tokens=100,
        cached_input_tokens=20,
        output_tokens=50,
        reasoning_output_tokens=10,
        source="codex_cli",
        complete=True,
    )
    with connect(path) as connection:
        upsert_record(connection, gateway)
        upsert_codex_usage(connection, partial)
        upsert_codex_usage(connection, complete)

    evidence = {item.key_alias: item for item in read_usage_evidence(path)}

    assert evidence[partial.key_alias].usage_source == "codex_cli"
    assert evidence[partial.key_alias].usage_status == "partial"
    assert evidence[partial.key_alias].metrics["prompt_tokens"].value == 100
    assert evidence[partial.key_alias].metrics["completion_tokens"].value == 50
    assert evidence[partial.key_alias].metrics["prompt_tokens"].complete is False
    assert evidence[partial.key_alias].metrics["completion_tokens"].complete is False
    assert evidence[partial.key_alias].complete_token_total is None
    assert evidence[complete.key_alias].usage_source == "codex_cli"
    assert evidence[complete.key_alias].usage_status == "complete"
    assert evidence[complete.key_alias].metrics["prompt_tokens"].complete is True
    assert evidence[complete.key_alias].metrics["completion_tokens"].complete is True
    assert evidence[complete.key_alias].metrics["cache_read_tokens"].value == 20
    assert evidence[complete.key_alias].metrics["cache_read_tokens"].complete is True
    assert evidence[complete.key_alias].metrics["cache_write_tokens"].value is None
    assert evidence[complete.key_alias].metrics["cache_write_tokens"].unavailable_reason == "unavailable"
    assert evidence[complete.key_alias].metrics["request_count"].value is None
    assert evidence[complete.key_alias].metrics["request_count"].unavailable_reason == "unavailable"
    assert evidence[complete.key_alias].metrics["spend_usd"].value is None
    assert evidence[complete.key_alias].metrics["spend_usd"].unavailable_reason == "unavailable"
    assert evidence[complete.key_alias].complete_token_total == 150
    assert evidence[complete.key_alias].complete_total is None

    gateway_row = evidence[gateway.key_alias]
    assert gateway_row.usage_source == "gateway"
    assert gateway_row.usage_status == "complete"
    assert gateway_row.complete_token_total == 150
    assert gateway_row.complete_total == pytest.approx(0.2)

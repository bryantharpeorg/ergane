"""US2: old-store reads, additive recording, limits, and provenance."""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from pathlib import Path

from factory.attestation import read_launches
from factory.attestation.journal import record_launch
from factory.attestation.journal import read_receipt_store, record_readiness_receipt
from factory.supervision.readiness_receipt import (
    CheckRecord,
    PolicyValue,
    RefinementEstimate,
)
from tests.test_201_us2_receipt_fixtures import (
    execution_receipt,
    launch_record,
    seed_launch,
)


def _journal_with_launch(path: Path, target: str = "org/repo") -> Path:
    record_launch(path, launch_record(target, "invocation-1", "delivery-1"))
    return path


def test_old_journal_read_is_unavailable_and_non_writing(tmp_path: Path) -> None:
    journal = _journal_with_launch(tmp_path / "attestation.db")
    with sqlite3.connect(journal) as connection:
        connection.execute("DROP TABLE IF EXISTS readiness_receipts")
    before_launches = read_launches(journal)
    with sqlite3.connect(journal) as connection:
        before_tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    readout = read_receipt_store(journal)

    with sqlite3.connect(journal) as connection:
        after_tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    assert readout.available is False
    assert readout.unavailable_reason == "readiness_receipts table is absent"
    assert readout.receipts == ()
    assert after_tables == before_tables
    assert read_launches(journal) == before_launches


def test_additive_recording_keeps_chronological_observations(tmp_path: Path) -> None:
    journal = _journal_with_launch(tmp_path / "attestation.db")
    before_launches = read_launches(journal)
    first = execution_receipt(
        receipt_id="execution-1", delivery_id="delivery-1"
    )
    second = replace(
        first,
        receipt_id="execution-2",
        observation_time="2026-09-20T00:01:00Z",
        checks=(
            CheckRecord(
                check_id="tool-present",
                status="unavailable",
                reason="tool probe was not run",
            ),
        ),
    )

    record_readiness_receipt(journal, first)
    record_readiness_receipt(journal, second)

    readout = read_receipt_store(
        journal,
        target="org/repo",
        invocation_id="invocation-1",
        delivery_id="delivery-1",
    )
    assert readout.receipts == (first, second)
    assert read_launches(journal) == before_launches


def test_oversized_or_secret_reason_becomes_unavailable(tmp_path: Path) -> None:
    journal = _journal_with_launch(tmp_path / "attestation.db")
    receipt = replace(
        execution_receipt(),
        checks=(
            CheckRecord(
                check_id="probe",
                status="mismatch",
                reason=(
                    "authorization Bearer sk-secret --api-key second-secret "
                    + "x" * 1100
                ),
            ),
        ),
    )

    record_readiness_receipt(journal, receipt)

    [stored] = read_receipt_store(journal).receipts
    check = stored.checks[0]
    assert check.status == "unavailable"
    assert "sk-secret" not in check.reason
    assert "second-secret" not in check.reason
    assert check.reason == "credential-bearing reason is unavailable"


def test_policy_values_sources_and_estimate_remain_distinct(tmp_path: Path) -> None:
    journal = _journal_with_launch(tmp_path / "attestation.db")
    receipt = replace(
        execution_receipt(),
        policy=replace(
            execution_receipt().policy,
            resolved_values=(
                PolicyValue(
                    name="verification_diff_limit",
                    value=65536,
                    source="factory.yaml",
                ),
            ),
            common_uncertainty=replace(
                execution_receipt().policy.common_uncertainty,
                value="lenient",
                source="193-common-policy",
                reason=None,
            ),
        ),
        refinement_estimate=RefinementEstimate(
            estimated_bytes=2048,
            source="refinement-estimate",
        ),
    )

    record_readiness_receipt(journal, receipt)
    readout = read_receipt_store(journal)

    assert readout.receipts == (receipt,)
    assert readout.receipts[0].policy.resolved_values[0].value == 65536
    assert readout.receipts[0].policy.common_uncertainty.source == "193-common-policy"
    assert readout.receipts[0].refinement_estimate is not None
    assert readout.receipts[0].refinement_estimate.estimated_bytes == 2048
    assert (
        readout.receipts[0].refinement_estimate.estimated_bytes
        != readout.receipts[0].diff_bound.value
    )


def test_absent_journal_read_is_unavailable(tmp_path: Path) -> None:
    readout = read_receipt_store(tmp_path / "missing.db")

    assert readout.available is False
    assert readout.receipts == ()
    assert not (tmp_path / "missing.db").exists()

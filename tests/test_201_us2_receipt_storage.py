"""US2: additive launch-journal persistence for execution receipts."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from factory.attestation import read_launches, record_launch
from factory.attestation.journal import (
    record_readiness_receipt,
    read_receipt_store,
)
from factory.supervision.readiness_receipt import CheckRecord
from tests.test_201_us2_receipt_fixtures import (
    execution_receipt,
    launch_record,
    seed_launch,
)


def test_exact_duplicate_recording_is_idempotent(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(
        journal,
        launch_record("org/repo", "invocation-1", "delivery-1"),
    )
    receipt = execution_receipt()
    baseline_launches = read_launches(journal)

    first = record_readiness_receipt(journal, receipt)
    second = record_readiness_receipt(journal, receipt)

    assert first == receipt
    assert second == receipt
    readout = read_receipt_store(
        journal,
        target="org/repo",
        invocation_id="invocation-1",
        delivery_id="delivery-1",
        role="builder",
    )
    assert readout.available is True
    assert readout.unavailable_reason is None
    assert readout.receipts == (receipt,)
    assert read_launches(journal) == baseline_launches


def test_conflicting_duplicate_refuses(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(journal, launch_record("org/repo", "invocation-1", "delivery-1"))
    receipt = execution_receipt()
    record_readiness_receipt(journal, receipt)
    changed = replace(
        receipt,
        checks=(
            CheckRecord(check_id="tool-present", status="mismatch", reason="changed"),
        ),
    )

    with pytest.raises(ValueError, match="receipt content conflict"):
        record_readiness_receipt(journal, changed)


def test_changed_delivery_refuses_reused_receipt_id(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    record_launch(journal, launch_record("org/repo", "invocation-1", "delivery-1"))
    record_readiness_receipt(journal, execution_receipt())

    with pytest.raises(
        ValueError, match=r"receipt identity conflict.*delivery identity conflicts"
    ):
        record_readiness_receipt(
            journal,
            execution_receipt(delivery_id="delivery-2"),
        )


def test_target_local_delivery_collision_does_not_leak(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    seed_launch(
        journal,
        target="org/one",
        invocation_id="one-invocation",
        delivery_id="local-delivery",
    )
    seed_launch(
        journal,
        target="org/two",
        invocation_id="two-invocation",
        delivery_id="local-delivery",
    )
    one = execution_receipt(
        receipt_id="one-receipt",
        target="org/one",
        invocation_id="one-invocation",
        delivery_id="local-delivery",
    )
    two = execution_receipt(
        receipt_id="two-receipt",
        target="org/two",
        invocation_id="two-invocation",
        delivery_id="local-delivery",
    )

    record_readiness_receipt(journal, one)
    record_readiness_receipt(journal, two)

    one_readout = read_receipt_store(
        journal, target="org/one", invocation_id="one-invocation", delivery_id="local-delivery"
    )
    assert one_readout.receipts == (one,)
    all_receipts = read_receipt_store(journal).receipts
    assert all_receipts == (one, two)

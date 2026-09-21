"""US4: receipt readback uses the closed receipt contract."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from factory.attestation import read_launches, record_launch
from factory.attestation.journal import (
    read_receipt_store,
    record_readiness_receipt,
)
from factory.supervision.readiness_receipt import (
    JudgeIdentity,
    PolicyValue,
    ReceiptValidationError,
    RefinementEstimate,
    receipt_from_json,
    receipt_payload_bytes,
    deserialize_receipt,
)
from tests.test_201_us2_receipt_fixtures import execution_receipt, launch_record


class _Deleted:
    """Marker for a table-driven missing-field mutation."""


def _valid_payload() -> dict[str, Any]:
    receipt = replace(
        execution_receipt(role="judge"),
        policy=replace(
            execution_receipt(role="judge").policy,
            resolved_values=(PolicyValue("uncertainty", "shared", "manifest"),),
        ),
        judge=JudgeIdentity(
            scoring_job_id="scoring-1",
            candidate_fingerprint="c" * 64,
            criteria_fingerprint="d" * 64,
        ),
        refinement_estimate=RefinementEstimate(
            estimated_bytes=2048,
            source="planner",
        ),
    )
    return json.loads(receipt_payload_bytes(receipt))


def _mutate(payload: dict[str, Any], path: tuple[Any, ...], value: Any) -> dict[str, Any]:
    current = payload
    for key in path[:-1]:
        current = current[key]
    if value is _Deleted:
        del current[path[-1]]
    else:
        current[path[-1]] = value
    return payload


def _settle_journal(journal: Path) -> None:
    with sqlite3.connect(journal) as connection:
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def test_valid_receipt_round_trips_every_public_read_path(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    receipt = execution_receipt()
    canonical = receipt_payload_bytes(receipt)
    payload = json.loads(canonical)
    record_launch(journal, launch_record("org/repo", "invocation-1", "delivery-1"))
    record_readiness_receipt(journal, receipt)
    _settle_journal(journal)
    journal_before = journal.read_bytes()

    direct = deserialize_receipt(payload)
    decoded = receipt_from_json(canonical)
    duplicate = record_readiness_receipt(journal, receipt)
    stored = read_receipt_store(
        journal,
        target="org/repo",
        invocation_id="invocation-1",
        delivery_id="delivery-1",
        role="builder",
    )

    assert direct == receipt
    assert decoded == receipt
    assert duplicate == receipt
    assert stored.receipts == (receipt,)
    assert receipt_payload_bytes(direct) == canonical
    assert receipt_payload_bytes(decoded) == canonical
    assert receipt_payload_bytes(duplicate) == canonical
    assert receipt_payload_bytes(stored.receipts[0]) == canonical
    assert journal.read_bytes() == journal_before


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("extra",), "unknown"),
        (("host", "extra"), "unknown"),
        (("target", "extra"), "unknown"),
        (("runner", "extra"), "unknown"),
        (("execution", "extra"), "unknown"),
        (("judge", "extra"), "unknown"),
        (("policy", "extra"), "unknown"),
        (("policy", "policy_version", "extra"), "unknown"),
        (("policy", "resolved_values", 0, "extra"), "unknown"),
        (("checks", 0, "extra"), "unknown"),
        (("refinement_estimate", "extra"), "unknown"),
        (("receipt_id",), _Deleted),
        (("observation_time",), _Deleted),
        (("scope",), _Deleted),
        (("host",), _Deleted),
        (("target",), _Deleted),
        (("runner",), _Deleted),
        (("execution",), _Deleted),
        (("judge",), _Deleted),
        (("bindings",), _Deleted),
        (("policy",), _Deleted),
        (("checks",), _Deleted),
        (("diff_bound",), _Deleted),
        (("refinement_estimate",), _Deleted),
        (("receipt_id",), ["not-a-scalar"]),
        (("schema_version",), "1"),
        (("scope",), 1),
        (("bindings",), {"journal": "/tmp/journal"}),
        (("checks",), {"check": {}}),
        (("host",), []),
        (("host", "observed_host_id"), []),
        (("runner", "backend"), []),
        (("execution", "invocation_id"), []),
        (("judge", "scoring_job_id"), []),
        (("policy", "manifest_fingerprint"), []),
        (("checks", 0, "status"), []),
        (("diff_bound", "value"), []),
        (("refinement_estimate", "estimated_bytes"), []),
        (("scope",), "deployment"),
        (("checks", 0, "status"), "failed"),
        (("runner", "role"), "implementer"),
        (("schema_version",), 2),
        (("schema_version",), True),
        (("diff_bound", "value"), True),
        (("refinement_estimate", "estimated_bytes"), True),
    ],
)
def test_closed_decode_refuses_mutated_payload(path: tuple[Any, ...], value: Any) -> None:
    payload = _valid_payload()
    _mutate(payload, path, value)

    with pytest.raises(ReceiptValidationError) as raised:
        deserialize_receipt(payload)

    assert len(str(raised.value).encode("utf-8")) <= 1024


def test_duplicate_check_ids_fail_closed_decode() -> None:
    payload = _valid_payload()
    payload["checks"].append(payload["checks"][0])

    with pytest.raises(ReceiptValidationError, match="duplicate check id"):
        deserialize_receipt(payload)


def test_judge_identity_is_not_borrowed_by_another_role() -> None:
    payload = _valid_payload()
    payload["runner"]["role"] = "builder"

    with pytest.raises(ReceiptValidationError, match="non-judge receipt"):
        deserialize_receipt(payload)


@pytest.mark.parametrize(
    "mutation",
    [
        {"receipt_id": "api-key sk-live-secret"},
        {"checks": [{"check_id": "probe", "status": "satisfied", "reason": "x" * 2048}]},
        {
            "checks": [
                {
                    "check_id": "probe",
                    "status": "satisfied",
                    "reason": "authorization Bearer sk-live-secret",
                }
            ]
        },
        {
            "policy": {
                "policy_version": {
                    "value": None,
                    "source": "manifest",
                    "reason": None,
                },
                "manifest_fingerprint": {
                    "value": "a" * 64,
                    "source": "manifest",
                    "reason": None,
                },
                "standards_fingerprint": {
                    "value": "b" * 64,
                    "source": "standards",
                    "reason": None,
                },
                "resolved_values": [],
                "common_uncertainty": {
                    "value": None,
                    "source": "resolver",
                    "reason": "uncertainty",
                },
            }
        },
    ],
)
def test_invalid_direct_readbacks_fail_closed(mutation: dict[str, Any]) -> None:
    payload = _valid_payload()
    payload.update(mutation)

    with pytest.raises(ReceiptValidationError) as raised:
        deserialize_receipt(payload)

    assert len(str(raised.value).encode("utf-8")) <= 1024
    assert "sk-live-secret" not in str(raised.value)


def test_malformed_journal_row_refuses_without_rewriting_history(tmp_path: Path) -> None:
    journal = tmp_path / "attestation.db"
    receipt = execution_receipt()
    launch = launch_record("org/repo", "invocation-1", "delivery-1")
    record_launch(journal, launch)
    record_readiness_receipt(journal, receipt)
    journal_before = journal.read_bytes()
    launches_before = read_launches(journal)
    stored_before = read_receipt_store(
        journal,
        target="org/repo",
        invocation_id="invocation-1",
        delivery_id="delivery-1",
        role="builder",
    ).receipts
    invalid_payload = json.loads(receipt_payload_bytes(receipt))
    invalid_payload["checks"][0]["status"] = "failed"
    invalid_payload["receipt_id"] = "external-invalid"
    with sqlite3.connect(journal) as connection:
        connection.execute(
            "INSERT INTO readiness_receipts "
            "(receipt_id, schema_version, payload, target, invocation_id, "
            "delivery_id, role, observed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "external-invalid",
                1,
                json.dumps(invalid_payload, sort_keys=True, separators=(",", ":")),
                "org/repo",
                "invocation-1",
                "delivery-1",
                "builder",
                receipt.observation_time,
            ),
        )
    _settle_journal(journal)
    journal_with_invalid = journal.read_bytes()

    with pytest.raises(ReceiptValidationError) as raised:
        read_receipt_store(
            journal,
            target="org/repo",
            invocation_id="invocation-1",
            delivery_id="delivery-1",
            role="builder",
        )

    assert "unknown check status" in str(raised.value)
    assert len(str(raised.value).encode("utf-8")) <= 1024
    assert journal.read_bytes() == journal_with_invalid
    assert read_launches(journal) == launches_before
    assert stored_before == (receipt,)

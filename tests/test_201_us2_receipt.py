"""US2: receipt schema, identity, unavailable evidence, and storage bounds."""

from __future__ import annotations

from dataclasses import replace

import pytest

from factory.supervision.readiness_receipt import (
    CHECK_COUNT_LIMIT,
    RECEIPT_SIZE_LIMIT,
    CheckRecord,
    HostIdentity,
    ReceiptValidationError,
    ReceiptValue,
    TargetIdentity,
    serialize_receipt,
    unavailable,
)
from tests.test_201_us2_receipt_fixtures import base_receipt


def _known(value: object = "known", source: str = "declared") -> ReceiptValue:
    return ReceiptValue(value=value, source=source, reason=None)


def _unavailable(reason: str = "not supplied") -> ReceiptValue:
    return unavailable(reason)


def test_receipt_distinguishes_schema_scope_identity_and_unavailable_fields() -> None:
    receipt = replace(
        base_receipt(),
        target=replace(base_receipt().target, spec_revision=_unavailable()),
        checks=(
            CheckRecord(
                check_id="tool-present",
                status="mismatch",
                reason="executable is absent",
            ),
        ),
    )

    payload = serialize_receipt(receipt)

    assert payload["schema_version"] == 1
    assert payload["scope"] == "preliminary"
    assert payload["host"]["observed_host_id"] == "host-a"
    assert payload["target"]["spec_revision"]["value"] is None
    assert payload["target"]["spec_revision"]["reason"] == "not supplied"
    assert payload["checks"][0]["status"] == "mismatch"


def test_unavailable_fields_never_supply_agreement_or_approval() -> None:
    field = _unavailable("base revision was not observed")

    assert field.value is None
    assert field.source is None
    assert "approved" not in (field.reason or "")
    assert "agreement" not in (field.reason or "")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"receipt_id": ""}, "receipt id is absent"),
        ({"observation_time": ""}, "observation time is absent"),
        ({"host": HostIdentity("", unavailable("absent"), unavailable("absent"))},
         "observed host id is absent"),
    ],
)
def test_receipt_rejects_incomplete_identity(changes: object, message: str) -> None:
    receipt = base_receipt()
    if isinstance(changes, dict):
        receipt = replace(receipt, **changes)
    else:
        field, field_changes = changes
        receipt = replace(receipt, **{field: replace(getattr(receipt, field), **field_changes)})

    with pytest.raises(ReceiptValidationError, match=message):
        serialize_receipt(receipt)


def test_receipt_rejects_unsupported_version() -> None:
    receipt = replace(base_receipt(), schema_version=2)

    with pytest.raises(ReceiptValidationError, match="unsupported receipt schema"):
        serialize_receipt(receipt)


def test_receipt_rejects_unknown_scope() -> None:
    receipt = replace(base_receipt(), scope="approval")

    with pytest.raises(ReceiptValidationError, match="unknown receipt scope"):
        serialize_receipt(receipt)


def test_receipt_rejects_duplicate_check_ids() -> None:
    check = CheckRecord(check_id="same", status="unavailable", reason="not run")
    receipt = replace(base_receipt(), checks=(check, check))

    with pytest.raises(ReceiptValidationError, match="duplicate check id"):
        serialize_receipt(receipt)


def test_receipt_rejects_more_than_the_check_limit() -> None:
    checks = tuple(
        CheckRecord(check_id=f"check-{index}", status="unavailable", reason="not run")
        for index in range(CHECK_COUNT_LIMIT + 1)
    )
    receipt = replace(base_receipt(), checks=checks)

    with pytest.raises(ReceiptValidationError, match="check count is larger than"):
        serialize_receipt(receipt)


def test_receipt_redacts_secret_reasons() -> None:
    receipt = replace(
        base_receipt(),
        checks=(
            CheckRecord(
                check_id="probe",
                status="mismatch",
                reason="--authorization Bearer sk-secret --prompt raw prompt",
            ),
        ),
    )

    serialized = serialize_receipt(receipt)

    assert "sk-secret" not in serialized
    assert "raw prompt" not in serialized


def test_receipt_refuses_secret_bearing_identity_keys() -> None:
    receipt = replace(
        base_receipt(),
        receipt_id="credential digest sha256 sk-secret",
    )

    with pytest.raises(ReceiptValidationError, match="receipt id contains"):
        serialize_receipt(receipt)


def test_receipt_refuses_secret_manifest_fingerprints() -> None:
    receipt = replace(
        base_receipt(),
        target=TargetIdentity(
            target="org/repo",
            base_revision=_known("base-1"),
            spec_revision=_known("spec-1"),
        ),
        policy=replace(
            base_receipt().policy,
            manifest_fingerprint=_known("api-key sk-secret", "manifest"),
        ),
    )

    with pytest.raises(ReceiptValidationError, match="manifest fingerprint"):
        serialize_receipt(receipt)


def test_serialized_receipt_stays_within_its_own_size_limit() -> None:
    receipt = replace(
        base_receipt(),
        checks=(
            CheckRecord(
                check_id="x" * (RECEIPT_SIZE_LIMIT + 1),
                status="unavailable",
                reason="not run",
            ),
        ),
    )

    with pytest.raises(
        ReceiptValidationError, match="serialized receipt is larger than"
    ):
        serialize_receipt(receipt)

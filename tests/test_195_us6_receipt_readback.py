"""US6: read-only readiness receipt readback preserves exact provenance."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from factory.attestation.archive import PacketError, show_subject
from factory.attestation.journal import record_launch, read_launches, record_readiness_receipt
from factory.attestation.models import LaunchRecord
from factory.cli.errors import EXIT_OK
from factory.cli.nouns.attestation import add_attestation_parser
from factory.supervision.readiness_receipt import (
    PolicyValue,
    project_receipt,
    Receipt,
    render_receipt_text,
    receipt_payload_bytes,
)
from tests.test_201_us2_receipt_fixtures import (
    execution_receipt,
    launch_record,
)


def _seed_target(
    journal: Path,
    *,
    target: str,
    invocation_id: str = "local-1",
    delivery_id: str = "delivery-1",
    policy_version: str,
    outcome: str = "201-attempt-1",
) -> tuple[LaunchRecord, Receipt]:
    raw_launch = launch_record(target, invocation_id, delivery_id)
    launch = record_launch(journal, replace(raw_launch, outcome=outcome))
    receipt = execution_receipt(
        receipt_id=f"{target}-receipt",
        target=target,
        invocation_id=invocation_id,
        delivery_id=delivery_id,
    )
    receipt = dataclasses.replace(
        receipt,
        policy=dataclasses.replace(
            receipt.policy,
            policy_version=dataclasses.replace(
                receipt.policy.policy_version, value=policy_version
            ),
            resolved_values=(
                PolicyValue("verification_diff_limit", 65536, "factory.yaml"),
            ),
        ),
    )
    record_readiness_receipt(journal, receipt)
    return launch, receipt


def _settle_journal(journal: Path) -> None:
    with closing(sqlite3.connect(journal)) as connection:
        connection.commit()
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")


def _journal_state(journal: Path) -> tuple[bytes, tuple[LaunchRecord, ...], set[str]]:
    with closing(sqlite3.connect(journal)) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    return journal.read_bytes(), read_launches(journal), tables


def test_json_show_selects_exact_target_with_colliding_delivery_ids(
    tmp_path: Path,
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    _seed_target(
        journal,
        target="alpha/repo",
        invocation_id="local-1",
        policy_version="alpha-policy",
    )
    _seed_target(
        journal,
        target="beta/repo",
        invocation_id="local-2",
        policy_version="beta-policy",
    )
    _settle_journal(journal)
    before = _journal_state(journal)

    shown = show_subject(root, "alpha/repo:201/US2")

    after = _journal_state(journal)
    readout = shown["readiness_receipts"]
    assert readout["available"] is True
    assert readout["unavailable_reason"] is None
    [projected] = readout["receipts"]
    assert projected["target"]["target"] == "alpha/repo"
    assert projected["runner"]["role"] == "builder"
    assert projected["execution"]["activity_delivery_id"] == "delivery-1"
    assert projected["policy"]["policy_version"]["value"] == "alpha-policy"
    assert projected["policy"]["resolved_values"][0]["name"] == "verification_diff_limit"
    assert "beta/repo" not in json.dumps(shown)
    assert "beta-policy" not in json.dumps(shown)
    assert after == before


def test_text_show_renders_exact_provenance_and_policy(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    _, receipt = _seed_target(journal, target="alpha/repo", policy_version="alpha-policy")
    text = render_receipt_text(receipt)

    assert "receipt alpha/repo-receipt" in text
    assert "target: alpha/repo" in text
    assert "role: builder" in text
    assert "delivery_id: delivery-1" in text
    assert "policy_version: alpha-policy" in text
    assert "verification_diff_limit: 65536" in text
    assert "\x1b[" not in text


def test_json_show_reports_absent_receipt_table_without_creating_it(
    tmp_path: Path,
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    record_launch(journal, launch_record("alpha/repo", "local-1", "delivery-1"))
    with closing(sqlite3.connect(journal)) as connection:
        connection.execute("DROP TABLE readiness_receipts")
        connection.commit()
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    before = _journal_state(journal)

    shown = show_subject(root, "alpha/repo:201/US2")

    after = _journal_state(journal)
    readout = shown["readiness_receipts"]
    assert readout["available"] is False
    assert readout["unavailable_reason"] == "readiness_receipts table is absent"
    assert readout["receipts"] == ()
    assert after == before


def test_json_show_refuses_malformed_receipt_without_writing(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    record_launch(journal, launch_record("alpha/repo", "local-1", "delivery-1"))
    valid = execution_receipt(
        receipt_id="valid",
        target="alpha/repo",
        invocation_id="local-1",
        delivery_id="delivery-1",
    )
    record_readiness_receipt(journal, valid)
    invalid_payload = json.loads(receipt_payload_bytes(valid))
    invalid_payload["receipt_id"] = "malformed"
    invalid_payload["checks"][0]["status"] = "failed"
    with closing(sqlite3.connect(journal)) as connection:
        connection.execute(
            "INSERT INTO readiness_receipts "
            "(receipt_id, schema_version, payload, target, invocation_id, "
            "delivery_id, role, observed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "malformed",
                1,
                json.dumps(invalid_payload, sort_keys=True, separators=(",", ":")),
                "alpha/repo",
                "local-1",
                "delivery-1",
                "builder",
                valid.observation_time,
            ),
        )
        connection.commit()
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    before = _journal_state(journal)

    with pytest.raises(PacketError, match="malformed readiness receipt"):
        show_subject(root, "alpha/repo:201/US2")

    assert _journal_state(journal) == before


def test_projection_redacts_prompt_evidence(
    tmp_path: Path,
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    record_launch(journal, launch_record("alpha/repo", "local-1", "delivery-1"))
    valid = execution_receipt(
        receipt_id="valid",
        target="alpha/repo",
        invocation_id="local-1",
        delivery_id="delivery-1",
    )
    raw = json.loads(receipt_payload_bytes(valid))
    receipt = replace(valid, checks=(replace(valid.checks[0], reason="raw prompt: private operator prompt"),))
    projected = project_receipt(receipt)

    serialized = json.dumps(projected)
    assert "private operator prompt" not in serialized
    assert "[REDACTED PROMPT]" in serialized


def test_json_show_keeps_unknown_unavailable_fields_not_zero(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    launch = record_launch(journal, launch_record("alpha/repo", "local-1", "delivery-1"))
    receipt = execution_receipt(
        receipt_id="unavailable",
        target="alpha/repo",
        invocation_id="local-1",
        delivery_id="delivery-1",
    )
    receipt = replace(
        receipt,
        host=replace(
            receipt.host,
            deployment_identity=replace(
                receipt.host.deployment_identity,
                value=None,
                source=None,
                reason="deployment identity was not frozen",
            ),
        ),
    )
    record_readiness_receipt(journal, receipt)

    shown = show_subject(root, "alpha/repo:201/US2")
    projected = shown["readiness_receipts"]["receipts"][0]
    deployment = projected["host"]["deployment_identity"]

    assert deployment == {
        "value": None,
        "source": None,
        "reason": "deployment identity was not frozen",
    }
    assert "deployment identity was not frozen" in render_receipt_text(receipt)
    assert launch.target == "alpha/repo"


def test_show_receipt_filtering_preserves_subject_revision_selection(
    tmp_path: Path,
) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    _seed_target(journal, target="alpha/repo", policy_version="alpha-policy")

    shown = show_subject(root, "alpha/repo:201/US2", revision="201-attempt-1")
    readout = shown["readiness_receipts"]

    assert [launch["invocation_id"] for launch in shown["launches"]] == ["local-1"]
    assert readout["available"] is True
    assert len(readout["receipts"]) == 1


def test_show_cli_defaults_to_json_and_explicit_text(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    journal = root / "attestation.db"
    _, receipt = _seed_target(journal, target="alpha/repo", policy_version="alpha-policy")
    parser = argparse.ArgumentParser()
    verbs = parser.add_subparsers(dest="noun", required=True)
    add_attestation_parser(verbs)

    arguments = parser.parse_args(
        [
            "attestation",
            "show",
            "--root",
            str(root),
            "--subject",
            "alpha/repo:201/US2",
        ]
    )
    assert arguments.run(arguments) == EXIT_OK
    document = json.loads(capsys.readouterr().out)
    projection = json.loads(json.dumps(project_receipt(receipt)))
    assert document["readiness_receipts"]["receipts"] == [projection]

    text_arguments = parser.parse_args(
        [
            "attestation",
            "show",
            "--root",
            str(root),
            "--subject",
            "alpha/repo:201/US2",
            "--format",
            "text",
        ]
    )
    assert text_arguments.run(text_arguments) == EXIT_OK
    rendered = capsys.readouterr().out
    assert rendered == render_receipt_text(receipt)
    with pytest.raises(SystemExit):
        parser.parse_args(
            [
                "attestation",
                "show",
                "--root",
                str(root),
                "--subject",
                "alpha/repo:201/US2",
                "--format",
                "yaml",
            ]
        )

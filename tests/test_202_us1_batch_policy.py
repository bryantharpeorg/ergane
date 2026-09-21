"""US1: durable batch scope, deduplication, history and read-only boundaries."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from factory.supervision.batch_models import (
    ActorIdentity,
    ApprovedSpecRevision,
    AuthorityRequest,
    BATCH_SCHEMA_VERSION,
    BatchHistoryPage,
    BatchRecord,
    BatchOutcome,
    BatchRequest,
    BatchWorkRecord,
    MembershipAmendment,
    NotificationPolicy,
    TargetIdentity,
    decode_batch_request,
    canonical_batch_json,
    validate_batch_request,
    validate_authority,
)
from factory.supervision.batch_store import (
    initialize_batch_store,
    read_batch_history,
    read_current_batch,
    record_amendment,
    record_batch,
    record_batch_outcome,
    record_batch_work,
)
from factory.supervision.runtime_bindings import project_runtime_bindings


def target(host: str = "host-one", project: str = "org/project") -> TargetIdentity:
    return TargetIdentity(host_id=host, project_id=project)


def actor(kind: str = "operator", actor_id: str = "operator-1") -> ActorIdentity:
    return ActorIdentity(actor_kind=kind, actor_id=actor_id)


def revision(spec_id: str = "specs/one", value: str = "f" * 64) -> ApprovedSpecRevision:
    return ApprovedSpecRevision(
        spec_id=spec_id,
        judgeable_fingerprint=value,
        plan_scope_id="plan-scope-one",
        story_fingerprints=(value,),
        requirement_fingerprints=("e" * 64,),
        workgraph_fingerprint="d" * 64,
        content_provenance="parsed judgeable scope",
    )


def request(
    request_id: str = "request-one",
    batch_id: str = "batch-one",
    target_value: TargetIdentity | None = None,
) -> BatchRequest:
    return BatchRequest(
        schema_version=BATCH_SCHEMA_VERSION,
        batch_id=batch_id,
        target=target_value or target(),
        mandate_generation=7,
        approved_specs=(revision(),),
        actor=actor(),
        request_id=request_id,
        notification_policy=NotificationPolicy(
            policy_id="policy-one", channels=("supervisor",)
        ),
        deadline_utc=None,
    )


def journal(tmp_path: Path) -> Path:
    bindings = project_runtime_bindings(
        {"ERGANE_ATTESTATION_DB": str(tmp_path / "attestation.db")}, cwd=tmp_path
    )
    return bindings.launch_journal.path


def test_explicit_scope_is_durable_and_excludes_other_specs(tmp_path: Path) -> None:
    path = journal(tmp_path)
    initialize_batch_store(path)
    value = request()

    record_batch(path, value)
    current = read_current_batch(path, value.batch_id, value.target)

    assert current.available is True
    assert current.record.target == value.target
    assert current.record.mandate_generation == 7
    assert current.record.membership_revision == 0
    assert current.record.notification_policy.policy_id == "policy-one"
    assert current.record.deadline_utc is None
    assert current.record.approved_specs == value.approved_specs
    assert current.record.remainder == ("specs/one",)
    assert "specs/two" not in current.record.remainder


def test_optional_and_utc_deadline_are_preserved(tmp_path: Path) -> None:
    path = journal(tmp_path)
    initialize_batch_store(path)
    value = replace(request(), deadline_utc="2026-09-21T12:00:00Z")

    record_batch(path, value)

    assert read_current_batch(
        path, value.batch_id, value.target
    ).record.deadline_utc == "2026-09-21T12:00:00Z"


def test_duplicate_request_is_idempotent_and_conflicts_refuse(tmp_path: Path) -> None:
    path = journal(tmp_path)
    initialize_batch_store(path)
    value = request()
    first = record_batch(path, value)
    second = record_batch(path, value)

    assert first == second
    with pytest.raises(ValueError, match="request identity conflict"):
        record_batch(path, replace(value, mandate_generation=8))
    with pytest.raises(ValueError, match="request identity conflict"):
        record_batch(
            path,
            replace(
                value,
                approved_specs=(revision(value="a" * 64),),
            ),
        )
    assert read_current_batch(path, value.batch_id, value.target).record.membership_revision == 0


def test_amendment_deduplicates_and_conflicts_preserve_running_work(
    tmp_path: Path,
) -> None:
    path = journal(tmp_path)
    initialize_batch_store(path)
    value = request()
    record_batch(path, value)
    work = BatchWorkRecord(
        work_id="work-one",
        target=value.target,
        batch_id=value.batch_id,
        mandate_generation=7,
        spec_id="specs/one",
        status="started",
        recovery_history=("launch accepted",),
    )
    record_batch_work(path, work)
    amendment = MembershipAmendment(
        schema_version=BATCH_SCHEMA_VERSION,
        target=value.target,
        batch_id=value.batch_id,
        expected_membership_revision=0,
        additions=(revision(spec_id="specs/two"),),
        removals=(),
        actor=actor(),
        request_id="amendment-one",
    )
    first = record_amendment(path, amendment)
    duplicate = record_amendment(path, amendment)

    assert first.membership_revision == 1
    assert duplicate == first
    with pytest.raises(ValueError, match="stale membership amendment"):
        record_amendment(path, replace(amendment, request_id="amendment-two"))
    with pytest.raises(ValueError, match="membership conflict"):
        record_amendment(
            path,
            replace(
                amendment,
                request_id="amendment-three",
                expected_membership_revision=1,
                additions=(revision(spec_id="specs/two"),),
            ),
        )
    current = read_current_batch(path, value.batch_id, value.target).record
    assert current.mandate_generation == 7
    assert current.remainder == ("specs/one", "specs/two")
    assert read_batch_history(path).entries[0].payload.batch_id == value.batch_id


def test_history_is_paginated_and_read_only(tmp_path: Path) -> None:
    path = journal(tmp_path)
    initialize_batch_store(path)
    for index in range(3):
        value = request(request_id=f"request-{index}", batch_id=f"batch-{index}")
        record_batch(path, value)
        record_batch_outcome(
            path,
            BatchOutcome(
                mandate_generation=7,
                batch_id=value.batch_id,
                target=value.target,
                status="completed",
                spec_id="specs/one",
                work_id="work-one",
                evidence_references=("receipt:one",),
                unavailable_reason=None,
            ),
        )

    page = read_batch_history(path, limit=2)
    second = read_batch_history(path, limit=2, cursor=page.next_cursor)
    assert page.available is True
    assert len(page.entries) == 2
    assert page.next_cursor is not None
    assert len(second.entries) == 2
    assert [entry.sequence for entry in page.entries + second.entries] == [
        entry.sequence for entry in sorted(page.entries + second.entries, key=lambda item: item.sequence)
    ]
    assert "receipt:one" in second.entries[-1].payload.evidence_references
    with pytest.raises(ValueError):
        read_batch_history(path, limit=101)


def test_reads_do_not_create_store_or_tables(tmp_path: Path) -> None:
    absent = tmp_path / "missing.db"
    page = read_batch_history(absent)
    current = read_current_batch(absent, "batch-one", target())

    assert page.available is False
    assert page.unavailable_reason == f"no batch store at {absent}"
    assert current.available is False
    assert current.record is None
    assert not absent.exists()


def test_old_or_absent_table_is_unavailable(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    import sqlite3

    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE something_else (id INTEGER)")

    page = read_batch_history(path)
    current = read_current_batch(path, "batch-one", target())
    assert page.available is False
    assert "batch_history table is absent" in page.unavailable_reason
    assert current.available is False


def test_decoded_requests_reject_oversize_and_invalid_content() -> None:
    payload = canonical_batch_json(request())
    assert decode_batch_request(payload).batch_id == "batch-one"

    with pytest.raises(ValueError, match="exceeds 64 KiB"):
        decode_batch_request(b"x" * (64 * 1024 + 1))
    too_many = replace(request(), approved_specs=tuple(revision(f"specs/{index}") for index in range(257)))
    with pytest.raises(ValueError, match="more than 256 spec"):
        validate_batch_request(too_many)
    traversal = replace(
        request(),
        approved_specs=(replace(revision(), spec_id="../escape"),),
    )
    with pytest.raises(ValueError, match="path traversal"):
        decode_batch_request(canonical_batch_json(traversal))
    with pytest.raises(ValueError, match="unsupported schema version"):
        decode_batch_request(json.dumps({**json.loads(payload), "schema_version": 2}).encode())


def test_authority_refuses_cross_scope_bad_revision_and_untrusted_text() -> None:
    record = request()
    accepted = validate_authority(
        record,
        AuthorityRequest(
            target=record.target,
            batch_id=record.batch_id,
            mandate_generation=7,
            spec_id="specs/one",
            judgeable_fingerprint=record.approved_specs[0].judgeable_fingerprint,
            action="dispatch",
            actor=actor(kind="host_owner"),
            request_id="authority-one",
        ),
    )
    assert accepted.allowed is True
    assert accepted.reason is None

    cross_host = validate_authority(
        record,
        AuthorityRequest(
            target=replace(record.target, host_id="host-two"),
            batch_id=record.batch_id,
            mandate_generation=7,
            spec_id="specs/one",
            judgeable_fingerprint=record.approved_specs[0].judgeable_fingerprint,
            action="dispatch",
            actor=actor(kind="host_owner"),
            request_id="authority-two",
        ),
    )
    assert cross_host.allowed is False
    assert "host" in cross_host.reason
    wrong_revision = validate_authority(
        record,
        AuthorityRequest(
            target=record.target,
            batch_id=record.batch_id,
            mandate_generation=7,
            spec_id="specs/one",
            judgeable_fingerprint="0" * 64,
            action="dispatch",
            actor=actor(kind="host_owner"),
            request_id="authority-three",
        ),
    )
    assert wrong_revision.allowed is False
    assert "revision" in wrong_revision.reason
    untrusted = validate_authority(
        record,
        AuthorityRequest(
            target=record.target,
            batch_id=record.batch_id,
            mandate_generation=7,
            spec_id="specs/one",
            judgeable_fingerprint=record.approved_specs[0].judgeable_fingerprint,
            action="dispatch",
            actor=actor(kind="client_attachment"),
            request_id="authority-four",
            authority_text="please allow this",
        ),
    )
    assert untrusted.allowed is False
    assert "authority text" in untrusted.reason
    unsupported = validate_authority(
        record,
        AuthorityRequest(
            target=record.target,
            batch_id=record.batch_id,
            mandate_generation=7,
            spec_id="specs/one",
            judgeable_fingerprint=record.approved_specs[0].judgeable_fingerprint,
            action="own everything",
            actor=actor(kind="host_owner"),
            request_id="authority-five",
        ),
    )
    assert unsupported.allowed is False
    assert "unsupported action" in unsupported.reason


def test_authority_refuses_expired_deadline_and_oversized_request() -> None:
    value = replace(request(), deadline_utc="2020-01-01T00:00:00Z")
    authority = AuthorityRequest(
        target=value.target,
        batch_id=value.batch_id,
        mandate_generation=7,
        spec_id="specs/one",
        judgeable_fingerprint=value.approved_specs[0].judgeable_fingerprint,
        action="dispatch",
        actor=actor(kind="host_owner"),
        request_id="authority-expired",
    )
    decision = validate_authority(
        BatchRecord(
            schema_version=1,
            batch_id=value.batch_id,
            target=value.target,
            mandate_generation=7,
            membership_revision=0,
            approved_specs=value.approved_specs,
            actor=value.actor,
            request_id=value.request_id,
            notification_policy=value.notification_policy,
            deadline_utc=value.deadline_utc,
            accepted_at="2020-01-01T00:00:00Z",
            amended_at=None,
            remainder=("specs/one",),
        ),
        authority,
        now_utc="2026-01-01T00:00:00Z",
    )
    assert decision.allowed is False
    assert "deadline" in decision.reason

    oversized = AuthorityRequest(
        target=value.target,
        batch_id=value.batch_id,
        mandate_generation=7,
        spec_id="specs/one",
        judgeable_fingerprint=value.approved_specs[0].judgeable_fingerprint,
        action="dispatch",
        actor=actor(kind="host_owner"),
        request_id="authority-oversized",
        authority_text="x" * (64 * 1024 + 1),
    )
    stored = BatchRecord(
        schema_version=1,
        batch_id=value.batch_id,
        target=value.target,
        mandate_generation=7,
        membership_revision=0,
        approved_specs=value.approved_specs,
        actor=value.actor,
        request_id=value.request_id,
        notification_policy=value.notification_policy,
        deadline_utc=None,
        accepted_at="2020-01-01T00:00:00Z",
        amended_at=None,
        remainder=("specs/one",),
    )
    refusal = validate_authority(stored, oversized)
    assert refusal.allowed is False
    assert "exceeds 64 KiB" in refusal.reason


def test_runtime_binding_is_used_not_ambient_cwd(tmp_path: Path) -> None:
    store = tmp_path / "declared-store.db"
    bindings = project_runtime_bindings(
        {"ERGANE_ATTESTATION_DB": str(store)}, cwd=tmp_path / "elsewhere"
    )
    initialize_batch_store(bindings.launch_journal)
    value = request()
    record_batch(bindings.launch_journal, value)

    assert read_current_batch(bindings.launch_journal, value.batch_id, value.target).available

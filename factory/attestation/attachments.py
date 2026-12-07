"""Transactional, local-only team evidence attachments."""

from __future__ import annotations

import hashlib
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from factory.verify.models import PacketPolicy
from factory.attestation.journal import connect


ATTACHMENT_CATEGORIES = frozenset({
    "integration", "uat", "security", "code_quality", "sbom", "coverage",
})
RELATIONSHIPS = frozenset({"branch", "merge_group", "landed", "post_landing"})


@dataclass(frozen=True)
class AttachmentInput:
    subject: str
    subject_revision: str
    tested_revision: str
    run_id: str
    delivery_id: str
    producer: str
    submitter: str
    claimed_status: str
    content_digest: str
    category: str
    relationship: str
    attempted_revision: str | None = None
    landed_revision: str | None = None


@dataclass(frozen=True)
class AttachmentRecord:
    event_revision: str
    predecessor_revision: str | None
    subject: str
    target: str
    epic_id: str
    node_id: str
    subject_revision: str
    tested_revision: str
    run_id: str
    delivery_id: str
    producer: str
    submitter: str
    claimed_status: str
    content_sha256: str
    category: str
    relationship: str
    attempted_revision: str | None
    landed_revision: str | None
    size: int
    retention: str


def read_attachment_events(path: str | Path, subject: str | None = None) -> tuple[AttachmentRecord, ...]:
    fields = (
        "event_revision", "predecessor_revision", "subject", "target", "epic_id", "node_id",
        "subject_revision", "tested_revision", "run_id", "delivery_id", "producer", "submitter",
        "claimed_status", "content_sha256", "category", "relationship", "attempted_revision",
        "landed_revision", "size", "retention",
    )
    query = f"SELECT {', '.join(fields)} FROM attachment_events"
    parameters: tuple[object, ...] = ()
    if subject is not None:
        target, epic_id, node_id = _subject(subject)
        query += " WHERE target = ? AND epic_id = ? AND node_id = ?"
        parameters = (target, epic_id, node_id)
    query += " ORDER BY delivery_id"
    try:
        with closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            return tuple(AttachmentRecord(**dict(row)) for row in connection.execute(query, parameters))
    except sqlite3.OperationalError:
        return ()


def read_attachment_content(path: str | Path, event_revision: str) -> bytes:
    with closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as connection:
        row = connection.execute(
            "SELECT content FROM attachment_events WHERE event_revision = ?",
            (event_revision,),
        ).fetchone()
    if row is None:
        raise ValueError(f"missing attachment event {event_revision}")
    return bytes(row[0])


def attach_attachment(
    path: str | Path,
    input_value: AttachmentInput | dict[str, object],
    content: bytes,
    *,
    policy: PacketPolicy | None = None,
) -> AttachmentRecord:
    if isinstance(input_value, dict):
        input_value = AttachmentInput(**input_value)
    _validate(input_value, content, policy)
    target, epic_id, node_id = _subject(input_value.subject)
    digest = hashlib.sha256(content).hexdigest()
    retention = policy.retention if policy is not None else "preserve"
    event_revision = hashlib.sha256(
        "\0".join((
            input_value.subject, input_value.subject_revision, input_value.tested_revision,
            input_value.run_id, input_value.delivery_id, input_value.producer,
            input_value.submitter, input_value.claimed_status, digest,
            input_value.category, input_value.relationship,
            input_value.attempted_revision or "", input_value.landed_revision or "",
            str(len(content)), retention,
        )).encode("utf-8")
    ).hexdigest()

    connection = connect(path)
    connection.execute("PRAGMA busy_timeout = 30000")
    try:
        connection.execute("BEGIN IMMEDIATE")
        recorded = sorted(
            str(row[0])
            for row in connection.execute(
                "SELECT DISTINCT spec_revision FROM launches"
                " WHERE target = ? AND epic_id = ? AND node_id = ?",
                (target, epic_id, node_id),
            )
        )
        if not recorded:
            raise ValueError(f"unknown subject: {input_value.subject}")
        if input_value.subject_revision not in recorded:
            raise ValueError(
                f"subject revision mismatch: {input_value.subject_revision}"
                f" is not one of the subject's recorded revisions: {', '.join(recorded)}"
            )
        existing = connection.execute(
            "SELECT content_sha256, subject_revision, tested_revision, run_id, producer,"
            " submitter, claimed_status, category, relationship, attempted_revision,"
            " landed_revision FROM attachment_events"
            " WHERE target = ? AND epic_id = ? AND node_id = ? AND delivery_id = ?",
            (target, epic_id, node_id, input_value.delivery_id),
        ).fetchone()
        if existing is not None and existing[0] == digest:
            if tuple(existing[1:]) != _metadata(input_value):
                raise ValueError("delivery conflict: same delivery ID has different metadata")
            record = next((record for record in read_attachment_events(
                path, input_value.subject
            ) if record.delivery_id == input_value.delivery_id), None)
            if record is None:
                raise RuntimeError("accepted attachment disappeared")
            connection.commit()
            return record
        if existing is not None:
            raise ValueError("delivery conflict: same delivery ID has different bytes")
        total = connection.execute(
            "SELECT COALESCE(SUM(size), 0) FROM attachment_events"
            " WHERE target = ? AND epic_id = ? AND node_id = ?",
            (target, epic_id, node_id),
        ).fetchone()[0]
        if policy is not None and total + len(content) > policy.max_total_attachment_bytes:
            raise ValueError("attachment total exceeds policy max_total_attachment_bytes")
        predecessor = connection.execute(
            "SELECT event_revision FROM attachment_events"
            " WHERE target = ? AND epic_id = ? AND node_id = ?"
            " ORDER BY rowid DESC LIMIT 1",
            (target, epic_id, node_id),
        ).fetchone()
        values = {
            "event_revision": event_revision,
            "predecessor_revision": predecessor[0] if predecessor else None,
            "subject": input_value.subject,
            "target": target,
            "epic_id": epic_id,
            "node_id": node_id,
            "subject_revision": input_value.subject_revision,
            "tested_revision": input_value.tested_revision,
            "run_id": input_value.run_id,
            "delivery_id": input_value.delivery_id,
            "producer": input_value.producer,
            "submitter": input_value.submitter,
            "claimed_status": input_value.claimed_status,
            "content_sha256": digest,
            "category": input_value.category,
            "relationship": input_value.relationship,
            "attempted_revision": input_value.attempted_revision,
            "landed_revision": input_value.landed_revision,
            "size": len(content),
            "retention": retention,
            "content": content,
        }
        connection.execute(
            "INSERT INTO attachment_events ("
            + ", ".join(values) + ") VALUES (" + ", ".join("?" for _ in values) + ")",
            tuple(values.values()),
        )
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()
    return next(record for record in read_attachment_events(path, input_value.subject)
                if record.event_revision == event_revision)


def _metadata(value: AttachmentInput) -> tuple[object, ...]:
    """The fields that tell one delivery of one ID from another."""
    return (
        value.subject_revision, value.tested_revision, value.run_id, value.producer,
        value.submitter, value.claimed_status, value.category, value.relationship,
        value.attempted_revision, value.landed_revision,
    )


def _subject(value: str) -> tuple[str, str, str]:
    if not value or ":" not in value or "/" not in value.partition(":")[2]:
        raise ValueError("subject must be TARGET:EPIC/NODE")
    target, remainder = value.split(":", 1)
    epic_id, node_id = remainder.split("/", 1)
    if not all((target, epic_id, node_id)):
        raise ValueError("subject must be TARGET:EPIC/NODE")
    return target, epic_id, node_id


def _validate(value: AttachmentInput, content: bytes, policy: PacketPolicy | None) -> None:
    _subject(value.subject)
    required = (
        "subject_revision", "tested_revision", "run_id", "delivery_id", "producer",
        "submitter", "claimed_status", "content_digest", "category", "relationship",
    )
    if any(not getattr(value, field) for field in required):
        raise ValueError("subject revision, tested revision, run/delivery ID, producer, submitter, claimed status, content digest, category, and relationship are required")
    if hashlib.sha256(content).hexdigest() != value.content_digest:
        raise ValueError("content digest mismatch")
    if value.category not in ATTACHMENT_CATEGORIES:
        raise ValueError(f"unknown attachment category: {value.category}")
    if value.relationship not in RELATIONSHIPS:
        raise ValueError(f"unknown relationship: {value.relationship}")
    if value.relationship in {"branch", "merge_group"}:
        if not value.attempted_revision:
            raise ValueError("branch and merge-group evidence require attempted_revision")
        if value.tested_revision == value.attempted_revision:
            raise ValueError("branch and merge-group tested revisions must be distinct from attempted content")
    if value.relationship in {"landed", "post_landing"} and not value.landed_revision:
        raise ValueError("landed and post-landing evidence require landed_revision")
    if policy is None:
        return
    if policy.categories and value.category not in policy.categories:
        raise ValueError(f"category {value.category} is not selected by team policy")
    if len(content) > policy.max_attachment_bytes:
        raise ValueError("attachment exceeds policy max_attachment_bytes")

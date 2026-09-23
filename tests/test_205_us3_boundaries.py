from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from factory.operator.brief import build_brief
from factory.operator.context_models import (
    CaptureStatus,
    ContextKind,
    ContextScope,
    OperatorIdentity,
    ProjectIdentity,
    SessionIdentity,
)
from factory.operator.context_store import ContextStore


def operator(name: str) -> OperatorIdentity:
    return OperatorIdentity(f"operator-{name}", f"{name}-personal-bank")


def project(name: str) -> ProjectIdentity:
    return ProjectIdentity(
        f"project-{name}",
        f"org/{name}",
        f"runtime-{name}",
    )


def session(name: str) -> SessionIdentity:
    return SessionIdentity(
        "shared-host",
        "shared-boot",
        f"operator-{name}",
        f"project-{name}",
        f"session-{name}",
        "shared-provider",
        "same-native-id",
        3,
        "authorized-task",
    )


def visible_text(message: object) -> str:
    return "".join(chunk.text for chunk in message.chunks)


def test_two_operator_and_project_collisions_remain_scoped(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    for name in ("alpha", "bravo"):
        identity = session(name)
        store.capture_visible(
            identity,
            source_id="same-source",
            sequence=1,
            role="user",
            content=f"{name} fact",
            project=project(name),
        )
        store.retain_context(
            operator(name),
            logical_key="same-personal-key",
            scope=ContextScope.PERSONAL,
            kind=ContextKind.PREFERENCE,
            text=f"{name} personal correction",
            source_identity=f"operator-{name}",
            evidence_references=[],
        )
        store.retain_context(
            project(name),
            logical_key="same-project-key",
            scope=ContextScope.PROJECT,
            kind=ContextKind.EXPLICIT_DECISION,
            text=f"{name} project authority",
            source_identity=f"project-{name}",
            evidence_references=[],
            is_authority=True,
        )

    alpha_brief = build_brief(
        store,
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="shared-host",
    )
    bravo_brief = build_brief(
        store,
        operator_id="operator-bravo",
        project_id="project-bravo",
        host_id="shared-host",
    )
    alpha_page = store.page_visible(
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="shared-host",
        provider="shared-provider",
        native_session_id="same-native-id",
        session_uuid="session-alpha",
    )
    alpha_visible = store.get_visible(
        "project-alpha",
        "shared-host",
        "same-source",
        operator_id="operator-alpha",
        session_uuid="session-alpha",
        provider="shared-provider",
        native_session_id="same-native-id",
    )

    assert [visible_text(message) for message in alpha_page.messages] == ["alpha fact"]
    assert alpha_visible.chunks[0].text == "alpha fact"
    assert alpha_visible.provenance.target_reference == "org/alpha"
    assert [revision.text for revision in alpha_brief.context_revisions] == [
        "alpha personal correction",
        "alpha project authority",
    ]
    assert [revision.text for revision in bravo_brief.context_revisions] == [
        "bravo personal correction",
        "bravo project authority",
    ]
    assert alpha_brief.authority_references != bravo_brief.authority_references
    assert alpha_brief.history_pointer.count == 1


def test_concurrent_heads_are_scoped_not_crossed(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    alpha = operator("alpha")
    bravo = operator("bravo")
    alpha_head = store.retain_context(
        alpha,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.TENTATIVE_LESSON,
        text="alpha original",
        source_identity="operator-alpha",
        evidence_references=[],
    )
    bravo_head = store.retain_context(
        bravo,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.TENTATIVE_LESSON,
        text="bravo original",
        source_identity="operator-bravo",
        evidence_references=[],
    )
    alpha_conflict = store.retain_context(
        alpha,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.TENTATIVE_LESSON,
        text="alpha correction",
        source_identity="operator-alpha",
        evidence_references=[],
        parent_revisions=[alpha_head.revision_id],
    )
    alpha_second_head = store.retain_context(
        alpha,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.TENTATIVE_LESSON,
        text="alpha alternate",
        source_identity="operator-alpha",
        evidence_references=[],
        parent_revisions=[alpha_head.revision_id],
    )
    alpha_brief = build_brief(
        store,
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="shared-host",
    )
    bravo_brief = build_brief(
        store,
        operator_id="operator-bravo",
        project_id="project-bravo",
        host_id="shared-host",
    )

    assert alpha_brief.conflict_keys == ["same-key"]
    assert set(alpha_brief.conflicts["same-key"]) == {
        alpha_conflict.revision_id,
        alpha_second_head.revision_id,
    }
    assert bravo_brief.conflict_keys == []
    assert bravo_head.revision_id not in {
        revision.revision_id for revision in alpha_brief.context_revisions
    }
    assert bravo_head.revision_id not in alpha_brief.conflicts["same-key"]


def test_multibyte_chunks_and_caller_limits_cannot_exceed_contract(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    identity = session("alpha")
    multibyte = "é" * 11_000
    multibyte_message = store.capture_visible(
        identity,
        source_id="multibyte",
        sequence=1,
        role="user",
        content=multibyte,
    )
    oversized = "x" * 110_000
    for sequence in range(1, 4):
        store.capture_visible(
            identity,
            source_id=f"history-{sequence}",
            sequence=sequence,
            role="user",
            content=oversized,
        )

    page = store.page_visible(
        project_id="project-alpha",
        host_id="shared-host",
        limit=500,
        max_bytes=1024 * 1024 * 1024,
    )
    older = store.page_visible(
        project_id="project-alpha",
        host_id="shared-host",
        older_than=3,
        limit=1,
    )

    assert visible_text(multibyte_message.message) == multibyte
    assert all(len(chunk.text.encode("utf-8")) <= 16_384 for chunk in multibyte_message.message.chunks)
    assert 0 < len(page.messages) <= 3
    assert page.bytes_used <= 256 * 1024
    assert older.older_available is True
    assert [message.sequence for message in older.messages] == [2]


def test_whole_brief_serialization_is_bounded(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    identity = operator("alpha")
    head = store.retain_context(
        identity,
        logical_key="conflicting",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.TENTATIVE_LESSON,
        text="original",
        source_identity="operator-alpha",
        evidence_references=[],
    )
    for index in range(80):
        store.retain_context(
            identity,
            logical_key="conflicting",
            scope=ContextScope.PERSONAL,
            kind=ContextKind.TENTATIVE_LESSON,
            text=f"conflict-{index} " + "z" * 900,
            source_identity="operator-alpha",
            evidence_references=[],
            parent_revisions=[head.revision_id],
        )
    for sequence in range(1, 5):
        store.capture_visible(
            session("alpha"),
            source_id=f"history-{sequence}",
            sequence=sequence,
            role="user",
            content=f"history {sequence}",
            project=project("alpha"),
        )

    brief = build_brief(
        store,
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="shared-host",
    )
    serialized = json.dumps(brief, default=lambda value: value.value if hasattr(value, "value") else str(value), separators=(",", ":"))

    assert len(serialized.encode("utf-8")) <= 32_768
    assert brief.bytes_used <= 32_768
    assert serialized.count("scope") >= 1
    assert serialized.count("correction") >= 1
    assert serialized.count("authority") >= 1
    assert "history" in serialized
    assert "facts" in serialized


def test_deletion_is_targeted_exact_and_idempotent(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    target = session("alpha")
    unrelated = session("bravo")
    store.capture_visible(target, source_id="delete-me", sequence=1, role="user", content="delete", project=project("alpha"))
    store.capture_visible(unrelated, source_id="delete-me", sequence=1, role="user", content="keep", project=project("bravo"))
    target_revision = store.retain_context(
        operator("alpha"),
        logical_key="target-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="target retain",
        source_identity="operator-alpha",
        evidence_references=["shared-host:session-alpha:delete-me"],
        conversation_id="delete-me",
        conversation_project_id="project-alpha",
    )
    unrelated_revision = store.retain_context(
        operator("bravo"),
        logical_key="unrelated-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="unrelated retain",
        source_identity="operator-bravo",
        evidence_references=["shared-host:session-bravo:delete-me"],
    )
    target_retain = store.queue_retain(target_revision.revision_id)
    unrelated_retain = store.queue_retain(unrelated_revision.revision_id)
    unrelated_message_before = tuple(
        store._connection.execute(
            """SELECT message_id, source_id, sequence, role, chunks, provenance, status, source_complete
            FROM messages WHERE source_id='delete-me'
            AND json_extract(provenance, '$.operator_id')='operator-bravo'"""
        ).fetchone()
    )
    unrelated_revision_before = tuple(
        store._connection.execute(
            "SELECT * FROM revisions WHERE revision_id=?", (unrelated_revision.revision_id,)
        ).fetchone()
    )
    unrelated_retain_before = tuple(
        store._connection.execute(
            "SELECT * FROM retain_queue WHERE operation_id=?", (unrelated_retain.operation_id,)
        ).fetchone()
    )

    deletion = store.delete_conversation(
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="shared-host",
        session_uuid="session-alpha",
        provider="shared-provider",
        native_session_id="same-native-id",
        conversation_id="delete-me",
        deletion_generation=7,
    )
    repeated = store.delete_conversation(
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="shared-host",
        session_uuid="session-alpha",
        provider="shared-provider",
        native_session_id="same-native-id",
        conversation_id="delete-me",
        deletion_generation=7,
    )
    resurrection = store.capture_visible(
        target,
        source_id="delete-me",
        sequence=1,
        role="user",
        content="late",
        project=project("alpha"),
        tombstones=deletion.tombstones,
    )
    kept = store.get_visible("project-bravo", "shared-host", "delete-me")
    first_ack = store.acknowledge_tombstone(
        "derived-store",
        "delete-me",
        operator_id="operator-alpha",
        project_id="project-alpha",
        deletion_generation=7,
    )
    second_ack = store.acknowledge_tombstone(
        "derived-store",
        "delete-me",
        operator_id="operator-alpha",
        project_id="project-alpha",
        deletion_generation=7,
    )
    other_store_ack = store.acknowledge_tombstone(
        "another-store",
        "delete-me",
        operator_id="operator-alpha",
        project_id="project-alpha",
        deletion_generation=7,
    )
    wrong_ack = store.acknowledge_tombstone(
        "wrong-store",
        "delete-me",
        operator_id="operator-bravo",
        project_id="project-alpha",
        deletion_generation=7,
    )

    assert deletion.local_deleted is True
    assert deletion.tombstones == (
        (store._tombstone("operator-alpha", "project-alpha", "delete-me", ())),
    )
    assert deletion.tombstones[0].deletion_generation == 7
    assert repeated.tombstones == deletion.tombstones
    assert deletion.cancelled_retains == [target_retain.operation_id]
    assert [retain.operation_id for retain in store.pending_retains()] == [unrelated_retain.operation_id]
    assert store.page_visible(project_id="project-alpha", host_id="shared-host").messages == []
    assert kept.provenance.project_id == "project-bravo"
    assert kept.provenance.session_uuid == "session-bravo"
    assert kept.chunks[0].text == "keep"
    unrelated_message_after = tuple(
        store._connection.execute(
            """SELECT message_id, source_id, sequence, role, chunks, provenance, status, source_complete
            FROM messages WHERE source_id='delete-me'
            AND json_extract(provenance, '$.operator_id')='operator-bravo'"""
        ).fetchone()
    )
    unrelated_revision_after = tuple(
        store._connection.execute(
            "SELECT * FROM revisions WHERE revision_id=?", (unrelated_revision.revision_id,)
        ).fetchone()
    )
    unrelated_retain_after = tuple(
        store._connection.execute(
            "SELECT * FROM retain_queue WHERE operation_id=?", (unrelated_retain.operation_id,)
        ).fetchone()
    )
    assert unrelated_message_after == unrelated_message_before
    assert unrelated_revision_after == unrelated_revision_before
    assert unrelated_retain_after == unrelated_retain_before
    assert resurrection.status == CaptureStatus.CONFLICT
    assert first_ack is True and other_store_ack is True
    assert second_ack is False and wrong_ack is False


def test_existing_v1_store_migrates_to_exact_ack_identity(tmp_path: Path) -> None:
    database = tmp_path / "context-v1.sqlite3"
    connection = sqlite3.connect(database)
    connection.executescript(
        """
        CREATE TABLE context_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE operators (operator_id TEXT PRIMARY KEY, personal_bank TEXT NOT NULL);
        CREATE TABLE projects (project_id TEXT PRIMARY KEY, target_reference TEXT NOT NULL, runtime_reference TEXT NOT NULL);
        CREATE TABLE sessions (session_uuid TEXT PRIMARY KEY, identity TEXT NOT NULL);
        CREATE TABLE messages (message_id TEXT PRIMARY KEY, source_id TEXT NOT NULL, sequence INTEGER NOT NULL,
          role TEXT NOT NULL, chunks TEXT NOT NULL, provenance TEXT NOT NULL, status TEXT NOT NULL,
          source_complete INTEGER NOT NULL);
        CREATE TABLE revisions (revision_id TEXT PRIMARY KEY, logical_key TEXT NOT NULL, parents TEXT NOT NULL,
          scope TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, evidence TEXT NOT NULL,
          verification_label TEXT NOT NULL, source_identity TEXT NOT NULL, is_authority INTEGER NOT NULL,
          operator_id TEXT NOT NULL, project_id TEXT NOT NULL);
        CREATE TABLE tombstones (operator_id TEXT NOT NULL, project_id TEXT NOT NULL,
          conversation_id TEXT NOT NULL, deletion_generation INTEGER NOT NULL, content TEXT NOT NULL,
          PRIMARY KEY (operator_id, project_id, conversation_id));
        CREATE TABLE retain_queue (operation_id TEXT PRIMARY KEY, revision_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL);
        CREATE TABLE tombstone_acknowledgements (managed_store TEXT NOT NULL, operator_id TEXT NOT NULL,
          project_id TEXT NOT NULL, conversation_id TEXT NOT NULL,
          PRIMARY KEY (managed_store, operator_id, project_id, conversation_id));
        INSERT INTO context_meta VALUES ('version', '1');
        INSERT INTO tombstones VALUES ('operator-alpha', 'project-alpha', 'delete-me', 1, '');
        INSERT INTO tombstone_acknowledgements VALUES ('old-store', 'operator-alpha', 'project-alpha', 'delete-me');
        """
    )
    connection.commit()
    connection.close()

    store = ContextStore(tmp_path)
    acknowledged = store.acknowledge_tombstone(
        "new-store",
        "delete-me",
        operator_id="operator-alpha",
        project_id="project-alpha",
        deletion_generation=1,
    )

    assert acknowledged is True
    assert store._connection.execute(
        "SELECT value FROM context_meta WHERE key='version'"
    ).fetchone()[0] == "2"

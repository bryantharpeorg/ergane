from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from factory.operator.brief import build_brief, serialize_brief
from factory.operator.context_models import (
    CaptureStatus,
    ContextKind,
    ContextScope,
    OperatorIdentity,
    ProjectIdentity,
    SessionIdentity,
)
from factory.operator.context_models import encode_utf8_chunks
from factory.operator.context_store import ContextStore


def project(project_id: str, target: str) -> ProjectIdentity:
    return ProjectIdentity(project_id, target, f"runtime-{project_id}")


def operator(operator_id: str) -> OperatorIdentity:
    return OperatorIdentity(operator_id, f"{operator_id}-bank")


def session(
    operator_id: str,
    project_id: str,
    host_id: str,
    *,
    session_uuid: str,
    provider: str,
    native_session_id: str = "same-native-id",
    generation: int = 1,
) -> SessionIdentity:
    return SessionIdentity(
        host_id,
        "same-boot-id",
        operator_id,
        project_id,
        session_uuid,
        provider,
        native_session_id,
        generation,
        f"task-{operator_id}-{project_id}",
    )


def test_colliding_ids_and_logical_keys_remain_scoped(
    tmp_path: Path,
) -> None:
    store = ContextStore(tmp_path, create=True)
    alpha_operator = operator("operator-alpha")
    bravo_operator = operator("operator-bravo")
    alpha_project = project("project-alpha", "org/alpha")
    bravo_project = project("project-bravo", "org/bravo")
    alpha_session = session(
        "operator-alpha",
        "project-alpha",
        "same-host",
        session_uuid="same-session-uuid",
        provider="provider-alpha",
    )
    bravo_session = session(
        "operator-bravo",
        "project-bravo",
        "same-host",
        session_uuid="same-session-uuid",
        provider="provider-bravo",
    )

    alpha_message = store.capture_visible(
        alpha_session,
        source_id="same-source-id",
        sequence=1,
        role="user",
        content="Alpha fact: authority A.",
        project=alpha_project,
    )
    bravo_message = store.capture_visible(
        bravo_session,
        source_id="same-source-id",
        sequence=1,
        role="assistant",
        content="Bravo fact: authority B.",
        project=bravo_project,
    )
    alpha_preference = store.retain_context(
        alpha_operator,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Alpha prefers A.",
        source_identity=alpha_operator.operator_id,
        evidence_references=[],
    )
    bravo_preference = store.retain_context(
        bravo_operator,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Bravo prefers B.",
        source_identity=bravo_operator.operator_id,
        evidence_references=[],
    )
    alpha_authority = store.retain_context(
        alpha_project,
        logical_key="same-authority",
        scope=ContextScope.PROJECT,
        kind=ContextKind.EXPLICIT_DECISION,
        text="Alpha authority A.",
        source_identity=alpha_project.project_id,
        evidence_references=[],
        is_authority=True,
        operator_id=alpha_operator.operator_id,
    )
    bravo_authority = store.retain_context(
        bravo_project,
        logical_key="same-authority",
        scope=ContextScope.PROJECT,
        kind=ContextKind.EXPLICIT_DECISION,
        text="Bravo authority B.",
        source_identity=bravo_project.project_id,
        evidence_references=[],
        is_authority=True,
        operator_id=bravo_operator.operator_id,
    )
    with pytest.raises(ValueError, match="parent revision belongs to a different scope"):
        store.retain_context(
            alpha_project,
            logical_key="foreign-parent",
            scope=ContextScope.PROJECT,
            kind=ContextKind.VERIFIED_FACT,
            text="Foreign parent.",
            source_identity=alpha_project.project_id,
            evidence_references=[],
            parent_revisions=[bravo_authority.revision_id],
            operator_id=alpha_operator.operator_id,
        )

    alpha_visible = store.get_visible(
        "project-alpha",
        "same-host",
        "same-source-id",
        operator_id="operator-alpha",
        session_uuid="same-session-uuid",
        provider="provider-alpha",
        native_session_id="same-native-id",
    )
    bravo_visible = store.get_visible(
        "project-bravo",
        "same-host",
        "same-source-id",
        operator_id="operator-bravo",
        session_uuid="same-session-uuid",
        provider="provider-bravo",
        native_session_id="same-native-id",
    )
    alpha_brief = build_brief(
        store,
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="same-host",
    )
    bravo_brief = build_brief(
        store,
        operator_id="operator-bravo",
        project_id="project-bravo",
        host_id="same-host",
    )

    assert alpha_visible.message_id == alpha_message.message_id
    assert bravo_visible.message_id == bravo_message.message_id
    assert alpha_visible.chunks[0].text == "Alpha fact: authority A."
    assert bravo_visible.chunks[0].text == "Bravo fact: authority B."
    assert alpha_visible.provenance.operator_id == "operator-alpha"
    assert alpha_visible.provenance.target_reference == "org/alpha"
    assert bravo_visible.provenance.target_reference == "org/bravo"
    assert {revision.revision_id for revision in alpha_brief.context_revisions} == {
        alpha_preference.revision_id,
        alpha_authority.revision_id,
    }
    assert {revision.revision_id for revision in bravo_brief.context_revisions} == {
        bravo_preference.revision_id,
        bravo_authority.revision_id,
    }
    assert alpha_brief.authority_references == [alpha_authority.revision_id]
    assert bravo_brief.authority_references == [bravo_authority.revision_id]
    assert alpha_brief.authority_mode == "reference_only"
    assert bravo_brief.authority_mode == "reference_only"
    with pytest.raises((ValueError, TypeError)):
        store.page_visible(project_id="project-alpha", host_id="same-host")


def test_identical_revision_content_stays_scoped(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    alpha = operator("operator-alpha")
    bravo = operator("operator-bravo")

    alpha_revision = store.retain_context(
        alpha,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Identical text.",
        source_identity="same-source",
        evidence_references=[],
    )
    bravo_revision = store.retain_context(
        bravo,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Identical text.",
        source_identity="same-source",
        evidence_references=[],
    )

    assert alpha_revision.revision_id != bravo_revision.revision_id
    assert bravo_revision.revision_id in {
        revision.revision_id
        for revision in build_brief(
            store,
            operator_id="operator-bravo",
            project_id="project-bravo",
            host_id="same-host",
        ).context_revisions
    }


def test_one_conversation_retains_ordered_message_sequences(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    conversation = session(
        "operator-alpha",
        "project-alpha",
        "same-host",
        session_uuid="session-alpha",
        provider="provider-alpha",
    )
    first = store.capture_visible(
        conversation,
        source_id="conversation",
        sequence=1,
        role="user",
        content="first",
    )
    second = store.capture_visible(
        conversation,
        source_id="conversation",
        sequence=2,
        role="assistant",
        content="second",
    )
    page = store.page_visible(
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="same-host",
        limit=2,
    )

    assert [message.message_id for message in page.messages] == [
        second.message_id,
        first.message_id,
    ]
    assert page.older_available is False


def test_exact_session_provenance_selects_colliding_native_ids(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    messages = {}
    for provider in ("provider-alpha", "provider-bravo"):
        provenance_session = session(
            "operator-alpha",
            "project-alpha",
            "same-host",
            session_uuid=f"session-{provider}",
            provider=provider,
        )
        messages[provider] = store.capture_visible(
            provenance_session,
            source_id="same-source-id",
            sequence=1,
            role="user",
            content=f"message-{provider}",
        )

    for provider, message in messages.items():
        visible = store.get_visible(
            "project-alpha",
            "same-host",
            "same-source-id",
            operator_id="operator-alpha",
            session_uuid=f"session-{provider}",
            provider=provider,
            native_session_id="same-native-id",
        )
        assert visible.message_id == message.message_id
        assert visible.provenance.provider == provider


def test_utf8_chunking_terminates_at_multibyte_boundary_and_reassembles() -> None:
    script = (
        "from factory.operator.context_models import encode_utf8_chunks\n"
        "text = '\\U0001f600' * 4097\n"
        "chunks = encode_utf8_chunks(text)\n"
        "encoded = [chunk.text.encode('utf-8') for chunk in chunks]\n"
        "assert chunks\n"
        "assert b''.join(encoded) == text.encode('utf-8')\n"
        "assert all(len(value) <= 16384 for value in encoded)\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        check=False,
        timeout=2,
    )
    assert completed.returncode == 0, completed.stderr.decode()
    for count in (4096, 4097):
        text = "\U0001f600" * count
        chunks = encode_utf8_chunks(text)
        assert chunks
        assert all(0 < len(chunk.text.encode("utf-8")) <= 16_384 for chunk in chunks)
        assert b"".join(chunk.text.encode("utf-8") for chunk in chunks) == text.encode("utf-8")


def test_page_ignores_oversized_caller_limits_and_truthfully_reports_older(
    tmp_path: Path,
) -> None:
    store = ContextStore(tmp_path, create=True)
    alpha_session = session(
        "operator-alpha",
        "project-alpha",
        "same-host",
        session_uuid="session-alpha",
        provider="provider-alpha",
    )
    for sequence in range(1, 102):
        store.capture_visible(
            alpha_session,
            source_id=f"source-{sequence}",
            sequence=sequence,
            role="user",
            content="message" * 100,
        )

    oversized_page = store.page_visible(
        operator_id="operator-alpha",
        project_id="project-alpha",
        limit=999,
        max_bytes=999_999,
    )
    oldest_page = store.page_visible(
        operator_id="operator-alpha",
        project_id="project-alpha",
        older_than=1,
        limit=999,
        max_bytes=999_999,
    )

    assert len(oversized_page.messages) == 100
    assert oversized_page.bytes_used <= 256 * 1024
    assert oversized_page.older_available is True
    assert oldest_page.messages == []
    assert oldest_page.older_available is False


def test_page_byte_cap_precedes_the_full_message_page(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    alpha_session = session(
        "operator-alpha",
        "project-alpha",
        "same-host",
        session_uuid="session-alpha",
        provider="provider-alpha",
    )
    for sequence in range(1, 102):
        store.capture_visible(
            alpha_session,
            source_id=f"source-{sequence}",
            sequence=sequence,
            role="user",
            content="x" * 3_000,
        )

    page = store.page_visible(
        operator_id="operator-alpha",
        project_id="project-alpha",
        limit=999,
        max_bytes=999_999,
    )

    assert len(page.messages) <= 100
    assert page.bytes_used <= 256 * 1024
    assert page.older_available is True


def test_final_native_brief_serialization_stays_at_the_32_kib_boundary(
    tmp_path: Path,
) -> None:
    store = ContextStore(tmp_path, create=True)
    identity = operator("operator-alpha")
    for key_index in range(100):
        key = f"{'k' * 128}-{key_index:03d}"
        if key_index == 99:
            key += "x" * 1221
        if key_index == 0:
            key += "x" * 281
        for revision_index in range(3):
            store.retain_context(
                identity,
                logical_key=key,
                scope=ContextScope.PERSONAL,
                kind=ContextKind.TENTATIVE_LESSON,
                text=f"revision-{revision_index}",
                source_identity=identity.operator_id,
                evidence_references=[],
                revision_id=f"revision-{key_index:03d}-{revision_index}",
            )

    brief = build_brief(
        store,
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="same-host",
    )
    serialized = serialize_brief(brief)
    parsed = json.loads(serialized)

    assert len(parsed["conflicts"]) == 98
    assert len(parsed["conflict_keys"]) == 98
    assert "conflicts" in parsed["omitted_sections"]
    assert len(serialized.encode("utf-8")) <= 32_768
    assert brief.bytes_used == len(serialized.encode("utf-8"))


def test_scoped_deletion_is_idempotent_and_preserves_unrelated_work(
    tmp_path: Path,
) -> None:
    store = ContextStore(tmp_path, create=True)
    target_session = session(
        "operator-alpha",
        "project-alpha",
        "same-host",
        session_uuid="session-alpha",
        provider="provider-alpha",
    )
    unrelated_session = session(
        "operator-bravo",
        "project-bravo",
        "same-host",
        session_uuid="session-alpha",
        provider="provider-alpha",
    )
    target_revision = store.retain_context(
        project("project-alpha", "org/alpha"),
        logical_key="target-key",
        scope=ContextScope.PROJECT,
        kind=ContextKind.PREFERENCE,
        text="Target derived context.",
        source_identity="operator-alpha",
        evidence_references=[],
        conversation_id="same-source-id",
        operator_id="operator-alpha",
    )
    unrelated_revision = store.retain_context(
        project("project-bravo", "org/bravo"),
        logical_key="unrelated-key",
        scope=ContextScope.PROJECT,
        kind=ContextKind.PREFERENCE,
        text="Unrelated derived context.",
        source_identity="operator-bravo",
        evidence_references=[],
        operator_id="operator-bravo",
    )
    target_retain = store.queue_retain(
        target_revision.revision_id,
        operator_id="operator-alpha",
        project_id="project-alpha",
        conversation_id="same-source-id",
    )
    unrelated_retain = store.queue_retain(unrelated_revision.revision_id)
    store.capture_visible(
        target_session,
        source_id="same-source-id",
        sequence=1,
        role="user",
        content="Delete target conversation.",
        project=project("project-alpha", "org/alpha"),
    )
    store.capture_visible(
        unrelated_session,
        source_id="same-source-id",
        sequence=1,
        role="user",
        content="Keep unrelated conversation.",
        project=project("project-bravo", "org/bravo"),
    )

    def unrelated_state() -> str:
        connection = store._connection
        values = {
            "messages": connection.execute(
                "SELECT * FROM messages WHERE source_id!='same-source-id' "
                "OR json_extract(provenance, '$.operator_id')!='operator-alpha'"
            ).fetchall(),
            "revisions": connection.execute(
                "SELECT * FROM revisions WHERE revision_id!=?",
                (target_revision.revision_id,),
            ).fetchall(),
            "revision_conversations": connection.execute(
                "SELECT * FROM revision_conversations WHERE revision_id!=?",
                (target_revision.revision_id,),
            ).fetchall(),
            "retain_queue": connection.execute(
                "SELECT * FROM retain_queue WHERE revision_id!=?",
                (target_revision.revision_id,),
            ).fetchall(),
            "unrelated_visible": store.page_visible(
                operator_id="operator-bravo",
                project_id="project-bravo",
                host_id="same-host",
                session_uuid="session-alpha",
                provider="provider-bravo",
            ).messages,
        }
        return json.dumps(values, default=lambda row: tuple(row), sort_keys=True)

    before = unrelated_state()
    first_deletion = store.delete_conversation(
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="same-host",
        session_uuid="session-alpha",
        conversation_id="same-source-id",
        deletion_generation=3,
    )
    second_deletion = store.delete_conversation(
        operator_id="operator-alpha",
        project_id="project-alpha",
        host_id="same-host",
        session_uuid="session-alpha",
        conversation_id="same-source-id",
        deletion_generation=3,
    )
    resurrection = store.capture_visible(
        target_session,
        source_id="same-source-id",
        sequence=2,
        role="user",
        content="Late resurrection attempt.",
        project=project("project-alpha", "org/alpha"),
    )
    exact_acknowledgement = store.acknowledge_tombstone(
        "managed-store-one",
        "same-source-id",
        operator_id="operator-alpha",
        project_id="project-alpha",
        deletion_generation=3,
    )
    wrong_generation_acknowledgement = store.acknowledge_tombstone(
        "managed-store-two",
        "same-source-id",
        operator_id="operator-alpha",
        project_id="project-alpha",
        deletion_generation=2,
    )
    second_store_acknowledgement = store.acknowledge_tombstone(
        "managed-store-three",
        "same-source-id",
        operator_id="operator-alpha",
        project_id="project-alpha",
        deletion_generation=3,
    )

    tombstone_rows = store._connection.execute(
        "SELECT operator_id, project_id, conversation_id, deletion_generation "
        "FROM tombstones WHERE operator_id='operator-alpha'"
    ).fetchall()
    acknowledged = store._connection.execute(
        "SELECT managed_store FROM tombstone_acknowledgements ORDER BY managed_store"
    ).fetchall()

    assert first_deletion.local_deleted is True
    assert first_deletion.cancelled_retains == [target_retain.operation_id]
    assert second_deletion.local_deleted is True
    assert second_deletion.cancelled_retains == []
    assert [tuple(row) for row in tombstone_rows] == [
        ("operator-alpha", "project-alpha", "same-source-id", 3)
    ]
    assert resurrection.status == CaptureStatus.CONFLICT
    assert resurrection.message is None
    assert exact_acknowledgement is True
    assert wrong_generation_acknowledgement is False
    assert second_store_acknowledgement is True
    assert [tuple(row)[0] for row in acknowledged] == [
        "managed-store-one",
        "managed-store-three",
    ]
    assert store.pending_retains() == [unrelated_retain]
    assert unrelated_state() == before
    with sqlite3.connect(store.path) as connection:
        target_revisions = connection.execute(
            "SELECT COUNT(*) FROM revisions WHERE revision_id=?",
            (target_revision.revision_id,),
        ).fetchone()[0]
        target_messages = connection.execute(
            "SELECT COUNT(*) FROM messages WHERE source_id='same-source-id' "
            "AND json_extract(provenance, '$.operator_id')='operator-alpha'"
        ).fetchone()[0]
    assert target_revisions == 0
    assert target_messages == 0

from __future__ import annotations

from pathlib import Path

import pytest

from factory.operator.brief import build_brief, serialize_brief
from factory.operator.context_models import (
    CaptureConflictError,
    CaptureStatus,
    ContextKind,
    ContextScope,
    OperatorIdentity,
    ProjectIdentity,
    SessionIdentity,
)
from factory.operator.context_store import ContextStore


def identity_pair(
    suffix: str, *, project_id: str | None = None
) -> tuple[OperatorIdentity, ProjectIdentity]:
    operator = OperatorIdentity(f"operator-{suffix}", f"personal-{suffix}")
    project = ProjectIdentity(
        project_id or f"project-{suffix}",
        f"org/target-{suffix}",
        f"runtime-{suffix}",
    )
    return operator, project


def session(
    operator_id: str,
    project_id: str,
    *,
    host_id: str = "same-host",
    session_uuid: str = "same-session",
    provider: str = "same-provider",
    native_session_id: str = "same-native",
) -> SessionIdentity:
    return SessionIdentity(
        host_id,
        "same-boot",
        operator_id,
        project_id,
        session_uuid,
        provider,
        native_session_id,
        7,
        "authorized-task",
    )


def test_scope_and_exact_provenance_prevent_collisions(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    alpha_operator, alpha_project = identity_pair("alpha")
    bravo_operator, bravo_project = identity_pair("bravo")
    alpha_session = session(alpha_operator.operator_id, alpha_project.project_id)
    bravo_session = session(bravo_operator.operator_id, bravo_project.project_id)
    store.capture_visible(
        alpha_session,
        source_id="same-source",
        sequence=1,
        role="user",
        content="Alpha source.",
        project=alpha_project,
    )
    bravo_message = store.capture_visible(
        bravo_session,
        source_id="same-source",
        sequence=1,
        role="assistant",
        content="Bravo source.",
        project=bravo_project,
    )
    assert bravo_message.message is not None
    assert bravo_message.message.chunks[0].text == "Bravo source."

    alpha_personal = store.retain_context(
        alpha_operator,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Alpha preference.",
        source_identity=alpha_operator.operator_id,
        evidence_references=(),
    )
    bravo_personal = store.retain_context(
        bravo_operator,
        logical_key="same-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Bravo preference.",
        source_identity=bravo_operator.operator_id,
        evidence_references=(),
    )
    store.retain_context(
        alpha_project,
        operator_id=alpha_operator.operator_id,
        logical_key="same-key",
        scope=ContextScope.PROJECT,
        kind=ContextKind.VERIFIED_FACT,
        text="Alpha project fact.",
        source_identity=alpha_project.project_id,
        evidence_references=(),
    )
    store.retain_context(
        bravo_project,
        operator_id=bravo_operator.operator_id,
        logical_key="same-key",
        scope=ContextScope.PROJECT,
        kind=ContextKind.VERIFIED_FACT,
        text="Bravo project fact.",
        source_identity=bravo_project.project_id,
        evidence_references=(),
    )
    alpha_brief = build_brief(
        store,
        operator_id=alpha_operator.operator_id,
        project_id=alpha_project.project_id,
        host_id="same-host",
    )
    bravo_brief = build_brief(
        store,
        operator_id=bravo_operator.operator_id,
        project_id=bravo_project.project_id,
        host_id="same-host",
    )
    assert [revision.revision_id for revision in alpha_brief.context_revisions] == [
        alpha_personal.revision_id
    ]
    assert [revision.revision_id for revision in bravo_brief.context_revisions] == [
        bravo_personal.revision_id
    ]
    assert alpha_brief.conflict_keys == bravo_brief.conflict_keys == []
    assert alpha_brief.authority_header == "context is not action authority"

    selected = store.get_visible(
        alpha_operator.operator_id,
        alpha_project.project_id,
        "same-host",
        "same-source",
        session_uuid="same-session",
        provider="same-provider",
        native_session_id="same-native",
    )
    assert selected.chunks[0].text == "Alpha source."
    assert selected.chunks[0].text == "Alpha source."


def test_utf8_and_retrieval_bounds_are_hard(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator, project = identity_pair("bounds")
    session_identity = session(operator.operator_id, project.project_id)
    multibyte = "é" * 50_000
    outcome = store.capture_visible(
        session_identity,
        source_id="multibyte",
        sequence=1,
        role="user",
        content=multibyte,
        project=project,
    )
    assert outcome.message is not None
    assert all(len(chunk.text.encode("utf-8")) <= 16_384 for chunk in outcome.message.chunks)

    for sequence in range(1, 102):
        store.capture_visible(
            session_identity,
            source_id=f"history-{sequence}",
            sequence=sequence,
            role="user",
            content="x" * 3_000,
            project=project,
        )
    page = store.page_visible(
        operator_id=operator.operator_id,
        project_id=project.project_id,
        host_id="same-host",
        limit=1_000_000,
        max_bytes=10_000_000,
    )
    assert len(page.messages) == 100
    assert page.bytes_used <= 262_144
    assert page.older_available is True
    byte_limited = store.page_visible(
        operator_id=operator.operator_id,
        project_id=project.project_id,
        host_id="same-host",
        limit=100,
        max_bytes=262_144,
    )
    assert byte_limited.bytes_used <= 262_144


def test_whole_brief_serialization_respects_exact_32k_edge(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator, project = identity_pair("edge")
    for key_index in range(100):
        key = f"key-{key_index:03d}"
        if key_index == 99:
            key += "-suffix" + "x" * 1_200
        for revision_index in range(3):
            store.retain_context(
                operator,
                logical_key=key,
                scope=ContextScope.PERSONAL,
                kind=ContextKind.TENTATIVE_LESSON,
                text=f"head {revision_index}",
                source_identity="conflict-source",
                evidence_references=(),
            )
    store.retain_context(
        operator,
        logical_key="selected-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="selected" + "y" * 6_000,
        source_identity="selected-source",
        evidence_references=(),
    )
    brief = build_brief(
        store,
        operator_id=operator.operator_id,
        project_id=project.project_id,
        host_id="same-host",
    )
    payload = serialize_brief(brief)
    assert brief.bytes_used == len(payload)
    assert len(payload) <= 32_768
    assert brief.conflict_keys != []
    assert "history" in brief.truncated_sections
    assert brief.history_pointer.first_message_id is None


def test_deletion_is_targeted_idempotent_and_acknowledgement_is_exact(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator, project = identity_pair("delete")
    target_session = session(operator.operator_id, project.project_id)
    other_session = session(
        operator.operator_id,
        project.project_id,
        session_uuid="other-session",
    )
    store.capture_visible(
        target_session,
        source_id="conversation-target",
        sequence=1,
        role="user",
        content="delete this",
        project=project,
    )
    unrelated_before = store.capture_visible(
        other_session,
        source_id="conversation-other",
        sequence=1,
        role="user",
        content="keep this",
        project=project,
    )
    unrelated_revision = store.retain_context(
        operator,
        logical_key="unrelated",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Keep this retain.",
        source_identity="unrelated-source",
        evidence_references=(),
    )
    unrelated_retain = store.queue_retain(unrelated_revision.revision_id)
    related_revision = store.retain_context(
        operator,
        logical_key="related",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Delete this retain.",
        source_identity="same-host:same-session:conversation-target",
        evidence_references=(
            "conversation:operator-delete:project-delete:same-session:conversation-target",
        ),
    )
    store.queue_retain(related_revision.revision_id)

    first = store.delete_conversation(
        operator_id=operator.operator_id,
        project_id=project.project_id,
        session_uuid="same-session",
        conversation_id="conversation-target",
        host_id="same-host",
    )
    second = store.delete_conversation(
        operator_id=operator.operator_id,
        project_id=project.project_id,
        session_uuid="same-session",
        conversation_id="conversation-target",
    )
    assert first.tombstones == second.tombstones
    assert first.cancelled_retains and second.cancelled_retains == []
    assert [retain.operation_id for retain in store.pending_retains()] == [
        unrelated_retain.operation_id
    ]
    assert store.page_visible(
        operator_id=operator.operator_id,
        project_id=project.project_id,
        host_id="same-host",
    ).messages == [unrelated_before.message]

    resurrection = store.capture_visible(
        target_session,
        source_id="conversation-target",
        sequence=2,
        role="user",
        content="late write",
        project=project,
    )
    assert resurrection.retained is False
    assert resurrection.status is CaptureStatus.CONFLICT

    assert (
        store.acknowledge_tombstone(
            "managed-a",
            operator_id=operator.operator_id,
            project_id=project.project_id,
            conversation_id="conversation-target",
            deletion_generation=first.tombstones[0].deletion_generation,
        )
        is True
    )
    assert (
        store.acknowledge_tombstone(
            "managed-b",
            operator_id=operator.operator_id,
            project_id=project.project_id,
            conversation_id="conversation-target",
            deletion_generation=first.tombstones[0].deletion_generation,
        )
        is True
    )
    assert (
        store.acknowledge_tombstone(
            "managed-c",
            operator_id="other-operator",
            project_id=project.project_id,
            conversation_id="conversation-target",
            deletion_generation=first.tombstones[0].deletion_generation,
        )
        is False
    )


def test_conflicting_capture_identity_is_not_ambient(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator, project = identity_pair("conflict")
    first = store.capture_visible(
        session(operator.operator_id, project.project_id),
        source_id="same-source",
        sequence=1,
        role="user",
        content="first",
        project=project,
    )
    with pytest.raises(CaptureConflictError):
        store.capture_visible(
            session(operator.operator_id, project.project_id, provider="same-provider"),
            source_id="same-source",
            sequence=1,
            role="user",
            content="conflict",
            project=project,
        )
    assert first.message is not None
    assert first.message.chunks[0].text == "first"

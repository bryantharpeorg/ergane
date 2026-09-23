from __future__ import annotations

import json
from pathlib import Path

import pytest

from factory.operator.brief import build_brief
from factory.operator.context_models import (
    CaptureConflictError,
    CaptureStatus,
    MissingStoreError,
    ContextKind,
    ContextScope,
    OperatorIdentity,
    ProjectIdentity,
    ProtectedContentError,
    SessionIdentity,
    StorageError,
)
from factory.operator.context_store import ContextStore


def identities(host: str = "host-alpha") -> tuple[OperatorIdentity, ProjectIdentity, SessionIdentity]:
    operator = OperatorIdentity(operator_id="operator-1", personal_bank="personal-main")
    project = ProjectIdentity(
        project_id="target-alpha",
        target_reference="org/alpha",
        runtime_reference="runtime-alpha",
    )
    session = SessionIdentity(
        host_id=host,
        boot_id="boot-1",
        operator_id="operator-1",
        project_id="target-alpha",
        session_uuid=f"session-{host}",
        provider="provider-a",
        native_session_id=f"native-{host}",
        generation=2,
        task_reference="task-1",
    )
    return operator, project, session


def collision_session(provider: str, host: str, session_uuid: str) -> SessionIdentity:
    operator, project, _ = identities()
    return SessionIdentity(
        host_id=host,
        boot_id=f"boot-{host}",
        operator_id=operator.operator_id,
        project_id=project.project_id,
        session_uuid=session_uuid,
        provider=provider,
        native_session_id="same-name",
        generation=1,
        task_reference="task-1",
    )


def message_text(size: int, marker: str) -> str:
    return marker * size


def test_scope_provenance_survives_colliding_local_names(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    _, project, _ = identities()
    alpha = collision_session("provider-a", "alpha-host", "session-alpha")
    bravo = collision_session("provider-b", "bravo-host", "session-bravo")
    alpha_message = store.capture_visible(
        alpha,
        source_id="same-name",
        sequence=1,
        role="user",
        content="Alpha project uses authority A.",
        project=project,
    )
    bravo_message = store.capture_visible(
        bravo,
        source_id="same-name",
        sequence=1,
        role="assistant",
        content="Bravo project uses authority B.",
        project=project,
    )
    personal = store.retain_context(
        identities()[0],
        logical_key="editor-preference",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Prefer explicit code review.",
        source_identity="operator-1",
        evidence_references=["alpha-host:session-alpha:1"],
    )
    authority = store.retain_context(
        identities()[1],
        logical_key="authority",
        scope=ContextScope.PROJECT,
        kind=ContextKind.EXPLICIT_DECISION,
        text="Authority A applies only to org/alpha.",
        source_identity="alpha-host",
        evidence_references=["alpha-host:session-alpha:1"],
        is_authority=True,
        operator_id="operator-1",
    )

    alpha_page = store.page_visible(
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="alpha-host",
        limit=10,
    )
    bravo_page = store.page_visible(
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="bravo-host",
        limit=10,
    )
    brief_alpha = build_brief(
        store,
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="alpha-host",
    )

    assert [record.message_id for record in alpha_page.messages] == [alpha_message.message_id]
    assert [record.message_id for record in bravo_page.messages] == [bravo_message.message_id]
    assert alpha_page.messages[0].provenance.provider == "provider-a"
    assert bravo_page.messages[0].provenance.provider == "provider-b"
    assert alpha_page.messages[0].provenance.native_session_id == "same-name"
    assert personal.scope == ContextScope.PERSONAL
    assert authority.scope == ContextScope.PROJECT and authority.is_authority
    assert authority.revision_id in {revision.revision_id for revision in brief_alpha.context_revisions}
    assert personal.revision_id in {revision.revision_id for revision in brief_alpha.context_revisions}
    assert brief_alpha.authority_references == [authority.revision_id]
    assert all(revision.logical_key != "authority-b" for revision in brief_alpha.context_revisions)
    assert alpha_page.messages[0].provenance.target_reference == "org/alpha"
    assert alpha_page.messages[0].provenance.runtime_reference == "runtime-alpha"
    assert (tmp_path.stat().st_mode & 0o777) == 0o700
    assert (tmp_path / "context-v1.sqlite3").stat().st_mode & 0o777 == 0o600
    with pytest.raises(MissingStoreError):
        ContextStore(tmp_path / "read-only-absent")
    assert not (tmp_path / "read-only-absent").exists()


def test_large_capture_stays_chunked_bounded_and_old_history_is_retrievable(
    tmp_path: Path,
) -> None:
    store = ContextStore(tmp_path, create=True)
    _, _, session = identities()
    large = message_text(48_000, "a")
    for sequence in range(1, 5):
        store.capture_visible(
            session,
            source_id=f"source-{sequence}",
            sequence=sequence,
            role="user" if sequence % 2 else "assistant",
            content=large if sequence == 1 else f"visible-{sequence}",
        )

    newest = store.page_visible(
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="host-alpha",
        limit=2,
    )
    older = store.page_visible(
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="host-alpha",
        older_than=newest.messages[-1].sequence,
        limit=2,
    )
    brief = build_brief(
        store,
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="host-alpha",
        max_context_revisions=32,
        max_bytes=32_768,
    )

    assert len(newest.messages) == 2 and len(older.messages) == 2
    assert all(len(chunk.text) <= 16_384 for record in newest.messages for chunk in record.chunks)
    oldest = store.get_visible(
        "target-alpha",
        "host-alpha",
        "source-1",
        operator_id="operator-1",
    )
    assert len(oldest.chunks) == 3
    assert "".join(chunk.text for chunk in oldest.chunks) == large
    assert newest.bytes_used <= 256 * 1024
    assert brief.bytes_used <= 32_768
    assert brief.truncated_sections == ["history"]
    assert brief.history_pointer.count == 4
    assert brief.history_pointer.older_available is True
    assert brief.omitted_sections == ["facts", "pending", "receipts"]


def test_corrections_heads_and_explicit_deletion_have_reviewable_status(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    _, project, session = identities()
    first = store.retain_context(
        project,
        logical_key="deploy-preference",
        scope=ContextScope.PROJECT,
        kind=ContextKind.TENTATIVE_LESSON,
        text="Deploy on Monday.",
        source_identity="operator-1",
        evidence_references=[],
        operator_id="operator-1",
    )
    correction = store.retain_context(
        project,
        logical_key="deploy-preference",
        scope=ContextScope.PROJECT,
        kind=ContextKind.TENTATIVE_LESSON,
        text="Deploy on Tuesday.",
        source_identity="operator-1",
        evidence_references=[],
        operator_id="operator-1",
        parent_revisions=[first.revision_id],
    )
    store.retain_context(
        project,
        logical_key="deploy-preference",
        scope=ContextScope.PROJECT,
        kind=ContextKind.TENTATIVE_LESSON,
        text="Deploy on Wednesday.",
        source_identity="operator-1",
        evidence_references=[],
        operator_id="operator-1",
        parent_revisions=[first.revision_id],
    )
    queued = store.queue_retain(
        correction.revision_id,
        operator_id="operator-1",
        project_id="target-alpha",
        conversation_id="delete-me",
    )
    store.capture_visible(session, source_id="delete-me", sequence=1, role="user", content="Remove this.")
    deletion = store.delete_conversation(
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="host-alpha",
        session_uuid="session-host-alpha",
        conversation_id="delete-me",
    )
    resurrection = store.capture_visible(
        session,
        source_id="delete-me",
        sequence=1,
        role="user",
        content="Attempt to resurrect.",
        tombstones=deletion.tombstones,
    )
    brief = build_brief(
        store,
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="host-alpha",
    )

    assert correction.parents == (first.revision_id,)
    assert brief.conflict_keys == ["deploy-preference"]
    assert queued.status == "queued" and deletion.cancelled_retains == [queued.operation_id]
    assert deletion.local_deleted is True
    assert deletion.provider_managed_status == "not-owned"
    assert deletion.factory_evidence_status == "not-owned"
    assert deletion.tombstones and all(tombstone.content == "" for tombstone in deletion.tombstones)
    assert deletion.acknowledgements == ()
    assert (
        store.acknowledge_tombstone(
            "derived-context",
            "delete-me",
            operator_id="operator-1",
            project_id="target-alpha",
            deletion_generation=1,
        )
        is True
    )
    assert resurrection.status == CaptureStatus.CONFLICT
    assert resurrection.message is None
    assert store.page_visible(
        operator_id="operator-1",
        project_id="target-alpha",
        host_id="host-alpha",
    ).messages == []


def test_protected_content_disk_failure_conflict_and_unsaved_status(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    _, _, session = identities()
    store.capture_visible(
        session,
        source_id="same-capture",
        sequence=1,
        role="assistant",
        content="First capture.",
    )
    store.capture_visible(
        session,
        source_id="interrupted",
        sequence=2,
        role="user",
        content="Interrupted.",
        capture_status=CaptureStatus.PARTIAL,
        source_complete=False,
    )

    with pytest.raises(ProtectedContentError):
        store.capture_visible(
            session,
            source_id="protected",
            sequence=3,
            role="assistant",
            content="Visible sentence.",
            hidden_reasoning="Do not store this chain.",
        )
    with pytest.raises(ProtectedContentError):
        store.capture_visible(
            session,
            source_id="protected-tool",
            sequence=4,
            role="assistant",
            content="Visible sentence.",
            tool_secrets=["token"],
        )
    with pytest.raises(CaptureConflictError):
        store.capture_visible(
            session,
            source_id="same-capture",
            sequence=1,
            role="assistant",
            content="Conflicting capture.",
        )

    def fail_writes(*args: object, **kwargs: object) -> None:
        raise OSError(28, "No space left on device")

    notifications: list[str] = []
    unsaved = store.capture_visible(
        session,
        source_id="disk-full",
        sequence=5,
        role="user",
        content="Not retained.",
        write_hook=fail_writes,
        notify_owner=notifications.append,
    )

    assert store.get_visible(
        "target-alpha",
        "host-alpha",
        "disk-full",
        operator_id="operator-1",
    ).status == CaptureStatus.UNSAVED
    assert unsaved.retained is False and unsaved.status == CaptureStatus.UNSAVED
    assert notifications == ["context store is full; operator-agent work is held"]
    interrupted = store.get_visible(
        "target-alpha",
        "host-alpha",
        "interrupted",
        operator_id="operator-1",
    )
    assert interrupted.status == CaptureStatus.PARTIAL and interrupted.source_complete is False
    assert interrupted.provenance.capture_status == CaptureStatus.PARTIAL
    assert store.operator_work_held is True
    with pytest.raises(StorageError):
        store.capture_visible(
            session,
            source_id="after-full",
            sequence=6,
            role="user",
            content="Blocked while full.",
        )
    store.release_hold("operator-1", "explicit operator decision after space was added")
    assert store.operator_work_held is False

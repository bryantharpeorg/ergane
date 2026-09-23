from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from factory.operator.brief import build_brief
from factory.operator.context_models import (
    BoundedPointer,
    CaptureStatus,
    ContextKind,
    ContextRevision,
    ContextScope,
    DeletionTombstone,
    OperatorIdentity,
    ProjectIdentity,
    SessionIdentity,
    WorkingBrief,
)
from factory.operator.context_store import ContextStore


def session(
    operator_id: str,
    project_id: str,
    *,
    host_id: str,
    session_uuid: str,
    provider: str,
    native_session_id: str,
) -> SessionIdentity:
    return SessionIdentity(
        host_id=host_id,
        boot_id="same-boot",
        operator_id=operator_id,
        project_id=project_id,
        session_uuid=session_uuid,
        provider=provider,
        native_session_id=native_session_id,
        generation=2,
        task_reference="authorized-task",
    )


def retain(
    store: ContextStore,
    identity: OperatorIdentity | ProjectIdentity,
    logical_key: str,
    text: str,
    *,
    scope: ContextScope,
    parents: list[str] | None = None,
    revision_id: str | None = None,
    is_authority: bool = False,
) -> object:
    return store.retain_context(
        identity,
        logical_key=logical_key,
        scope=scope,
        kind=ContextKind.PREFERENCE if scope is ContextScope.PERSONAL else ContextKind.VERIFIED_FACT,
        text=text,
        source_identity="declared-source",
        evidence_references=[],
        parent_revisions=parents,
        revision_id=revision_id,
        is_authority=is_authority,
    )


def _json_state(value: object) -> str:
    return json.dumps(
        asdict(value),
        default=lambda value: value.value if hasattr(value, "value") else str(value),
        separators=(",", ":"),
    )


def test_colliding_identities_and_heads_remain_scoped_and_non_authoritative(
    tmp_path: Path,
) -> None:
    store = ContextStore(tmp_path, create=True)
    operator_one = OperatorIdentity("operator-one", "bank-one")
    operator_two = OperatorIdentity("operator-two", "bank-two")
    alpha = ProjectIdentity("alpha", "org/alpha", "runtime-alpha")
    beta = ProjectIdentity("beta", "org/beta", "runtime-beta")
    alpha_session = session(
        "operator-one", "alpha", host_id="same-host", session_uuid="session-alpha",
        provider="provider-alpha", native_session_id="same-native",
    )
    beta_session = session(
        "operator-two", "beta", host_id="same-host", session_uuid="session-beta",
        provider="provider-beta", native_session_id="same-native",
    )
    alpha_capture = store.capture_visible(
        alpha_session, source_id="same-source", sequence=1, role="user",
        content="alpha fact", project=alpha,
    )
    beta_capture = store.capture_visible(
        beta_session, source_id="same-source", sequence=1, role="assistant",
        content="beta fact", project=beta,
    )
    alpha_head = retain(store, alpha, "same-key", "alpha current", scope=ContextScope.PROJECT)
    beta_head = retain(store, beta, "same-key", "beta current", scope=ContextScope.PROJECT)
    shared_first = retain(store, operator_one, "same-key", "shared first", scope=ContextScope.PERSONAL)
    shared_second = retain(
        store,
        operator_one,
        "same-key",
        "shared correction",
        scope=ContextScope.PERSONAL,
        parents=[shared_first.revision_id],
    )
    other_personal = retain(store, operator_two, "same-key", "other operator", scope=ContextScope.PERSONAL)
    alpha_brief = build_brief(
        store, operator_id="operator-one", project_id="alpha", host_id="same-host"
    )
    beta_brief = build_brief(
        store, operator_id="operator-two", project_id="beta", host_id="same-host"
    )
    alpha_page = store.page_visible(
        project_id="alpha", host_id="same-host", session_uuid="session-alpha",
        provider="provider-alpha",
    )
    beta_page = store.page_visible(
        project_id="beta", host_id="same-host", session_uuid="session-beta",
        provider="provider-beta",
    )

    assert alpha_capture.message.chunks[0].text == "alpha fact"
    assert beta_capture.message.chunks[0].text == "beta fact"
    assert alpha_page.messages[0].message_id == alpha_capture.message_id
    assert beta_page.messages[0].message_id == beta_capture.message_id
    assert alpha_page.messages[0].provenance.target_reference == "org/alpha"
    assert beta_page.messages[0].provenance.target_reference == "org/beta"
    assert shared_second.parents == (shared_first.revision_id,)
    assert alpha_brief.scope_headers == ("operator:operator-one", "project:alpha")
    assert beta_brief.scope_headers == ("operator:operator-two", "project:beta")
    assert [revision.text for revision in alpha_brief.context_revisions] == ["alpha current", "shared correction"]
    assert [revision.text for revision in beta_brief.context_revisions] == ["beta current", "other operator"]
    assert alpha_brief.conflict_keys == []
    assert beta_brief.conflict_keys == []
    assert all(not revision.is_authority for revision in alpha_brief.context_revisions)
    assert all(not revision.is_authority for revision in beta_brief.context_revisions)


def test_utf8_chunks_terminate_at_exact_boundary(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator = OperatorIdentity("operator-one", "bank-one")
    project = ProjectIdentity("alpha", "org/alpha", "runtime-alpha")
    source = session(
        "operator-one", "alpha", host_id="same-host", session_uuid="session-alpha",
        provider="provider-alpha", native_session_id="same-native",
    )
    content = "\U0001f600" * 4_097
    capture = store.capture_visible(
        source, source_id="multibyte", sequence=1, role="user", content=content,
        project=project,
    )
    chunks = capture.message.chunks

    assert capture.retained and chunks
    assert all(len(chunk.text.encode("utf-8")) <= 16_384 for chunk in chunks)
    assert "".join(chunk.text for chunk in chunks) == content
    assert [len(chunk.text) for chunk in chunks] == [4_096, 1]

    program = (
        "import sys\n"
        "from pathlib import Path\n"
        "from factory.operator.context_store import ContextStore\n"
        "from factory.operator.context_models import SessionIdentity\n"
        "root = Path(sys.argv[1])\n"
        "store = ContextStore(root, create=True)\n"
        "store.capture_visible(\n"
        "    SessionIdentity('same-host', 'same-boot', 'operator-one', 'alpha',"
        " 'session-alpha', 'provider-alpha', 'same-native', 2, 'authorized-task'),\n"
        "    source_id='bounded-loop', sequence=1, role='user',"
        " content='\\U0001f600' * 4_097,\n"
        ")\n"
    )
    with tempfile.TemporaryDirectory() as directory:
        result = subprocess.run(
            [sys.executable, "-c", program, directory],
            cwd=Path.cwd(),
            timeout=10,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    assert result.returncode == 0


def test_page_limits_are_contract_caps_and_older_truthful(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator = OperatorIdentity("operator-one", "bank-one")
    project = ProjectIdentity("alpha", "org/alpha", "runtime-alpha")
    source = session(
        "operator-one", "alpha", host_id="same-host", session_uuid="session-alpha",
        provider="provider-alpha", native_session_id="same-native",
    )
    for sequence in range(1, 106):
        store.capture_visible(
            source,
            source_id=f"source-{sequence}",
            sequence=sequence,
            role="user",
            content="x" * 1_500,
            project=project,
        )

    oversized = store.page_visible(
        project_id="alpha", host_id="same-host", limit=10_000, max_bytes=10**9
    )
    tail = oversized.messages[-1]
    older = store.page_visible(
        project_id="alpha", host_id="same-host", older_than=tail.sequence,
        limit=10_000, max_bytes=10**9,
    )
    tiny = store.page_visible(
        project_id="alpha", host_id="same-host", limit=100, max_bytes=256,
    )

    assert len(oversized.messages) == 100
    assert oversized.bytes_used <= 256 * 1024
    assert oversized.older_available is True
    assert len(older.messages) == 5
    assert older.bytes_used <= 256 * 1024
    assert older.older_available is False
    assert tiny.messages == [] and tiny.older_available is True
    assert tiny.bytes_used == 0


def test_conflict_brief_has_mandatory_headers_and_final_cap(tmp_path: Path) -> None:
    from factory.operator.brief import serialize_brief

    store = ContextStore(tmp_path, create=True)
    operator = OperatorIdentity("operator-one", "bank-one")
    project = ProjectIdentity("alpha", "org/alpha", "runtime-alpha")
    history_session = session(
        "operator-one", "alpha", host_id="same-host", session_uuid="session-alpha",
        provider="provider-alpha", native_session_id="same-native",
    )
    for sequence in range(1, 106):
        store.capture_visible(
            history_session,
            source_id=f"source-{sequence}",
            sequence=sequence,
            role="user",
            content=f"visible-{sequence}",
        )
    for number in range(1, 101):
        logical_key = f"conflict-{number:03d}"
        if number == 100:
            logical_key += "x" * 1_221
        first = retain(store, project, logical_key, "first head", scope=ContextScope.PROJECT)
        retain(
            store,
            project,
            logical_key,
            "second head",
            scope=ContextScope.PROJECT,
            parents=[first.revision_id],
        )
        retain(
            store,
            project,
            logical_key,
            "third head",
            scope=ContextScope.PROJECT,
        )
    brief = build_brief(
        store, operator_id="operator-one", project_id="alpha", host_id="same-host"
    )
    serialized = serialize_brief(brief)

    assert b'"scope_headers"' in serialized
    assert b'"correction_headers"' in serialized
    assert b'"authority_references"' in serialized
    assert "history" in brief.truncated_sections
    assert brief.omitted_sections
    assert len(serialized) <= 32_768
    assert brief.bytes_used <= 32_768
    assert len(brief.conflict_keys) == 100

    edge_key = "edge-" + "x" * 16_081
    edge_revision = ContextRevision(
        "edge-revision",
        edge_key,
        (),
        ContextScope.PROJECT,
        ContextKind.VERIFIED_FACT,
        "edge conflict",
        (),
        "unverified",
        "declared-source",
        False,
    )
    edge_brief = WorkingBrief(
        None,
        ("history:operator-one:alpha:same-host",),
        (),
        (),
        [],
        (),
        (),
        {edge_key: [edge_revision.revision_id, edge_revision.revision_id]},
        [edge_key],
        BoundedPointer(0, False, None, None),
        ["conflicts"],
        ["facts", "pending", "receipts"],
        0,
        ("operator:operator-one", "project:alpha"),
        ("corrections=append-only", "conflicts=visible", "authority=non-action"),
    )
    edge_serialized = serialize_brief(edge_brief)
    edge_brief = replace(edge_brief, bytes_used=len(edge_serialized))
    edge_serialized = serialize_brief(edge_brief)
    assert len(edge_serialized) == 32_768
    assert edge_brief.bytes_used == 32_764


def test_delete_exact_conversation_and_preserve_unrelated_work(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator = OperatorIdentity("operator-one", "bank-one")
    project = ProjectIdentity("alpha", "org/alpha", "runtime-alpha")
    target_session = session(
        "operator-one", "alpha", host_id="same-host", session_uuid="session-alpha",
        provider="provider-alpha", native_session_id="same-native",
    )
    other_session = session(
        "operator-two", "beta", host_id="same-host", session_uuid="session-beta",
        provider="provider-beta", native_session_id="same-native",
    )
    target = store.capture_visible(
        target_session, source_id="delete-target", sequence=1, role="user",
        content="delete me", project=project,
    )
    related = store.capture_visible(
        target_session, source_id="delete-target", sequence=2, role="assistant",
        content="related", project=project,
    )
    unrelated = store.capture_visible(
        other_session, source_id="delete-target", sequence=1, role="user",
        content="keep me", project=ProjectIdentity("beta", "org/beta", "runtime-beta"),
    )
    derived = store.retain_context(
        operator,
        logical_key="derived-decision",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="derived",
        source_identity="same-host",
        evidence_references=["same-host:session-alpha:delete-target"],
        conversation_id="delete-target",
    )
    unrelated_revision = store.retain_context(
        project,
        logical_key="unrelated-decision",
        scope=ContextScope.PROJECT,
        kind=ContextKind.VERIFIED_FACT,
        text="unrelated",
        source_identity="same-host",
        evidence_references=[],
    )
    related_queue = store.queue_retain(derived.revision_id, conversation_id="delete-target")
    unrelated_queue = store.queue_retain(
        unrelated_revision.revision_id, conversation_id="unrelated"
    )
    before_unrelated = (
        _json_state(unrelated.message),
        _json_state(unrelated_revision),
        _json_state(unrelated_queue),
    )

    first = store.delete_conversation(
        operator_id="operator-one", project_id="alpha", host_id="same-host",
        session_uuid="session-alpha", conversation_id="delete-target",
        deletion_generation=7,
    )
    repeated = store.delete_conversation(
        operator_id="operator-one", project_id="alpha", host_id="same-host",
        session_uuid="session-alpha", conversation_id="delete-target",
        deletion_generation=7,
    )
    wrong_ack = store.acknowledge_tombstone(
        "managed-store", "operator-two", "alpha", "delete-target", 7
    )
    exact_ack = store.acknowledge_tombstone(
        "managed-one", "operator-one", "alpha", "delete-target", 7
    )
    repeated_ack = store.acknowledge_tombstone(
        "managed-one", "operator-one", "alpha", "delete-target", 7
    )
    second_ack = store.acknowledge_tombstone(
        "managed-two", "operator-one", "alpha", "delete-target", 7
    )
    resurrection = store.capture_visible(
        target_session, source_id="delete-target", sequence=1, role="user",
        content="late write", tombstones=first.tombstones,
    )
    after_unrelated = (
        _json_state(unrelated.message),
        _json_state(unrelated_revision),
        _json_state(unrelated_queue),
    )

    assert first.local_deleted is True and repeated == first
    assert first.tombstones == (DeletionTombstone("operator-one", "alpha", "delete-target", 7),)
    assert first.cancelled_retains == [related_queue.operation_id]
    assert first.acknowledgements == ()
    assert wrong_ack is False
    assert exact_ack is True
    assert repeated_ack is False
    assert second_ack is True
    assert store.pending_retains() == [unrelated_queue]
    with pytest.raises(KeyError):
        store.get_visible("alpha", "same-host", "delete-target")
    assert store.get_visible("beta", "same-host", "delete-target").message_id == unrelated.message_id
    assert resurrection.status == CaptureStatus.CONFLICT and resurrection.message is None
    assert before_unrelated == after_unrelated
    assert store._connection.execute(
        "SELECT 1 FROM retain_queue WHERE operation_id=?", (unrelated_queue.operation_id,)
    ).fetchone()
    assert store._connection.execute(
        "SELECT COUNT(*) FROM tombstone_acknowledgements WHERE operator_id='operator-one'"
        " AND project_id='alpha' AND conversation_id='delete-target'"
        " AND deletion_generation=7"
    ).fetchone()[0] == 2
    assert store._connection.execute(
        "SELECT status FROM retain_queue WHERE revision_id=?", (derived.revision_id,)
    ).fetchone()[0] == "cancelled"

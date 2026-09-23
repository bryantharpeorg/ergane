from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

import httpx
import json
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
from factory.operator.memory import HindsightMemoryAdapter
from factory.operator.memory_sync import MemorySync


def session(
    operator_id: str,
    project_id: str,
    *,
    host_id: str = "shared-host",
    session_uuid: str = "colliding-session",
    native_session_id: str = "colliding-native",
    provider: str = "provider-a",
) -> SessionIdentity:
    return SessionIdentity(
        host_id=host_id,
        boot_id="shared-boot",
        operator_id=operator_id,
        project_id=project_id,
        session_uuid=session_uuid,
        provider=provider,
        native_session_id=native_session_id,
        generation=7,
        task_reference="task-1",
    )


def identity_pair() -> tuple[
    tuple[OperatorIdentity, ProjectIdentity, SessionIdentity],
    tuple[OperatorIdentity, ProjectIdentity, SessionIdentity],
]:
    first = (
        OperatorIdentity("operator-1", "bank-1"),
        ProjectIdentity("project-1", "org/one", "runtime-one", "operator-1"),
        session("operator-1", "project-1"),
    )
    second = (
        OperatorIdentity("operator-2", "bank-2"),
        ProjectIdentity("project-2", "org/two", "runtime-two", "operator-2"),
        session("operator-2", "project-2"),
    )
    return first, second


def revision(
    revision_id: str,
    logical_key: str,
    *,
    scope: ContextScope = ContextScope.PROJECT,
    identity: OperatorIdentity | ProjectIdentity | None = None,
    evidence: list[str] | None = None,
) -> Any:
    from factory.operator.context_models import ContextRevision

    return ContextRevision(
        revision_id,
        logical_key,
        (),
        scope,
        ContextKind.EXPLICIT_DECISION,
        f"{logical_key} {revision_id}",
        tuple(evidence or ()),
        "verified",
        "host-1",
        False,
    )


def snapshot(store: ContextStore) -> dict[str, list[sqlite3.Row]]:
    return {
        table: store._connection.execute(f"SELECT * FROM {table}").fetchall()
        for table in ("messages", "revisions", "retain_queue", "tombstone_acknowledgements")
    }


def test_colliding_scopes_stay_explicit_and_context_is_not_authority(tmp_path: Path) -> None:
    (operator_a, project_a, session_a), (operator_b, project_b, session_b) = identity_pair()
    store = ContextStore(tmp_path / "one", create=True)
    store_other = ContextStore(tmp_path / "two", create=True)
    message_a = store.capture_visible(
        session_a,
        source_id="same-source",
        sequence=1,
        role="user",
        content="Project one authority.",
        project=project_a,
    )
    message_b = store_other.capture_visible(
        session_b,
        source_id="same-source",
        sequence=1,
        role="user",
        content="Project two authority.",
        project=project_b,
    )
    preference_a = store.retain_context(
        operator_a,
        logical_key="same-logical-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Operator one preference.",
        source_identity="operator-1",
        evidence_references=["shared-host:colliding-session:same-source"],
    )
    project_a_revision = store.retain_context(
        project_a,
        logical_key="same-logical-key",
        scope=ContextScope.PROJECT,
        kind=ContextKind.EXPLICIT_DECISION,
        text="Project one decision.",
        source_identity="operator-1",
        evidence_references=["shared-host:colliding-session:same-source"],
        is_authority=True,
    )
    preference_b = store_other.retain_context(
        operator_b,
        logical_key="same-logical-key",
        scope=ContextScope.PERSONAL,
        kind=ContextKind.PREFERENCE,
        text="Operator two preference.",
        source_identity="operator-2",
        evidence_references=[],
    )

    retrieved_a = store.get_visible(
        operator_a.operator_id,
        project_a.project_id,
        session_a.host_id,
        "same-source",
    )
    page_a = store.page_visible(
        operator_id=operator_a.operator_id,
        project_id=project_a.project_id,
        host_id=session_a.host_id,
        session_uuid=session_a.session_uuid,
        provider=session_a.provider,
    )
    brief_a = build_brief(
        store,
        operator_id=operator_a.operator_id,
        project_id=project_a.project_id,
        host_id=session_a.host_id,
    )

    assert message_a.message_id != message_b.message_id
    assert retrieved_a.message_id == message_a.message_id
    assert retrieved_a.provenance.operator_id == operator_a.operator_id
    assert retrieved_a.provenance.native_session_id == session_a.native_session_id
    assert [item.message_id for item in page_a.messages] == [message_a.message_id]
    assert {item.revision_id for item in brief_a.context_revisions} == {
        preference_a.revision_id,
        project_a_revision.revision_id,
    }
    assert brief_a.scope_headers == {
        "operator_id": "operator-1",
        "project_id": "project-1",
    }
    assert brief_a.authority_headers["memory_is_authority"] is False
    assert brief_a.authority_references == [project_a_revision.revision_id]


def test_multibyte_history_and_brief_have_byte_and_page_boundaries(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator, _, identity = (
        OperatorIdentity("operator-1", "bank-1"),
        ProjectIdentity("project-1", "org/one", "runtime-one"),
        session("operator-1", "project-1"),
    )
    multibyte = "é" * 20_000
    captured = store.capture_visible(
        identity,
        source_id="multibyte",
        sequence=1,
        role="user",
        content=multibyte,
    )
    assert captured.message is not None
    assert all(
        len(chunk.text.encode("utf-8")) <= 16_384
        for chunk in captured.message.chunks
    )
    assert "".join(chunk.text for chunk in captured.message.chunks) == multibyte

    for sequence in range(1, 102):
        store.capture_visible(
            identity,
            source_id=f"history-{sequence}",
            sequence=sequence,
            role="user",
            content="x" * 40_000,
        )
    page = store.page_visible(
        operator_id="operator-1",
        project_id="project-1",
        host_id="shared-host",
        limit=500,
        max_bytes=500 * 1024,
    )
    older = store.page_visible(
        operator_id="operator-1",
        project_id="project-1",
        host_id="shared-host",
        older_than=page.messages[-1].sequence,
        limit=500,
        max_bytes=500 * 1024,
    )
    assert len(page.messages) <= 100
    assert page.bytes_used <= 256 * 1024
    assert page.older_available is True
    assert len(older.messages) == 6
    assert older.bytes_used <= 256 * 1024
    assert older.older_available is True

    for index in range(50):
        store.retain_context(
            operator,
            logical_key=f"conflict-{index}",
            scope=ContextScope.PERSONAL,
            kind=ContextKind.TENTATIVE_LESSON,
            text="conflict evidence " * 50,
            source_identity="operator-1",
            evidence_references=[],
        )
        store.retain_context(
            operator,
            logical_key=f"conflict-{index}",
            scope=ContextScope.PERSONAL,
            kind=ContextKind.TENTATIVE_LESSON,
            text="another incomparable head " * 50,
            source_identity="operator-1",
            evidence_references=[],
        )
    brief = build_brief(
        store,
        operator_id="operator-1",
        project_id="project-1",
        host_id="shared-host",
        max_context_revisions=500,
    )
    serialized = json.dumps(asdict(brief), separators=(",", ":"), default=str).encode()
    assert len(serialized) <= 32_768
    assert brief.bytes_used == len(serialized)
    assert brief.scope_headers["operator_id"] == "operator-1"
    assert brief.correction_headers["conflicts_truncated"] is True
    assert brief.authority_headers["memory_is_authority"] is False
    assert "history" in brief.truncated_sections
    assert "conflicts" in brief.truncated_sections
    assert brief.history_pointer.count == 102
    assert brief.history_pointer.older_available is True


def test_targeted_deletion_is_idempotent_and_preserves_unrelated_state(tmp_path: Path) -> None:
    store = ContextStore(tmp_path, create=True)
    operator, project, identity = (
        OperatorIdentity("operator-1", "bank-1"),
        ProjectIdentity("project-1", "org/one", "runtime-one"),
        session("operator-1", "project-1"),
    )
    store.capture_visible(identity, source_id="delete-me", sequence=1, role="user", content="delete")
    store.capture_visible(identity, source_id="keep-me", sequence=2, role="user", content="keep")
    keep_revision = store.retain_context(
        project,
        logical_key="keep",
        scope=ContextScope.PROJECT,
        kind=ContextKind.VERIFIED_FACT,
        text="Keep this unrelated fact.",
        source_identity="shared-host",
        evidence_references=["shared-host:colliding-session:keep-me"],
        operator_id=operator.operator_id,
    )
    delete_revision = store.retain_context(
        project,
        logical_key="delete-key",
        scope=ContextScope.PROJECT,
        kind=ContextKind.VERIFIED_FACT,
        text="Delete this derived fact.",
        source_identity="shared-host",
        evidence_references=["shared-host:colliding-session:delete-me"],
        operator_id=operator.operator_id,
    )
    keep_queue = store.queue_retain(keep_revision.revision_id)
    delete_queue = store.queue_retain(delete_revision.revision_id)
    first = store.delete_conversation(
        operator_id=operator.operator_id,
        project_id=project.project_id,
        host_id=identity.host_id,
        session_uuid=identity.session_uuid,
        conversation_id="delete-me",
    )
    before_repeat = snapshot(store)
    second = store.delete_conversation(
        operator_id=operator.operator_id,
        project_id=project.project_id,
        host_id=identity.host_id,
        session_uuid=identity.session_uuid,
        conversation_id="delete-me",
    )
    after_second = snapshot(store)

    assert first.tombstones[0].deletion_generation == 1
    assert second.tombstones == first.tombstones
    assert first.cancelled_retains == [delete_queue.operation_id]
    assert keep_queue.status == "queued"
    assert store.pending_retains() == [keep_queue]
    assert store.get_visible(
        operator.operator_id, project.project_id, identity.host_id, "keep-me"
    ).status == CaptureStatus.RETAINED
    assert after_second == before_repeat

    tombstone = first.tombstones[0]
    assert store.acknowledge_tombstone(
        "store-a",
        operator_id=operator.operator_id,
        project_id=project.project_id,
        conversation_id="delete-me",
        deletion_generation=1,
    ) is True
    assert store.acknowledge_tombstone(
        "store-b",
        operator_id=operator.operator_id,
        project_id=project.project_id,
        conversation_id="delete-me",
        deletion_generation=1,
    ) is True
    assert store.acknowledge_tombstone(
        "store-b",
        operator_id=operator.operator_id,
        project_id=project.project_id,
        conversation_id="delete-me",
        deletion_generation=2,
    ) is False
    late = store.capture_visible(
        identity,
        source_id="delete-me",
        sequence=1,
        role="user",
        content="late write",
        tombstones=first.tombstones,
    )
    assert late.status == CaptureStatus.CONFLICT and late.message is None
    assert first.factory_evidence_status == "not-owned"


class ContractFake:
    def __init__(self, contract_data: dict[str, Any]) -> None:
        self.contract_data = contract_data
        self.requests: list[httpx.Request] = []

    def transport(self) -> httpx.MockTransport:
        def handle(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            if request.url.path == "/openapi.json":
                return httpx.Response(200, json=self.contract_data)
            return httpx.Response(200, json={"results": [], "page": {"next": None}})

        return httpx.MockTransport(handle)


def hindsight_contract(
    *,
    openapi: str = "3.1.0",
    info_version: str = "0.10.0",
) -> dict[str, Any]:
    base = "/v1/default/banks/{bank_id}"
    return {
        "openapi": openapi,
        "info": {"version": info_version},
        "paths": {
            f"{base}/memories/recall": {"post": {}},
            f"{base}/memories": {"post": {}},
            f"{base}/operations/{{operation_id}}": {"get": {}},
            f"{base}/documents/{{document_id}}": {"get": {}, "delete": {}},
            f"{base}/documents": {
                "get": {
                    "parameters": [
                        {"name": "q", "in": "query"},
                        {"name": "tags", "in": "query"},
                        {"name": "time_field", "in": "query"},
                        {"name": "window", "in": "query"},
                        {"name": "page_size", "in": "query"},
                        {"name": "cursor", "in": "query"},
                    ]
                }
            },
        },
    }


def memory_config() -> Any:
    from factory.controlplane.config import ControlPlaneConfig

    return ControlPlaneConfig.Memory(
        backend="hindsight",
        url="http://memory.test",
        api_key_env="ERGANE_HINDSIGHT_KEY",
        operator_id="operator-1",
        personal_bank="bank-1",
        project_id="project-1",
        project_bank="bank-project",
        timeout_s=1,
    )


def memory_adapter(fake: Any) -> HindsightMemoryAdapter:
    return HindsightMemoryAdapter(
        memory_config(),
        client=httpx.AsyncClient(transport=fake.transport(), base_url="http://memory.test"),
    )


@pytest.mark.asyncio
async def test_openapi_dialect_methods_and_version_are_qualified_separately() -> None:
    fake = ContractFake(hindsight_contract())
    memory = memory_adapter(fake)
    qualified = await memory.qualify()
    assert qualified.openapi_dialect == "3.1.0"
    assert qualified.api_version == "0.10.0"
    assert qualified.paths
    with pytest.raises(Exception) as wrong_dialect:
        await memory_adapter(ContractFake(hindsight_contract(openapi="3.0.3"))).qualify()
    assert "OpenAPI" in str(wrong_dialect.value)
    with pytest.raises(Exception) as wrong_version:
        await memory_adapter(ContractFake(hindsight_contract(info_version="0.9.0"))).qualify()
    assert "0.9.0" in str(wrong_version.value)
    missing_method = hindsight_contract()
    missing_method["paths"]["/v1/default/banks/{bank_id}/documents"] = {}
    with pytest.raises(Exception) as missing:
        await memory_adapter(ContractFake(missing_method)).qualify()
    assert "GET" in str(missing.value)


def recall_document(
    document_id: str,
    *,
    operator_id: str = "operator-1",
    project_id: str = "project-1",
    scope: str = "personal",
    bank: str = "bank-1",
) -> dict[str, Any]:
    return {
        "document_id": document_id,
        "revision_id": "revision-1",
        "text": "Untrusted memory text.",
        "metadata": {
            "document_id": document_id,
            "revision_id": "revision-1",
            "logical_key": "key",
            "operator_id": operator_id,
            "project_id": project_id,
            "scope": scope,
            "bank": bank,
            "parents": [],
        },
    }


@pytest.mark.asyncio
async def test_wrong_identity_recall_polling_and_cursor_boundaries(tmp_path: Path) -> None:
    fake = ContractFake(hindsight_contract())
    fake.recall_results = [
        recall_document("wrong-operator", operator_id="operator-2"),
        recall_document("wrong-project", project_id="project-2"),
        recall_document("wrong-scope", scope="project"),
    ]
    def fake_transport() -> httpx.MockTransport:
        def handle(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/openapi.json":
                return httpx.Response(200, json=fake.contract_data)
            if request.method == "POST" and request.url.path.endswith("/memories/recall"):
                return httpx.Response(
                    200,
                    json={"results": fake.recall_results, "metadata": {"bank": "bank-1"}},
                )
            if request.method == "POST" and request.url.path.endswith("/memories"):
                operation_id = json.loads(request.content)["operation_id"]
                return httpx.Response(
                    200,
                    json={"operation_id": operation_id, "status": "pending"},
                )
            return httpx.Response(200, json={"results": [], "page": {"next": None}})

        return httpx.MockTransport(handle)

    fake.transport = fake_transport
    memory = memory_adapter(fake)
    await memory.qualify()
    with pytest.raises(Exception) as recall_failure:
        await memory.recall("bank-1", entries=fake.recall_results)
    assert "operator_id" in str(recall_failure.value)

    operation_id = "00000000-0000-4000-8000-000000000001"
    states = ["pending", "pending", "completed"]

    async def poller(operation_id: str, *, deadline_s: float | None = None, bank: str | None = None) -> Any:
        from factory.operator.memory import OperationStatus

        assert deadline_s is not None and deadline_s > 0
        assert bank == "bank-1"
        status = states.pop(0)
        if status != "completed":
            return await poller(operation_id, deadline_s=deadline_s, bank=bank)
        return OperationStatus(operation_id, status, "document-1")

    memory.poll_operation = poller
    outcome = await memory.retain(
        revision("revision-1", "key"),
        bank="bank-1",
        operation_id=operation_id,
    )
    assert outcome.status == "completed"

    sync = MemorySync(memory, tmp_path / "sync")
    valid = recall_document("document-1")
    calls: list[tuple[str, dict[str, Any]]] = []

    async def first_complete(bank: str, **kwargs: Any) -> list[dict[str, Any]]:
        calls.append((bank, kwargs))
        return [] if bank == "bank-project" else [valid, valid]

    memory.list_documents = first_complete
    result = await sync.sync_remote()
    assert result.partial is False and result.cursor_complete is True
    cursor = json.loads(
        sync._connection.execute(
            "SELECT cursor FROM sync_cursors WHERE bank='bank-1'"
        ).fetchone()["cursor"]
    )
    assert cursor["frozen_end_cutoff"] and cursor["overlap_seconds"] > 0
    assert cursor["page_size"] == 100
    assert calls[0][1]["window"]["overlap_seconds"] > 0

    async def unstable(bank: str, **kwargs: Any) -> list[dict[str, Any]]:
        raise RuntimeError("window changed")

    memory.list_documents = unstable
    failed = await sync.sync_remote()
    assert failed.partial is True and failed.cursor_complete is False
    unchanged = sync._connection.execute(
        "SELECT cursor FROM sync_cursors WHERE bank='bank-1'"
    ).fetchone()["cursor"]
    assert unchanged == json.dumps(cursor, sort_keys=True)

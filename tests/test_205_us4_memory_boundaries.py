from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import httpx
import pytest

from factory.controlplane.config import ControlPlaneConfig
from factory.operator.context_models import ContextKind, ContextScope, ContextRevision
from factory.operator.memory import (
    API_VERSION,
    HindsightMemoryAdapter,
    MemoryFailure,
)
from factory.operator.memory_sync import MemorySync


def memory_config(**overrides: Any) -> ControlPlaneConfig.Memory:
    values: dict[str, Any] = {
        "backend": "hindsight",
        "url": "http://memory.test",
        "api_key_env": "ERGANE_HINDSIGHT_KEY",
        "operator_id": "operator-1",
        "personal_bank": "personal-main",
        "project_id": "project-1",
        "project_bank": "project-main",
        "timeout_s": 1,
    }
    values.update(overrides)
    return ControlPlaneConfig.Memory(**values)


def contract(
    *,
    openapi_version: str = "3.1.0",
    api_version: str = API_VERSION,
    required_methods: set[tuple[str, str]] | None = None,
    pagination: bool = True,
) -> dict[str, Any]:
    required_operations = required_methods or {
        ("/v1/default/banks/{bank_id}/memories/recall", "post"),
        ("/v1/default/banks/{bank_id}/memories", "post"),
        ("/v1/default/banks/{bank_id}/operations/{operation_id}", "get"),
        ("/v1/default/banks/{bank_id}/documents/{document_id}", "get"),
        ("/v1/default/banks/{bank_id}/documents/{document_id}", "delete"),
        ("/v1/default/banks/{bank_id}/documents", "get"),
    }
    path_names = {
        "/v1/default/banks/{bank_id}/memories/recall",
        "/v1/default/banks/{bank_id}/memories",
        "/v1/default/banks/{bank_id}/operations/{operation_id}",
        "/v1/default/banks/{bank_id}/documents/{document_id}",
        "/v1/default/banks/{bank_id}/documents",
    }
    paths: dict[str, dict[str, Any]] = {}
    for path in sorted(path_names):
        methods: dict[str, Any] = {}
        for method in ("get", "post", "delete"):
            if (path, method) not in required_operations:
                continue
            operation: dict[str, Any] = {"responses": {"200": {}}}
            if path.endswith("/documents") and method == "get":
                operation["responses"] = {
                    "200": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["results", "page"],
                                    "properties": {
                                        "results": {"type": "array"},
                                        "page": {
                                            "type": "object",
                                            "properties": {"next": {"type": "string"}},
                                        },
                                    },
                                }
                            }
                        }
                    }
                }
                if pagination:
                    operation["parameters"] = [
                        {"name": name, "in": "query"}
                        for name in ("page_size", "cursor", "q", "tags", "time_field", "window")
                    ]
            methods[method] = operation
        paths[path] = methods
    return {"openapi": openapi_version, "info": {"version": api_version}, "paths": paths}


def revision(revision_id: str, *, parents: tuple[str, ...] = ()) -> ContextRevision:
    return ContextRevision(
        revision_id,
        "editor-preference",
        parents,
        ContextScope.PERSONAL,
        ContextKind.PREFERENCE,
        "Prefer explicit review.",
        (),
        "unverified",
        "host-1",
        False,
        "operator-1",
        "project-1",
    )


def document(
    document_id: str,
    revision_id: str,
    *,
    bank: str = "personal-main",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "document_id": document_id,
        "revision_id": revision_id,
        "text": "Prefer explicit review.",
        "metadata": {
            "revision_id": revision_id,
            "operator_id": "operator-1",
            "project_id": "project-1",
            "scope": "personal",
            "bank": bank,
            "logical_key": "editor-preference",
            "parents": [],
            "verification_label": "unverified",
            **(metadata or {}),
        },
    }


class FakeHindsight:
    def __init__(self, *, contract_data: dict[str, Any] | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self.operations: dict[str, dict[str, Any]] = {}
        self.documents: dict[str, dict[str, Any]] = {}
        self.pages: list[list[dict[str, Any]]] = []
        self.recall_results: list[dict[str, Any]] = []
        self.contract = contract() if contract_data is None else contract_data

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/openapi.json":
            return httpx.Response(200, json=self.contract)
        parts = path.strip("/").split("/")
        if len(parts) < 5 or parts[:3] != ["v1", "default", "banks"]:
            return httpx.Response(404)
        bank = parts[3]
        if bank not in {"personal-main", "project-main"}:
            return httpx.Response(404)
        if request.method == "POST" and parts[4:] == ["memories", "recall"]:
            body = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "results": self.recall_results,
                    "metadata": {
                        "bank": bank,
                        "operator_id": "operator-1",
                        "project_id": "project-1",
                        "scope": "personal",
                    },
                },
            )
        if request.method == "POST" and parts[4:] == ["memories"]:
            body = json.loads(request.content)
            operation_id = str(body["operation_id"])
            if operation_id not in self.operations:
                self.operations[operation_id] = {
                    "operation_id": operation_id,
                    "status": "completed",
                    "pending_polls": 2,
                    "document_id": body["document_id"],
                    "request": body,
                }
                self.documents[str(body["document_id"])] = {
                    "document_id": body["document_id"],
                    "revision_id": body["revision_id"],
                    "text": body["text"],
                    "metadata": body["metadata"],
                    "deleted": False,
                }
            elif self.operations[operation_id]["request"] != body:
                return httpx.Response(409, json={"error": "operation_id_mismatch"})
            return httpx.Response(
                202,
                json={"operation_id": operation_id, "status": "pending"},
            )
        if request.method == "GET" and parts[4] == "operations":
            operation = self.operations.get(parts[5])
            if operation is None:
                return httpx.Response(404, json={"error": "not_found"})
            if operation["pending_polls"] > 0:
                operation["pending_polls"] -= 1
            status = "pending" if operation["pending_polls"] > 0 else operation["status"]
            return httpx.Response(
                200,
                json={"operation_id": parts[5], "status": status, "document_id": operation["document_id"]},
            )
        if request.method == "GET" and parts[4:] == ["documents"]:
            if bank == "project-main":
                return httpx.Response(200, json={"results": [], "page": {"next": None}})
            if not self.pages:
                return httpx.Response(200, json={"results": [], "page": {"next": None}})
            cursor = request.url.params.get("cursor")
            page_index = int(cursor.removeprefix("cursor-")) if cursor else 0
            if page_index >= len(self.pages):
                return httpx.Response(200, json={"results": [], "page": {"next": None}})
            has_next = page_index + 1 < len(self.pages)
            return httpx.Response(
                200,
                json={
                    "results": self.pages[page_index],
                    "page": {"next": f"cursor-{page_index + 1}" if has_next else None},
                },
            )
        return httpx.Response(404)


def adapter(fake: FakeHindsight, **kwargs: Any) -> HindsightMemoryAdapter:
    defaults: dict[str, Any] = {
        "poll_deadline_s": 1.0,
        "poll_backoff_s": 0.001,
        "poll_max_backoff_s": 0.002,
    }
    defaults.update(kwargs)
    return HindsightMemoryAdapter(
        memory_config(),
        client=httpx.AsyncClient(transport=fake.transport(), base_url="http://memory.test"),
        **defaults,
    )


def recall_document(document_id: str, **overrides: Any) -> dict[str, Any]:
    result = document(document_id, "revision-1")
    result["metadata"].update(overrides)
    return result


@pytest.mark.asyncio
async def test_openapi_dialect_service_version_and_semantics_are_independent() -> None:
    memory = adapter(FakeHindsight())
    qualified = await memory.qualify()
    assert qualified.openapi_version == "3.1.0"
    assert qualified.api_version == "0.10.0"
    assert qualified.paths["/v1/default/banks/{bank_id}/memories/recall"] == {"post"}
    assert qualified.paths["/v1/default/banks/{bank_id}/documents"] == {"get"}
    await memory.aclose()

    for broken, message in (
        (contract(openapi_version="3.0.0"), "OpenAPI dialect"),
        (contract(api_version="0.9.0"), "Hindsight API"),
        (
            contract(
                required_methods={
                    ("/v1/default/banks/{bank_id}/operations/{operation_id}", "get"),
                    ("/v1/default/banks/{bank_id}/documents/{document_id}", "get"),
                    ("/v1/default/banks/{bank_id}/documents/{document_id}", "delete"),
                    ("/v1/default/banks/{bank_id}/documents", "get"),
                }
            ),
            "required operations",
        ),
        (contract(pagination=False), "filter/pagination"),
    ):
        broken_memory = adapter(FakeHindsight(contract_data=broken))
        with pytest.raises(MemoryFailure) as failure:
            await broken_memory.qualify()
        assert failure.value.kind == "schema"
        assert message in failure.value.message
        await broken_memory.aclose()


@pytest.mark.asyncio
async def test_strict_tags_do_not_substitute_for_returned_provenance() -> None:
    for field_name, wrong_value in (
        ("operator_id", "operator-2"),
        ("project_id", "project-2"),
        ("bank", "other-bank"),
        ("scope", "project"),
    ):
        fake = FakeHindsight()
        memory = adapter(fake)
        await memory.qualify()
        fake.recall_results = [recall_document("doc-1", **{field_name: wrong_value})]
        with pytest.raises(MemoryFailure) as failure:
            await memory.recall(
                "personal-main",
                entries=[],
                tags=["scope:personal", "operator:operator-1"],
            )
        assert failure.value.kind == "scope"
        await memory.aclose()


@pytest.mark.asyncio
async def test_pending_retain_is_polled_through_terminal_deadline_and_backoff() -> None:
    fake = FakeHindsight()
    memory = adapter(fake)
    await memory.qualify()
    outcome = await memory.retain(
        revision("child"),
        bank="personal-main",
        operation_id="00000000-0000-4000-8000-000000000001",
    )
    assert outcome.status == "completed"
    get_paths = [request.url.path for request in fake.requests if request.method == "GET" and "/operations/" in request.url.path]
    assert len(get_paths) == 2
    await memory.aclose()

    forever = FakeHindsight()
    forever_memory = adapter(forever)
    await forever_memory.qualify()
    pending = await forever_memory.retain(
        revision("pending"),
        bank="personal-main",
        operation_id="00000000-0000-4000-8000-000000000002",
        poll_deadline_s=0.001,
    )
    assert pending.status == "pending"
    forever.operations["00000000-0000-4000-8000-000000000002"]["pending_polls"] = 100
    pending_polls = len(forever.requests)
    with pytest.raises(MemoryFailure) as failure:
        await forever_memory.poll_operation(
            "00000000-0000-4000-8000-000000000002",
            bank="personal-main",
            deadline_s=0.003,
            backoff_s=0.001,
        )
    assert failure.value.kind == "timeout"
    assert len(forever.requests) >= pending_polls + 2
    await forever_memory.aclose()



@pytest.mark.asyncio
async def test_sync_windows_are_frozen_deduplicated_and_cursor_safe(tmp_path: Path) -> None:
    fake = FakeHindsight()
    memory = adapter(fake)
    await memory.qualify()
    sync = MemorySync(memory, tmp_path / "memory-sync")
    first = recall_document("doc-1", revision_id="revision-1")
    duplicate = json.loads(json.dumps(first))
    unstable = recall_document("doc-2", revision_id="revision-2")
    unstable["metadata"].pop("logical_key")
    sync.record_remote_window([first, duplicate], partial=True)
    result = await sync.sync_remote()
    assert result.current == ["doc-1"]
    assert result.partial is True
    assert result.cursor_complete is False
    connection = sqlite3.connect(tmp_path / "memory-sync" / "memory-sync-v1.sqlite3")
    before = connection.execute("SELECT cursor FROM sync_cursors WHERE bank='personal-main'").fetchone()
    assert isinstance(json.loads(before[0]), dict)
    assert json.loads(before[0])["complete"] is False
    assert json.loads(before[0])["partial"] is True
    connection.close()

    sync.record_remote_window([first, duplicate], partial=False)
    result = await sync.sync_remote()
    assert result.current == ["doc-1"]
    assert result.partial is False
    assert result.cursor_complete is True
    connection = sqlite3.connect(tmp_path / "memory-sync" / "memory-sync-v1.sqlite3")
    after = connection.execute("SELECT cursor FROM sync_cursors WHERE bank='personal-main'").fetchone()
    persisted = json.loads(after[0])
    assert persisted["complete"] is True
    assert persisted["partial"] is False
    assert persisted["end_cutoff"]
    assert persisted["overlap_start"] == persisted["start"]
    connection.close()


@pytest.mark.asyncio
async def test_real_pagination_refuses_oversized_pages_and_freezes_the_window(tmp_path: Path) -> None:
    fake = FakeHindsight()
    memory = adapter(fake)
    await memory.qualify()
    first = recall_document("doc-1", revision_id="revision-1")
    duplicate = json.loads(json.dumps(first))
    second = recall_document("doc-2", revision_id="revision-2", logical_key="other-preference")
    fake.pages = [[first, duplicate], [second]]
    sync = MemorySync(memory, tmp_path / "memory-sync")
    with pytest.raises(MemoryFailure) as bounded:
        await memory.list_documents("personal-main", page_size=101, max_pages=21)
    assert bounded.value.kind == "declaration"

    result = await sync.sync_remote(start_cutoff=10, end_cutoff=20)
    assert result.current == ["doc-1", "doc-2"]
    assert result.partial is False and result.cursor_complete is True
    document_requests = [
        request
        for request in fake.requests
        if (
            request.method == "GET"
            and "/banks/personal-main/documents" in request.url.path
            and request.url.path.endswith("/documents")
        )
    ]
    assert [request.url.params["page_size"] for request in document_requests] == ["100", "100"]
    assert [request.url.params.get("cursor") for request in document_requests] == [None, "cursor-1"]
    assert {str(request.url.params["window"]) for request in document_requests} == {
        json.dumps({"gte": 10, "lt": 20}, separators=(",", ":"))
    }

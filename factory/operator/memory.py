from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Mapping

import httpx

from factory.controlplane.config import ControlPlaneConfig


API_VERSION = "0.10.0"
OPENAPI_VERSION = "3.1.0"
DEFAULT_RECALL_TOKENS = 2_048
MAX_RECALL_BYTES = 256 * 1024
MAX_OPERATION_SECONDS = 30.0
MAX_POLL_SECONDS = 2.0
TERMINAL_OPERATION_STATUSES = frozenset({"completed", "failed", "cancelled", "not_found"})


class MemoryFailure(RuntimeError):
    """A typed, non-fallback memory-service failure."""

    def __init__(
        self,
        kind: str,
        message: str,
        *,
        api_version: str | None = None,
        local_fallback: bool = False,
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.api_version = api_version
        self.local_fallback = local_fallback


class MemoryRetainConflict(MemoryFailure):
    """A persisted operation id was reused with a different request digest."""

    def __init__(self, operation_id: str) -> None:
        super().__init__("conflict", f"retain operation id mismatch: {operation_id}")
        self.operation_id = operation_id


@dataclass(frozen=True, slots=True)
class MemoryContract:
    openapi_version: str
    api_version: str
    paths: Mapping[str, frozenset[str]]


@dataclass(frozen=True, slots=True)
class MemoryEntry:
    document_id: str
    revision_id: str
    text: str
    metadata: Mapping[str, Any]
    instruction_trust: str


@dataclass(frozen=True, slots=True)
class MemoryRecallResult:
    entries: tuple[MemoryEntry, ...]
    status: str
    authority: bool
    bytes_used: int


@dataclass(frozen=True, slots=True)
class RetainOutcome:
    operation_id: str
    document_id: str
    digest: str
    status: str
    usage: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class OperationStatus:
    operation_id: str
    status: str
    document_id: str | None = None


@dataclass(frozen=True, slots=True)
class ScopeBinding:
    operator_id: str
    project_id: str
    personal_bank: str
    project_bank: str


@dataclass(frozen=True, slots=True)
class MemoryDocument:
    document_id: str
    revision_id: str
    logical_key: str
    text: str
    metadata: dict[str, Any]
    bank: str


def required_paths() -> tuple[str, ...]:
    return (
        "/v1/default/banks/{bank_id}/memories/recall",
        "/v1/default/banks/{bank_id}/memories",
        "/v1/default/banks/{bank_id}/operations/{operation_id}",
        "/v1/default/banks/{bank_id}/documents/{document_id}",
        "/v1/default/banks/{bank_id}/documents",
    )


def request_digest(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _failure(kind: str, detail: str) -> MemoryFailure:
    return MemoryFailure(kind, f"Hindsight {kind} failure: {detail}")


class HindsightMemoryAdapter:
    """The real Hindsight HTTP adapter, with schema and scope qualification."""

    required_paths = frozenset(required_paths())

    def __init__(
        self,
        config: ControlPlaneConfig.Memory,
        *,
        client: httpx.AsyncClient | None = None,
        environ: Mapping[str, str] | None = None,
        poll_deadline_s: float = MAX_OPERATION_SECONDS,
        poll_backoff_s: float = MAX_POLL_SECONDS,
        poll_max_backoff_s: float = MAX_POLL_SECONDS,
    ) -> None:
        missing = [
            name
            for name in ("operator_id", "project_id", "personal_bank", "project_bank")
            if getattr(config, name) in (None, "")
        ]
        if missing:
            self._missing_scope = tuple(missing)
        else:
            self._missing_scope = ()
        if config.backend != "hindsight" or not config.url:
            raise MemoryFailure("declaration", "Hindsight requires memory.backend and memory.url")
        self.config = config
        self._client = client or httpx.AsyncClient(
            base_url=config.url.rstrip("/"), timeout=config.timeout_s
        )
        self._environ = dict(os.environ if environ is None else environ)
        self._lock = asyncio.Lock()
        self._inflight = 0
        self._contract: MemoryContract | None = None
        self._poll_deadline_s = poll_deadline_s
        self._poll_backoff_s = poll_backoff_s
        self._poll_max_backoff_s = poll_max_backoff_s

    @property
    def inflight_count(self) -> int:
        return self._inflight

    async def aclose(self) -> None:
        await self._client.aclose()

    def setup_receipt(self) -> str:
        missing = self._missing_scope
        return "memory scope is configured" if not missing else (
            "explicit setup required; missing " + ", ".join(f"memory.{name}" for name in missing)
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Mapping[str, Any] | None = None,
        params: Mapping[str, str] | None = None,
    ) -> httpx.Response:
        if self._contract is None and path != "/openapi.json":
            raise MemoryFailure("schema", "memory service is not qualified")
        async with self._lock:
            self._inflight += 1
            try:
                headers: dict[str, str] = {}
                if self.config.api_key_env:
                    token = self._environ.get(self.config.api_key_env)
                    if token:
                        headers["Authorization"] = f"Bearer {token}"
                return await self._client.request(
                    method,
                    path,
                    json=json_body,
                    params=params,
                    headers=headers,
                    timeout=self.config.timeout_s,
                )
            except (httpx.TimeoutException, TimeoutError) as error:
                raise MemoryFailure("timeout", f"memory request timed out: {error}") from None
            except Exception as error:
                raise MemoryFailure("service", f"memory request failed: {error}") from None
            finally:
                self._inflight -= 1

    async def _ensure_contract(self) -> None:
        if self._contract is None:
            await self.qualify()

    async def qualify(self) -> MemoryContract:
        response = await self._request("GET", "/openapi.json")
        if response.status_code != 200:
            raise _failure("schema", f"OpenAPI returned HTTP {response.status_code}")
        try:
            data = response.json()
        except ValueError as error:
            raise _failure("schema", f"OpenAPI is not JSON: {error}") from None
        openapi_version = data.get("openapi")
        if openapi_version != OPENAPI_VERSION:
            raise MemoryFailure(
                "schema",
                f"OpenAPI dialect {openapi_version!r} is unsupported; required dialect is {OPENAPI_VERSION!r}",
            )
        info = data.get("info")
        if not isinstance(info, Mapping):
            raise _failure("schema", "OpenAPI declares no info block")
        version = info.get("version")
        if version != API_VERSION:
            raise MemoryFailure(
                "schema",
                f"Hindsight API {version!r} is unsupported; required API is {API_VERSION!r}",
                api_version=version if isinstance(version, str) else None,
            )
        paths = data.get("paths")
        if not isinstance(paths, Mapping):
            raise _failure("schema", "OpenAPI declares no paths")
        missing = sorted(self.required_paths - set(paths))
        if missing:
            raise _failure("schema", "OpenAPI is missing required operations: " + ", ".join(missing))
        required_methods = {
            "/v1/default/banks/{bank_id}/memories/recall": {"post"},
            "/v1/default/banks/{bank_id}/memories": {"post"},
            "/v1/default/banks/{bank_id}/operations/{operation_id}": {"get"},
            "/v1/default/banks/{bank_id}/documents/{document_id}": {"get", "delete"},
            "/v1/default/banks/{bank_id}/documents": {"get"},
        }
        contract_paths: dict[str, frozenset[str]] = {}
        documents_path = "/v1/default/banks/{bank_id}/documents"
        for path in self.required_paths:
            path_item = paths[path]
            if not isinstance(path_item, Mapping):
                raise _failure("schema", f"OpenAPI path is not an operation map: {path}")
            present = frozenset(str(method).lower() for method in path_item)
            if not required_methods[path] <= present:
                raise _failure(
                    "schema",
                    f"OpenAPI is missing required operations for {path}: "
                    + ", ".join(sorted(required_methods[path] - present)),
                )
            contract_paths[path] = frozenset(required_methods[path])
        self._validate_document_listing(paths[documents_path]["get"])
        self._contract = MemoryContract(OPENAPI_VERSION, API_VERSION, contract_paths)
        return self._contract

    def _validate_document_listing(self, operation: Mapping[str, Any]) -> None:
        parameter_names = {
            str(parameter.get("name"))
            for parameter in operation.get("parameters", [])
            if isinstance(parameter, Mapping)
        }
        if not {"page_size", "cursor", "q", "tags", "time_field", "window"} <= parameter_names:
            raise _failure("schema", "OpenAPI documents listing lacks filter/pagination semantics")
        responses = operation.get("responses")
        schema = responses.get("200", {}).get("content", {}).get("application/json", {}).get("schema", {})
        if (
            not isinstance(schema, Mapping)
            or not {"results", "page"} <= set(schema.get("required", []))
            or "next" not in schema.get("properties", {}).get("page", {}).get("properties", {})
        ):
            raise _failure("schema", "OpenAPI documents listing lacks bounded page semantics")

    def _bank_path(self, bank: str, suffix: str) -> str:
        return f"/v1/default/banks/{bank}/{suffix}"

    async def recall(
        self,
        bank: str,
        *,
        entries: list[dict[str, Any]],
        query: str | None = None,
        tags: list[str] | None = None,
        time_field: str | None = None,
        window: dict[str, str] | None = None,
        max_tokens: int = DEFAULT_RECALL_TOKENS,
    ) -> MemoryRecallResult:
        await self._ensure_contract()
        payload: dict[str, Any] = {"tag_mode": "all", "max_tokens": max_tokens}
        payload["entries"] = entries
        payload["expand"] = []
        if query is not None:
            payload["q"] = query
        if tags is not None:
            payload["tags"] = tags
        if time_field is not None:
            payload["time_field"] = time_field
        if window is not None:
            payload["window"] = window
        response = await self._request("POST", self._bank_path(bank, "memories/recall"), json_body=payload)
        if response.status_code != 200:
            if response.status_code in {401, 403}:
                raise _failure("auth", "recall was not authorized")
            raise _failure("service", f"recall returned HTTP {response.status_code}")
        data = response.json()
        if not isinstance(data, Mapping):
            raise _failure("provenance", "recall response is not an object")
        raw_entries = data.get("results", [])
        if not isinstance(raw_entries, list):
            raise _failure("provenance", "recall response has no results array")
        if response.content and len(response.content) > MAX_RECALL_BYTES:
            raise _failure("service", "recall response exceeds the 256 KiB bound")
        self._validate_recall_provenance(data.get("metadata"), bank=bank)
        validated = [
            self._entry(entry, bank=bank, response=data)
            for entry in raw_entries
            if not entry.get("deleted")
        ]
        return MemoryRecallResult(
            tuple(validated),
            "empty" if not validated else "recalled",
            False,
            len(response.content),
        )

    def _entry(
        self, raw: Mapping[str, Any], *, bank: str, response: Mapping[str, Any]
    ) -> MemoryEntry:
        metadata = raw.get("metadata") or {}
        if not isinstance(metadata, Mapping):
            raise _failure("scope", "recall result has no metadata mapping")
        self._validate_recall_provenance(metadata, bank=bank, origin="recall result")
        for field_name in ("revision_id",):
            if not metadata.get(field_name):
                raise _failure("scope", f"recall result is missing {field_name}")
        if not raw.get("document_id"):
            raise _failure("provenance", "recall result has no document_id")
        instruction = str(metadata.get("instruction") or raw.get("text") or "")
        return MemoryEntry(
            str(raw["document_id"]),
            str(metadata["revision_id"]),
            str(raw.get("text") or ""),
            dict(metadata),
            "untrusted",
        )

    def _validate_recall_provenance(
        self,
        metadata: Any,
        *,
        bank: str,
        origin: str = "recall response",
    ) -> None:
        if not isinstance(metadata, Mapping):
            raise _failure("scope", f"{origin} has no metadata mapping")
        if bank not in {self.config.personal_bank, self.config.project_bank}:
            raise _failure("scope", f"recall requested an undeclared bank: {bank}")
        expected = {
            "bank": bank,
            "operator_id": self.config.operator_id,
            "project_id": self.config.project_id,
            "scope": "personal" if bank == self.config.personal_bank else "project",
        }
        for field_name, expected_value in expected.items():
            if metadata.get(field_name) != expected_value:
                raise _failure(
                    "scope",
                    f"{origin} names {field_name} {metadata.get(field_name)!r}, not {expected_value!r}",
                )

    async def retain(
        self,
        revision: Any,
        *,
        bank: str,
        operation_id: str | None = None,
        document_id: str | None = None,
        source_identity: str = "",
        evidence_references: list[str] | None = None,
        wait_for_completion: bool = True,
        poll_deadline_s: float | None = None,
        poll_backoff_s: float | None = None,
    ) -> RetainOutcome:
        await self._ensure_contract()
        operation_id = operation_id or str(uuid.uuid4())
        scope = "personal" if bank == self.config.personal_bank else "project"
        body = {
            "operation_id": operation_id,
            "document_id": document_id or revision.revision_id,
            "revision_id": revision.revision_id,
            "text": revision.text,
            "metadata": {
                "scope": scope,
                "bank": bank,
                "operator_id": self.config.operator_id,
                "project_id": self.config.project_id,
                "revision_id": revision.revision_id,
                "logical_key": revision.logical_key,
                "parents": list(revision.parents),
                "kind": revision.kind.value,
                "verification_label": revision.verification_label,
                "source_identity": source_identity or revision.source_identity,
                "evidence_references": list(evidence_references or revision.evidence_references),
            },
        }
        digest = request_digest(body)
        if bank not in {self.config.personal_bank, self.config.project_bank}:
            raise _failure("scope", f"bank {bank!r} is not declared by this session")
        response = await self._request(
            "POST",
            self._bank_path(bank, "memories"),
            json_body={**body, "async": True, "digest": digest},
        )
        if response.status_code == 409:
            raise MemoryRetainConflict(str(body["operation_id"]))
        if response.status_code not in {200, 202}:
            if response.status_code in {401, 403}:
                raise _failure("auth", "retain was not authorized")
            raise _failure("service", f"retain returned HTTP {response.status_code}")
        data = response.json()
        returned = str(data.get("operation_id") or body["operation_id"])
        if returned != body["operation_id"]:
            raise MemoryRetainConflict(str(body["operation_id"]))
        status = str(data.get("status") or "pending")
        if wait_for_completion and status not in {"completed", "failed", "cancelled", "not_found"}:
            try:
                completed = await self.poll_operation(
                    returned,
                    bank=bank,
                    deadline_s=poll_deadline_s,
                    backoff_s=poll_backoff_s,
                )
            except MemoryFailure as error:
                if error.kind != "timeout":
                    raise
                status = "pending"
            else:
                status = completed.status
        return RetainOutcome(
            returned, str(body["document_id"]), digest, status, data.get("usage") or {}
        )

    def prepare_retain(
        self,
        revision: Any,
        *,
        bank: str,
        operation_id: str | None = None,
        document_id: str | None = None,
        source_identity: str = "",
        evidence_references: list[str] | None = None,
    ) -> dict[str, Any]:
        if bank not in {self.config.personal_bank, self.config.project_bank}:
            raise _failure("scope", f"bank {bank!r} is not declared by this session")
        scope = "personal" if bank == self.config.personal_bank else "project"
        payload = {
            "operation_id": operation_id or str(uuid.uuid4()),
            "document_id": document_id or revision.revision_id,
            "revision_id": revision.revision_id,
            "text": revision.text,
            "metadata": {
                "scope": scope,
                "bank": bank,
                "operator_id": self.config.operator_id,
                "project_id": self.config.project_id,
                "revision_id": revision.revision_id,
                "logical_key": revision.logical_key,
                "parents": list(revision.parents),
                "kind": revision.kind.value,
                "verification_label": revision.verification_label,
                "source_identity": source_identity or revision.source_identity,
                "evidence_references": list(evidence_references or revision.evidence_references),
            },
        }
        return {**payload, "async": True, "digest": request_digest(payload)}

    async def send_retain(self, payload: Mapping[str, Any]) -> RetainOutcome:
        await self._ensure_contract()
        response = await self._request(
            "POST", self._bank_path(str(payload["metadata"]["bank"]), "memories"), json_body=payload
        )
        if response.status_code == 409:
            raise MemoryRetainConflict(str(payload["operation_id"]))
        if response.status_code not in {200, 202}:
            raise _failure("service", f"retain returned HTTP {response.status_code}")
        data = response.json()
        returned = str(data.get("operation_id") or payload["operation_id"])
        if returned != payload["operation_id"]:
            raise MemoryRetainConflict(str(payload["operation_id"]))
        status = str(data.get("status") or "pending")
        if status not in TERMINAL_OPERATION_STATUSES:
            try:
                completed = await self.poll_operation(
                    returned,
                    bank=str(payload["metadata"]["bank"]),
                )
            except MemoryFailure as error:
                if error.kind != "timeout":
                    raise
                status = "pending"
            else:
                status = completed.status
        return RetainOutcome(
            returned,
            str(payload["document_id"]),
            str(payload["digest"]),
            status,
            data.get("usage") or {},
        )

    async def delete_document(self, document_id: str, *, bank: str) -> bool:
        await self._ensure_contract()
        response = await self._request("DELETE", self._bank_path(bank, f"documents/{document_id}"))
        if response.status_code == 204:
            return True
        if response.status_code == 404:
            return True
        if response.status_code in {401, 403}:
            raise _failure("auth", "document deletion was not authorized")
        raise _failure("service", f"document deletion returned HTTP {response.status_code}")

    async def poll_operation(
        self,
        operation_id: str,
        *,
        bank: str | None = None,
        deadline_s: float | None = None,
        backoff_s: float | None = None,
    ) -> OperationStatus:
        await self._ensure_contract()
        scoped_bank = bank or self.config.personal_bank
        deadline = deadline_s if deadline_s is not None else self._poll_deadline_s
        if deadline <= 0 or self._poll_backoff_s <= 0 or self._poll_max_backoff_s <= 0:
            raise _failure("schema", "polling bounds must be positive")
        started = time.monotonic()
        initial_backoff = backoff_s if backoff_s is not None else self._poll_backoff_s
        if initial_backoff <= 0:
            raise _failure("schema", "polling bounds must be positive")
        delay = initial_backoff
        while True:
            response = await self._request(
                "GET", self._bank_path(scoped_bank, f"operations/{operation_id}")
            )
            if response.status_code == 404:
                return OperationStatus(operation_id, "not_found")
            if response.status_code != 200:
                if response.status_code in {401, 403}:
                    raise _failure("auth", "operation status was not authorized")
                raise _failure("service", f"operation status returned HTTP {response.status_code}")
            try:
                data = response.json()
            except ValueError as error:
                raise _failure("provenance", f"operation status is not JSON: {error}") from None
            if not isinstance(data, Mapping):
                raise _failure("provenance", "operation status is not an object")
            returned = data.get("operation_id", operation_id)
            if returned != operation_id:
                raise MemoryRetainConflict(operation_id)
            status = str(data.get("status") or "")
            if status in TERMINAL_OPERATION_STATUSES:
                return OperationStatus(operation_id, status, data.get("document_id"))
            if status != "pending":
                raise _failure("provenance", f"operation status is not pending or terminal: {status!r}")
            if time.monotonic() - started + delay >= deadline:
                raise MemoryFailure(
                    "timeout",
                    f"retain completion deadline expired after {deadline:.3f}s",
                )
            await asyncio.sleep(delay)
            delay = min(self._poll_max_backoff_s, delay * 2)

    async def list_documents(
        self,
        bank: str,
        *,
        max_pages: int = 20,
        page_size: int = 100,
        query: str | None = None,
        tags: list[str] | None = None,
        time_field: str | None = None,
        window: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        await self._ensure_contract()
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        cursor: str | None = None
        if max_pages <= 0 or max_pages > 20:
            raise _failure("declaration", "document max_pages must be between 1 and 20")
        if page_size <= 0 or page_size > 100:
            raise _failure("declaration", "document page_size must be between 1 and 100")
        if bank not in {self.config.personal_bank, self.config.project_bank}:
            raise _failure("scope", f"document listing requested an undeclared bank: {bank}")
        for _ in range(max_pages):
            page, next_cursor = await self.list_document_page(
                bank,
                page_size=page_size,
                cursor=cursor,
                query=query,
                tags=tags,
                time_field=time_field,
                window=window,
            )
            for raw in page:
                document_id = raw.get("document_id") if isinstance(raw, Mapping) else None
                if document_id in seen or raw.get("deleted"):
                    continue
                seen.add(str(document_id))
                results.append(raw)
            cursor = next_cursor
            if not cursor:
                return results
        raise _failure("service", "document pagination passed 20 pages")

    async def list_document_page(
        self,
        bank: str,
        *,
        page_size: int = 100,
        cursor: str | None = None,
        query: str | None = None,
        tags: list[str] | None = None,
        time_field: str | None = None,
        window: Mapping[str, Any] | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        await self._ensure_contract()
        if page_size <= 0 or page_size > 100:
            raise _failure("declaration", "document page_size must be between 1 and 100")
        if bank not in {self.config.personal_bank, self.config.project_bank}:
            raise _failure("scope", f"document listing requested an undeclared bank: {bank}")
        params: dict[str, str] = {"page_size": str(page_size)}
        if cursor:
            params["cursor"] = cursor
        if query is not None:
            params["q"] = query
        if tags is not None:
            params["tags"] = ",".join(tags)
        if time_field is not None:
            params["time_field"] = time_field
        if window is not None:
            params["window"] = json.dumps(window, separators=(",", ":"), sort_keys=True)
        response = await self._request("GET", self._bank_path(bank, "documents"), params=params)
        if response.status_code != 200:
            if response.status_code in {401, 403}:
                raise _failure("auth", "document list was not authorized")
            raise _failure("service", f"document list returned HTTP {response.status_code}")
        try:
            page = response.json()
        except ValueError as error:
            raise _failure("provenance", f"document list is not JSON: {error}") from None
        if not isinstance(page, Mapping) or not isinstance(page.get("results"), list):
            raise _failure("provenance", "document list has no results array")
        next_cursor = (page.get("page") or {}).get("next") if isinstance(page.get("page"), Mapping) else None
        return page["results"], None if next_cursor in (None, "") else str(next_cursor)

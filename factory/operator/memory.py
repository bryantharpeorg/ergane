from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from dataclasses import dataclass, field
from typing import Any, Mapping

import httpx

from factory.controlplane.config import ControlPlaneConfig


OPENAPI_DIALECT = "3.1.0"
API_VERSION = "0.10.0"
DEFAULT_RECALL_TOKENS = 2_048
MAX_RECALL_BYTES = 256 * 1024
MAX_OPERATION_SECONDS = 30.0
MAX_POLL_SECONDS = 2.0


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
    openapi_dialect: str
    api_version: str
    paths: frozenset[str]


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


def required_methods() -> dict[str, set[str]]:
    return {
        "/v1/default/banks/{bank_id}/memories/recall": {"POST"},
        "/v1/default/banks/{bank_id}/memories": {"POST"},
        "/v1/default/banks/{bank_id}/operations/{operation_id}": {"GET"},
        "/v1/default/banks/{bank_id}/documents/{document_id}": {"GET", "DELETE"},
        "/v1/default/banks/{bank_id}/documents": {"GET"},
    }


def required_document_filters() -> frozenset[str]:
    return frozenset({"q", "tags", "time_field", "window", "page_size", "cursor"})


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
        params: Mapping[str, Any] | None = None,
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
        dialect = data.get("openapi")
        if dialect != OPENAPI_DIALECT:
            raise MemoryFailure(
                "schema",
                f"OpenAPI dialect {dialect!r} is unsupported; required dialect is {OPENAPI_DIALECT!r}",
                api_version=str(data.get("info", {}).get("version"))
                if isinstance(data.get("info"), Mapping)
                else None,
            )
        info = data.get("info")
        version = info.get("version") if isinstance(info, Mapping) else None
        if version != API_VERSION:
            raise MemoryFailure(
                "schema",
                f"Hindsight version {version!r} is unsupported; required version is {API_VERSION!r}",
                api_version=version if isinstance(version, str) else None,
            )
        paths = data.get("paths")
        if not isinstance(paths, Mapping):
            raise _failure("schema", "OpenAPI declares no paths")
        missing_paths = sorted(self.required_paths - set(paths))
        if missing_paths:
            raise _failure("schema", "OpenAPI is missing required operations: " + ", ".join(missing_paths))
        missing_methods: list[str] = []
        for path, methods in required_methods().items():
            operation = paths.get(path)
            if not isinstance(operation, Mapping):
                missing_methods.append(f"{path}")
                continue
            for method in methods:
                if method.lower() not in operation:
                    missing_methods.append(f"{method} {path}")
        if missing_methods:
            raise _failure("schema", "OpenAPI is missing required methods: " + ", ".join(missing_methods))
        document_path = "/v1/default/banks/{bank_id}/documents"
        declared_filters = {
            parameter.get("name")
            for parameter in paths.get(document_path, {}).get("get", {}).get("parameters", [])
            if isinstance(parameter, Mapping) and parameter.get("in") == "query"
        }
        missing_filters = sorted(required_document_filters() - declared_filters)
        if missing_filters:
            raise _failure(
                "schema", "document listing is missing filter/pagination parameters: "
                + ", ".join(missing_filters)
            )
        self._contract = MemoryContract(OPENAPI_DIALECT, API_VERSION, self.required_paths)
        return self._contract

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
        max_tokens = min(max_tokens, DEFAULT_RECALL_TOKENS)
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
        raw_entries = data.get("results", [])
        if response.content and len(response.content) > MAX_RECALL_BYTES:
            raise _failure("service", "recall response exceeds the 256 KiB bound")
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
        if metadata.get("bank") != bank or response.get("metadata", {}).get("bank") != bank:
            raise _failure("scope", f"recall evidence names bank {metadata.get('bank')!r}, not {bank!r}")
        expected_scope = "personal" if bank == self.config.personal_bank else "project"
        identity_fields = {
            "operator_id": self.config.operator_id,
            "project_id": self.config.project_id,
            "scope": expected_scope,
            "bank": bank,
        }
        for field_name, expected in identity_fields.items():
            if metadata.get(field_name) != expected:
                raise _failure(
                    "scope",
                    f"recall result {field_name} is {metadata.get(field_name)!r}, "
                    f"not declared {expected!r}",
                )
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
            completed = await self.poll_operation(
                returned, bank=bank, deadline_s=MAX_OPERATION_SECONDS
            )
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
        if status not in {"completed", "failed", "cancelled", "not_found"}:
            completed = await self.poll_operation(
                returned,
                bank=str(payload["metadata"]["bank"]),
                deadline_s=MAX_OPERATION_SECONDS,
            )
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
    ) -> OperationStatus:
        await self._ensure_contract()
        scoped_bank = bank or self.config.personal_bank
        loop = asyncio.get_running_loop()
        deadline = loop.time() + (
            MAX_OPERATION_SECONDS if deadline_s is None else deadline_s
        )
        delay = 0.01
        while True:
            response = await self._request(
                "GET", self._bank_path(scoped_bank, f"operations/{operation_id}")
            )
            if response.status_code != 200:
                if response.status_code in {401, 403}:
                    raise _failure("auth", "operation status was not authorized")
                raise _failure("service", f"operation status returned HTTP {response.status_code}")
            data = response.json()
            status = str(data.get("status") or "")
            if status:
                return OperationStatus(operation_id, status, data.get("document_id"))
            if loop.time() >= deadline:
                raise MemoryFailure("timeout", "retain completion deadline expired")
            await asyncio.sleep(delay)
            delay = min(delay * 2, MAX_POLL_SECONDS)

    async def list_documents(
        self,
        bank: str,
        *,
        max_pages: int = 20,
        time_field: str | None = None,
        window: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        await self._ensure_contract()
        results: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(max_pages):
            path = self._bank_path(bank, "documents")
            params: dict[str, Any] = {"page_size": 100}
            if cursor:
                params["cursor"] = cursor
            if time_field is not None:
                params["time_field"] = time_field
            if window is not None:
                params["window"] = json.dumps(window, sort_keys=True, separators=(",", ":"))
            response = await self._request("GET", path, params=params)
            if response.status_code != 200:
                if response.status_code in {401, 403}:
                    raise _failure("auth", "document list was not authorized")
                raise _failure("service", f"document list returned HTTP {response.status_code}")
            page = response.json()
            results.extend(page.get("results", []))
            if len(results) > 2_000:
                raise _failure("service", "document pagination exceeds 2000 entries")
            cursor = (page.get("page") or {}).get("next")
            if not cursor:
                return results
        raise _failure("service", "document pagination passed 20 pages")

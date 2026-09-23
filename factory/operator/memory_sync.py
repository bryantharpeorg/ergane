from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from factory.operator.context_models import ContextKind, ContextRevision, ContextScope
from factory.operator.memory import (
    MemoryFailure,
    HindsightMemoryAdapter,
    MemoryDocument,
)


class MemoryQueueFull(MemoryFailure):
    def __init__(self, message: str) -> None:
        super().__init__("queue", message)


class MemoryTombstoned(MemoryFailure):
    def __init__(self, message: str) -> None:
        super().__init__("tombstone", message)


@dataclass(frozen=True, slots=True)
class QueuedMemoryRetain:
    operation_id: str
    revision_id: str
    bank: str
    status: str


@dataclass(frozen=True, slots=True)
class MemoryDeletion:
    document_id: str
    revision_id: str | None
    local_deleted: bool
    remote_deleted: bool
    status: str


@dataclass(frozen=True, slots=True)
class SyncResult:
    current: list[str]
    conflicts: list[str]
    partial: bool
    cursor_complete: bool


_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_sync_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS retain_operations (
  operation_id TEXT PRIMARY KEY, revision_id TEXT NOT NULL, bank TEXT NOT NULL,
  status TEXT NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS remote_tombstones (
  document_id TEXT PRIMARY KEY, revision_id TEXT NOT NULL, generation INTEGER NOT NULL,
  content TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_cursors (
  bank TEXT PRIMARY KEY, cursor TEXT NOT NULL, complete INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS injected_windows (
  bank TEXT PRIMARY KEY, documents TEXT NOT NULL, complete INTEGER NOT NULL
);
"""


class MemorySync:
    """Bounded, honest synchronization between local revisions and Hindsight."""

    max_queue_entries = 2_000
    max_window_entries = 2_000

    def __init__(self, memory: HindsightMemoryAdapter, root: Path | str):
        self.memory = memory
        self.root = root if isinstance(root, Path) else Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = self.root / "memory-sync-v1.sqlite3"
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.executescript(_SCHEMA)
        self._connection.commit()
        self._injected: dict[
            str, tuple[list[Any], bool, float | None, float | None]
        ] = {}

    @property
    def queue_size(self) -> int:
        return len(
            self._connection.execute("SELECT operation_id FROM retain_operations").fetchall()
        )

    def close(self) -> None:
        self._connection.close()

    def _prepare(self, revision: ContextRevision, bank: str) -> tuple[str, dict[str, Any], str]:
        payload = self.memory.prepare_retain(revision, bank=bank)
        operation_id = str(payload["operation_id"])
        digest = str(payload["digest"])
        self._connection.execute(
            "INSERT INTO retain_operations VALUES (?, ?, ?, 'pending', ?, ?)",
            (operation_id, revision.revision_id, bank, json.dumps(payload, sort_keys=True), digest),
        )
        self._connection.commit()
        return operation_id, payload, digest

    async def enqueue_retain(
        self, revision: ContextRevision, *, bank: str | None = None
    ) -> QueuedMemoryRetain:
        if self._tombstoned(revision.revision_id):
            raise MemoryTombstoned("retain refused: revision is tombstoned")
        if self.queue_size >= self.max_queue_entries:
            raise MemoryQueueFull("local memory sync queue is full at 2000 entries")
        scoped_bank = bank or self.memory.config.personal_bank
        operation_id, payload, _ = self._prepare(revision, scoped_bank)
        self._connection.execute(
            "UPDATE retain_operations SET status='sending' WHERE operation_id=?",
            (operation_id,),
        )
        self._connection.commit()
        try:
            outcome = await self.memory.send_retain(payload)
        except MemoryFailure as error:
            self._connection.execute(
                "UPDATE retain_operations SET status='pending' WHERE operation_id=?",
                (operation_id,),
            )
            self._connection.commit()
            raise
        self._connection.execute(
            "UPDATE retain_operations SET status=? WHERE operation_id=?",
            (outcome.status, operation_id),
        )
        self._connection.commit()
        return QueuedMemoryRetain(operation_id, revision.revision_id, scoped_bank, outcome.status)

    async def reconcile(self, operation_id: str) -> QueuedMemoryRetain:
        row = self._connection.execute(
            "SELECT revision_id, bank, status, payload FROM retain_operations WHERE operation_id=?",
            (operation_id,),
        ).fetchone()
        if row is None:
            raise MemoryFailure("unknown", f"unknown memory operation: {operation_id}")
        payload = json.loads(row["payload"])
        if row["status"] == "pending":
            outcome = await self.memory.send_retain(payload)
            operation_id = outcome.operation_id
            status = outcome.status
        else:
            status = row["status"]
            if status not in {"completed", "failed", "cancelled", "not_found"}:
                status = (await self.memory.poll_operation(operation_id, bank=row["bank"])).status
        self._connection.execute(
            "UPDATE retain_operations SET status=? WHERE operation_id=?", (status, operation_id)
        )
        self._connection.commit()
        return QueuedMemoryRetain(operation_id, row["revision_id"], row["bank"], status)

    async def fill_queue_to_limit(self, requested: int) -> None:
        if requested > self.max_queue_entries:
            raise MemoryQueueFull("local memory sync queue is full at 2000 entries")
        for _ in range(self.queue_size, requested):
            revision = ContextRevision(
                f"queued-{uuid.uuid4()}",
                "bounded",
                (),
                ContextScope.PERSONAL,
                ContextKind.PREFERENCE,
                "Bounded queue entry.",
                (),
                "unverified",
                "sync",
                False,
            )
            self._prepare(revision, self.memory.config.personal_bank)
    def _tombstoned(self, revision_id: str) -> bool:
        return bool(
            self._connection.execute(
                "SELECT 1 FROM remote_tombstones WHERE revision_id=?", (revision_id,)
            ).fetchone()
        )

    async def delete_document(self, document_id: str) -> MemoryDeletion:
        row = self._connection.execute(
            "SELECT revision_id, payload FROM retain_operations WHERE payload LIKE ? ORDER BY rowid LIMIT 1",
            (f'%"document_id": "{document_id}"%',),
        ).fetchone()
        if row is None:
            raise MemoryFailure("unknown", f"unknown memory document: {document_id}")
        payload = json.loads(row["payload"])
        revision_id = row["revision_id"]
        generation = 1
        self._connection.execute(
            "UPDATE retain_operations SET status='cancelled' WHERE revision_id=? AND status='pending'",
            (revision_id,),
        )
        self._connection.execute(
            "INSERT OR REPLACE INTO remote_tombstones VALUES (?, ?, ?, '')",
            (document_id, revision_id, generation),
        )
        self._connection.commit()
        try:
            await self.memory.delete_document(document_id, bank=payload["metadata"]["bank"])
            remote_deleted = True
        except MemoryFailure:
            remote_deleted = False
        return MemoryDeletion(document_id, revision_id, True, remote_deleted, "deleted" if remote_deleted else "incomplete")

    def record_remote_window(
        self,
        documents: list[Any],
        *,
        partial: bool = False,
        bank: str | None = None,
        start_cutoff: float | None = None,
        end_cutoff: float | None = None,
    ) -> None:
        if not partial and len(documents) > self.max_window_entries:
            raise MemoryFailure("sync", "remote window exceeds 2000 entries")
        self._injected[bank or self.memory.config.personal_bank] = (
            documents,
            partial,
            start_cutoff,
            end_cutoff,
        )

    async def sync_remote(
        self,
        *,
        start_cutoff: float | None = None,
        end_cutoff: float | None = None,
        overlap_s: float = 1.0,
    ) -> SyncResult:
        await self.memory.qualify()
        if overlap_s <= 0:
            raise MemoryFailure("declaration", "sync overlap must be positive")
        frozen_end = end_cutoff if end_cutoff is not None else time.time() / 1_000_000_000
        all_current: list[str] = []
        conflicts: set[str] = set()
        partial = False
        cursor_complete = True
        banks = (
            ("personal", self.memory.config.personal_bank),
            ("project", self.memory.config.project_bank),
        )
        for scope, bank in banks:
            prior_cursor = self._cursor(bank)
            injected = self._injected.get(bank)
            injected_start = injected[2] if injected is not None else None
            injected_end = injected[3] if injected is not None else None
            if start_cutoff is not None:
                overlap_start = start_cutoff
            elif injected_start is not None:
                overlap_start = injected_start
            elif prior_cursor.get("complete") and prior_cursor.get("end_cutoff"):
                overlap_start = max(0.0, float(prior_cursor["end_cutoff"]) - overlap_s)
            else:
                overlap_start = 0.0
            if injected is not None:
                documents, bank_partial = injected[0], injected[1]
            else:
                documents, bank_partial = await self._window(
                    bank,
                    window={"gte": overlap_start, "lt": frozen_end},
                )
            parsed: list[MemoryDocument] = []
            seen: set[str] = set()
            for raw in documents:
                document_id = raw.get("document_id")
                if document_id in seen or raw.get("deleted"):
                    continue
                try:
                    parsed.append(self._document(raw, bank=bank))
                    seen.add(str(document_id))
                except MemoryFailure:
                    bank_partial = True
            cursor_complete = cursor_complete and not bank_partial
            if bank_partial:
                partial = True
            heads = self._heads(parsed)
            for head in heads:
                all_current.append(head.document_id)
            for key, head_list in self._heads_by_key(parsed).items():
                if len(head_list) > 1:
                    conflicts.add(key)
            if bank_partial:
                if prior_cursor:
                    self._store_cursor(
                        bank,
                        {
                            **prior_cursor,
                            "complete": False,
                            "partial": True,
                        },
                    )
                else:
                    self._store_cursor(
                        bank,
                        {
                            "start": "",
                            "overlap_start": "",
                            "end_cutoff": "",
                            "complete": False,
                            "partial": True,
                        },
                    )
            else:
                self._store_cursor(
                    bank,
                    {
                        "start": overlap_start,
                        "overlap_start": overlap_start,
                    "end_cutoff": injected_end if injected_end is not None else frozen_end,
                        "complete": True,
                        "partial": False,
                    },
                )
        self._connection.commit()
        return SyncResult(all_current, sorted(conflicts), partial, cursor_complete)

    def _cursor(self, bank: str) -> dict[str, Any]:
        row = self._connection.execute(
            "SELECT cursor FROM sync_cursors WHERE bank=?", (bank,)
        ).fetchone()
        if row is None:
            return {}
        try:
            value = json.loads(row["cursor"])
            return value if isinstance(value, dict) else {}
        except (TypeError, ValueError):
            return {}

    def _store_cursor(self, bank: str, cursor: dict[str, Any]) -> None:
        self._connection.execute(
            "INSERT OR REPLACE INTO sync_cursors VALUES (?, ?, ?)",
            (bank, json.dumps(cursor, sort_keys=True), int(cursor["complete"])),
        )

    async def recall(self) -> Any:
        from factory.operator.memory import MemoryRecallResult

        personal = await self.memory.recall(
            self.memory.config.personal_bank,
            entries=[],
            tags=["scope:personal", f"operator:{self.memory.config.operator_id}"],
        )
        project = await self.memory.recall(
            self.memory.config.project_bank,
            entries=[],
            tags=["scope:project", f"project:{self.memory.config.project_id}"],
        )
        entries = (*personal.entries, *project.entries)
        used = personal.bytes_used + project.bytes_used
        if used > 256 * 1024:
            raise MemoryFailure("service", "combined recall response exceeds 256 KiB")
        return MemoryRecallResult(
            entries,
            "empty" if not entries else "recalled",
            False,
            used,
        )

    async def _window(
        self,
        bank: str,
        *,
        window: dict[str, Any],
    ) -> tuple[list[Any], bool]:
        if bank in self._injected:
            documents, partial, _, _ = self._injected[bank]
            if not partial and len(documents) > self.max_window_entries:
                raise MemoryFailure("sync", "remote window exceeds 2000 entries")
            return documents, partial
        tags = ["scope:personal", f"operator:{self.memory.config.operator_id}"]
        if bank == self.memory.config.project_bank:
            tags = [
                "scope:project",
                f"operator:{self.memory.config.operator_id}",
                f"project:{self.memory.config.project_id}",
            ]
        documents: list[dict[str, Any]] = []
        cursor: str | None = None
        try:
            for _ in range(20):
                page, cursor = await self.memory.list_document_page(
                    bank,
                    page_size=100,
                    cursor=cursor,
                    tags=tags,
                    time_field="metadata.updated_at",
                    window=window,
                )
                documents.extend(page)
                if cursor is None:
                    return documents, False
        except MemoryFailure as error:
            if error.kind == "declaration":
                raise
            if error.kind in {"timeout", "auth", "schema"} or (
                error.kind == "service" and "pagination passed" not in error.message
            ):
                raise
            return [], True
        return [], True

    def _document(self, raw: dict[str, Any], *, bank: str) -> MemoryDocument:
        metadata = raw.get("metadata") or {}
        if metadata.get("bank") != bank:
            raise MemoryFailure("scope", "document bank does not match requested scope")
        if metadata.get("operator_id") != self.memory.config.operator_id or metadata.get("project_id") != self.memory.config.project_id:
            raise MemoryFailure("scope", "document identity does not match declared session")
        if metadata.get("scope") not in {"personal", "project"}:
            raise MemoryFailure("scope", "document has no strict scope tag")
        expected_scope = "personal" if bank == self.memory.config.personal_bank else "project"
        if metadata.get("scope") != expected_scope:
            raise MemoryFailure("scope", "document scope does not match requested bank")
        if not metadata.get("logical_key") or not metadata.get("revision_id"):
            raise MemoryFailure("provenance", "document has missing logical/revision metadata")
        return MemoryDocument(
            str(raw["document_id"]),
            str(metadata["revision_id"]),
            str(metadata["logical_key"]),
            str(raw.get("text") or ""),
            dict(metadata),
            bank,
        )

    def _heads_by_key(self, documents: list[MemoryDocument]) -> dict[str, list[MemoryDocument]]:
        ids = {document.revision_id for document in documents}
        children: set[str] = set()
        for document in documents:
            children.update(str(parent) for parent in document.metadata.get("parents", []))
        return {
            key: [doc for doc in documents if doc.logical_key == key and doc.revision_id not in children and doc.revision_id in ids]
            for key in {document.logical_key for document in documents}
        }

    def _heads(self, documents: list[MemoryDocument]) -> list[MemoryDocument]:
        return [head for key in sorted(self._heads_by_key(documents)) for head in self._heads_by_key(documents)[key]]

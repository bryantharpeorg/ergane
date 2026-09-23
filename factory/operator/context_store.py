from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Callable

from factory.operator.context_models import (
    CaptureConflictError,
    CaptureOutcome,
    CaptureStatus,
    ContextKind,
    ContextRevision,
    ContextScope,
    chunk_utf8,
    DeletionStatus,
    DeletionTombstone,
    MessageChunk,
    MissingStoreError,
    OperatorIdentity,
    ProjectIdentity,
    ProtectedContentError,
    Provenance,
    QueuedRetain,
    SessionIdentity,
    StorageError,
    VisibleMessage,
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS context_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS operators (operator_id TEXT PRIMARY KEY, personal_bank TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS projects (project_id TEXT PRIMARY KEY, target_reference TEXT NOT NULL, runtime_reference TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (session_uuid TEXT PRIMARY KEY, identity TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
  message_id TEXT PRIMARY KEY, source_id TEXT NOT NULL, sequence INTEGER NOT NULL,
  role TEXT NOT NULL, chunks TEXT NOT NULL, provenance TEXT NOT NULL,
  status TEXT NOT NULL, source_complete INTEGER NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS messages_identity ON messages(
  source_id, sequence, json_extract(provenance, '$.session_uuid')
);
CREATE TABLE IF NOT EXISTS revisions (
  revision_id TEXT PRIMARY KEY, logical_key TEXT NOT NULL, parents TEXT NOT NULL,
  scope TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, evidence TEXT NOT NULL,
  verification_label TEXT NOT NULL, source_identity TEXT NOT NULL, is_authority INTEGER NOT NULL,
  operator_id TEXT NOT NULL, project_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tombstones (
  operator_id TEXT NOT NULL, project_id TEXT NOT NULL, conversation_id TEXT NOT NULL,
  deletion_generation INTEGER NOT NULL, content TEXT NOT NULL,
  PRIMARY KEY (operator_id, project_id, conversation_id, deletion_generation)
);
CREATE TABLE IF NOT EXISTS retain_queue (
  operation_id TEXT PRIMARY KEY, revision_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tombstone_acknowledgements (
  managed_store TEXT NOT NULL, operator_id TEXT NOT NULL, project_id TEXT NOT NULL,
  conversation_id TEXT NOT NULL, deletion_generation INTEGER NOT NULL,
  PRIMARY KEY (managed_store, operator_id, project_id, conversation_id, deletion_generation)
);
CREATE TABLE IF NOT EXISTS retain_queue_conversations (
  operation_id TEXT PRIMARY KEY REFERENCES retain_queue(operation_id) ON DELETE CASCADE,
  operator_id TEXT NOT NULL, project_id TEXT NOT NULL, conversation_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS revision_conversations (
  revision_id TEXT PRIMARY KEY,
  operator_id TEXT NOT NULL,
  project_id TEXT NOT NULL,
  conversation_id TEXT NOT NULL
);
"""


class ContextStore:
    """Versioned private operator context storage."""

    def __init__(self, root: Path, *, create: bool = False):
        self.root = Path(root)
        self.path = self.root / "context-v1.sqlite3"
        if not create:
            if not self.path.is_file():
                raise MissingStoreError(f"context store does not exist: {self.path}")
        else:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(self.root, 0o700)
        if create:
            self._connection = sqlite3.connect(self.path)
        else:
            self._connection = sqlite3.connect(
                f"{self.path.resolve().as_uri()}?mode=rw", uri=True
            )
        os.chmod(self.path, 0o600)
        self._connection.execute("PRAGMA synchronous = FULL")
        if create:
            self._connection.executescript(_SCHEMA)
            self._connection.execute("DROP INDEX IF EXISTS messages_identity")
            self._connection.execute(
                "CREATE UNIQUE INDEX messages_identity ON messages("
                "source_id, sequence, json_extract(provenance, '$.session_uuid'))"
            )
            self._connection.execute(
                "INSERT OR REPLACE INTO context_meta VALUES ('version', '2')"
            )
            self._connection.commit()
        self._connection.row_factory = sqlite3.Row
        self._operator_work_held = False

    def close(self) -> None:
        self._connection.close()

    def capture_visible(
        self,
        session: SessionIdentity,
        *,
        source_id: str,
        sequence: int,
        role: str,
        content: str,
        capture_status: CaptureStatus = CaptureStatus.RETAINED,
        source_complete: bool = True,
        hidden_reasoning: str = "",
        tool_secrets: list[str] | None = None,
        write_hook: Callable[[], None] | None = None,
        notify_owner: Callable[[str], None] | None = None,
        project: ProjectIdentity | None = None,
        tombstones: tuple[DeletionTombstone, ...] = (),
    ) -> CaptureOutcome:
        if hidden_reasoning or tool_secrets:
            raise ProtectedContentError("hidden reasoning and tool secrets are excluded from conversation")
        if role not in {"user", "assistant"}:
            raise ProtectedContentError(f"role is not visible conversation: {role}")
        if self.operator_work_held:
            raise StorageError("operator-agent work is held after context-store exhaustion")
        tombstone = self._tombstone(session.operator_id, session.project_id, source_id, tombstones)
        if tombstone:
            return CaptureOutcome(False, CaptureStatus.CONFLICT)
        provenance = Provenance(
            session.operator_id,
            session.project_id,
            session.host_id,
            session.boot_id,
            session.session_uuid,
            session.provider,
            session.native_session_id,
            session.generation,
            session.task_reference,
            project.target_reference if project else "unconfigured",
            project.runtime_reference if project else "unconfigured",
            capture_status,
        )
        self._remember_identities(session, project)
        chunks = tuple(
            MessageChunk(index, text) for index, text in enumerate(chunk_utf8(content))
        )
        payload = json.dumps([chunk.text for chunk in chunks], separators=(",", ":"))
        message_id = hashlib.sha256(
            f"{session.session_uuid}\0{session.provider}\0{session.native_session_id}\0{source_id}\0{sequence}".encode()
        ).hexdigest()
        row = (
            message_id,
            source_id,
            sequence,
            role,
            payload,
            json.dumps(
                {
                    **asdict(provenance),
                    "capture_status": capture_status.value,
                },
                separators=(",", ":"),
            ),
            capture_status.value,
            int(source_complete),
        )
        try:
            self._insert(row)
        except CaptureConflictError:
            raise
        except (OSError, sqlite3.OperationalError) as error:
            if not self._disk_is_full(error):
                raise
            if notify_owner:
                notify_owner("context store is full; operator-agent work is held")
            self._operator_work_held = True
            try:
                self._record_unsaved(row)
            except (OSError, sqlite3.OperationalError):
                pass
            return CaptureOutcome(False, CaptureStatus.UNSAVED)
        if write_hook:
            try:
                write_hook()
            except (OSError, sqlite3.OperationalError) as error:
                if not self._disk_is_full(error):
                    raise
                if notify_owner:
                    notify_owner("context store is full; operator-agent work is held")
                self._operator_work_held = True
                try:
                    self._record_unsaved(row)
                except (OSError, sqlite3.OperationalError):
                    pass
                return CaptureOutcome(False, CaptureStatus.UNSAVED, message_id, self.get_visible(session.project_id, session.host_id, source_id))
        message = self.get_visible(session.project_id, session.host_id, source_id)
        return CaptureOutcome(True, capture_status, message_id, message)

    @staticmethod
    def _disk_is_full(error: BaseException) -> bool:
        return getattr(error, "errno", None) == 28 or "disk is full" in str(error).lower()

    def _remember_identities(self, session: SessionIdentity, project: ProjectIdentity | None) -> None:
        with self._connection:
            self._connection.execute(
                "INSERT OR IGNORE INTO operators VALUES (?, '')", (session.operator_id,)
            )
            if project:
                self._connection.execute(
                    "INSERT OR REPLACE INTO projects VALUES (?, ?, ?)",
                    (project.project_id, project.target_reference, project.runtime_reference),
                )
            self._connection.execute(
                "INSERT OR REPLACE INTO sessions VALUES (?, ?)",
                (session.session_uuid, json.dumps(asdict(session))),
            )

    def acknowledge_tombstone(
        self,
        managed_store: str,
        operator_id: str,
        project_id: str,
        conversation_id: str,
        deletion_generation: int,
    ) -> bool:
        row = self._connection.execute(
            "SELECT * FROM tombstones WHERE operator_id=? AND project_id=?"
            " AND conversation_id=? AND deletion_generation=?",
            (operator_id, project_id, conversation_id, deletion_generation),
        ).fetchone()
        if not row:
            return False
        with self._connection:
            cursor = self._connection.execute(
                "INSERT OR IGNORE INTO tombstone_acknowledgements VALUES (?, ?, ?, ?, ?)",
                (
                    managed_store,
                    operator_id,
                    project_id,
                    conversation_id,
                    deletion_generation,
                ),
            )
        return cursor.rowcount == 1

    def _insert(self, row: tuple[object, ...]) -> None:
        with self._connection:
            existing = self._connection.execute(
                "SELECT chunks, sequence, role FROM messages WHERE message_id = ?", (row[0],)
            ).fetchone()
            if existing:
                same = (
                    existing["sequence"] == row[2]
                    and existing["role"] == row[3]
                    and json.loads(existing["chunks"]) == json.loads(row[4])
                )
                if not same:
                    raise CaptureConflictError(f"conflicting capture for source {row[1]}")
                return
            self._connection.execute(
                "INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row
            )

    def _record_unsaved(self, row: tuple[object, ...]) -> None:
        unsaved = list(row)
        unsaved[5] = json.dumps(
            {**json.loads(row[5]), "capture_status": CaptureStatus.UNSAVED.value}
        )
        unsaved[6] = CaptureStatus.UNSAVED.value
        with self._connection:
            self._connection.execute(
                "INSERT OR REPLACE INTO messages VALUES (?, ?, ?, ?, ?, ?, ?, ?)", unsaved
            )

    def _tombstone(
        self,
        operator_id: str,
        project_id: str,
        conversation_id: str,
        provided: tuple[DeletionTombstone, ...] = (),
    ) -> DeletionTombstone | None:
        row = self._connection.execute(
            "SELECT * FROM tombstones WHERE operator_id=? AND project_id=? AND conversation_id=?",
            (operator_id, project_id, conversation_id),
        ).fetchone()
        if row:
            return DeletionTombstone(**row)
        for tombstone in provided:
            if (
                tombstone.operator_id == operator_id
                and tombstone.project_id == project_id
                and tombstone.conversation_id == conversation_id
            ):
                return tombstone
        return None

    def get_visible(
        self,
        project_id: str,
        host_id: str,
        source_id: str,
        *,
        session_uuid: str | None = None,
        provider: str | None = None,
    ) -> VisibleMessage:
        rows = self._connection.execute(
            "SELECT * FROM messages WHERE source_id=?"
            " AND json_extract(provenance, '$.project_id')=?"
            " AND json_extract(provenance, '$.host_id')=?"
            " AND (? IS NULL OR json_extract(provenance, '$.session_uuid')=?)"
            " AND (? IS NULL OR json_extract(provenance, '$.provider')=?)"
            " ORDER BY sequence DESC",
            (
                source_id,
                project_id,
                host_id,
                session_uuid,
                session_uuid,
                provider,
                provider,
            ),
        ).fetchall()
        if not rows:
            raise KeyError((project_id, host_id, source_id))
        return self._message(rows[0])

    def page_visible(
        self,
        *,
        project_id: str | None = None,
        host_id: str | None = None,
        session_uuid: str | None = None,
        provider: str | None = None,
        older_than: int | None = None,
        limit: int = 100,
        max_bytes: int = 256 * 1024,
    ) -> "VisiblePage":
        clauses: list[str] = []
        values: list[object] = []
        for column, expression in (
            ("$.project_id", project_id),
            ("$.host_id", host_id),
            ("$.session_uuid", session_uuid),
            ("$.provider", provider),
        ):
            if expression is not None:
                clauses.append(f"json_extract(provenance, '{column}')=?")
                values.append(expression)
        if older_than is not None:
            clauses.append("sequence < ?")
            values.append(older_than)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit = max(0, min(limit, 100))
        max_bytes = min(max_bytes, 256 * 1024)
        if limit == 0:
            rows = self._connection.execute(f"SELECT * FROM messages {where} LIMIT 1", values).fetchall()
        else:
            rows = self._connection.execute(
                f"SELECT * FROM messages {where} ORDER BY sequence DESC LIMIT ?",
                [*values, limit + 1],
            ).fetchall()
        messages: list[VisibleMessage] = []
        used = 0
        for row in rows:
            message = self._message(row)
            size = len(
                json.dumps(
                    asdict(message),
                    default=lambda value: value.value
                    if hasattr(value, "value")
                    else str(value),
                    separators=(",", ":"),
                ).encode()
            )
            if len(messages) >= limit or used + size > max_bytes:
                break
            messages.append(message)
            used += size
        return VisiblePage(messages, used, len(rows) > len(messages))

    def _message(self, row: sqlite3.Row) -> VisibleMessage:
        provenance_data = json.loads(row["provenance"])
        provenance_data["capture_status"] = CaptureStatus(provenance_data["capture_status"])
        return VisibleMessage(
            row["message_id"],
            row["source_id"],
            row["sequence"],
            row["role"],
            tuple(
                MessageChunk(index, text)
                for index, text in enumerate(json.loads(row["chunks"]))
            ),
            Provenance(**provenance_data),
            CaptureStatus(row["status"]),
            bool(row["source_complete"]),
        )

    def retain_context(
        self,
        identity: OperatorIdentity | ProjectIdentity,
        *,
        logical_key: str,
        scope: ContextScope,
        kind: ContextKind,
        text: str,
        source_identity: str,
        evidence_references: list[str],
        parent_revisions: list[str] | None = None,
        verification_label: str = "unverified",
        is_authority: bool = False,
        revision_id: str | None = None,
        conversation_id: str | None = None,
    ) -> ContextRevision:
        if scope is ContextScope.PERSONAL and not isinstance(identity, OperatorIdentity):
            raise ValueError("personal context requires operator identity")
        if scope is ContextScope.PROJECT and not isinstance(identity, ProjectIdentity):
            raise ValueError("project context requires project identity")
        parents = tuple(parent_revisions or [])
        operator_id = identity.operator_id if isinstance(identity, OperatorIdentity) else ""
        project_id = identity.project_id if isinstance(identity, ProjectIdentity) else ""
        for parent in parents:
            parent = self._connection.execute(
                "SELECT scope, operator_id, project_id FROM revisions WHERE revision_id=?",
                (parent,),
            ).fetchone()
            if not parent:
                raise ValueError(f"unknown parent revision: {parent}")
            if parent["scope"] != scope.value or parent["operator_id"] != operator_id or parent["project_id"] != project_id:
                raise ValueError("parent revision must have the same declared identity and scope")
        revision_id = revision_id or hashlib.sha256(
            f"{operator_id}\0{project_id}\0{logical_key}\0{scope.value}\0{text}\0{''.join(parents)}".encode()
        ).hexdigest()
        revision = ContextRevision(
            revision_id,
            logical_key,
            parents,
            scope,
            kind,
            text,
            tuple(evidence_references),
            verification_label,
            source_identity,
            is_authority,
            operator_id,
            project_id,
        )
        with self._connection:
            self._connection.execute(
                "INSERT INTO revisions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    revision.revision_id,
                    logical_key,
                    json.dumps(parents),
                    scope.value,
                    kind.value,
                    text,
                    json.dumps(revision.evidence_references),
                    verification_label,
                    source_identity,
                    int(is_authority),
                    operator_id,
                    project_id,
                ),
            )
            if conversation_id is not None:
                self._connection.execute(
                    "INSERT INTO revision_conversations VALUES (?, ?, ?, ?)",
                    (revision.revision_id, operator_id, project_id, conversation_id),
                )
        return revision

    def _heads(
        self,
        logical_key: str,
        *,
        scope: ContextScope | None = None,
        operator_id: str | None = None,
        project_id: str | None = None,
    ) -> list[ContextRevision]:
        clauses = ["logical_key=?"]
        values: list[object] = [logical_key]
        if scope is not None:
            clauses.append("scope=?")
            values.append(scope.value)
        if operator_id is not None:
            clauses.append("operator_id=?")
            values.append(operator_id)
        if project_id is not None:
            clauses.append("project_id=?")
            values.append(project_id)
        rows = self._connection.execute(
            f"SELECT * FROM revisions WHERE {' AND '.join(clauses)} ORDER BY revision_id",
            values,
        ).fetchall()
        revisions = [self._revision(row) for row in rows]
        child_ids = {parent for revision in revisions for parent in revision.parents}
        return [revision for revision in revisions if revision.revision_id not in child_ids]

    def _all_revisions(self) -> list[ContextRevision]:
        return [self._revision(row) for row in self._connection.execute("SELECT * FROM revisions").fetchall()]

    def _scoped_revisions_for_brief(
        self, operator_id: str, project_id: str, limit: int
    ) -> list[ContextRevision]:
        rows = self._connection.execute(
            "SELECT * FROM revisions WHERE (scope='project' AND project_id=?)"
            " OR (scope='personal' AND operator_id=?)"
            " ORDER BY logical_key, revision_id",
            (project_id, operator_id),
        ).fetchall()
        selected: list[ContextRevision] = []
        groups: dict[tuple[str, str, str, str], list[ContextRevision]] = {}
        for row in rows:
            revision = self._revision(row)
            identity_key = (
                revision.scope.value,
                revision.operator_id,
                revision.project_id,
                revision.logical_key,
            )
            groups.setdefault(identity_key, []).append(revision)
        for group in groups.values():
            child_ids = {parent for revision in group for parent in revision.parents}
            heads = [revision for revision in group if revision.revision_id not in child_ids]
            if len(heads) == 1:
                selected.append(heads[0])
                if len(selected) >= limit:
                    break
        return sorted(
            selected[:limit],
            key=lambda revision: (
                revision.scope is not ContextScope.PROJECT,
                revision.revision_id,
            ),
        )

    def _scoped_conflicts(
        self, operator_id: str, project_id: str
    ) -> dict[str, list[str]]:
        rows = self._connection.execute(
            "SELECT * FROM revisions WHERE (scope='project' AND project_id=?)"
            " OR (scope='personal' AND operator_id=?)"
            " ORDER BY logical_key, revision_id",
            (project_id, operator_id),
        ).fetchall()
        groups: dict[tuple[str, str, str, str], list[ContextRevision]] = {}
        for row in rows:
            revision = self._revision(row)
            identity_key = (
                revision.scope.value,
                revision.operator_id,
                revision.project_id,
                revision.logical_key,
            )
            groups.setdefault(identity_key, []).append(revision)
        conflicts: dict[str, list[str]] = {}
        for identity_key, group in groups.items():
            child_ids = {parent for revision in group for parent in revision.parents}
            heads = [
                revision for revision in group if revision.revision_id not in child_ids
            ]
            if len(heads) > 1:
                conflicts[identity_key[3]] = [
                    revision.revision_id for revision in heads
                ]
        return conflicts

    def _revision(self, row: sqlite3.Row) -> ContextRevision:
        return ContextRevision(
            row["revision_id"],
            row["logical_key"],
            tuple(json.loads(row["parents"])),
            ContextScope(row["scope"]),
            ContextKind(row["kind"]),
            row["text"],
            tuple(json.loads(row["evidence"])),
            row["verification_label"],
            row["source_identity"],
            bool(row["is_authority"]),
        )

    def queue_retain(
        self, revision_id: str, *, conversation_id: str | None = None
    ) -> QueuedRetain:
        operation_id = str(uuid.uuid4())
        with self._connection:
            if conversation_id is not None:
                revision = self._connection.execute(
                    "SELECT operator_id, project_id FROM revisions WHERE revision_id=?",
                    (revision_id,),
                ).fetchone()
                if not revision:
                    raise ValueError(f"unknown retain revision: {revision_id}")
                if self._connection.execute(
                    "SELECT 1 FROM tombstones WHERE operator_id=? AND project_id=?"
                    " AND conversation_id=?",
                    (
                        revision["operator_id"],
                        revision["project_id"],
                        conversation_id,
                    ),
                ).fetchone():
                    raise StorageError("conversation is deleted")
            self._connection.execute(
                "INSERT INTO retain_queue VALUES (?, ?, 'queued')", (operation_id, revision_id)
            )
            if conversation_id is not None:
                revision = self._connection.execute(
                    "SELECT operator_id, project_id FROM revisions WHERE revision_id=?",
                    (revision_id,),
                ).fetchone()
                self._connection.execute(
                    "INSERT INTO retain_queue_conversations VALUES (?, ?, ?, ?)",
                    (
                        operation_id,
                        revision["operator_id"],
                        revision["project_id"],
                        conversation_id,
                    ),
                )
        return QueuedRetain(operation_id, revision_id, "queued")

    def pending_retains(self) -> list[QueuedRetain]:
        return [
            QueuedRetain(row["operation_id"], row["revision_id"], row["status"])
            for row in self._connection.execute(
                "SELECT * FROM retain_queue WHERE status='queued'"
            ).fetchall()
        ]

    def delete_conversation(
        self,
        *,
        operator_id: str,
        project_id: str,
        host_id: str,
        session_uuid: str,
        conversation_id: str,
        deletion_generation: int = 1,
    ) -> DeletionStatus:
        tombstone = DeletionTombstone(
            operator_id, project_id, conversation_id, deletion_generation
        )
        existing = self._connection.execute(
            "SELECT * FROM tombstones WHERE operator_id=? AND project_id=?"
            " AND conversation_id=? AND deletion_generation=?",
            (operator_id, project_id, conversation_id, deletion_generation),
        ).fetchone()
        if existing:
            cancelled = [
                row["operation_id"]
                for row in self._connection.execute(
                    "SELECT retain_queue.operation_id FROM retain_queue"
                    " JOIN retain_queue_conversations USING (operation_id)"
                    " WHERE retain_queue_conversations.conversation_id=?"
                    " AND retain_queue.status='cancelled'",
                    (conversation_id,),
                ).fetchall()
            ]
            return DeletionStatus(
                True,
                cancelled,
                "not-owned",
                "not-owned",
                (tombstone,),
                (),
            )
        with self._connection:
            self._connection.execute(
                "INSERT INTO tombstones VALUES (?, ?, ?, ?, '')",
                (operator_id, project_id, conversation_id, deletion_generation),
            )
            relations = self._connection.execute(
                "SELECT retain_queue.operation_id, retain_queue.revision_id,"
                " revisions.scope, revisions.operator_id, revisions.project_id"
                " FROM retain_queue_conversations"
                " JOIN retain_queue USING (operation_id)"
                " JOIN revisions ON revisions.revision_id=retain_queue.revision_id"
                " WHERE retain_queue_conversations.conversation_id=?",
                (conversation_id,),
            ).fetchall()
            related = [
                row
                for row in relations
                if (row["scope"] == ContextScope.PERSONAL.value and row["operator_id"] == operator_id)
                or (row["scope"] == ContextScope.PROJECT.value and row["project_id"] == project_id)
            ]
            related_queue_ids = [row["operation_id"] for row in related]
            related_revision_ids = [row["revision_id"] for row in related]
            for operation_id in related_queue_ids:
                self._connection.execute(
                    "UPDATE retain_queue SET status='cancelled' WHERE operation_id=?",
                    (operation_id,),
                )
            for revision_id in related_revision_ids:
                self._connection.execute(
                    "DELETE FROM revisions WHERE revision_id=?", (revision_id,)
                )
            self._connection.execute(
                "DELETE FROM messages WHERE source_id=?"
                " AND json_extract(provenance, '$.operator_id')=?"
                " AND json_extract(provenance, '$.project_id')=?",
                (conversation_id, operator_id, project_id),
            )
        return DeletionStatus(
            True,
            related_queue_ids,
            "not-owned",
            "not-owned",
            (tombstone,),
            (),
        )

    @property
    def operator_work_held(self) -> bool:
        return self._operator_work_held

    def release_hold(self, operator_id: str, decision: str) -> None:
        if not operator_id or not decision:
            raise ValueError("explicit operator identity and decision are required")
        self._operator_work_held = False


class VisiblePage:
    def __init__(self, messages: list[VisibleMessage], bytes_used: int, more: bool):
        self.messages = messages
        self.bytes_used = bytes_used
        self.older_available = more

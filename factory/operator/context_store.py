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
CREATE TABLE IF NOT EXISTS session_identities (
  operator_id TEXT NOT NULL, project_id TEXT NOT NULL, host_id TEXT NOT NULL,
  boot_id TEXT NOT NULL, session_uuid TEXT NOT NULL, provider TEXT NOT NULL,
  native_session_id TEXT NOT NULL, generation INTEGER NOT NULL, task_reference TEXT NOT NULL,
  PRIMARY KEY (operator_id, project_id, host_id, session_uuid, provider, native_session_id)
);
CREATE TABLE IF NOT EXISTS messages (
  message_id TEXT PRIMARY KEY, source_id TEXT NOT NULL, sequence INTEGER NOT NULL,
  role TEXT NOT NULL, chunks TEXT NOT NULL, provenance TEXT NOT NULL,
  status TEXT NOT NULL, source_complete INTEGER NOT NULL
);
DROP INDEX IF EXISTS messages_identity;
CREATE UNIQUE INDEX IF NOT EXISTS messages_identity ON messages(
  source_id,
  json_extract(provenance, '$.operator_id'),
  json_extract(provenance, '$.project_id'),
  json_extract(provenance, '$.host_id'),
  json_extract(provenance, '$.session_uuid'),
  json_extract(provenance, '$.provider'),
  json_extract(provenance, '$.native_session_id')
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
        chunks = self._content_chunks(content)
        payload = json.dumps([chunk.text for chunk in chunks], separators=(",", ":"))
        message_id = hashlib.sha256(
            f"{session.operator_id}\0{session.project_id}\0{session.host_id}\0{session.session_uuid}\0"
            f"{session.provider}\0{session.native_session_id}\0{source_id}\0{sequence}".encode()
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
                return CaptureOutcome(
                    False,
                    CaptureStatus.UNSAVED,
                    message_id,
                    self.get_visible(
                        session.operator_id,
                        session.project_id,
                        session.host_id,
                        source_id,
                    ),
                )
        message = self.get_visible(
            session.operator_id, session.project_id, session.host_id, source_id
        )
        return CaptureOutcome(True, capture_status, message_id, message)

    @staticmethod
    def _disk_is_full(error: BaseException) -> bool:
        return getattr(error, "errno", None) == 28 or "disk is full" in str(error).lower()

    @staticmethod
    def _content_chunks(content: str) -> tuple[MessageChunk, ...]:
        chunks: list[MessageChunk] = []
        current: list[str] = []
        current_bytes = 0
        for character in content:
            character_bytes = len(character.encode("utf-8"))
            if character_bytes > 16_384:
                raise ProtectedContentError("visible text is not valid bounded UTF-8")
            if current_bytes + character_bytes > 16_384:
                chunks.append(MessageChunk(len(chunks), "".join(current)))
                current = []
                current_bytes = 0
            current.append(character)
            current_bytes += character_bytes
        if current or not chunks:
            chunks.append(MessageChunk(len(chunks), "".join(current)))
        return tuple(chunks)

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
                "INSERT OR REPLACE INTO session_identities VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session.operator_id,
                    session.project_id,
                    session.host_id,
                    session.boot_id,
                    session.session_uuid,
                    session.provider,
                    session.native_session_id,
                    session.generation,
                    session.task_reference,
                ),
            )
            self._connection.execute(
                "INSERT OR REPLACE INTO sessions VALUES (?, ?)",
                (session.session_uuid, json.dumps(asdict(session))),
            )

    def acknowledge_tombstone(
        self,
        managed_store: str,
        *,
        operator_id: str,
        project_id: str,
        conversation_id: str,
        deletion_generation: int,
    ) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM tombstones WHERE operator_id=? AND project_id=? "
            "AND conversation_id=? AND deletion_generation=?",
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
        self, operator_id: str, project_id: str, host_id: str, source_id: str
    ) -> VisibleMessage:
        rows = self._connection.execute(
            "SELECT * FROM messages WHERE json_extract(provenance, '$.operator_id')=? "
            "AND json_extract(provenance, '$.project_id')=? "
            "AND json_extract(provenance, '$.host_id')=? AND source_id=? ORDER BY sequence DESC",
            (operator_id, project_id, host_id, source_id),
        ).fetchall()
        if not rows:
            raise KeyError((operator_id, project_id, host_id, source_id))
        return self._message(rows[0])

    def page_visible(
        self,
        *,
        operator_id: str,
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
            ("$.operator_id", operator_id),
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
        rows = self._connection.execute(
            f"SELECT * FROM messages {where} ORDER BY sequence DESC LIMIT ?",
            [*values, min(max(limit, 0) + 1, 101)],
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
            if len(messages) >= min(max(limit, 0), 100) or used + size > min(
                max(0, max_bytes), 256 * 1024
            ):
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
        operator_id: str | None = None,
    ) -> ContextRevision:
        if scope is ContextScope.PERSONAL and not isinstance(identity, OperatorIdentity):
            raise ValueError("personal context requires operator identity")
        if scope is ContextScope.PROJECT and not isinstance(identity, ProjectIdentity):
            raise ValueError("project context requires project identity")
        parents = tuple(parent_revisions or [])
        scoped_operator_id = (
            identity.operator_id
            if isinstance(identity, OperatorIdentity)
            else (operator_id or getattr(identity, "operator_id", ""))
        )
        if not scoped_operator_id:
            raise ValueError("project context requires explicit operator identity")
        project_id = identity.project_id if isinstance(identity, ProjectIdentity) else ""
        for parent in parents:
            if not self._connection.execute(
                "SELECT 1 FROM revisions WHERE revision_id=? AND operator_id=? "
                "AND project_id=?",
                (parent, scoped_operator_id, project_id),
            ).fetchone():
                raise ValueError(f"unknown parent revision: {parent}")
        revision_id = revision_id or hashlib.sha256(
            f"{scoped_operator_id}\0{project_id}\0{logical_key}\0{scope.value}\0"
            f"{text}\0{''.join(parents)}".encode()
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
            scoped_operator_id,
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
                    scoped_operator_id,
                    project_id,
                ),
            )
        return revision

    def _heads(
        self,
        logical_key: str,
        *,
        operator_id: str | None = None,
        project_id: str | None = None,
        scope: ContextScope | None = None,
    ) -> list[ContextRevision]:
        rows = self._connection.execute(
            "SELECT * FROM revisions WHERE logical_key=? ORDER BY revision_id", (logical_key,)
        ).fetchall()
        revisions = [self._revision(row) for row in rows]
        if operator_id is not None:
            revisions = [revision for revision in revisions if revision.operator_id == operator_id]
        if project_id is not None:
            revisions = [
                revision
                for revision in revisions
                if (scope is ContextScope.PERSONAL and revision.operator_id == operator_id)
                or (scope is ContextScope.PROJECT and revision.project_id == project_id)
            ]
        child_ids = {parent for revision in revisions for parent in revision.parents}
        return [revision for revision in revisions if revision.revision_id not in child_ids]

    def _all_revisions(self) -> list[ContextRevision]:
        return [self._revision(row) for row in self._connection.execute("SELECT * FROM revisions").fetchall()]

    def _history_pointer(
        self, operator_id: str, project_id: str, host_id: str
    ) -> object:
        count = len(
            self._connection.execute(
                "SELECT message_id FROM messages WHERE json_extract(provenance, '$.operator_id')=? "
                "AND json_extract(provenance, '$.project_id')=? "
                "AND json_extract(provenance, '$.host_id')=?",
                (operator_id, project_id, host_id),
            ).fetchall()
        )
        newest = self.page_visible(
            operator_id=operator_id,
            project_id=project_id,
            host_id=host_id,
            limit=1,
        )
        from factory.operator.context_models import BoundedPointer

        newest_id = newest.messages[0].message_id if newest.messages else None
        return BoundedPointer(count, count > 1, newest_id, newest_id)

    def _revisions_for_brief(
        self, operator_id: str, project_id: str, limit: int
    ) -> list[ContextRevision]:
        selected: list[ContextRevision] = []
        seen: set[str] = set()
        for row in self._connection.execute(
            "SELECT * FROM revisions ORDER BY logical_key, revision_id"
        ).fetchall():
            revision = self._revision(row)
            if revision.scope is ContextScope.PERSONAL and revision.operator_id != operator_id:
                continue
            if revision.scope is ContextScope.PROJECT and revision.project_id != project_id:
                continue
            heads = self._heads(
                revision.logical_key,
                operator_id=revision.operator_id,
                project_id=revision.project_id,
                scope=revision.scope,
            )
            for head in heads:
                if head.revision_id not in seen:
                    selected.append(head)
                    seen.add(head.revision_id)
            if len(selected) >= limit:
                break
        return selected[:limit]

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
            row["operator_id"],
            row["project_id"],
        )

    def queue_retain(self, revision_id: str) -> QueuedRetain:
        operation_id = str(uuid.uuid4())
        with self._connection:
            self._connection.execute(
                "INSERT INTO retain_queue VALUES (?, ?, 'queued')", (operation_id, revision_id)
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
        existing = self._connection.execute(
            "SELECT * FROM tombstones WHERE operator_id=? AND project_id=? "
            "AND conversation_id=? AND deletion_generation=?",
            (operator_id, project_id, conversation_id, deletion_generation),
        ).fetchone()
        if existing:
            tombstone = DeletionTombstone(**existing)
            return DeletionStatus(
                True,
                [],
                "not-owned",
                "not-owned",
                (tombstone,),
                (),
            )
        tombstone = DeletionTombstone(
            operator_id, project_id, conversation_id, deletion_generation
        )
        with self._connection:
            self._connection.execute(
                "INSERT INTO tombstones VALUES (?, ?, ?, ?, '')",
                (operator_id, project_id, conversation_id, deletion_generation),
            )
            evidence_marker = f"{host_id}:{session_uuid}:{conversation_id}"
            cancelled = []
            rows = [
                row
                for row in self._connection.execute(
                    "SELECT * FROM revisions WHERE operator_id=? "
                    "AND (project_id=? OR scope='personal')",
                    (operator_id, project_id),
                ).fetchall()
                if evidence_marker in json.loads(row["evidence"])
            ]
            for row in rows:
                cancelled.extend(
                    queue_row["operation_id"]
                    for queue_row in self._connection.execute(
                        "SELECT operation_id FROM retain_queue WHERE revision_id=? AND status='queued'",
                        (row["revision_id"],),
                    ).fetchall()
                )
                self._connection.execute(
                    "DELETE FROM retain_queue WHERE revision_id=?", (row["revision_id"],)
                )
                self._connection.execute("DELETE FROM revisions WHERE revision_id=?", (row["revision_id"],))
            self._connection.execute(
                "DELETE FROM messages WHERE json_extract(provenance, '$.operator_id')=? "
                "AND json_extract(provenance, '$.project_id')=? "
                "AND json_extract(provenance, '$.host_id')=? "
                "AND json_extract(provenance, '$.session_uuid')=? "
                "AND source_id=?",
                (operator_id, project_id, host_id, session_uuid, conversation_id),
            )
        return DeletionStatus(
            True,
            cancelled,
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

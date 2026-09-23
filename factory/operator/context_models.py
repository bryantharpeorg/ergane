from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


def encode_utf8_chunks(content: str) -> tuple["MessageChunk", ...]:
    """Split UTF-8 text without splitting or losing a complete character."""
    chunks: list[MessageChunk] = []
    current: list[str] = []
    current_bytes = 0
    for character in content:
        character_bytes = len(character.encode("utf-8"))
        if current and current_bytes + character_bytes > 16_384:
            chunks.append(MessageChunk(len(chunks), "".join(current)))
            current = []
            current_bytes = 0
        current.append(character)
        current_bytes += character_bytes
    if current:
        chunks.append(MessageChunk(len(chunks), "".join(current)))
    return tuple(chunks)


class CaptureStatus(str, Enum):
    RETAINED = "retained"
    PARTIAL = "partial"
    UNSAVED = "unsaved"
    CONFLICT = "conflict"
    DELETED = "deleted"


class ContextScope(str, Enum):
    PERSONAL = "personal"
    PROJECT = "project"


class ContextKind(str, Enum):
    EXPLICIT_DECISION = "explicit_decision"
    VERIFIED_FACT = "verified_fact"
    TENTATIVE_LESSON = "tentative_lesson"
    PREFERENCE = "preference"


class StorageError(RuntimeError):
    pass


class ProtectedContentError(StorageError):
    pass


class CaptureConflictError(StorageError):
    pass


class MissingStoreError(StorageError):
    pass


@dataclass(frozen=True, slots=True)
class OperatorIdentity:
    operator_id: str
    personal_bank: str


@dataclass(frozen=True, slots=True)
class ProjectIdentity:
    project_id: str
    target_reference: str
    runtime_reference: str


@dataclass(frozen=True, slots=True)
class SessionIdentity:
    host_id: str
    boot_id: str
    operator_id: str
    project_id: str
    session_uuid: str
    provider: str
    native_session_id: str
    generation: int
    task_reference: str


@dataclass(frozen=True, slots=True)
class MessageChunk:
    index: int
    text: str


@dataclass(frozen=True, slots=True)
class Provenance:
    operator_id: str
    project_id: str
    host_id: str
    boot_id: str
    session_uuid: str
    provider: str
    native_session_id: str
    generation: int
    task_reference: str
    target_reference: str
    runtime_reference: str
    capture_status: CaptureStatus


@dataclass(frozen=True, slots=True)
class VisibleMessage:
    message_id: str
    source_id: str
    sequence: int
    role: str
    chunks: tuple[MessageChunk, ...]
    provenance: Provenance
    status: CaptureStatus
    source_complete: bool


@dataclass(frozen=True, slots=True)
class ContextRevision:
    revision_id: str
    logical_key: str
    parents: tuple[str, ...]
    scope: ContextScope
    kind: ContextKind
    text: str
    evidence_references: tuple[str, ...]
    verification_label: str
    source_identity: str
    is_authority: bool


@dataclass(frozen=True, slots=True)
class DeletionTombstone:
    operator_id: str
    project_id: str
    conversation_id: str
    deletion_generation: int
    content: str = ""


@dataclass(frozen=True, slots=True)
class CaptureOutcome:
    retained: bool
    status: CaptureStatus
    message_id: str | None = None
    message: VisibleMessage | None = None


@dataclass(frozen=True, slots=True)
class QueuedRetain:
    operation_id: str
    revision_id: str
    status: str


@dataclass(frozen=True, slots=True)
class DeletionStatus:
    local_deleted: bool
    cancelled_retains: list[str]
    provider_managed_status: str
    factory_evidence_status: str
    tombstones: tuple[DeletionTombstone, ...]
    acknowledgements: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class BoundedPointer:
    count: int
    older_available: bool
    first_message_id: str | None
    last_message_id: str | None


@dataclass(frozen=True, slots=True)
class WorkingBrief:
    task_reference: str | None
    source_pointers: tuple[str, ...]
    context_revisions: tuple[ContextRevision, ...]
    facts: tuple[ContextRevision, ...]
    authority_references: list[str]
    pending: tuple[str, ...]
    receipts: tuple[str, ...]
    conflicts: dict[str, list[str]]
    conflict_keys: list[str]
    history_pointer: BoundedPointer
    truncated_sections: list[str]
    omitted_sections: list[str]
    bytes_used: int
    scope_headers: tuple[str, ...] = ()
    correction_headers: tuple[str, ...] = ()
    authority_mode: str = "reference_only"

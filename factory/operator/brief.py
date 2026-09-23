from __future__ import annotations

import json
from dataclasses import asdict, replace

from factory.operator.context_models import (
    BoundedPointer,
    ContextRevision,
    StorageError,
    WorkingBrief,
)
from factory.operator.context_store import ContextStore


def build_brief(
    store: ContextStore,
    *,
    operator_id: str,
    project_id: str,
    host_id: str,
    max_context_revisions: int = 32,
    max_bytes: int = 32_768,
) -> WorkingBrief:
    max_context_revisions = min(max(0, max_context_revisions), 32)
    max_bytes = min(max(0, max_bytes), 32_768)
    scoped = store._revisions_for_brief(
        max_context_revisions, operator_id=operator_id, project_id=project_id
    )
    all_revisions = store._all_revisions(operator_id=operator_id, project_id=project_id)
    conflicts = {
        revision.logical_key: [
            head.revision_id
            for head in store._heads(
                revision.logical_key, operator_id=operator_id, project_id=project_id
            )
        ]
        for revision in all_revisions
    }
    conflict_keys = sorted(key for key, heads in conflicts.items() if len(heads) > 1)
    selected = [revision for revision in scoped if revision.logical_key not in conflict_keys]
    newest = store.page_visible(
        operator_id=operator_id,
        project_id=project_id,
        host_id=host_id,
        limit=1,
    )
    all_count = len(
        store._connection.execute(
            "SELECT message_id FROM messages WHERE json_extract(provenance, '$.operator_id')=? "
            "AND json_extract(provenance, '$.project_id')=? "
            "AND json_extract(provenance, '$.host_id')=?",
            (operator_id, project_id, host_id),
        ).fetchall()
    )
    history_pointer = BoundedPointer(
        all_count,
        all_count > 1,
        newest.messages[0].message_id if newest.messages else None,
        newest.messages[0].message_id if newest.messages else None,
    )
    omitted = ["facts", "pending", "receipts"] if all_count > 1 else []
    bounded, bounded_conflicts, bounded_keys, truncated = _bound(
        selected,
        conflicts,
        conflict_keys,
        max_bytes=max_bytes,
        operator_id=operator_id,
        project_id=project_id,
        host_id=host_id,
        history_pointer=history_pointer,
        all_count=all_count,
        omitted=omitted,
    )
    authority = [revision.revision_id for revision in bounded if revision.is_authority]
    payload_size = len(
        _serialize_candidate(
            bounded,
            bounded_conflicts,
            bounded_keys,
            history_pointer,
            truncated,
            omitted,
            operator_id=operator_id,
            project_id=project_id,
            host_id=host_id,
        )
    )
    return WorkingBrief(
        task_reference=None,
        source_pointers=(f"history:{operator_id}:{project_id}:{host_id}",),
        context_revisions=tuple(bounded),
        facts=(),
        authority_references=authority,
        pending=(),
        receipts=(),
        conflicts=bounded_conflicts,
        conflict_keys=bounded_keys,
        history_pointer=history_pointer,
        truncated_sections=truncated,
        omitted_sections=omitted,
        bytes_used=payload_size,
        scope_header=f"scope=operator:{operator_id},project:{project_id},host:{host_id}",
    )


def _candidate(
    revisions: list[ContextRevision],
    conflicts: dict[str, list[str]],
    conflict_keys: list[str],
    *,
    history_pointer: BoundedPointer,
    truncated_sections: list[str],
    omitted_sections: list[str],
    operator_id: str,
    project_id: str,
    host_id: str,
    bytes_used: int = 0,
) -> WorkingBrief:
    return WorkingBrief(
        task_reference=None,
        source_pointers=(f"history:{operator_id}:{project_id}:{host_id}",),
        context_revisions=tuple(revisions),
        facts=(),
        authority_references=[
            revision.revision_id for revision in revisions if revision.is_authority
        ],
        pending=(),
        receipts=(),
        conflicts=conflicts,
        conflict_keys=conflict_keys,
        history_pointer=history_pointer,
        truncated_sections=truncated_sections,
        omitted_sections=omitted_sections,
        bytes_used=bytes_used,
        scope_header=f"scope=operator:{operator_id},project:{project_id},host:{host_id}",
    )


def _serialize(brief: WorkingBrief) -> bytes:
    payload = _json_bytes(brief)
    final = replace(brief, bytes_used=len(payload))
    payload = _json_bytes(final)
    while final.bytes_used != len(payload):
        final = replace(brief, bytes_used=len(payload))
        payload = _json_bytes(final)
    return payload


def _json_bytes(brief: WorkingBrief) -> bytes:
    return json.dumps(
        asdict(brief),
        default=lambda value: value.value if hasattr(value, "value") else str(value),
        separators=(",", ":"),
    ).encode("utf-8")


def _serialize_candidate(
    revisions: list[ContextRevision],
    conflicts: dict[str, list[str]],
    conflict_keys: list[str],
    history_pointer: BoundedPointer,
    truncated_sections: list[str],
    omitted_sections: list[str],
    *,
    operator_id: str,
    project_id: str,
    host_id: str,
) -> bytes:
    return _serialize(
        _candidate(
            revisions,
            conflicts,
            conflict_keys,
            history_pointer=history_pointer,
            truncated_sections=truncated_sections,
            omitted_sections=omitted_sections,
            operator_id=operator_id,
            project_id=project_id,
            host_id=host_id,
        )
    )


def _bound(
    selected: list[ContextRevision],
    conflicts: dict[str, list[str]],
    conflict_keys: list[str],
    *,
    max_bytes: int,
    operator_id: str,
    project_id: str,
    host_id: str,
    history_pointer: BoundedPointer,
    all_count: int,
    omitted: list[str],
) -> tuple[list[ContextRevision], dict[str, list[str]], list[str], list[str]]:
    truncated = ["history"] if all_count > 1 else []
    revisions = list(selected)
    entries = [(key, conflicts[key]) for key in conflict_keys]

    while True:
        payload = _serialize_candidate(
            revisions,
            dict(entries),
            [key for key, _ in entries],
            history_pointer,
            truncated,
            omitted,
            operator_id=operator_id,
            project_id=project_id,
            host_id=host_id,
        )
        if len(payload) <= max_bytes:
            break
        if revisions:
            revisions.pop()
            if "context_revisions" not in truncated:
                truncated.append("context_revisions")
        elif entries:
            entries.pop()
            if "conflicts" not in truncated:
                truncated.append("conflicts")
        else:
            raise StorageError("brief mandatory sections exceed configured byte cap")
    return revisions, dict(entries), [key for key, _ in entries], truncated


def serialize_brief(brief: WorkingBrief) -> bytes:
    payload = _json_bytes(brief)
    if len(payload) != brief.bytes_used:
        raise StorageError("brief byte accounting is not final-serialized")
    return payload

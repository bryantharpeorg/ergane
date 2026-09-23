from __future__ import annotations

import json
from dataclasses import asdict, replace

from factory.operator.context_models import (
    BoundedPointer,
    ContextRevision,
    WorkingBrief,
)
from factory.operator.context_store import _BRIEF_MAX_BYTES, ContextStore


def build_brief(
    store: ContextStore,
    *,
    operator_id: str,
    project_id: str,
    host_id: str,
    max_context_revisions: int = 32,
    max_bytes: int = 32_768,
) -> WorkingBrief:
    max_bytes = min(max_bytes, _BRIEF_MAX_BYTES)
    revisions = store._revisions_for_brief(
        min(max_context_revisions, 32), operator_id=operator_id, project_id=project_id
    )
    conflicts = {
        revision.logical_key: [
            head.revision_id
            for head in store._heads(
                revision.logical_key, operator_id=operator_id, project_id=project_id
            )
        ]
        for revision in store._all_revisions(operator_id=operator_id, project_id=project_id)
        if len(
            store._heads(
                revision.logical_key, operator_id=operator_id, project_id=project_id
            )
        )
        > 1
    }
    conflict_keys = sorted(key for key, heads in conflicts.items() if len(heads) > 1)
    selected = [revision for revision in revisions if revision.logical_key not in conflict_keys]
    bounded: list[ContextRevision] = []
    for revision in selected:
        bounded.append(revision)
    authority = [revision.revision_id for revision in bounded if revision.is_authority]
    newest = store.page_visible(
        operator_id=operator_id,
        project_id=project_id,
        host_id=host_id,
        limit=1,
    )
    all_count = len(
        store._connection.execute(
            """SELECT message_id FROM messages WHERE json_extract(provenance, '$.operator_id')=?
            AND json_extract(provenance, '$.project_id')=? AND json_extract(provenance, '$.host_id')=?""",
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
    draft = WorkingBrief(
        task_reference=None,
        scope=f"operator:{operator_id};project:{project_id};host:{host_id}",
        correction="append-only;host-clock-order-is-not-authority",
        authority="reference-only;context-is-not-action-authority",
        source_pointers=(f"history:{project_id}:{host_id}",),
        context_revisions=tuple(bounded),
        facts=(),
        authority_references=authority,
        pending=(),
        receipts=(),
        conflicts=conflicts,
        conflict_keys=conflict_keys,
        history_pointer=history_pointer,
        truncated_sections=["history"] if all_count > 1 else [],
        omitted_sections=omitted,
        bytes_used=0,
    )
    while True:
        draft_bytes = len(serialize_brief(draft).encode("utf-8"))
        if draft_bytes <= max_bytes:
            break
        if bounded:
            bounded.pop()
            authority = [revision.revision_id for revision in bounded if revision.is_authority]
            draft = replace(
                draft,
                context_revisions=tuple(bounded),
                authority_references=authority,
            )
        elif conflicts:
            conflicts = {
                key: heads[: max(1, len(heads) // 2)] for key, heads in conflicts.items()
            }
            draft = replace(
                draft,
                conflicts=conflicts,
                truncated_sections=[*draft.truncated_sections, "conflicts"],
            )
        else:
            raise ValueError("mandatory brief headers do not fit the serialization bound")
    return replace(draft, bytes_used=len(serialize_brief(draft).encode("utf-8")))


def serialize_brief(brief: WorkingBrief) -> str:
    return json.dumps(
        asdict(brief),
        default=lambda value: value.value if hasattr(value, "value") else str(value),
        separators=(",", ":"),
    )

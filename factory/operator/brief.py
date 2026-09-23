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
    max_context_revisions = max(0, min(max_context_revisions, 32))
    max_bytes = max(0, min(max_bytes, 32_768))
    revisions = store._revisions_for_brief(
        max_context_revisions,
        operator_id=operator_id,
        project_id=project_id,
    )
    all_revisions = store._all_revisions(
        operator_id=operator_id,
        project_id=project_id,
    )
    logical_keys = sorted({revision.logical_key for revision in all_revisions})
    conflicts = {
        logical_key: [
            head.revision_id
            for head in store._heads(
                logical_key,
                operator_id=operator_id,
                project_id=project_id,
            )
        ]
        for logical_key in logical_keys
    }
    conflict_keys = sorted(key for key, heads in conflicts.items() if len(heads) > 1)
    selected = [revision for revision in revisions if revision.logical_key not in conflict_keys]
    revision_limit = max(0, max_bytes - 1024)
    bounded: list[ContextRevision] = []
    payload_bytes = 0
    for revision in selected:
        revision_bytes = len(
            json.dumps(
                asdict(revision),
                default=lambda value: value.value
                if hasattr(value, "value")
                else str(value),
                separators=(",", ":"),
            ).encode()
        )
        if payload_bytes + revision_bytes > revision_limit:
            break
        bounded.append(revision)
        payload_bytes += revision_bytes
    authority = [revision.revision_id for revision in bounded if revision.is_authority]
    newest = store.page_visible(
        operator_id=operator_id,
        project_id=project_id,
        host_id=host_id,
        limit=1,
    )
    all_count = len(
        store._connection.execute(
            "SELECT message_id FROM messages WHERE json_extract(provenance, '$.project_id')=? "
            "AND json_extract(provenance, '$.host_id')=? "
            "AND json_extract(provenance, '$.operator_id')=?",
            (project_id, host_id, operator_id),
        ).fetchall()
    )
    omitted = ["facts", "pending", "receipts"] if all_count > 1 else []
    brief = WorkingBrief(
        task_reference=None,
        source_pointers=(f"history:{project_id}:{host_id}",),
        context_revisions=tuple(bounded),
        facts=(),
        authority_references=authority,
        pending=(),
        receipts=(),
        conflicts=conflicts,
        conflict_keys=conflict_keys,
        authority_mode="reference_only",
        history_pointer=BoundedPointer(
            all_count,
            all_count > 1,
            newest.messages[0].message_id if newest.messages else None,
            newest.messages[0].message_id if newest.messages else None,
        ),
        truncated_sections=["history"] if all_count > 1 else [],
        omitted_sections=omitted,
        scope_headers=(f"operator:{operator_id}", f"project:{project_id}"),
        correction_headers=(f"conflicts:{len(conflict_keys)}", "corrections:append_only"),
        bytes_used=payload_bytes,
    )
    candidate = replace(brief, bytes_used=max_bytes)
    while len(_serialize(candidate).encode("utf-8")) > max_bytes:
        dropped = _drop_largest_payload(candidate)
        if dropped == candidate:
            raise StorageError("brief mandatory headers cannot fit within 32 KiB")
        candidate = dropped
    final_bytes = _serialize(candidate).encode("utf-8")
    final = replace(candidate, bytes_used=len(final_bytes))
    final_bytes = _serialize(final).encode("utf-8")
    while len(final_bytes) != final.bytes_used:
        final = replace(final, bytes_used=len(final_bytes))
        final_bytes = _serialize(final).encode("utf-8")
    return final


def _drop_largest_payload(brief: WorkingBrief) -> WorkingBrief:
    if brief.conflicts:
        key = list(brief.conflicts)[-1]
        conflicts = dict(brief.conflicts)
        del conflicts[key]
        conflict_keys = [item for item in brief.conflict_keys if item in conflicts]
        return replace(
            brief,
            conflicts=conflicts,
            conflict_keys=conflict_keys,
            omitted_sections=list(brief.omitted_sections) + ["conflicts"],
        )
    if brief.conflict_keys:
        return replace(
            brief,
            conflict_keys=brief.conflict_keys[:-1],
            omitted_sections=list(brief.omitted_sections) + ["conflicts"],
        )
    if brief.context_revisions:
        return replace(
            brief,
            context_revisions=brief.context_revisions[:-1],
            truncated_sections=list(brief.truncated_sections) + ["context_revisions"],
        )
    if brief.facts:
        return replace(
            brief,
            facts=(),
            omitted_sections=list(brief.omitted_sections) + ["facts"],
        )
    if brief.pending:
        return replace(
            brief,
            pending=(),
            omitted_sections=list(brief.omitted_sections) + ["pending"],
        )
    if brief.receipts:
        return replace(
            brief,
            receipts=(),
            omitted_sections=list(brief.omitted_sections) + ["receipts"],
        )
    return replace(
        brief,
        authority_references=[],
        truncated_sections=list(brief.truncated_sections) + ["authority_references"],
    )


def _serialize(brief: WorkingBrief) -> str:
    return json.dumps(
        asdict(brief),
        default=lambda value: value.value if hasattr(value, "value") else str(value),
        ensure_ascii=False,
        separators=(",", ":"),
    )


def serialize_brief(brief: WorkingBrief) -> str:
    serialized = _serialize(brief)
    if len(serialized.encode("utf-8")) > 32_768:
        raise ValueError("serialized brief is larger than 32768 UTF-8 bytes")
    return serialized

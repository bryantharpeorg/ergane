from __future__ import annotations

import json
from dataclasses import asdict

from factory.operator.context_models import (
    BoundedPointer,
    ContextRevision,
    WorkingBrief,
)
from factory.operator.context_store import ContextStore


def build_brief(
    store: ContextStore,
    *,
    project_id: str,
    host_id: str,
    max_context_revisions: int = 32,
    max_bytes: int = 32_768,
) -> WorkingBrief:
    revisions = store._revisions_for_brief(max_context_revisions)
    conflicts = {
        revision.logical_key: [head.revision_id for head in store._heads(revision.logical_key)]
        for revision in store._all_revisions()
    }
    conflict_keys = sorted(key for key, heads in conflicts.items() if len(heads) > 1)
    selected = [revision for revision in revisions if revision.logical_key not in conflict_keys]
    revision_limit = max(0, max_bytes - 1024)
    bounded: list[ContextRevision] = []
    bytes_used = 0
    for revision in selected:
        revision_bytes = len(
            json.dumps(
                asdict(revision),
                default=lambda value: value.value if hasattr(value, "value") else str(value),
                separators=(",", ":"),
            ).encode()
        )
        if bytes_used + revision_bytes > revision_limit:
            break
        bounded.append(revision)
        bytes_used += revision_bytes
    authority = [revision.revision_id for revision in bounded if revision.is_authority]
    newest = store.page_visible(project_id=project_id, host_id=host_id, limit=1)
    all_count = len(
        store._connection.execute(
            "SELECT message_id FROM messages WHERE json_extract(provenance, '$.project_id')=? "
            "AND json_extract(provenance, '$.host_id')=?",
            (project_id, host_id),
        ).fetchall()
    )
    history_pointer = BoundedPointer(
        all_count,
        all_count > 1,
        newest.messages[0].message_id if newest.messages else None,
        newest.messages[0].message_id if newest.messages else None,
    )
    omitted = ["facts", "pending", "receipts"] if all_count > 1 else []
    return WorkingBrief(
        task_reference=None,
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
        bytes_used=bytes_used,
    )

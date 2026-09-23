from __future__ import annotations

import json
from dataclasses import asdict, replace

from factory.operator.context_models import ContextRevision, ContextScope, WorkingBrief
from factory.operator.context_store import ContextStore


def _serialized(data: object) -> bytes:
    return json.dumps(
        data,
        default=lambda value: value.value if hasattr(value, "value") else str(value),
        separators=(",", ":"),
    ).encode("utf-8")


def build_brief(
    store: ContextStore,
    *,
    operator_id: str,
    project_id: str,
    host_id: str,
    max_context_revisions: int = 32,
    max_bytes: int = 32_768,
) -> WorkingBrief:
    revision_limit = max(0, min(max_context_revisions, 32))
    byte_limit = min(max(0, max_bytes), 32_768)
    scoped = store._revisions_for_brief(operator_id, project_id, revision_limit)
    grouped: dict[tuple[object, str, str, str], list[ContextRevision]] = {}
    all_scoped = [
        revision
        for revision in store._all_revisions()
        if (
            (revision.scope is ContextScope.PERSONAL and revision.operator_id == operator_id)
            or (revision.scope is ContextScope.PROJECT and revision.project_id == project_id)
        )
    ]
    for revision in scoped:
        grouped.setdefault(
            (revision.scope, revision.operator_id, revision.project_id, revision.logical_key),
            [],
        ).append(revision)
    full_grouped: dict[tuple[object, str, str, str], list[ContextRevision]] = {}
    for revision in all_scoped:
        full_grouped.setdefault(
            (revision.scope, revision.operator_id, revision.project_id, revision.logical_key),
            [],
        ).append(revision)
    scoped_conflicts = {
        heads[0].logical_key: [head.revision_id for head in heads]
        for heads in full_grouped.values()
        if len(heads) > 1
    }
    selected = [heads[0] for heads in grouped.values() if len(heads) == 1]
    conflict_keys = sorted(scoped_conflicts)
    conflicts_truncated = len(conflict_keys) > 32
    conflicts = {
        key: scoped_conflicts[key]
        for key in conflict_keys[:32]
    }

    newest = store.page_visible(
        operator_id=operator_id,
        project_id=project_id,
        host_id=host_id,
        limit=1,
    )
    newest_message = newest.messages[0] if newest.messages else None
    history_pointer = store._history_pointer(operator_id, project_id, host_id)
    all_count = history_pointer.count

    def candidate(
        revisions: list[ContextRevision], conflicts: dict[str, list[str]]
    ) -> WorkingBrief:
        return WorkingBrief(
            task_reference=newest_message.provenance.task_reference if newest_message else None,
            source_pointers=(f"history:{operator_id}:{project_id}:{host_id}",),
            context_revisions=tuple(revisions),
            facts=(),
            authority_references=[
                revision.revision_id for revision in revisions if revision.is_authority
            ],
            pending=(),
            receipts=(),
            conflicts=conflicts,
            conflict_keys=list(conflicts),
            history_pointer=history_pointer,
            truncated_sections=truncated,
            omitted_sections=["facts", "pending", "receipts"] if all_count > 1 else [],
            bytes_used=0,
            scope_headers={"operator_id": operator_id, "project_id": project_id},
            correction_headers={"conflicts_truncated": conflicts_truncated},
            authority_headers={"memory_is_authority": False},
        )

    truncated: list[str] = []
    bounded: list[ContextRevision] = []
    conflicts = {
        key: scoped_conflicts[key]
        for key in conflict_keys[:32]
    }
    for revision in selected:
        if len(_serialized(asdict(candidate(bounded + [revision], conflicts)))) > byte_limit:
            truncated.append("history")
            break
        bounded.append(revision)
    final = candidate(bounded, conflicts)
    if all_count > 1 and "history" not in truncated:
        truncated.append("history")
    if conflicts_truncated and "conflicts" not in truncated:
        truncated.append("conflicts")
    if len(_serialized(asdict(final))) > byte_limit:
        conflicts = {}
        conflicts_truncated = bool(scoped_conflicts)
        final = candidate(bounded, conflicts)
        truncated.append("conflicts")
    serialized = len(_serialized(asdict(replace(final, bytes_used=0))))
    for _ in range(4):
        serialized = len(_serialized(asdict(replace(final, bytes_used=serialized))))
    if serialized > byte_limit:
        bounded.clear()
        final = candidate(bounded, conflicts)
        serialized = len(_serialized(asdict(final)))
        if serialized > byte_limit:
            raise ValueError(f"brief mandatory headers do not fit {byte_limit} bytes")
    return replace(final, bytes_used=serialized)

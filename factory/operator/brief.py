from __future__ import annotations

import json
from dataclasses import asdict, replace
from typing import Callable

from factory.operator.context_models import (
    BoundedPointer,
    ContextRevision,
    WorkingBrief,
)
from factory.operator.context_store import ContextStore

BRIEF_BYTE_LIMIT = 32_768
CONTEXT_REVISION_LIMIT = 32


def serialize_brief(brief: WorkingBrief) -> bytes:
    return json.dumps(
        asdict(brief),
        default=lambda value: value.value if hasattr(value, "value") else str(value),
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _brief(
    *,
    scope_headers: tuple[str, ...],
    correction_headers: tuple[str, ...],
    source_pointer: str,
    conflicts: dict[str, list[str]],
    conflict_keys: list[str],
    history_pointer: BoundedPointer,
    context_revisions: tuple[ContextRevision, ...] = (),
    authority_references: tuple[str, ...] = (),
    omitted_sections: list[str],
    truncated_sections: list[str],
    bytes_used: int = 0,
) -> WorkingBrief:
    return WorkingBrief(
        task_reference=None,
        source_pointers=(source_pointer,),
        context_revisions=context_revisions,
        facts=(),
        authority_references=list(authority_references),
        pending=(),
        receipts=(),
        conflicts=conflicts,
        conflict_keys=conflict_keys,
        history_pointer=history_pointer,
        truncated_sections=truncated_sections,
        omitted_sections=omitted_sections,
        bytes_used=bytes_used,
        scope_headers=scope_headers,
        correction_headers=correction_headers,
    )


def build_brief(
    store: ContextStore,
    *,
    operator_id: str,
    project_id: str,
    host_id: str,
    max_context_revisions: int = CONTEXT_REVISION_LIMIT,
    max_bytes: int = BRIEF_BYTE_LIMIT,
) -> WorkingBrief:
    max_context_revisions = max(0, min(max_context_revisions, CONTEXT_REVISION_LIMIT))
    max_bytes = min(max_bytes, BRIEF_BYTE_LIMIT)
    scoped_conflicts = store._scoped_conflicts(operator_id, project_id)
    conflict_keys = sorted(scoped_conflicts)
    conflicts = {key: scoped_conflicts[key] for key in conflict_keys}
    selected = [
        revision
        for revision in store._scoped_revisions_for_brief(
            operator_id, project_id, max_context_revisions
        )
        if revision.logical_key not in conflict_keys
    ]
    newest = store.page_visible(project_id=project_id, host_id=host_id, limit=1)
    count = store._connection.execute(
        "SELECT COUNT(*) FROM messages WHERE json_extract(provenance, '$.project_id')=? "
        "AND json_extract(provenance, '$.host_id')=?",
        (project_id, host_id),
    ).fetchone()[0]
    history_pointer = BoundedPointer(
        count,
        count > 1,
        newest.messages[0].message_id if newest.messages else None,
        newest.messages[0].message_id if newest.messages else None,
    )
    scope_headers = (f"operator:{operator_id}", f"project:{project_id}")
    correction_headers = (
        "corrections=append-only",
        "conflicts=visible",
        "authority=non-action",
    )
    omitted_sections = ["facts", "pending", "receipts"]
    truncated_sections = ["history"] if count > 1 else []
    source_pointer = f"history:{operator_id}:{project_id}:{host_id}"

    bounded: list[ContextRevision] = []
    for revision in selected:
        candidate_contexts = tuple([*bounded, revision])
        authority_references = tuple(
            item.revision_id for item in candidate_contexts if item.is_authority
        )
        candidate = _brief(
            scope_headers=scope_headers,
            correction_headers=correction_headers,
            source_pointer=source_pointer,
            conflicts=conflicts,
            conflict_keys=conflict_keys,
            history_pointer=history_pointer,
            context_revisions=candidate_contexts,
            authority_references=authority_references,
            omitted_sections=omitted_sections,
            truncated_sections=[*truncated_sections, "context"],
        )
        if len(serialize_brief(candidate)) > max_bytes:
            break
        bounded.append(revision)

    if len(bounded) != len(selected):
        truncated_sections = [*truncated_sections, "context"]
    while conflicts and len(
        serialize_brief(
            _brief(
                scope_headers=scope_headers,
                correction_headers=correction_headers,
                source_pointer=source_pointer,
                conflicts={key: conflicts[key] for key in conflict_keys},
                conflict_keys=conflict_keys,
                history_pointer=history_pointer,
                context_revisions=tuple(bounded),
                authority_references=tuple(
                    item.revision_id for item in bounded if item.is_authority
                ),
                omitted_sections=omitted_sections,
                truncated_sections=[*truncated_sections, "conflicts"],
            )
        )
    ) > max_bytes:
        omitted_key = conflict_keys[-1]
        conflicts.pop(omitted_key, None)
        conflict_keys.remove(omitted_key)
        truncated_sections = [*truncated_sections, "conflicts"]

    authority_references = tuple(
        item.revision_id for item in bounded if item.is_authority
    )
    while True:
        candidate = _brief(
            scope_headers=scope_headers,
            correction_headers=correction_headers,
            source_pointer=source_pointer,
            conflicts={key: conflicts[key] for key in conflict_keys},
            conflict_keys=conflict_keys,
            history_pointer=history_pointer,
            context_revisions=tuple(bounded),
            authority_references=authority_references,
            omitted_sections=omitted_sections,
            truncated_sections=sorted(set(truncated_sections)),
        )
        draft_size = len(serialize_brief(candidate))
        candidate = replace(candidate, bytes_used=draft_size)
        actual_size = len(serialize_brief(candidate))
        if actual_size <= max_bytes:
            final = replace(candidate, bytes_used=actual_size)
            if len(serialize_brief(final)) > max_bytes:
                raise ValueError("brief cannot fit mandatory headers within the byte limit")
            return final
        if not conflicts:
            raise ValueError("brief cannot fit mandatory headers within the byte limit")
        omitted_key = conflict_keys[-1]
        conflicts.pop(omitted_key, None)
        conflict_keys.remove(omitted_key)
        truncated_sections = [*truncated_sections, "conflicts"]

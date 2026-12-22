"""Pure selection and accounting for spec-revision audit packets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence


@dataclass(frozen=True)
class UsageRecord:
    """One attributable source row, keyed by immutable source identity."""

    invocation_id: str
    source_id: str
    source: str
    builder_or_judge: str
    metrics: Mapping[str, int | float | None]
    metrics_complete: bool = False


@dataclass(frozen=True)
class StoryRevision:
    """One story content candidate and its landing provenance."""

    node_id: str
    revision_id: str
    content_fingerprint: str
    provenance: str
    execution_id: str
    packet_id: str | None = None
    packet_revision: str | None = None
    packet_digest: str | None = None
    packet_bytes: bytes | None = None
    packet_status: str = "included"


@dataclass(frozen=True)
class EpicExecution:
    """A contributing execution and its story/usage evidence."""

    execution_id: str
    target: str
    spec_name: str
    spec_revision: str
    spec_fingerprint: str
    stories: Sequence[StoryRevision] = ()
    usage: Sequence[UsageRecord] = ()


@dataclass(frozen=True)
class SpecRollup:
    target: str
    spec_name: str
    spec_revision: str
    spec_fingerprint: str
    included_executions: tuple[str, ...]
    excluded_executions: tuple[tuple[str, str], ...]
    selected_content: tuple[StoryRevision, ...]
    predecessor_content: tuple[StoryRevision, ...]
    usage_history: tuple[UsageRecord, ...]
    known_totals: Mapping[str, Mapping[str, int | float]]
    unknown_usage_contributors: int
    totals_complete: bool
    coverage: Mapping[str, str]
    selections: Mapping[str, str]


class RollupError(Exception):
    """A refusal for ambiguous or inconsistent explicit evidence."""


def resolve_spec_rollup(
    *,
    target: str,
    spec_name: str,
    spec_revision: str,
    spec_fingerprint: str,
    executions: Sequence[EpicExecution | Mapping[str, object]],
    selections: Mapping[str, str] | None = None,
) -> SpecRollup:
    """Resolve explicit evidence without reading the filesystem or process state."""
    if not target or not spec_name or not spec_revision or not spec_fingerprint:
        raise RollupError("target, spec name, revision, and fingerprint are required")

    normalized: list[EpicExecution] = []
    for value in executions:
        if isinstance(value, EpicExecution):
            normalized.append(value)
        else:
            try:
                normalized.append(EpicExecution(
                    execution_id=str(value["execution_id"]),
                    target=str(value["target"]),
                    spec_name=str(value["spec_name"]),
                    spec_revision=str(value["spec_revision"]),
                    spec_fingerprint=str(value["spec_fingerprint"]),
                    stories=tuple(value.get("stories", ())),
                    usage=tuple(value.get("usage", ())),
                ))
            except KeyError as error:
                raise RollupError(f"execution identity is missing {error.args[0]}") from error

    included: list[EpicExecution] = []
    excluded: list[tuple[str, str]] = []
    for execution in normalized:
        if execution.target != target:
            excluded.append((execution.execution_id, "target-mismatch"))
        elif execution.spec_name != spec_name:
            excluded.append((execution.execution_id, "spec-name-mismatch"))
        elif execution.spec_revision != spec_revision:
            excluded.append((execution.execution_id, "spec-revision-mismatch"))
        elif execution.spec_fingerprint != spec_fingerprint:
            excluded.append((execution.execution_id, "spec-fingerprint-mismatch"))
        else:
            included.append(execution)
    if not included:
        raise RollupError(f"no execution matches {target}:{spec_name}@{spec_revision}")

    selected: list[StoryRevision] = []
    predecessor: list[StoryRevision] = []
    coverage: dict[str, str] = {}
    nodes: list[str] = []
    for execution in included:
        for story in execution.stories:
            if story.node_id not in nodes:
                nodes.append(story.node_id)
    selections = selections or {}
    unknown_selections = sorted(set(selections) - set(nodes))
    if unknown_selections:
        raise RollupError(f"unknown selection target: {unknown_selections[0]}")
    for node_id in nodes:
        candidates_by_revision: dict[str, StoryRevision] = {}
        for execution in included:
            for story in execution.stories:
                if story.node_id != node_id:
                    continue
                prior = candidates_by_revision.get(story.revision_id)
                if prior is None:
                    candidates_by_revision[story.revision_id] = story
                elif prior != story:
                    raise RollupError(
                        f"conflicting {node_id} evidence for revision {story.revision_id}"
                    )
        candidates = tuple(candidates_by_revision.values())
        wanted = selections.get(node_id)
        if wanted is None and len(candidates) > 1:
            raise RollupError(f"ambiguous {node_id} selection; pass an explicit revision")
        chosen = next((story for story in candidates if story.revision_id == wanted), None)
        if chosen is None:
            if wanted is None and len(candidates) == 1:
                chosen = candidates[0]
            else:
                raise RollupError(f"unknown {node_id} selection: {wanted}")
        selected.append(chosen)
        predecessor.extend(item for item in candidates if item is not chosen)

    usage: dict[str, UsageRecord] = {}
    for execution in included:
        for record in execution.usage:
            key = f"{record.source}:{record.source_id}"
            usage.setdefault(key, record)
    ordered = tuple(usage[key] for key in sorted(usage))

    totals: dict[str, dict[str, int | float]] = {}
    unknown_contributors = 0
    for record in ordered:
        bucket = totals.setdefault(record.source, {})
        unknown_metrics = any(value is None for value in record.metrics.values())
        if not record.metrics_complete or unknown_metrics:
            unknown_contributors += 1
        for metric, value in record.metrics.items():
            if value is None:
                complete = False
                continue
            bucket[metric] = bucket.get(metric, 0) + value
    return SpecRollup(
        target=target,
        spec_name=spec_name,
        spec_revision=spec_revision,
        spec_fingerprint=spec_fingerprint,
        included_executions=tuple(item.execution_id for item in included),
        excluded_executions=tuple(excluded),
        selected_content=tuple(selected),
        predecessor_content=tuple(predecessor),
        usage_history=ordered,
        known_totals={source: dict(values) for source, values in sorted(totals.items())},
        unknown_usage_contributors=unknown_contributors,
        totals_complete=bool(ordered) and all(item.metrics_complete for item in ordered),
        coverage={story.node_id: "selected" for story in selected},
        selections=dict(selections or {}),
    )

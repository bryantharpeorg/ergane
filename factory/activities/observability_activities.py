"""Assemble and publish the retrospective view after an epic goes terminal."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable

from temporalio import activity

from factory.activities.agent_activities import factory_root
from factory.attestation.journal import read_launches, read_usage_observations
from factory.attestation.usage import UsageEvidence, read_usage_evidence
from factory.env import (
    ERGANE_LEDGER_PATH_ENV,
    ERGANE_VERIFICATION_DB_PATH_ENV,
    FACTORY_LEDGER_PATH_ENV,
    FACTORY_VERIFICATION_DB_PATH_ENV,
    resolve_env_path,
)
from factory.observability.bundle import BundleInput, BundleNode, write_bundle
from factory.verify.store import connect_readonly, node_history


@dataclass(frozen=True)
class FinalizeObservabilityInput:
    bundle: BundleInput


@dataclass(frozen=True)
class FinalizeObservabilityOutput:
    directory: str
    error: str | None = None


@activity.defn
async def finalize_observability_bundle(
    request: FinalizeObservabilityInput,
) -> FinalizeObservabilityOutput:
    """Join durable evidence into one export; absent evidence remains explicit."""
    root = factory_root()
    nodes = _enrich_nodes(root, request.bundle)
    result = write_bundle(root, replace(request.bundle, nodes=nodes))
    return FinalizeObservabilityOutput(str(result.directory))


def _enrich_nodes(root: Path, bundle: BundleInput) -> tuple[BundleNode, ...]:
    journal = _configured_path(
        "ERGANE_ATTESTATION_DB", "FACTORY_ATTESTATION_DB", root / "attestation.db"
    )
    ledger = resolve_env_path(
        ERGANE_LEDGER_PATH_ENV, FACTORY_LEDGER_PATH_ENV, root / "ledger.db"
    )
    verification = resolve_env_path(
        ERGANE_VERIFICATION_DB_PATH_ENV,
        FACTORY_VERIFICATION_DB_PATH_ENV,
        root / "verification.db",
    )
    launches = tuple(
        launch
        for launch in read_launches(journal)
        if launch.epic_id == bundle.epic_id and launch.epic_run_id == bundle.run_id
    )
    observations = tuple(
        observation
        for observation in read_usage_observations(journal)
        if observation.invocation_id in {launch.invocation_id for launch in launches}
    )
    usage_by_id = {
        evidence.usage_id: evidence
        for evidence in read_usage_evidence(ledger)
        if evidence.usage_id is not None
    }

    histories: dict[str, list[object]] = {}
    if verification.is_file():
        with closing(connect_readonly(verification)) as connection:
            for node in bundle.nodes:
                histories[node.node_id] = [
                    result
                    for result in node_history(connection, bundle.epic_id, node.node_id)
                    if result.dispatch == bundle.run_id
                ]

    enriched = []
    for node in bundle.nodes:
        node_launches = [launch for launch in launches if launch.node_id == node.node_id]
        evidence = [
            usage_by_id.get(launch.usage_id)
            for launch in node_launches
            if launch.usage_id is not None
        ]
        results = histories.get(node.node_id, [])
        attempts = tuple(_attempt_row(result) for result in results)
        launch_rows = tuple(
            {
                "invocation_id": launch.invocation_id,
                "ladder_ordinal": launch.ladder_ordinal,
                "launch_ordinal": launch.launch_ordinal,
                "phase": launch.phase,
                "persona": launch.actual_rung.persona,
                "runner": launch.actual_rung.runner,
                "route": launch.actual_rung.route,
                "model_aliases": launch.actual_rung.model_aliases,
                "rung": launch.actual_rung.reason,
                "transition_reason": launch.transition_reason,
                "outcome": launch.outcome,
                "outcome_reason": launch.outcome_reason,
                "usage_id": launch.usage_id,
            }
            for launch in node_launches
        )
        gates = tuple(
            {
                "attempt": result.attempt,
                "name": gate.name,
                "status": gate.status.value,
                "duration_s": gate.duration_s,
                "concurrent_gates": gate.concurrent_gates,
            }
            for result in results
            for gate in result.gate_results
        )
        judge_rows = [result for result in results if result.judge is not None]
        judge = None
        if judge_rows:
            latest = judge_rows[-1]
            judge = {
                "attempt": latest.attempt,
                "outcome": latest.judge.outcome.value,
                "model_alias": latest.judge.model_alias,
                "unavailable": latest.judge_unavailable,
                "duration_s": None,
            }
        route = results[-1].route if results else node.route
        enriched.append(
            replace(
                node,
                route=route,
                attempts=attempts,
                launches=launch_rows,
                usage=_aggregate_usage(
                    (item for item in evidence if item is not None),
                    (
                        observation
                        for observation in observations
                        if observation.invocation_id
                        in {launch.invocation_id for launch in node_launches}
                    ),
                ),
                gates=gates,
                judge=judge,
            )
        )
    return tuple(enriched)


def _attempt_row(result: object) -> dict[str, object]:
    return {
        "attempt": result.attempt,
        "form": result.form.value,
        "verdict": result.verdict.value,
        "persona": result.persona,
        "model_alias": result.model_alias,
        "route": result.route,
        "started_at": result.started_at,
        "finished_at": result.finished_at,
        "duration_s": _seconds(result.started_at, result.finished_at),
        "judge_outcome": None if result.judge is None else result.judge.outcome.value,
        "judge_unavailable": result.judge_unavailable,
    }


def _aggregate_usage(
    evidence: Iterable[UsageEvidence], observations: Iterable[object] = ()
) -> dict[str, object]:
    rows = tuple(evidence)
    observed = tuple(observations)
    metrics: dict[str, object] = {}
    for name in (
        "prompt_tokens",
        "completion_tokens",
        "cache_read_tokens",
        "cache_write_tokens",
        "request_count",
        "spend_usd",
    ):
        values = [row.metrics[name].value for row in rows if row.metrics[name].value is not None]
        metrics[name] = sum(values) if values else None
    if not rows:
        status = "unavailable"
    elif all(row.usage_status == "complete" for row in rows):
        status = "complete"
    elif any(any(metric.value is not None for metric in row.metrics.values()) for row in rows):
        status = "partial"
    else:
        status = "unavailable"
    return {
        **metrics,
        "provider_latency_ms": None,
        "status": status,
        "sources": sorted({row.usage_source for row in rows}),
        "cost_basis": sorted({row.cost_basis for row in rows}),
        "serving_models": sorted(
            {
                observation.serving_model
                for observation in observed
                if observation.serving_model is not None
            }
        ),
    }


def _seconds(started_at: str, finished_at: str) -> float | None:
    from datetime import datetime

    try:
        start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        finish = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return max((finish - start).total_seconds(), 0.0)


def _configured_path(new: str, old: str, default: Path) -> Path:
    return resolve_env_path(new, old, default)

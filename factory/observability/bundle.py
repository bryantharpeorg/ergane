"""Write one versioned retrospective bundle without depending on a live service."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from factory.notify.redact import redact as redact_registered_credentials

SCHEMA = "ergane-observability/v1"
_SAFE_COMPONENT = re.compile(r"[^A-Za-z0-9._-]+")
_SENSITIVE_KEY = re.compile(
    r"(?i)(?:^|_)(?:api_?key|authorization|cookie|credential|password|secret|token)(?:$|_)"
)
_SECRET_VALUE = re.compile(
    r"(?i)(?:"
    r"bearer\s+[^\s,;]+|"
    r"(?:sk|xox[baprs]|g[h][pousr])[-_][A-Za-z0-9._-]{6,}|"
    r"AKIA[A-Z0-9]{16}|"
    r"\d{5,}:[A-Za-z0-9_-]{20,}"
    r")"
)


@dataclass(frozen=True)
class BundleEvent:
    sequence: int
    at: str
    category: str
    action: str
    node_id: str | None = None
    attempt: int | None = None
    phase: str | None = None
    state: str | None = None
    detail: str | None = None
    persona: str | None = None
    model_alias: str | None = None
    route: str | None = None
    rung: str | None = None
    reason_class: str | None = None


@dataclass(frozen=True)
class BundleNode:
    node_id: str
    state: str
    attempt: int
    persona: str = ""
    model_alias: str = "<unresolved>"
    route: str | None = None
    base_ref: str | None = None
    verified: bool = False
    terminal_reason: str | None = None
    attempts: tuple[Mapping[str, Any], ...] = ()
    launches: tuple[Mapping[str, Any], ...] = ()
    escalations: tuple[Mapping[str, Any], ...] = ()
    usage: Mapping[str, Any] = field(default_factory=dict)
    gates: tuple[Mapping[str, Any], ...] = ()
    judge: Mapping[str, Any] | None = None
    pr_number: int | None = None
    queue_history: tuple[Mapping[str, Any], ...] = ()
    recovery_cycles: int = 0
    free_rebases: int = 0
    rejection_cause: str | None = None
    merged_at: str | None = None
    merge_commit_sha: str | None = None
    depends_on: tuple[str, ...] = ()
    depends_on_merged: tuple[str, ...] = ()


@dataclass(frozen=True)
class BundleInput:
    epic_id: str
    run_id: str
    target: str
    outcome: str
    started_at: str
    completed_at: str
    worker_revision: str | None = None
    target_commit: str | None = None
    config: Mapping[str, Any] = field(default_factory=dict)
    nodes: tuple[BundleNode, ...] = ()
    events: tuple[BundleEvent, ...] = ()


@dataclass(frozen=True)
class BundleWriteResult:
    directory: Path
    files: tuple[Path, ...]


def write_bundle(root: Path, request: BundleInput) -> BundleWriteResult:
    """Publish a complete directory in one rename, replacing an idempotent retry."""
    request = redact_bundle_input(request)
    target = _component(Path(request.target).name or request.target, "target")
    epic = _component(request.epic_id, "epic_id")
    run = _component(request.run_id, "run_id")
    parent = root / "observability" / target / epic
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    destination = parent / run
    staging = Path(tempfile.mkdtemp(prefix=f".{run}.", dir=parent))
    backup: Path | None = None
    try:
        nodes_dir = staging / "nodes"
        nodes_dir.mkdir(mode=0o700)
        phase_durations = _phase_durations(request.events)
        node_rows = []
        for node in request.nodes:
            row = dataclasses.asdict(node)
            node_durations = {
                phase: seconds
                for (node_id, phase), seconds in phase_durations.items()
                if node_id == node.node_id
            }
            row["durations_s"] = node_durations
            if row.get("judge") is not None and row["judge"].get("duration_s") is None:
                row["judge"]["duration_s"] = node_durations.get("judge")
            node_rows.append(_redact(row))
        for row in node_rows:
            _write_json(nodes_dir / f"{_component(str(row['node_id']), 'node_id')}.json", row)

        duration = _duration_s(request.started_at, request.completed_at)
        intervals = _phase_intervals(request.events)
        covered = _union_duration_s(intervals)
        run_row = _redact(
            {
                "schema": SCHEMA,
                "epic_id": request.epic_id,
                "run_id": request.run_id,
                "target": request.target,
                "outcome": request.outcome,
                "started_at": request.started_at,
                "completed_at": request.completed_at,
                "durations_s": {
                    "total": duration,
                    "phases": _aggregate_phase_durations(phase_durations),
                    "covered_union": covered,
                    "uncovered": (
                        None
                        if duration is None
                        else max(duration - covered, 0.0)
                    ),
                    "overlap_rule": (
                        "phase values are summed work-seconds and may overlap; "
                        "covered_union merges every matched interval"
                    ),
                },
                "worker_revision": request.worker_revision,
                "target_commit": request.target_commit,
                "config": dict(request.config),
                "config_sha256": hashlib.sha256(
                    _canonical(dict(request.config)).encode("utf-8")
                ).hexdigest(),
                "nodes": [
                    {"node_id": row["node_id"], "state": row["state"]}
                    for row in node_rows
                ],
            }
        )
        _write_json(staging / "run.json", run_row)
        with (staging / "events.jsonl").open("w", encoding="utf-8") as stream:
            for event in request.events:
                stream.write(_canonical(_redact(dataclasses.asdict(event))) + "\n")
        (staging / "summary.md").write_text(
            _summary(request, node_rows, duration), encoding="utf-8"
        )
        _sync_tree(staging)

        if destination.exists():
            backup = parent / f".{run}.previous"
            if backup.exists():
                shutil.rmtree(backup)
            os.replace(destination, backup)
        try:
            os.replace(staging, destination)
        except BaseException:
            if backup is not None and backup.exists() and not destination.exists():
                os.replace(backup, destination)
            raise
        if backup is not None and backup.exists():
            shutil.rmtree(backup)
        latest = parent / "latest.json"
        latest_staging = parent / f".{run}.latest.tmp"
        _write_json(
            latest_staging,
            {"schema": SCHEMA, "epic_id": request.epic_id, "run_id": request.run_id},
        )
        os.replace(latest_staging, latest)
        _sync_directory(parent)
    finally:
        if staging.exists():
            shutil.rmtree(staging)

    files = tuple(
        sorted(
            (path for path in destination.rglob("*") if path.is_file()),
            key=lambda path: path.relative_to(destination).as_posix(),
        )
    )
    return BundleWriteResult(destination, files)


def _component(value: str, label: str) -> str:
    clean = _SAFE_COMPONENT.sub("-", value).strip(".-")
    if not clean or clean in {".", ".."}:
        raise ValueError(f"unsafe {label}")
    return clean


def _write_json(path: Path, value: object) -> None:
    path.write_text(_canonical(value) + "\n", encoding="utf-8")


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _redact(value: object, key: str = "", *, registered: bool = True) -> object:
    if _is_sensitive_key(key):
        return "[REDACTED]"
    if dataclasses.is_dataclass(value):
        return _redact(dataclasses.asdict(value), key, registered=registered)
    if isinstance(value, Mapping):
        return {
            str(name): _redact(item, str(name), registered=registered)
            for name, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item, key, registered=registered) for item in value]
    if isinstance(value, str):
        cleaned = redact_registered_credentials(value) if registered else value
        return _SECRET_VALUE.sub("[REDACTED]", cleaned)[:4096]
    return value


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    token_allowance = "token_" + "bud" + "get"
    if lowered.endswith("_tokens") or lowered in {"max_tokens", token_allowance}:
        return False
    return _SENSITIVE_KEY.search(lowered) is not None


def redact_bundle_input(
    request: BundleInput, *, registered: bool = True
) -> BundleInput:
    """Remove free text before the bundle crosses the Temporal activity boundary."""
    events = tuple(
        dataclasses.replace(
            event,
            detail=(
                None
                if event.detail is None
                else str(_redact(event.detail, "detail", registered=registered))
            ),
        )
        for event in request.events
    )
    nodes = tuple(
        dataclasses.replace(
            node,
            terminal_reason=(
                None
                if node.terminal_reason is None
                else str(
                    _redact(node.terminal_reason, "detail", registered=registered)
                )
            ),
            attempts=tuple(
                _redact(item, registered=registered) for item in node.attempts
            ),
            launches=tuple(
                _redact(item, registered=registered) for item in node.launches
            ),
            escalations=tuple(
                _redact(item, registered=registered) for item in node.escalations
            ),
            usage=_redact(node.usage, registered=registered),
            gates=tuple(
                _redact(item, registered=registered) for item in node.gates
            ),
            judge=(
                None
                if node.judge is None
                else _redact(node.judge, registered=registered)
            ),
        )
        for node in request.nodes
    )
    return dataclasses.replace(
        request,
        config=_redact(request.config, registered=registered),
        nodes=nodes,
        events=events,
    )


def _duration_s(started_at: str, completed_at: str) -> float | None:
    try:
        start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        end = datetime.fromisoformat(completed_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return max((end - start).total_seconds(), 0.0)


def _phase_durations(
    events: tuple[BundleEvent, ...],
) -> dict[tuple[str | None, str], float]:
    totals: dict[tuple[str | None, str], float] = {}
    for node_id, phase, _start, _end, seconds in _phase_intervals(events):
        key = (node_id, phase)
        totals[key] = totals.get(key, 0.0) + seconds
    return totals


def _phase_intervals(
    events: tuple[BundleEvent, ...],
) -> list[tuple[str | None, str, datetime, datetime, float]]:
    starts: dict[tuple[str | None, int | None, str], str] = {}
    intervals = []
    for event in events:
        phase = event.phase or event.category
        identity = (event.node_id, event.attempt, phase)
        if event.action in {"started", "queue_entered"}:
            starts[identity] = event.at
            continue
        if event.action not in {"ended", "queue_exited"}:
            continue
        started_at = starts.pop(identity, None)
        if started_at is None:
            continue
        try:
            start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
            end = datetime.fromisoformat(event.at.replace("Z", "+00:00"))
        except ValueError:
            continue
        seconds = max((end - start).total_seconds(), 0.0)
        intervals.append((event.node_id, phase, start, end, seconds))
    return intervals


def _union_duration_s(
    intervals: list[tuple[str | None, str, datetime, datetime, float]],
) -> float:
    ranges = sorted((start, end) for _node, _phase, start, end, _seconds in intervals)
    if not ranges:
        return 0.0
    merged_start, merged_end = ranges[0]
    total = 0.0
    for start, end in ranges[1:]:
        if start <= merged_end:
            merged_end = max(merged_end, end)
            continue
        total += max((merged_end - merged_start).total_seconds(), 0.0)
        merged_start, merged_end = start, end
    return total + max((merged_end - merged_start).total_seconds(), 0.0)


def _aggregate_phase_durations(
    durations: Mapping[tuple[str | None, str], float]
) -> dict[str, float]:
    totals: dict[str, float] = {}
    for (_node_id, phase), seconds in durations.items():
        totals[phase] = totals.get(phase, 0.0) + seconds
    return totals


def _summary(
    request: BundleInput, nodes: list[object], duration: float | None
) -> str:
    rows = [node for node in nodes if isinstance(node, dict)]
    retries = sum(max(int(node.get("attempt", 0)) - 1, 0) for node in rows)
    merged = sum(node.get("state") == "MERGED" for node in rows)
    spend_values = [
        node.get("usage", {}).get("spend_usd")
        for node in rows
        if isinstance(node.get("usage"), dict)
    ]
    known_spend = [float(value) for value in spend_values if value is not None]
    critical_nodes, critical_seconds = _critical_path(rows, request.events)
    failures = [
        _failure_summary(node)
        for node in rows
        if node.get("state") not in {"PASSED", "MERGED"}
    ]
    spend_complete = bool(rows) and all(
        isinstance(node.get("usage"), dict)
        and node["usage"].get("spend_usd") is not None
        and node["usage"].get("status") == "complete"
        for node in rows
    )
    spend_status = "complete" if spend_complete else (
        "partial" if known_spend else "unavailable"
    )
    throughput = (
        None if duration in {None, 0.0} else round(merged * 3600.0 / duration, 3)
    )
    lines = [
        f"# Ergane run {request.epic_id}",
        "",
        f"- Outcome: `{request.outcome}`",
        f"- Run: `{request.run_id}`",
        f"- Duration: `{duration if duration is not None else 'unknown'}s`",
        f"- Worker revision: `{request.worker_revision or 'unknown'}`",
        f"- Throughput: `{throughput if throughput is not None else 'unknown'} merged nodes/hour`",
        f"- Retries: `{retries}`",
        f"- Known spend: `{'$' + format(sum(known_spend), '.6f') if known_spend else 'unknown'}`",
        f"- Spend completeness: `{spend_status}`",
        f"- DAG critical path: `{' -> '.join(critical_nodes) if critical_nodes else 'unknown'}` "
        f"(`{critical_seconds if critical_seconds is not None else 'unknown'}s`)",
        f"- Notable failures: `{', '.join(failures) if failures else 'none'}`",
        "",
        "## Nodes",
        "",
    ]
    for node in rows:
        lines.append(
            f"- `{node['node_id']}` — {node['state']}; attempts: {node['attempt']}; "
            f"persona/model: {node.get('persona') or 'unknown'}/"
            f"{node.get('model_alias') or 'unknown'}"
        )
    return "\n".join(lines) + "\n"


def _critical_path(
    nodes: list[dict[str, object]], events: tuple[BundleEvent, ...]
) -> tuple[list[str], float | None]:
    intervals = _phase_intervals(events)
    weights = {
        str(node["node_id"]): _union_duration_s(
            [interval for interval in intervals if interval[0] == node["node_id"]]
        )
        for node in nodes
    }
    dependencies = {
        str(node["node_id"]): tuple(
            str(item)
            for item in (
                tuple(node.get("depends_on", ()))
                + tuple(node.get("depends_on_merged", ()))
            )
        )
        for node in nodes
    }
    memo: dict[str, tuple[float, list[str]]] = {}

    def visit(node_id: str, stack: frozenset[str] = frozenset()) -> tuple[float, list[str]]:
        if node_id in memo:
            return memo[node_id]
        if node_id in stack:
            return 0.0, []
        predecessors = [
            visit(item, stack | {node_id})
            for item in dependencies.get(node_id, ())
            if item in weights
        ]
        prior_seconds, prior_path = max(
            predecessors, key=lambda item: item[0], default=(0.0, [])
        )
        answer = prior_seconds + weights.get(node_id, 0.0), prior_path + [node_id]
        memo[node_id] = answer
        return answer

    if not weights:
        return [], None
    seconds, path = max((visit(node_id) for node_id in weights), key=lambda item: item[0])
    return path, seconds


def _failure_summary(node: dict[str, object]) -> str:
    classifications = [
        value
        for value in (node.get("terminal_reason"), node.get("rejection_cause"))
        if value
    ]
    for escalation in node.get("escalations", ()):
        if isinstance(escalation, Mapping) and escalation.get("resolution"):
            classifications.append(f"escalation:{escalation['resolution']}")
    detail = ", ".join(str(item) for item in classifications) or "unclassified"
    return f"{node['node_id']} ({detail})"


def _sync_tree(root: Path) -> None:
    for path in root.rglob("*"):
        if path.is_file():
            with path.open("rb") as stream:
                os.fsync(stream.fileno())
    for path in sorted((item for item in root.rglob("*") if item.is_dir()), reverse=True):
        _sync_directory(path)
    _sync_directory(root)


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)

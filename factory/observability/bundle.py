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

SCHEMA = "ergane-observability/v1"
_SAFE_COMPONENT = re.compile(r"[^A-Za-z0-9._-]+")
_SECRET_VALUE = re.compile(
    r"(?i)(?:bearer\s+)?(?:sk|xox[baprs]|g[h][pousr])[-_][A-Za-z0-9._-]{6,}"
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


def _redact(value: object, key: str = "") -> object:
    if key.lower() in {"prompt", "output", "stdout", "stderr", "token", "key", "secret"}:
        return "[REDACTED]"
    if dataclasses.is_dataclass(value):
        return _redact(dataclasses.asdict(value), key)
    if isinstance(value, Mapping):
        return {str(name): _redact(item, str(name)) for name, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(item, key) for item in value]
    if isinstance(value, str):
        return _SECRET_VALUE.sub("[REDACTED]", value)[:4096]
    return value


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
    starts: dict[tuple[str | None, int | None, str], str] = {}
    totals: dict[tuple[str | None, str], float] = {}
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
        seconds = _duration_s(started_at, event.at)
        if seconds is None:
            continue
        key = (event.node_id, phase)
        totals[key] = totals.get(key, 0.0) + seconds
    return totals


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
    lines = [
        f"# Ergane run {request.epic_id}",
        "",
        f"- Outcome: `{request.outcome}`",
        f"- Run: `{request.run_id}`",
        f"- Duration: `{duration if duration is not None else 'unknown'}s`",
        f"- Worker revision: `{request.worker_revision or 'unknown'}`",
        "",
        "## Nodes",
        "",
    ]
    for node in nodes:
        assert isinstance(node, dict)
        lines.append(
            f"- `{node['node_id']}` — {node['state']}; attempts: {node['attempt']}; "
            f"persona/model: {node.get('persona') or 'unknown'}/"
            f"{node.get('model_alias') or 'unknown'}"
        )
    return "\n".join(lines) + "\n"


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

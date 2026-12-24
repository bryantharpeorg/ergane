"""Render frozen factory-floor observations without consulting a registry.

Input documents are the JSON produced by ``ergane build status --json`` and a
typed attempt-history read. The renderer itself opens no process and no service.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence


UNKNOWN = "<unknown>"
UNAVAILABLE = "<unavailable>"


def _value(value: Any) -> str:
    if value is None or value == "":
        return UNKNOWN
    return str(value)


def _count(number: int, singular: str, plural: str) -> str:
    return f"{number} {singular if number == 1 else plural}"


def _attempt_line(row: Mapping[str, Any]) -> str:
    """One recorded attempt: what it was graded against, then who ran it."""
    criteria = _value(row.get("criteria_sha256"))
    if criteria != UNKNOWN:
        criteria = criteria[:8]
    drift = row.get("criteria_drift")
    drifted = UNKNOWN if drift is None else "yes" if drift else "no"
    return (
        f"    attempt {_value(row.get('attempt'))}  "
        f"verdict {_value(row.get('verdict'))}  "
        f"criteria {criteria}  criteria drift {drifted}  "
        f"runner {_value(row.get('persona'))}  "
        f"model {_value(row.get('model_alias'))}  "
        f"route {_value(row.get('route'))}  "
        f"evidence {_value(row.get('evidence_source', 'verification-store'))}"
    )


def _attempt_lines(attempts: Sequence[Mapping[str, Any]]) -> list[str]:
    """Every row under its story, and within it under the dispatch that ran it.

    Attempt numbers start again at 1 on a re-dispatch, so rows of one story from
    two dispatches are two groups even when their numbers coincide. Rows with no
    recorded dispatch share one `<unknown>` group.
    """
    stories: dict[str, dict[str, list[Mapping[str, Any]]]] = {}
    for row in attempts:
        story = stories.setdefault(_value(row.get("node_id")), {})
        story.setdefault(_value(row.get("dispatch")), []).append(row)

    lines: list[str] = []
    for node_id, dispatches in stories.items():
        recorded = sum(len(rows) for rows in dispatches.values())
        lines.append(
            f"node {node_id}: "
            f"{_count(len(dispatches), 'recorded dispatch', 'recorded dispatches')}, "
            f"{_count(recorded, 'attempt', 'attempts')}"
        )
        for index, (dispatch, rows) in enumerate(dispatches.items(), start=1):
            lines.append(f"  dispatch {index} of {len(dispatches)}: {dispatch}")
            lines.extend(_attempt_line(row) for row in rows)
    return lines


def _service_lines(services: Mapping[str, Any]) -> list[str]:
    lines: list[str] = []
    for name, fact in services.items():
        if not isinstance(fact, Mapping):
            lines.append(f"unavailable: {name} {_value(fact)}")
            continue
        state = _value(fact.get("state", UNAVAILABLE))
        reason = _value(fact.get("reason", "reason unavailable"))
        display_name = name.replace("_", " ")
        lines.append(
            f"unavailable: {display_name} {reason}"
            if state == "unavailable"
            else f"{display_name}: {state}"
        )
    return lines


def render_floor(
    *,
    status: Mapping[str, Any],
    attempts: Sequence[Mapping[str, Any]],
    services: Mapping[str, Any],
    epic_id: str | None = None,
    registry: Mapping[str, Any] | None = None,
    mutations: Any | None = None,
) -> str:
    """Render only the recorded facts in the supplied typed documents.

    ``epic_id`` is the one the attempts document carries. The status document
    has none of its own today; one that does is the fallback.

    ``registry`` is accepted for callers that want to prove a renderer does not
    consult it. It is deliberately read by no code path. ``mutations`` exists
    for denied-seam tests and is likewise never called.
    """
    del registry, mutations
    epic = _value(epic_id or status.get("epic_id"))
    execution = _value(status.get("execution_status"))
    worker_revision = _value(status.get("worker_revision"))
    lines = [
        f"floor report: {epic} ({execution}; worker {worker_revision})",
        "evidence source: recorded status and verification-store rows",
    ]

    nodes = status.get("nodes", {})
    if not isinstance(nodes, Mapping):
        raise ValueError("status nodes must be a mapping")
    if not nodes:
        lines.append("no running nodes recorded")
    for node_id, node in nodes.items():
        state = _value(node.get("state"))
        attempt = _value(node.get("attempt"))
        lines.append(f"node {node_id}: state {state}  attempt {attempt}")

    if not attempts:
        lines.append("no recorded dispatches")
        lines.append("no recorded attempts")
    lines.extend(_attempt_lines(attempts))

    lines.extend(_service_lines(services))
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="render frozen floor observations")
    parser.add_argument("status", type=Path)
    parser.add_argument("attempts", type=Path)
    parser.add_argument("services", type=Path)
    args = parser.parse_args(argv)

    with args.status.open(encoding="utf-8") as source:
        status_document = json.load(source)
    with args.attempts.open(encoding="utf-8") as source:
        attempts_document = json.load(source)
    with args.services.open(encoding="utf-8") as source:
        services_document = json.load(source)
    print(
        render_floor(
            status=status_document,
            attempts=attempts_document.get("attempts", ()),
            services=services_document,
            epic_id=attempts_document.get("epic_id"),
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

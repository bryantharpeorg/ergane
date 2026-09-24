"""Pytest plugin that records serial evidence without changing execution."""

from __future__ import annotations

import json
import os
import platform
import time
from pathlib import Path
from typing import Any

import pytest

EVENT_SCHEMA = "ergane.ci_evidence.pytest_event/1"


_state: dict[str, Any] = {
    "events": [],
    "inventory": [],
    "collection_errors": [],
    "reports": [],
    "collection_started": None,
    "collection_finished": None,
    "session_finish": None,
    "start": None,
}


def _secrets() -> tuple[str, ...]:
    try:
        values = json.loads(os.environ.get("CI_EVIDENCE_SECRETS", "[]"))
    except (TypeError, json.JSONDecodeError):
        return ()
    if not isinstance(values, list):
        return ()
    return tuple(value for value in values if isinstance(value, str) and value)


def _redact(value: Any, secrets: tuple[str, ...]) -> Any:
    if not secrets:
        return value
    if isinstance(value, str):
        redacted = value
        for secret in secrets:
            redacted = redacted.replace(secret, "[REDACTED]")
        return redacted
    if isinstance(value, dict):
        return {key: _redact(item, secrets) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_redact(item, secrets) for item in value]
    return value


def _append(event: dict[str, Any]) -> None:
    path = _state.get("events_path")
    if not path:
        return
    with Path(path).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n")


def pytest_configure(config: Any) -> None:
    _state["events_path"] = os.environ.get("CI_EVIDENCE_EVENTS") or config.getvalue("ci_evidence_events")
    _state["secrets"] = _secrets()
    _state["start"] = time.monotonic()
    _append(
        {
            "schema_version": EVENT_SCHEMA,
            "kind": "start",
            "tool_versions": {
                "python": platform.python_version(),
                "pytest": pytest.__version__,
            },
            "started_at_monotonic": time.monotonic(),
        }
    )


def pytest_addoption(parser: Any) -> None:
    group = parser.getgroup("ci-evidence")
    group.addoption(
        "--ci-evidence-events",
        default=None,
        help="internal JSONL destination managed by record_serial.py",
    )


@pytest.hookimpl(wrapper=True)
def pytest_collection() -> Any:
    _state["collection_started"] = time.monotonic()
    try:
        yield
    finally:
        _state["collection_finished"] = time.monotonic()
        _append(
            {
                "kind": "collection_finish",
                "started_at_monotonic": _state["collection_started"],
                "finished_at_monotonic": _state["collection_finished"],
            }
        )


def pytest_collection_finish(session: Any) -> None:
    _state["collection_finished"] = time.monotonic()
    _state["inventory"] = [
        {
            "nodeid": item.nodeid,
            "order": order,
            "markers": sorted({marker.name for marker in item.iter_markers()}),
        }
        for order, item in enumerate(session.items)
    ]
    _append({"kind": "inventory", "items": _state["inventory"]})


def pytest_collectreport(report: Any) -> None:
    if report.failed:
        record = {
            "nodeid": report.nodeid,
            "outcome": report.outcome,
            "diagnostic": str(report.longrepr),
        }
        _state["collection_errors"].append(record)
        _append({"kind": "collection_error", "error": record})


def pytest_runtest_logreport(report: Any) -> None:
    record = {
        "nodeid": report.nodeid,
        "phase": report.when,
        "outcome": report.outcome,
        "duration_seconds": report.duration,
        "keywords": sorted(report.keywords),
        "wasxfail": bool(
            getattr(report, "wasxfail", False)
            or (report.when == "call" and "xfail" in report.keywords)
        ),
        "diagnostic": None if report.passed else str(report.longrepr),
    }
    _state["reports"].append(record)
    _append({"kind": "phase_report", "report": record})


def pytest_sessionfinish(session: Any, exitstatus: Any) -> None:
    _state["session_finish"] = {
        "exitstatus": int(exitstatus),
        "session_duration_seconds": max(0.0, time.monotonic() - _state["start"]),
    }
    _append({"kind": "session_finish", "result": _state["session_finish"]})


def pytest_internalerror(excrepr: Any, excinfo: Any) -> None:
    _append(
        {
            "kind": "internal_error",
            "diagnostic": f"{excrepr}\n{excinfo}",
        }
    )

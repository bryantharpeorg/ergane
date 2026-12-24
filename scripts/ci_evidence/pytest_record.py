"""Per-phase pytest hook for the serial evidence recorder (spec 218 US1).

Loaded by ``scripts/ci_evidence/record_serial.py`` with ``-p pytest_record``
and activated only by an explicit ``--record-dir``.  Without that option
every hook here no-ops, so ordinary pytest runs are untouched: selection,
ordering, skip/xfail policy, output and exit status are observed, never
changed.

This hook owns none of the verdicts.  It appends one durable (fsynced) JSON
event per observed phase into ``<record-dir>/events.jsonl`` and nothing
more.  The subprocess wrapper owns the real process exit, the identity
binding and the completion seal, because a plugin cannot certify its own
process succeeded.

Fixture-only synchronization seam: when ``ERGANE_RECORD_READY_FILE`` is set
in the environment, the hook touches that path right after the first
passing call-phase report is durably written, so an interruption fixture
arms a real timeout on event evidence rather than on elapsed time since
launch.  Unset — ordinary recorder use — the seam is inert.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

_ACTIVE = None


def pytest_addoption(parser):
    group = parser.getgroup("ci-evidence-record")
    group.addoption(
        "--record-dir",
        action="store",
        default=None,
        help="append durable per-phase reports here; inert when unset",
    )


class _EventWriter:
    """One append-only, fsynced event file; owns no verdicts."""

    def __init__(self, record_dir: Path):
        record_dir.mkdir(parents=True, exist_ok=True)
        self.events_path = record_dir / "events.jsonl"
        self._fd = os.open(
            self.events_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644
        )
        self._ready_path = os.environ.get("ERGANE_RECORD_READY_FILE") or None

    def append(self, event: dict) -> None:
        event["mono_ns"] = time.monotonic_ns()
        line = json.dumps(event, sort_keys=True).encode("utf-8") + b"\n"
        os.write(self._fd, line)
        os.fsync(self._fd)
        if (
            self._ready_path
            and event.get("event") == "phase"
            and event.get("phase") == "call"
            and event.get("outcome") == "passed"
            and "wasxfail" not in event
        ):
            Path(self._ready_path).touch()

    def close(self) -> None:
        os.close(self._fd)


def pytest_configure(config):
    global _ACTIVE
    record_dir = config.getoption("record_dir")
    if record_dir is not None:
        _ACTIVE = _EventWriter(Path(record_dir))


def pytest_unconfigure(config):
    global _ACTIVE
    if _ACTIVE is not None:
        _ACTIVE.close()
        _ACTIVE = None


@pytest.hookimpl(hookwrapper=True)
def pytest_collection(session):
    started = time.monotonic_ns()
    yield
    if _ACTIVE is not None:
        _ACTIVE.append(
            {
                "event": "collection",
                "nodeids": [item.nodeid for item in session.items],
                "duration_ms": (time.monotonic_ns() - started) / 1e6,
            }
        )


def pytest_collectreport(report):
    if _ACTIVE is not None and report.outcome != "passed":
        _ACTIVE.append(
            {
                "event": "collecterror",
                "nodeid": str(report.nodeid),
                "outcome": report.outcome,
            }
        )


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    if _ACTIVE is None:
        return
    report = outcome.get_result()
    event = {
        "event": "phase",
        "phase": report.when,
        "nodeid": item.nodeid,
        "outcome": report.outcome,
        "duration_ms": report.duration * 1000.0,
    }
    # pytest sets this to the xfail's reason, which is empty when none was given:
    # whether it is set is the fact, and its text is not.
    if hasattr(report, "wasxfail"):
        event["wasxfail"] = str(report.wasxfail)
        marker = item.get_closest_marker("xfail")
        event["xfail_strict"] = bool(marker and marker.kwargs.get("strict", False))
    _ACTIVE.append(event)


def pytest_sessionfinish(session, exitstatus):
    if _ACTIVE is not None:
        _ACTIVE.append({"event": "sessionfinish", "exitstatus": int(exitstatus)})

"""US3: every operator brief reads bounded sections from the shared rows."""

import importlib.util
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BRIEF = REPO / "operator" / "session-brief.py"
NOW = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def stamp(hours=0):
    return (NOW - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    brief = load_module(BRIEF, "brief_281_us3")
    rows = load_module(REPO / "operator" / "rows.py", "rows_281_us3")
    db = brief.WAKE_DB
    db.parent.mkdir()
    with sqlite3.connect(db) as conn:
        conn.executescript(rows.ROWS_SCHEMA)
    return brief, db


def test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count(rig):
    brief, db = rig
    with sqlite3.connect(db) as conn:
        conn.executemany(
            "INSERT INTO asks (ask_id, question, asked_by, asked_at, state) VALUES (?, ?, 'Bryan', ?, ?)",
            [(f"ask-{i:02}", "a long question " * 12, stamp(24 - i), "open") for i in reversed(range(14))]
            + [(f"answered-{i}", "answered", stamp(48), state)
               for i, state in enumerate(("granted", "declined"))],
        )

    body = brief.asks_section(db, NOW)
    header, *lines = body.splitlines()

    assert header == f"14 open, {len(lines)} shown, oldest first."
    assert len(header) <= 48
    assert 12 <= len(lines) < 14
    assert lines == [
        (f"- ask-{i:02} ({24 - i} h old): " + "a long question " * 12)[:120]
        for i in range(len(lines))
    ]
    assert all(len(line) == 120 for line in lines)
    assert "answered" not in body
    assert len(body) <= 1500

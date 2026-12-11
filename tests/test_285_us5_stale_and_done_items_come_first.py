"""US5: age, explicit keeps and bounded live completion checks in the brief."""

import io
import json
import runpy
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BRIEF = REPO / "operator/session-brief.py"
NOW = datetime(2026, 12, 15, 18, tzinfo=timezone.utc)
LIVE = ("floor", "wake_daemon", "bounds", "peer_drops", "pull_requests", "findings", "specs")
STALE_KNOBS = tuple(f"ERGANE_BRIEF_STALE_{kind}_DAYS" for kind in ("ASK", "GRANT", "WORK"))


@pytest.fixture(autouse=True)
def private_environment(tmp_path, monkeypatch):
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    for name in (*STALE_KNOBS, "ERGANE_TURN_DIR", "ERGANE_BRIEF_WINDOW_TOKENS", "ERGANE_BRIEF_WARN_PERCENT"):
        monkeypatch.delenv(name, raising=False)


def load_brief(tmp_path):
    ns = {"__name__": "landed_brief_285_us5"}
    exec(compile(BRIEF.read_text(), "<landed brief>", "exec"), ns)
    fallback, checkout = tmp_path / "tmp", tmp_path / "checkout"
    fallback.mkdir(mode=0o700, exist_ok=True)
    checkout.mkdir(exist_ok=True)
    ns.update(BRIEF_FALLBACK_ROOT=fallback, CHECKOUT=checkout,
              session_process=lambda: None, clock=lambda: NOW)
    for name in LIVE:
        ns[name] = lambda: "fixture source"
    ns["run"] = lambda *a, **kw: pytest.fail("live source attempted")
    return ns


@pytest.fixture
def brief(tmp_path):
    return load_brief(tmp_path)


def database(brief, legacy=False):
    source = REPO / "tests/test_285_us1_rows_keep_their_time_session_and_review.py"
    schema = (runpy.run_path(str(source))["SCHEMA_1_DDL"] if legacy else
              runpy.run_path(str(REPO / "operator/rows.py"))["ROWS_SCHEMA"])
    db = brief["WAKE_DB"]
    db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db) as conn:
        conn.executescript(schema)
        conn.execute("INSERT INTO rows_schema_version VALUES (?)", (1 if legacy else 2,))
    return db


@pytest.fixture
def db(brief):
    return database(brief)


def stamp(days=0):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def seed(db, kind, row_id, days=0, *, done=None, kept=None):
    with sqlite3.connect(db) as conn:
        if kind == "ask":
            conn.execute("INSERT INTO asks (ask_id, question, asked_by, asked_at, state) "
                         "VALUES (?, 'Question?', 'Bryan', ?, 'open')", (row_id, stamp(days)))
        elif kind == "grant":
            conn.execute("INSERT INTO grants (grant_id, action, scope, source, granted_at, recorded_by, state) "
                         "VALUES (?, ?, 'scope', 'Bryan said yes', ?, 'Bryan', 'active')",
                         (row_id, row_id, stamp(days)))
        else:
            conn.execute("INSERT INTO work VALUES (?, 'review', 'tree', 'finish', 'open', ?, 'Bryan')",
                         (row_id, stamp(days)))
        if done is not None or kept is not None:
            conn.execute("INSERT INTO row_lifecycle (kind, row_id, created_at, done_when, review_after) "
                         "VALUES (?, ?, ?, ?, ?)",
                         (kind, row_id, stamp(days), json.dumps(done) if done is not None else None, kept))


def test_an_eight_day_ask_is_stale(brief, db):
    seed(db, "ask", "old-ask", 8)
    body = brief["asks_section"](db)
    assert body.items[0].full.startswith("- old-ask STALE — close or keep (")
    assert body.items[0].flag == "stale"

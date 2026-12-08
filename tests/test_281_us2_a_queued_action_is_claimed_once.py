"""US2: recording, leasing and finishing actions never executes them."""

import importlib.util
import os
import socket
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "operator" / "rows.py"


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    rows = load_module(SCRIPT, "rows_281_us2")
    return rows, tmp_path / "operator.db", tmp_path / "away-log.md"


@pytest.fixture
def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def utc(value):
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def read_rows(db, table):
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY 1")]


def call(rig, now, verb, *args, by="X", status=0):
    rows, db, log = rig
    result = rows.main(
        [verb, *args, "--by", by, "--db", str(db), "--away-log", str(log)], now=now,
    )
    assert result == status


def grant(rig, now):
    call(rig, now, "grant", "--id", "g1", "--action", "dispatch", "--scope", "epic-275-x",
         "--source", "Bryan: dispatch once")


def queue(rig, now, row_id="q1"):
    call(rig, now, "queue", "--id", row_id, "--grant", "g1", "--when",
         '{"epic": "epic-275-x", "status": "COMPLETED"}', "--run",
         '["bash", "/x/dispatch.sh"]', "--env", '{"GO": "1"}',
         "--expires", utc(now + timedelta(days=1)))


def test_claim_records_holder_and_moves_the_queued_row(rig, now):
    grant(rig, now)
    queue(rig, now)
    call(rig, now, "claim", "--id", "q1", "--lease-min", "30", "--pid", "4242", by="turn A")
    assert read_rows(rig[1], "claims") == [{
        "event_id": "q1", "claimed_by": "turn A", "claimed_at": utc(now),
        "lease_until": utc(now + timedelta(minutes=30)), "holder_host": socket.gethostname(),
        "holder_pid": 4242, "outcome": None, "finished_at": None,
    }]
    queued = read_rows(rig[1], "queue")[0]
    assert queued["state"] == "claimed"
    assert queued["updated_at"] == utc(now)

"""US1: operator writes share a database and append one line of history."""

import importlib.util
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "operator" / "rows.py"
NOW = datetime(2026, 12, 7, 4, 40, tzinfo=timezone.utc)


def load_rows():
    spec = importlib.util.spec_from_file_location("rows_281_us1", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_an_ask_is_an_open_row(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    rows = load_rows()
    db, log = tmp_path / "db" / "operator.db", tmp_path / "away-log.md"
    assert rows.main([
        "ask", "--id", "land_959", "--question", "Land #959?",
        "--by", "Claude 7dffbd47", "--db", str(db), "--away-log", str(log),
    ], now=NOW) == 0
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT ask_id, state, asked_by, asked_at FROM asks").fetchall() == [
            ("land_959", "open", "Claude 7dffbd47", "2026-12-07T04:40:00Z"),
        ]

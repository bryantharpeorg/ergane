"""US1: operator writes share a database and append one line of history."""

import ast
import hashlib
import importlib.util
import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "operator" / "rows.py"
NOW = datetime(2026, 12, 7, 4, 40, tzinfo=timezone.utc)
STAMP = "2026-12-07T04:40:00Z"
TABLES = ("asks", "grants", "queue", "work", "claims")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_rows():
    return load_module(SCRIPT, "rows_281_us1")


def read_rows(db, table):
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY 1")]


def counts(db):
    if not db.exists():
        return dict.fromkeys(TABLES, 0)
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        present = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        return {table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                if table in present else 0 for table in TABLES}


def snapshot(db):
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        return list(conn.iterdump())


def log_bytes(log):
    return log.read_bytes() if log.exists() else b""


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    rows = load_rows()
    db, log = tmp_path / "db" / "operator.db", tmp_path / "away-log.md"
    rows.open_rows(db).close()
    return rows, db, log


def write(rig, verb, *args, now=NOW, by="X", delta=None, status=0):
    rows, db, log = rig
    before_counts, before_log = counts(db), log_bytes(log)
    before = snapshot(db)
    result = rows.main([verb, *args, "--by", by, "--db", str(db), "--away-log", str(log)], now=now)
    assert result == status
    if status == 0:
        assert counts(db) == {table: number + (delta or {}).get(table, 0)
                              for table, number in before_counts.items()}
        assert log.read_bytes().startswith(before_log)
        assert len(log.read_bytes()[len(before_log):].splitlines()) == 1
    elif status in (1, 2, 3):
        assert snapshot(db) == before
        assert log_bytes(log) == before_log
    return result


def ask(rig, row_id="land_959", **kwargs):
    return write(rig, "ask", "--id", row_id, "--question", "Land #959?", delta={"asks": 1}, **kwargs)


def grant(rig, row_id="g1", action="land_pr", extra=(), **kwargs):
    return write(rig, "grant", "--id", row_id, "--action", action, "--scope", "#959 only",
                 "--source", "Bryan: yes, 10:40 PM", *extra, delta={"grants": 1}, **kwargs)


def test_an_ask_is_an_open_row(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    rows = load_rows()
    db, log = tmp_path / "db" / "operator.db", tmp_path / "away-log.md"
    wake = load_module(REPO / "operator" / "wake.py", "wake_281_us1")
    db.parent.mkdir()
    with sqlite3.connect(db) as conn:
        conn.executescript(wake.SCHEMA)
        conn.execute("INSERT INTO schema_version VALUES (?)", (wake.SCHEMA_VERSION,))
        conn.execute("INSERT INTO wakes (taken_at, outcome, digest, snapshot) VALUES (?, 'ok', ?, ?)",
                     (STAMP, "a" * 64, '{}'))
        conn.execute("INSERT INTO events VALUES ('e1', 1, 'milestone', 'test', 'us1', 'ergane', '{}', 'read')")
        wake_tables = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE name IN ('schema_version', 'wakes', 'events', 'sqlite_sequence')"
        ).fetchall()
    wake_rows = {table: read_rows(db, table) for table in ("schema_version", "wakes", "events", "sqlite_sequence")}
    before_counts = counts(db)
    assert rows.main([
        "ask", "--id", "land_959", "--question", "Land #959?",
        "--by", "Claude 7dffbd47", "--db", str(db), "--away-log", str(log),
    ], now=NOW) == 0
    assert counts(db) == {**before_counts, "asks": before_counts["asks"] + 1}
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT ask_id, state, asked_by, asked_at FROM asks").fetchall() == [
            ("land_959", "open", "Claude 7dffbd47", "2026-12-07T04:40:00Z"),
        ]
        # Since 286, a successful write records rows schema 3.
        assert conn.execute("SELECT version FROM rows_schema_version").fetchall() == [(3,)]
        assert conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE name IN ('schema_version', 'wakes', 'events', 'sqlite_sequence')"
        ).fetchall() == wake_tables
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    assert {table: read_rows(db, table) for table in wake_rows} == wake_rows
    assert rows.ROWS_SCHEMA_VERSION == 3
    assert all(f"CREATE TABLE IF NOT EXISTS {table} (" in rows.ROWS_SCHEMA for table in TABLES)
    assert rows.OPS == tmp_path
    assert rows.DEFAULT_DB == tmp_path / "operator" / "operator.db"
    assert rows.DEFAULT_AWAY_LOG == tmp_path / "away-log.md"
    assert rows.DEFAULT_PACKET == tmp_path / "operator" / "operator-packet.json"
    assert not db.with_name(db.name + "-wal").exists()
    assert not db.with_name(db.name + "-shm").exists()


def test_grant_answers_ask_in_one_immediate_transaction(rig, monkeypatch):
    rows, db, log = rig
    ask(rig)
    trace = []
    real_connect = rows.sqlite3.connect

    def traced_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        if "isolation_level" in kwargs:
            assert kwargs["timeout"] == 10
            conn.set_trace_callback(trace.append)
        return conn

    monkeypatch.setattr(rows.sqlite3, "connect", traced_connect)
    grant(rig, extra=("--ask", "land_959"), by="Bryan")
    assert trace[0] == "BEGIN IMMEDIATE"
    assert trace[-1] == "COMMIT"
    assert trace.count("BEGIN IMMEDIATE") == trace.count("COMMIT") == 1
    recorded = read_rows(db, "grants")[0]
    assert (recorded["grant_id"], recorded["action"], recorded["scope"], recorded["source"],
            recorded["ask_id"], recorded["granted_at"], recorded["recorded_by"], recorded["state"]) == (
                "g1", "land_pr", "#959 only", "Bryan: yes, 10:40 PM", "land_959", STAMP, "Bryan", "active")
    answered = read_rows(db, "asks")[0]
    assert (answered["state"], answered["closed_at"], answered["closed_by"]) == ("granted", STAMP, "Bryan")
    assert log.read_text().splitlines()[-1] == (
        "- 2026-12-06 10:40 PM CST (Bryan): rows grant g1: land_pr: #959 only (answers land_959)"
    )


def test_database_failure_rolls_back_the_whole_grant(rig, capsys):
    _, db, _ = rig
    ask(rig)
    grant(rig)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TRIGGER refuse_answer BEFORE UPDATE ON asks BEGIN SELECT RAISE(ABORT, 'control'); END")
    grant(rig, "g2", extra=("--supersedes", "g1", "--ask", "land_959"), status=3)
    assert "rows: database:" in capsys.readouterr().err


def test_duplicate_action_requires_explicit_supersession(rig, capsys):
    _, db, log = rig
    grant(rig)
    grant(rig, "g2", status=1)
    assert capsys.readouterr().err == (
        "rows: refused: active grant g1 has the same action; name it with --supersedes\n"
    )
    grant(rig, "g2", extra=("--supersedes", "g1"))
    old, new = read_rows(db, "grants")
    assert (old["state"], old["superseded_by"], old["closed_at"]) == ("superseded", "g2", STAMP)
    assert new["state"] == "active"
    assert log.read_text().splitlines()[-1].endswith("rows grant g2: land_pr: #959 only (supersedes g1)")
    write(rig, "close-grant", "--id", "g1", "--state", "spent", status=1)


def test_supersedes_can_name_multiple_active_grants(rig):
    _, db, log = rig
    grant(rig)
    grant(rig, "other", action="prepare")
    grant(rig, "g2", extra=("--supersedes", "g1", "--supersedes", "other"))
    for row in read_rows(db, "grants"):
        if row["grant_id"] != "g2":
            assert (row["state"], row["superseded_by"], row["closed_at"]) == ("superseded", "g2", STAMP)
    assert "(supersedes g1, other)" in log.read_text().splitlines()[-1]


@pytest.mark.parametrize("state", ["spent", "revoked"])
def test_grant_closes_only_once(rig, state):
    _, db, log = rig
    grant(rig)
    write(rig, "close-grant", "--id", "g1", "--state", state, "--note", "recorded reason")
    row = read_rows(db, "grants")[0]
    assert (row["state"], row["closed_at"], row["note"]) == (state, STAMP, "recorded reason")
    assert log.read_text().splitlines()[-1].endswith(f"rows close-grant g1: {state}: recorded reason")
    write(rig, "close-grant", "--id", "g1", "--state", state, status=1)
    grant(rig, "g2", extra=("--supersedes", "g1"), status=1)


@pytest.mark.parametrize("state", ["granted", "declined", "withdrawn"])
def test_ask_answers_only_once(rig, state):
    _, db, log = rig
    ask(rig)
    write(rig, "answer", "--id", "land_959", "--state", state, "--note", "a reason", by="Bryan")
    row = read_rows(db, "asks")[0]
    assert (row["state"], row["closed_at"], row["closed_by"], row["note"]) == (state, STAMP, "Bryan", "a reason")
    assert log.read_text().splitlines()[-1].endswith(f"rows answer land_959: {state}: a reason")
    write(rig, "answer", "--id", "land_959", "--state", state, status=1)
    grant(rig, extra=("--ask", "land_959"), status=1)


@pytest.mark.parametrize("extra", [("--ask", "missing"), ("--supersedes", "missing")])
def test_missing_grant_links_are_refused(rig, extra, capsys):
    grant(rig, extra=extra, status=1)
    assert "missing" in capsys.readouterr().err


@pytest.mark.parametrize("verb,state", [("answer", "declined"), ("close-grant", "spent"), ("close-work", "done")])
def test_missing_row_cannot_be_closed(rig, verb, state):
    write(rig, verb, "--id", "missing", "--state", state, status=1)


def test_existing_ids_are_refused(rig):
    ask(rig)
    ask(rig, status=1)
    grant(rig)
    grant(rig, status=1)


@pytest.mark.parametrize("state", ["done", "dropped"])
def test_work_upserts_open_row_and_never_reopens_closed_row(rig, state, capsys):
    _, db, log = rig
    args = ("--id", "prep_274", "--what", "274 rebased", "--where", "~/code/ergane-wt-274")
    write(rig, "work", *args, "--next", "set corpus to 250, then push", delta={"work": 1})
    later = NOW + timedelta(minutes=5)
    write(rig, "work", *args, "--next", "push", now=later, by="Y")
    assert read_rows(db, "work") == [{
        "work_id": "prep_274", "what": "274 rebased", "location": "~/code/ergane-wt-274",
        "next_step": "push", "state": "open", "touched_at": "2026-12-07T04:45:00Z", "touched_by": "Y",
    }]
    assert log.read_text().splitlines()[-1].endswith("rows work prep_274: 274 rebased; next: push")
    write(rig, "close-work", "--id", "prep_274", "--state", state)
    assert read_rows(db, "work")[0]["state"] == state
    write(rig, "work", *args, "--next", "again", status=1)
    assert capsys.readouterr().err == f"rows: refused: work prep_274 is {state}; record new work under a new id\n"
    write(rig, "close-work", "--id", "prep_274", "--state", state, status=1)


def test_append_preserves_bytes_collapses_whitespace_and_is_one_write(rig, monkeypatch):
    rows, db, log = rig
    earlier = b"earlier history\r\nincluding bytes \xff\n"
    log.write_bytes(earlier)
    real_open, real_write = os.open, os.write
    opened, written = [], []

    def record_open(path, flags, mode):
        opened.append((path, flags, mode))
        return real_open(path, flags, mode)

    def record_write(fd, data):
        # An independent reader must already see the committed row at append time.
        assert read_rows(db, "asks")[0]["ask_id"] == "line"
        written.append(data)
        return real_write(fd, data)

    monkeypatch.setattr(rows.os, "open", record_open)
    monkeypatch.setattr(rows.os, "write", record_write)
    write(rig, "ask", "--id", "line", "--question", "first\n  second\tthird", delta={"asks": 1})
    assert opened == [(log, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)]
    assert written == [b"- 2026-12-06 10:40 PM CST (X): rows ask line: first second third\n"]
    assert log.read_bytes() == earlier + written[0]


def test_log_line_is_bounded_and_uses_daylight_time(rig):
    _, _, log = rig
    summer = datetime(2026, 7, 1, 17, 0, tzinfo=timezone.utc)
    write(rig, "ask", "--id", "long", "--question", "word\n" * 200,
          now=summer, by="a\nrecorder", delta={"asks": 1})
    text = log.read_text()
    assert text.startswith("- 2026-07-01 12:00 PM CDT (a recorder): rows ask long: word word")
    assert len(text.rstrip("\n")) == 400
    assert text.endswith("\n") and text.count("\n") == 1


def test_append_failure_retains_committed_row(rig, capsys):
    rows, db, log = rig
    before = counts(db)
    log.mkdir()
    assert rows.main(["ask", "--id", "committed", "--question", "keep me", "--by", "X",
                      "--db", str(db), "--away-log", str(log)], now=NOW) == 5
    assert counts(db) == {**before, "asks": before["asks"] + 1}
    assert read_rows(db, "asks")[0]["ask_id"] == "committed"
    assert "row committed, but away-log append failed" in capsys.readouterr().err
    assert log.is_dir()


def test_database_open_failure_writes_no_log(rig, tmp_path, capsys):
    rows, db, log = rig
    blocked = tmp_path / "directory"
    blocked.mkdir()
    before = snapshot(db)
    assert rows.main(["ask", "--id", "a", "--question", "q", "--by", "X", "--db", str(blocked),
                      "--away-log", str(log)], now=NOW) == 3
    assert snapshot(db) == before
    assert not log.exists()
    assert "rows: database:" in capsys.readouterr().err


def test_schema_version_mismatch_refuses_without_schema_changes(rig, capsys):
    rows, db, _ = rig
    with sqlite3.connect(db) as conn:
        # Since 286, version 3 is current and 4 is the unknown version.
        conn.execute("UPDATE rows_schema_version SET version = 4")
    ask(rig, status=3)
    assert "rows_schema_version" in capsys.readouterr().err
    with pytest.raises(rows.SchemaMismatch):
        rows.open_rows(db)


def test_first_refusal_leaves_the_wake_database_unchanged(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    rows = load_rows()
    wake = load_module(REPO / "operator" / "wake.py", "wake_281_first_refusal")
    db, log = tmp_path / "operator.db", tmp_path / "away-log.md"
    with sqlite3.connect(db) as conn:
        conn.executescript(wake.SCHEMA)
        conn.execute("INSERT INTO schema_version VALUES (?)", (wake.SCHEMA_VERSION,))
        conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (STAMP,))
    before, before_counts = snapshot(db), counts(db)
    assert rows.main([
        "grant", "--id", "g1", "--action", "land_pr", "--scope", "#959 only", "--source", "yes",
        "--ask", "missing", "--by", "X", "--db", str(db), "--away-log", str(log),
    ], now=NOW) == 1
    assert snapshot(db) == before
    assert counts(db) == before_counts
    assert not log.exists()


@pytest.fixture
def packet(tmp_path):
    value = {
        "generated_at": "2026-12-06T23:00:00Z",
        "authorizations": {
            "approved": [
                {"action": "land_pr", "scope": "#959 only", "source_ref": "Bryan: yes",
                 "granted_at": "2026-12-06T22:00:00Z"},
                {"action": "inspect", "scope": "read the floor"},
            ],
            "approval_required": [
                {"action": "deploy", "scope": "Deploy?", "source_ref": "packet ask"},
                {"action": "push", "scope": "Push?"},
                {"action": "publish", "scope": "Publish?"},
            ],
        },
        "pending_decision": {"for": "Bryan", "question": "Continue?", "asked_at": "2026-12-06T21:00:00Z"},
        "next_transition": "finish the preparation",
    }
    path = tmp_path / "operator-packet.json"
    path.write_text(json.dumps(value, indent=2))
    return path, value


def import_args(packet):
    return ("--packet", str(packet[0]))


def test_packet_maps_every_row_and_second_import_changes_nothing(rig, packet, capsys):
    _, db, log = rig
    path, value = packet
    original = path.read_bytes()
    write(rig, "import-packet", *import_args(packet), by="Bryan", delta={"grants": 2, "asks": 4, "work": 1})
    grants = {row["grant_id"]: row for row in read_rows(db, "grants")}
    for entry in value["authorizations"]["approved"]:
        row = grants[entry["action"]]
        assert row == {
            "grant_id": entry["action"], "action": entry["action"], "scope": entry["scope"],
            "source": entry.get("source_ref", "packet"), "ask_id": None,
            "granted_at": entry.get("granted_at", value["generated_at"]), "recorded_by": "Bryan",
            "state": "active", "superseded_by": None, "closed_at": None, "note": "",
        }
    asks = {row["ask_id"]: row for row in read_rows(db, "asks")}
    for entry in value["authorizations"]["approval_required"]:
        assert asks[entry["action"]] == {
            "ask_id": entry["action"], "question": entry["scope"], "asked_at": value["generated_at"],
            "asked_by": "packet", "note": entry.get("source_ref", ""), "state": "open",
            "closed_at": None, "closed_by": None,
        }
    assert asks["pending_decision"] == {
        "ask_id": "pending_decision", "question": "Continue?", "asked_at": "2026-12-06T21:00:00Z",
        "asked_by": "packet", "note": "for Bryan", "state": "open", "closed_at": None, "closed_by": None,
    }
    assert read_rows(db, "work") == [{
        "work_id": "next_transition", "what": "the packet's next transition", "location": str(path),
        "next_step": value["next_transition"], "state": "open", "touched_at": value["generated_at"],
        "touched_by": "packet",
    }]
    assert log.read_text() == (
        "- 2026-12-06 10:40 PM CST (Bryan): rows import-packet operator-packet.json: "
        f"2 grants, 4 asks, 1 work rows from {path} (sha256 {hashlib.sha256(original).hexdigest()[:12]})\n"
    )
    assert path.read_bytes() == original
    write(rig, "import-packet", *import_args(packet), status=1)
    assert capsys.readouterr().err == "rows: refused: grant_id land_pr already exists\n"
    assert path.read_bytes() == original


@pytest.mark.parametrize("generated", [None, "bad", "2026-02-30T01:00:00Z", "2026-12-06T23:00:00+00:00"])
def test_invalid_or_missing_packet_generated_time_falls_back(rig, packet, generated):
    _, db, _ = rig
    path, value = packet
    if generated is None:
        del value["generated_at"]
    else:
        value["generated_at"] = generated
    del value["pending_decision"]["asked_at"]
    path.write_text(json.dumps(value))
    write(rig, "import-packet", *import_args(packet), delta={"grants": 2, "asks": 4, "work": 1})
    assert {row["asked_at"] for row in read_rows(db, "asks")} == {STAMP}
    assert read_rows(db, "work")[0]["touched_at"] == STAMP
    assert next(row for row in read_rows(db, "grants") if row["grant_id"] == "inspect")["granted_at"] == STAMP


@pytest.mark.parametrize("lane,index,field,value", [
    ("approved", 1, "action", "INVALID"),
    ("approval_required", 2, "action", "not an id"),
    ("approved", 1, "action", "land_pr"),
    ("approval_required", 2, "action", "deploy"),
    ("approved", 1, "granted_at", "2026-12-07T04:40:00+00:00"),
    ("approved", 1, "granted_at", "2026-02-30T04:40:00Z"),
    ("approved", 1, "granted_at", None),
    ("approval_required", 2, "scope", 123),
    ("approval_required", 2, "source_ref", []),
])
def test_invalid_packet_entry_rolls_back_all_earlier_entries(rig, packet, lane, index, field, value, capsys):
    path, data = packet
    data["authorizations"][lane][index][field] = value
    path.write_text(json.dumps(data))
    original = path.read_bytes()
    write(rig, "import-packet", *import_args(packet), status=1)
    error = capsys.readouterr().err
    assert error.startswith("rows: refused: ") and len(error.splitlines()) == 1
    assert str(value) in error or field in error
    assert path.read_bytes() == original


def test_invalid_pending_time_rolls_back_import(rig, packet, capsys):
    path, data = packet
    data["pending_decision"]["asked_at"] = "yesterday"
    path.write_text(json.dumps(data))
    write(rig, "import-packet", *import_args(packet), status=1)
    assert "pending_decision: asked_at" in capsys.readouterr().err


@pytest.mark.parametrize("collision", ["ask", "work", "action"])
def test_late_packet_collision_rolls_back_whole_import(rig, packet, collision, capsys):
    if collision == "ask":
        ask(rig, "publish")
        expected = "publish"
    elif collision == "work":
        write(rig, "work", "--id", "next_transition", "--what", "existing", "--where", "branch",
              "--next", "wait", delta={"work": 1})
        expected = "next_transition"
    else:
        grant(rig, "manual", action="inspect")
        expected = "active grant manual has the same action"
    write(rig, "import-packet", *import_args(packet), status=1)
    assert expected in capsys.readouterr().err


@pytest.mark.parametrize("content", ["{bad", "[]", '{"authorizations":{"approved":[null]}}'])
def test_malformed_packet_is_refused(rig, packet, content):
    packet[0].write_text(content)
    write(rig, "import-packet", *import_args(packet), status=1)
    assert packet[0].read_text() == content


@pytest.mark.parametrize("bad_id", ["Upper", "_first", "has space", "../escape", "a" * 65, "a\n", ""])
def test_invalid_ids_are_usage_errors(rig, bad_id):
    write(rig, "ask", "--id", bad_id, "--question", "question", status=2)


@pytest.mark.parametrize("field", ["--action", "--ask", "--supersedes"])
def test_grant_link_ids_are_validated(rig, field):
    args = ["--id", "g", "--action", "land_pr", "--scope", "scope", "--source", "source"]
    if field == "--action":
        args[3] = "INVALID"
    else:
        args.extend([field, "INVALID"])
    write(rig, "grant", *args, status=2)


@pytest.mark.parametrize("verb,args", [
    ("ask", ["--id", "a", "--question", "q"]),
    ("answer", ["--id", "a", "--state", "granted"]),
    ("grant", ["--id", "g", "--action", "act", "--scope", "scope", "--source", "source"]),
    ("close-grant", ["--id", "g", "--state", "spent"]),
    ("work", ["--id", "w", "--what", "what", "--where", "here", "--next", "next"]),
    ("close-work", ["--id", "w", "--state", "done"]),
    ("import-packet", []),
])
def test_every_verb_requires_by(rig, verb, args, capsys):
    rows, db, log = rig
    before, before_log = snapshot(db), log_bytes(log)
    assert rows.main([verb, *args, "--db", str(db), "--away-log", str(log)], now=NOW) == 2
    assert snapshot(db) == before and log_bytes(log) == before_log
    assert "--by" in capsys.readouterr().err


@pytest.mark.parametrize("verb,state", [("answer", "open"), ("close-grant", "superseded"), ("close-work", "open")])
def test_cannot_request_an_illegal_transition(rig, verb, state):
    write(rig, verb, "--id", "a", "--state", state, status=2)


def test_full_length_id_is_accepted(rig):
    ask(rig, "a" + "b_.-" * 15 + "123")


def test_isolated_file_and_source_write_equivalent_rows(tmp_path):
    results = []
    for label, invocation in (("file", [str(SCRIPT)]), ("source", ["-c", SCRIPT.read_text()])):
        root = tmp_path / label
        db, log = root / "operator.db", root / "away-log.md"
        env = {**os.environ, "ERGANE_OPS_DIR": str(root)}
        before = counts(db)
        result = subprocess.run(
            [sys.executable, "-I", *invocation, "ask", "--id", "same", "--question", "Same row?", "--by", "X",
             "--db", str(db), "--away-log", str(log)],
            env=env, capture_output=True, text=True, timeout=20,
        )
        assert result.returncode == 0, result.stderr
        assert counts(db) == {**before, "asks": before["asks"] + 1}
        data = read_rows(db, "asks")[0]
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", data.pop("asked_at"))
        results.append(data)  # Wall-clock seconds can differ between the two invocations.
        assert len(log.read_text().splitlines()) == 1
    assert results[0] == results[1]
    source = SCRIPT.read_text()
    tree = ast.parse(source)
    imports = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
               for alias in node.names}
    imports |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert imports <= sys.stdlib_module_names
    assert "__file__" not in {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}


def test_two_processes_append_100_whole_lines(rig, tmp_path):
    _, db, log = rig
    before, earlier = counts(db), b"existing history\n"
    log.write_bytes(earlier)
    runner = """
import runpy, sys
rows = runpy.run_path(sys.argv[1])
for number in range(50):
    code = rows['main'](['ask', '--id', sys.argv[4] + '_' + str(number),
                        '--question', 'a whole question', '--by', sys.argv[4],
                        '--db', sys.argv[2], '--away-log', sys.argv[3]])
    if code:
        sys.exit(code)
"""
    env = {**os.environ, "ERGANE_OPS_DIR": str(tmp_path)}
    processes = []
    try:
        for writer in ("w0", "w1"):
            processes.append(subprocess.Popen(
                [sys.executable, "-I", "-c", runner, str(SCRIPT), str(db), str(log), writer],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            ))
        for process in processes:
            stdout, stderr = process.communicate(timeout=30)
            assert process.returncode == 0, (stdout, stderr)
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
            process.wait()
    assert counts(db) == {**before, "asks": before["asks"] + 100}
    data = log.read_bytes()
    assert data.startswith(earlier)
    lines = data[len(earlier):].decode().splitlines()
    assert len(lines) == 100 and data.endswith(b"\n")
    ids = set()
    for line in lines:
        match = re.fullmatch(
            r"- \d{4}-\d{2}-\d{2} \d{1,2}:\d{2} [AP]M C[SD]T \((w[01])\): rows ask (w[01]_\d+): a whole question",
            line,
        )
        assert match, line
        assert match[2].startswith(match[1] + "_")
        ids.add(match[2])
    assert ids == {f"w{writer}_{number}" for writer in range(2) for number in range(50)}

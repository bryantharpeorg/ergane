"""US1: schema-1 rows migrate losslessly and retain lifecycle metadata."""

import ast
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "operator" / "rows.py"
NOW = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
STAMP = "2026-12-07T12:00:00Z"
AT = "2026-12-01T09:00:00Z"
UNTIL = "2026-12-08T12:00:00Z"
SESSION = "0f6c2a1e-1111-4a2b-9c3d-123456789abc"

# Frozen byte for byte from ROWS_SCHEMA before any US1 implementation edit.
SCHEMA_1_DDL = """
CREATE TABLE IF NOT EXISTS rows_schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS asks (
    ask_id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    asked_by TEXT NOT NULL,
    asked_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('open', 'granted', 'declined', 'withdrawn')),
    closed_at TEXT,
    closed_by TEXT,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS grants (
    grant_id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    scope TEXT NOT NULL,
    source TEXT NOT NULL,
    ask_id TEXT REFERENCES asks (ask_id),
    granted_at TEXT NOT NULL,
    recorded_by TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('active', 'spent', 'superseded', 'revoked')),
    superseded_by TEXT REFERENCES grants (grant_id),
    closed_at TEXT,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS queue (
    queue_id TEXT PRIMARY KEY,
    grant_id TEXT NOT NULL REFERENCES grants (grant_id),
    when_json TEXT NOT NULL,
    requires TEXT NOT NULL,
    run TEXT NOT NULL,
    env TEXT NOT NULL,
    mode TEXT NOT NULL CHECK (mode IN ('model', 'direct')),
    expires_at TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'claimed', 'done', 'failed', 'expired')),
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS work (
    work_id TEXT PRIMARY KEY,
    what TEXT NOT NULL,
    location TEXT NOT NULL,
    next_step TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('open', 'done', 'dropped')),
    touched_at TEXT NOT NULL,
    touched_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    event_id TEXT PRIMARY KEY,
    claimed_by TEXT NOT NULL,
    claimed_at TEXT NOT NULL,
    lease_until TEXT NOT NULL,
    holder_host TEXT NOT NULL,
    holder_pid INTEGER,
    outcome TEXT,
    finished_at TEXT
);
"""


@pytest.fixture(autouse=True)
def isolated_ops(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)


def load_rows():
    namespace = {"__name__": "landed_rows_285_us1"}
    exec(compile(SCRIPT.read_text(), "<rows>", "exec"), namespace)
    return namespace


def sql(db, statement, parameters=()):
    with sqlite3.connect(db) as conn:
        return conn.execute(statement, parameters).fetchall()


def dump(db):
    if not db.exists():
        return None
    with sqlite3.connect(db) as conn:
        return tuple(conn.iterdump())


def tables(db):
    return dict(sql(db, "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"))


def records(db, table):
    return sorted(sql(db, f"SELECT * FROM {table}"))


def legacy_db(db):
    """Build a populated schema-1 file, including the wake's independent tables."""
    db.parent.mkdir(parents=True, exist_ok=True)
    wake = {"__name__": "wake_fixture_285"}
    exec(compile((REPO / "operator" / "wake.py").read_text(), "<wake>", "exec"), wake)
    with sqlite3.connect(db) as conn:
        conn.executescript(SCHEMA_1_DDL + wake["SCHEMA"])
        conn.execute("INSERT INTO rows_schema_version VALUES (1)")
        conn.execute("INSERT INTO schema_version VALUES (?)", (wake["SCHEMA_VERSION"],))
        conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (AT,))
        conn.execute("INSERT INTO events VALUES ('event', 1, 'milestone', 'fixture', 'us1', 'ergane', '{}', 'read')")
        for state, row_id in (("open", "shared"), ("declined", "closed")):
            conn.execute("INSERT INTO asks VALUES (?, 'Question?', 'Bryan', ?, ?, ?, ?, '')",
                         (row_id, AT, state, AT if state != "open" else None,
                          "Bryan" if state != "open" else None))
        for state, row_id in (("active", "shared"), ("spent", "closed")):
            conn.execute("INSERT INTO grants VALUES (?, ?, 'scope', 'yes', NULL, ?, 'Bryan', ?, NULL, ?, '')",
                         (row_id, row_id, AT, state, AT if state != "active" else None))
        for state, row_id in (("pending", "queued"), ("done", "finished")):
            conn.execute("INSERT INTO queue VALUES (?, 'shared', '{}', '[]', '[\"true\"]', '{}', 'direct', ?, ?, ?, 'Bryan', ?)",
                         (row_id, UNTIL, state, AT, AT))
            conn.execute("INSERT INTO claims VALUES (?, 'Bryan', ?, ?, 'fixture-host', NULL, ?, ?)",
                         (row_id, AT, AT, "done" if state == "done" else None,
                          AT if state == "done" else None))
        for state, row_id in (("open", "ongoing"), ("done", "closed")):
            conn.execute("INSERT INTO work VALUES (?, 'review', 'tree', 'finish', ?, ?, 'Bryan')",
                         (row_id, state, AT))
    return db


def invoke(rows, db, log, verb, *args, status=0, now=NOW):
    before, history = dump(db), log.read_bytes() if log.exists() else b""
    result = rows["main"]([verb, *args, "--by", "Bryan", "--db", str(db),
                           "--away-log", str(log)], now=now)
    assert result == status
    after = log.read_bytes() if log.exists() else b""
    if status:
        assert dump(db) == before
        assert after == history
    else:
        assert after.startswith(history)
        addition = after[len(history):].decode()
        assert len(addition.splitlines()) == 1
        assert len(addition.rstrip("\n")) <= 400
    return after.decode().splitlines()[-1] if after else ""


def test_first_write_migrates_only_version_and_adds_new_tables_and_rows(tmp_path):
    # Since 286, the same lossless migration records schema 3 (1 and 2 migrate).
    rows = load_rows()
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    definitions = tables(db)
    earlier = {table: records(db, table) for table in definitions if table != "rows_schema_version"}
    invoke(rows, db, log, "ask", "--id", "new", "--question", "New question?")
    assert records(db, "rows_schema_version") == [(3,)]
    assert rows["ROWS_SCHEMA_VERSION"] == 3
    assert rows["ROWS_SCHEMA"].startswith(SCHEMA_1_DDL)
    assert tables(db) == {**definitions, **{name: tables(db)[name] for name in
                                          ("row_lifecycle", "sessions", "prompts", "operator_repos", "repo_scope")}}
    for table, expected in earlier.items():
        actual = records(db, table)
        if table == "asks":
            assert actual == sorted([*expected, ("new", "New question?", "Bryan", STAMP, "open", None, None, "")])
        else:
            assert actual == expected
    assert records(db, "row_lifecycle") == [("ask", "new", STAMP, None, None, None, "")]
    assert records(db, "sessions") == records(db, "prompts") == []
    assert sql(db, "PRAGMA journal_mode") == [("delete",)]


@pytest.mark.parametrize("command", [
    ("ask", "--id", "shared", "--question", "Duplicate?"),
    ("grant", "--id", "new", "--action", "new", "--scope", "scope", "--source", "yes", "--ask", "absent"),
    ("work", "--id", "closed", "--what", "x", "--where", "y", "--next", "z"),
])
def test_refusal_rolls_back_schema_1_migration(tmp_path, command):
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    invoke(load_rows(), db, log, *command, status=1)
    assert records(db, "rows_schema_version") == [(1,)]


@pytest.mark.parametrize("versions", [(4,), (0,), (1, 1), (1, 2)])
def test_other_versions_refuse_without_changes(tmp_path, capsys, versions):
    # Since 286, the same lossless migration records schema 3 (1 and 2 migrate).
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    sql(db, "DELETE FROM rows_schema_version")
    for version in versions:
        sql(db, "INSERT INTO rows_schema_version VALUES (?)", (version,))
    invoke(load_rows(), db, log, "ask", "--id", "new", "--question", "Question?", status=3)
    error = capsys.readouterr().err
    assert "expected 3" in error and "1 and 2 migrate" in error
    assert str(versions[0]) in error


def test_fresh_schema_and_missing_version_create_version_2(tmp_path):
    # Since 286, the same lossless migration records schema 3 (1 and 2 migrate).
    rows = load_rows()
    for name in ("fresh", "missing-version"):
        db, log = tmp_path / f"{name}.db", tmp_path / f"{name}.log"
        if name == "missing-version":
            legacy_db(db)
            sql(db, "DELETE FROM rows_schema_version")
        invoke(rows, db, log, "ask", "--id", "new", "--question", "Question?")
        assert records(db, "rows_schema_version") == [(3,)]
        assert {name: [col[1] for col in sql(db, f"PRAGMA table_info({name})")]
                for name in ("row_lifecycle", "sessions", "prompts")} == {
            "row_lifecycle": ["kind", "row_id", "created_at", "session_id", "done_when", "review_after", "review_note"],
            "sessions": ["session_id", "first_seen_at", "last_seen_at", "transcript_path", "holder_host", "holder_pid",
                         "holder_start", "paused", "ended_at", "end_reason"],
            "prompts": ["prompt_key", "session_id", "prompt_id", "submitted_at", "reconciled_at", "reconciled_by"],
        }
        assert records(db, "sessions") == records(db, "prompts") == []
        assert "AUTOINCREMENT" not in tables(db)["prompts"]


NEW_ARGS = {
    "ask": ("--question", "x" * 632),
    "grant": ("--action", "new", "--scope", "scope", "--source", "Bryan: yes"),
    "work": ("--what", "review", "--where", "tree", "--next", "finish"),
}


@pytest.mark.parametrize("verb,time_column", [("ask", "asked_at"), ("grant", "granted_at"), ("work", "touched_at")])
@pytest.mark.parametrize("options", [("--at", AT), ("--session", SESSION), ("--at", AT, "--session", SESSION)])
def test_new_row_stores_its_time_and_session_with_whole_log_suffix(tmp_path, verb, time_column, options):
    db, log = tmp_path / "fresh.db", tmp_path / "away-log.md"
    line = invoke(load_rows(), db, log, verb, "--id", "new", *NEW_ARGS[verb], *options)
    own_time = AT if "--at" in options else STAMP
    session = SESSION if "--session" in options else None
    assert sql(db, f"SELECT {time_column} FROM {'work' if verb == 'work' else verb + 's'}") == [(own_time,)]
    assert records(db, "row_lifecycle") == [(verb, "new", own_time, session, None, None, "")]
    suffix = (f" (at {AT})" if "--at" in options else "") + (f" [session {SESSION}]" if session else "")
    assert line.endswith(suffix)
    if verb == "ask":
        assert len(line) == 400
        assert sql(db, "SELECT length(question) FROM asks") == [(632,)]


@pytest.mark.parametrize("verb", NEW_ARGS)
@pytest.mark.parametrize("at,status", [
    ("2026-12-07T12:00:01Z", 1), ("tomorrow", 2), ("2026-02-30T09:00:00Z", 2),
    ("2026-12-01T09:00:00+00:00", 2), ("2026-12-01T09:00:00.000Z", 2),
    ("2026-12-01T09:00:00Z\n", 2),
])
def test_invalid_or_future_at_writes_nothing(tmp_path, capsys, verb, at, status):
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    invoke(load_rows(), db, log, verb, "--id", "new", *NEW_ARGS[verb], "--at", at, status=status)
    if status == 1:
        assert f"--at {at} is after now" in capsys.readouterr().err


def test_at_now_is_allowed_and_other_grant_transitions_use_write_time(tmp_path):
    rows = load_rows()
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    invoke(rows, db, log, "grant", "--id", "new", "--action", "shared", "--scope", "scope",
           "--source", "yes", "--ask", "shared", "--supersedes", "shared", "--at", AT)
    assert sql(db, "SELECT granted_at FROM grants WHERE grant_id='new'") == [(AT,)]
    assert sql(db, "SELECT closed_at FROM asks WHERE ask_id='shared'") == [(STAMP,)]
    assert sql(db, "SELECT closed_at FROM grants WHERE grant_id='shared'") == [(STAMP,)]
    invoke(rows, db, log, "ask", "--id", "now", "--question", "Now?", "--at", STAMP)
    assert sql(db, "SELECT asked_at FROM asks WHERE ask_id='now'") == [(STAMP,)]


def test_work_updates_touch_time_without_replacing_created_at_or_unnamed_metadata(tmp_path):
    rows = load_rows()
    db, log = tmp_path / "fresh.db", tmp_path / "away-log.md"
    condition = '{"epic":"epic-284-x","status":"COMPLETED"}'
    invoke(rows, db, log, "work", "--id", "new", *NEW_ARGS["work"], "--at", AT,
           "--session", SESSION, "--done-when", condition)
    later = "2026-12-02T09:00:00Z"
    invoke(rows, db, log, "work", "--id", "new", *NEW_ARGS["work"], "--at", later)
    assert sql(db, "SELECT touched_at FROM work") == [(later,)]
    assert records(db, "row_lifecycle") == [("work", "new", AT, SESSION, condition, None, "")]
    invoke(rows, db, log, "work", "--id", "new", *NEW_ARGS["work"], "--at", AT, status=1)
    # Equal times are allowed; explicitly named metadata replaces the old values.
    invoke(rows, db, log, "work", "--id", "new", *NEW_ARGS["work"], "--at", later,
           "--session", "next-session", "--done-when", '{"pr":994,"state":"MERGED"}')
    invoke(rows, db, log, "work", "--id", "new", *NEW_ARGS["work"])
    assert sql(db, "SELECT touched_at FROM work") == [(STAMP,)]
    assert records(db, "row_lifecycle") == [("work", "new", AT, "next-session", '{"pr":994,"state":"MERGED"}', None, "")]


# The ten unknown forms in 282 US4, followed by the other explicitly refused forms.
NODE = {"epic": "epic-280-x", "node": "us3", "state": "MERGED"}
UNKNOWN_DONE = [
    {"ready": True}, {"epic": "epic-280-x", "status": "COMPLETED", "extra": True},
    {"epic": "epic-280-x", "status": "FAILED"}, {"epic": "epic-280-x", "state": "MERGED"},
    {**NODE, "status": "COMPLETED"}, {"landing_tip_moved": 1}, {"landing_tip_moved": False},
    {"landing_tip_moved": "true"}, {"epic": 3, "status": "COMPLETED"}, {**NODE, "node": 3},
    NODE, {"pr": True, "state": "MERGED"}, {"landing_tip_moved": True},
    {}, [], None, {"epic": "", "status": "COMPLETED"}, {"pr": 0, "state": "MERGED"},
    {"pr": -1, "state": "MERGED"}, {"pr": 1.5, "state": "MERGED"}, {"pr": "994", "state": "MERGED"},
    {"pr": 994, "state": "CLOSED"}, {"spec": "../284-x", "state": "landed"},
    {"spec": "284-X", "state": "landed"}, {"spec": "284-x", "state": "ready"},
    {"spec": 284, "state": "landed"}, {"pr": 994, "state": "MERGED", "extra": True},
]
DONE = [
    {"epic": "epic-284-x", "status": "COMPLETED"}, {"pr": 994, "state": "MERGED"},
    {"spec": "284-the-launcher-test-checks-the-bit-git-records", "state": "landed"},
]


@pytest.mark.parametrize("verb", ["grant", "work"])
@pytest.mark.parametrize("condition", DONE)
def test_done_when_accepts_only_the_three_live_read_forms_as_canonical_json(tmp_path, verb, condition):
    db, log = tmp_path / "fresh.db", tmp_path / "away-log.md"
    invoke(load_rows(), db, log, verb, "--id", "new", *NEW_ARGS[verb], "--done-when", json.dumps(condition, indent=2))
    assert sql(db, "SELECT done_when FROM row_lifecycle") == [
        (json.dumps(condition, sort_keys=True, separators=(",", ":")),),
    ]


@pytest.mark.parametrize("verb", ["grant", "work"])
@pytest.mark.parametrize("condition", [json.dumps(value) for value in UNKNOWN_DONE] + ["{", '{"pr":NaN,"state":"MERGED"}'])
def test_unknown_done_when_exits_2_without_writes(tmp_path, verb, condition):
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    invoke(load_rows(), db, log, verb, "--id", "new", *NEW_ARGS[verb], "--done-when", condition, status=2)


@pytest.mark.parametrize("kind,row_id", [("ask", "shared"), ("grant", "shared"), ("work", "ongoing")])
def test_keep_sets_review_on_legacy_rows_using_the_original_time(tmp_path, kind, row_id):
    rows = load_rows()
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    before = {table: records(db, table) for table in ("asks", "grants", "queue", "work", "claims")}
    line = invoke(rows, db, log, "keep", "--kind", kind, "--id", row_id, "--until", UNTIL,
                  "--note", "waiting on 278")
    assert line.endswith(f"rows keep {row_id}: {kind} until {UNTIL}: waiting on 278")
    assert records(db, "row_lifecycle") == [(kind, row_id, AT, None, None, UNTIL, "waiting on 278")]
    assert {table: records(db, table) for table in before} == before


def test_keep_is_keyed_by_kind_and_work_updates_preserve_review(tmp_path):
    rows = load_rows()
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    for kind, until in (("ask", UNTIL), ("grant", "2026-12-09T12:00:00Z")):
        invoke(rows, db, log, "keep", "--kind", kind, "--id", "shared", "--until", until, "--note", kind)
    assert sql(db, "SELECT kind, review_note FROM row_lifecycle ORDER BY kind") == [("ask", "ask"), ("grant", "grant")]
    invoke(rows, db, log, "work", "--id", "ongoing", *NEW_ARGS["work"], "--session", SESSION,
           "--done-when", '{"pr":994,"state":"MERGED"}')
    assert sql(db, "SELECT created_at FROM row_lifecycle WHERE kind='work'") == [(AT,)]
    invoke(rows, db, log, "keep", "--kind", "work", "--id", "ongoing", "--until", UNTIL, "--note", "review")
    invoke(rows, db, log, "work", "--id", "ongoing", *NEW_ARGS["work"])
    assert sql(db, "SELECT * FROM row_lifecycle WHERE kind='work'") == [
        ("work", "ongoing", AT, SESSION, '{"pr":994,"state":"MERGED"}', UNTIL, "review"),
    ]
    invoke(rows, db, log, "keep", "--kind", "work", "--id", "ongoing", "--until", "2026-12-10T12:00:00Z", "--note", "again")
    assert sql(db, "SELECT review_after, review_note FROM row_lifecycle WHERE kind='work'") == [("2026-12-10T12:00:00Z", "again")]


@pytest.mark.parametrize("kind", ["ask", "grant", "work"])
@pytest.mark.parametrize("row_id,until,note,status", [
    ("closed", UNTIL, "review", 1), ("missing", UNTIL, "review", 1),
    (None, STAMP, "review", 1), (None, AT, "review", 1),
    (None, "tomorrow", "review", 2), (None, "2026-02-30T09:00:00Z", "review", 2),
    (None, UNTIL, "", 2), (None, UNTIL, " \n\t", 2),
])
def test_keep_refusals_write_nothing_including_no_migration(tmp_path, kind, row_id, until, note, status):
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    row_id = row_id or ("ongoing" if kind == "work" else "shared")
    invoke(load_rows(), db, log, "keep", "--kind", kind, "--id", row_id, "--until", until, "--note", note, status=status)


VERB_ARGS = {
    "ask": ("--id", "new", *NEW_ARGS["ask"]),
    "grant": ("--id", "new", *NEW_ARGS["grant"]),
    "work": ("--id", "ongoing", *NEW_ARGS["work"]),
    "answer": ("--id", "shared", "--state", "declined"),
    "close-grant": ("--id", "shared", "--state", "revoked"),
    "close-work": ("--id", "ongoing", "--state", "done"),
    "queue": ("--id", "new", "--grant", "shared", "--when", '{"ready":true}', "--run", '["true"]', "--expires", UNTIL),
    "claim": ("--id", "event"), "finish": ("--id", "queued", "--outcome", "done"),
    "expire": ("--id", "queued"), "import-packet": (),
    "keep": ("--kind", "ask", "--id", "shared", "--until", UNTIL, "--note", "review"),
}


@pytest.mark.parametrize("verb", VERB_ARGS)
def test_every_verb_accepts_session_and_preserves_the_log_suffix(tmp_path, verb):
    rows = load_rows()
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    args = VERB_ARGS[verb]
    if verb == "import-packet":
        packet = tmp_path / "packet.json"
        packet.write_text('{}')
        args = ("--packet", str(packet))
    elif verb == "expire":
        sql(db, "UPDATE queue SET expires_at=? WHERE queue_id='queued'", (AT,))
    line = invoke(rows, db, log, verb, *args, "--session", SESSION)
    assert line.endswith(f" [session {SESSION}]")
    if verb == "import-packet":
        assert records(db, "row_lifecycle") == []


@pytest.mark.parametrize("verb", VERB_ARGS)
@pytest.mark.parametrize("session", ["", " space", "a/b", "_first", "a" * 129, "abc\n"])
def test_every_verb_refuses_invalid_session_before_writing(tmp_path, verb, session):
    db, log = legacy_db(tmp_path / "legacy.db"), tmp_path / "away-log.md"
    invoke(load_rows(), db, log, verb, *VERB_ARGS[verb], "--session", session, status=2)


def test_session_pattern_accepts_full_length_and_uppercase(tmp_path):
    rows = load_rows()
    session = "A" + "a._-" * 31 + "xyz"
    assert len(session) == 128 and rows["SESSION_PATTERN"].fullmatch(session)
    db, log = tmp_path / "fresh.db", tmp_path / "away-log.md"
    invoke(rows, db, log, "ask", "--id", "new", *NEW_ARGS["ask"], "--session", session, "--at", AT)
    assert sql(db, "SELECT session_id FROM row_lifecycle") == [(session,)]
    assert log.read_text().rstrip().endswith(f" (at {AT}) [session {session}]")


def test_file_and_isolated_source_migrate_schema_1_identically(tmp_path):
    # Since 286, the same lossless migration records schema 3 (1 and 2 migrate).
    source = SCRIPT.read_text()
    imports = {alias.name.split(".")[0] for node in ast.walk(ast.parse(source))
               if isinstance(node, (ast.Import, ast.ImportFrom))
               for alias in (node.names if isinstance(node, ast.Import) else [ast.alias(name=node.module or "")])}
    assert imports <= sys.stdlib_module_names
    assert "__file__" not in source
    snapshots = []
    logs = []
    for mode in ("file", "source"):
        root = tmp_path / mode
        db = legacy_db(root / "operator.db")
        log = root / "away-log.md"
        env = {**os.environ, "ERGANE_OPS_DIR": str(root / "ops")}
        env.pop("ERGANE_TURN_DIR", None)
        command = [sys.executable, "-I", *([str(SCRIPT)] if mode == "file" else ["-c", source])]
        command += ["ask", "--id", "new", "--question", "Question?", "--at", AT,
                    "--session", SESSION, "--by", "Bryan", "--db", str(db), "--away-log", str(log)]
        result = subprocess.run(command, env=env, cwd=root, capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
        assert result.stdout == result.stderr == ""
        assert records(db, "rows_schema_version") == [(3,)]
        assert records(db, "row_lifecycle") == [("ask", "new", AT, SESSION, None, None, "")]
        snapshots.append(dump(db))
        # The write clock may cross a minute between the two commands.
        logs.append(log.read_text().split(": rows ", 1)[1])
    assert snapshots[0] == snapshots[1]
    assert logs[0] == logs[1] == f"ask new: Question? (at {AT}) [session {SESSION}]\n"


@pytest.mark.parametrize("existing", [False, True])
def test_keep_refuses_every_turn_path_flag_spelling_without_writes(tmp_path, monkeypatch, capsys, existing):
    if existing:
        legacy_db(tmp_path / "ops" / "operator" / "operator.db")
    monkeypatch.setenv("ERGANE_TURN_DIR", str(tmp_path / "turns" / "1"))
    rows = load_rows()
    def files():
        return {str(p.relative_to(tmp_path)): p.read_bytes() if p.is_file() else None for p in tmp_path.rglob("*")}
    before = files()
    argv = ["keep", *VERB_ARGS["keep"], "--by", "Bryan"]
    for option in ("--db", "--away-log"):
        path = str(tmp_path / "requested" / option[2:])
        for length in range(3, len(option) + 1):
            prefix = option[:length]
            for flags in ([prefix, path], [f"{prefix}={path}"]):
                assert rows["main"]([*argv, *flags], now=NOW) == 2
                output = capsys.readouterr()
                assert output.out == ""
                if prefix == option:
                    assert output.err.strip() == "rows: refused: no path flags inside a turn"
                else:
                    assert "unrecognized arguments" in output.err
                assert files() == before

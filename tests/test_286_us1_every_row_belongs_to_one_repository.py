"""US1: one lossless rows store with explicit repository ownership."""

import ast
import json
import os
import runpy
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "operator/rows.py"
LEGACY = runpy.run_path(str(ROOT / "tests/test_285_us1_rows_keep_their_time_session_and_review.py"))
SCHEMA_1_DDL = LEGACY["SCHEMA_1_DDL"]
NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
STAMP = "2026-12-12T12:00:00Z"
UNTIL = "2026-12-13T12:00:00Z"

# Frozen byte for byte from the assignment base before changing rows.py.
SCHEMA_2_DDL = """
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
CREATE TABLE IF NOT EXISTS row_lifecycle (
    kind TEXT NOT NULL CHECK (kind IN ('ask', 'grant', 'work')),
    row_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    session_id TEXT,
    done_when TEXT,
    review_after TEXT,
    review_note TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (kind, row_id)
);
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    transcript_path TEXT NOT NULL DEFAULT '',
    holder_host TEXT NOT NULL DEFAULT '',
    holder_pid INTEGER,
    holder_start TEXT NOT NULL DEFAULT '',
    paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0, 1)),
    ended_at TEXT,
    end_reason TEXT
);
CREATE TABLE IF NOT EXISTS prompts (
    prompt_key INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL,
    prompt_id TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL,
    reconciled_at TEXT,
    reconciled_by TEXT
);
"""


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    for name, folder in (("ERGANE_OPS_DIR", "ops"), ("ERGANE_STATE_HOME", "state"),
                         ("XDG_STATE_HOME", "xdg-state"), ("XDG_RUNTIME_DIR", "runtime"),
                         ("HOME", "home")):
        monkeypatch.setenv(name, str(tmp_path / folder))
    for name in ("ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO"):
        monkeypatch.delenv(name, raising=False)


def load_rows():
    namespace = {"__name__": "rows_286_test"}
    exec(compile(SCRIPT.read_text(), "<rows>", "exec"), namespace)
    return namespace


def sql(db, statement, params=()):
    with sqlite3.connect(db) as conn:
        return conn.execute(statement, params).fetchall()


def dump(db):
    if not db.exists():
        return None
    with sqlite3.connect(db) as conn:
        return tuple(conn.iterdump())


def definitions(db):
    return dict(sql(db, "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"))


def records(db, table):
    return sorted(sql(db, f"SELECT * FROM {table}"))


def legacy_db(db, version):
    # Reuse 285's populated schema-1 fixture and its independent wake tables.
    LEGACY["legacy_db"](db)
    if version == 2:
        with sqlite3.connect(db) as conn:
            conn.executescript(SCHEMA_2_DDL)
            conn.execute("UPDATE rows_schema_version SET version=2")
            conn.execute("INSERT INTO row_lifecycle VALUES ('work', 'ongoing', ?, 'old-session', NULL, ?, 'later')", (STAMP, UNTIL))
            conn.execute("INSERT INTO sessions (session_id, first_seen_at, last_seen_at) VALUES ('old-session', ?, ?)", (STAMP, STAMP))
            conn.execute("INSERT INTO prompts (session_id, submitted_at) VALUES ('old-session', ?)", (STAMP,))
    return db


def invoke(rows, verb, *args, status=0, unchanged=False):
    db, log = rows["DEFAULT_DB"], rows["DEFAULT_AWAY_LOG"]
    before, history = dump(db), log.read_bytes() if log.exists() else b""
    result = rows["main"]([verb, *map(str, args), "--by", "X"], now=NOW)
    assert result == status
    if status or unchanged:
        assert dump(db) == before
        assert (log.read_bytes() if log.exists() else b"") == history
    return log.read_text().splitlines()[-1] if log.exists() else ""


def register(rows, tmp_path, slug="plate-solver", **kwargs):
    return invoke(rows, "repo", "--id", slug, "--checkout", tmp_path / slug,
                  "--landing-branch", "main", **kwargs)


@pytest.mark.parametrize("version", [1, 2])
def test_first_repo_write_migrates_each_old_schema_without_changing_a_row(tmp_path, version):
    rows = load_rows()
    db = legacy_db(rows["DEFAULT_DB"], version)
    old_definitions = definitions(db)
    old_rows = {table: records(db, table) for table in old_definitions if table != "rows_schema_version"}
    assert all(old_rows.values())  # Every old table, including the wake's, is populated.
    line = register(rows, tmp_path)
    assert rows["ROWS_SCHEMA_VERSION"] == 3
    assert rows["ROWS_SCHEMA"].startswith(SCHEMA_2_DDL)
    assert records(db, "rows_schema_version") == [(3,)]
    new_definitions = definitions(db)
    assert set(new_definitions) == set(old_definitions) | {"row_lifecycle", "sessions", "prompts", "operator_repos", "repo_scope"}
    assert {key: new_definitions[key] for key in old_definitions} == old_definitions
    assert {table: records(db, table) for table in old_rows} == old_rows
    for table in ("row_lifecycle", "sessions", "prompts"):
        assert records(db, table) == old_rows.get(table, [])
    assert records(db, "repo_scope") == []
    assert records(db, "operator_repos") == [("plate-solver", str(tmp_path / "plate-solver"), "main", "active", STAMP, "X", None)]
    assert sql(db, "SELECT name FROM sqlite_master WHERE type='index' AND name='operator_repos_active_checkout'") == [("operator_repos_active_checkout",)]
    assert line.endswith(f"rows repo plate-solver: {tmp_path / 'plate-solver'} lands on main")
    assert len(rows["DEFAULT_AWAY_LOG"].read_text().splitlines()) == 1


def test_repo_records_noop_updates_reopens_and_closes_without_touching_rows(tmp_path):
    rows = load_rows()
    db = rows["DEFAULT_DB"]
    register(rows, tmp_path)
    before = dump(db)
    register(rows, tmp_path, unchanged=True)
    assert dump(db) == before
    invoke(rows, "repo", "--id", "plate-solver", "--checkout", tmp_path / "plate-solver",
           "--landing-branch", "release/main")
    assert sql(db, "SELECT checkout, landing_branch FROM operator_repos") == [
        (str(tmp_path / "plate-solver"), "release/main")]
    invoke(rows, "repo", "--id", "plate-solver", "--checkout", tmp_path / "moved",
           "--landing-branch", "release/main")
    assert sql(db, "SELECT checkout, landing_branch, state, closed_at FROM operator_repos") == [
        (str(tmp_path / "moved"), "release/main", "active", None)]
    # Keep a scope entry, including after the repository is closed.
    sql(db, "INSERT INTO repo_scope VALUES ('ask', 'retained', 'plate-solver')")
    invoke(rows, "close-repo", "--id", "plate-solver")
    assert sql(db, "SELECT state, closed_at FROM operator_repos") == [("closed", STAMP)]
    assert records(db, "repo_scope") == [("ask", "retained", "plate-solver")]
    invoke(rows, "close-repo", "--id", "plate-solver", status=1)
    invoke(rows, "close-repo", "--id", "nosuch", status=1)
    invoke(rows, "close-repo", "--id", "ergane", status=1)
    register(rows, tmp_path)
    assert sql(db, "SELECT state, closed_at, added_at, added_by FROM operator_repos") == [
        ("active", None, STAMP, "X")]
    register(rows, tmp_path, "ergane")  # The home slug can be registered, but never closed.
    invoke(rows, "close-repo", "--id", "ergane", status=1)
    assert records(db, "repo_scope") == [("ask", "retained", "plate-solver")]


def test_checkout_is_unique_only_among_active_repositories(tmp_path):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, "repo", "--id", "another", "--checkout", tmp_path / "plate-solver",
           "--landing-branch", "main", status=1)
    with pytest.raises(sqlite3.IntegrityError):
        sql(rows["DEFAULT_DB"], "INSERT INTO operator_repos VALUES ('bypass', ?, 'main', 'active', ?, 'X', NULL)",
            (str(tmp_path / "plate-solver"), STAMP))
    invoke(rows, "close-repo", "--id", "plate-solver")
    invoke(rows, "repo", "--id", "another", "--checkout", tmp_path / "plate-solver",
           "--landing-branch", "main")
    register(rows, tmp_path, status=1)


@pytest.mark.parametrize("checkout", ["relative", "/", 'bad"path', "has space", "dot/./part",
                                      "dot/../part", "double//part", "trailing/", "glob/*",
                                      "brace/{tree}", "home", "ancestor"])
def test_invalid_checkout_refuses_before_creating_any_file(tmp_path, checkout):
    rows = load_rows()
    value = {"home": os.environ["HOME"], "ancestor": str(tmp_path)}.get(checkout)
    if value is None:
        value = checkout if checkout in ("relative", "/") else str(tmp_path) + "/" + checkout
    invoke(rows, "repo", "--id", "invalid", "--checkout", value, "--landing-branch", "main", status=2)
    assert not rows["DEFAULT_DB"].parent.exists()


@pytest.mark.parametrize("home", [None, ""])
def test_no_home_refuses_every_checkout(tmp_path, monkeypatch, home):
    rows = load_rows()
    if home is None:
        monkeypatch.delenv("HOME")
    else:
        monkeypatch.setenv("HOME", home)
    register(rows, tmp_path, status=2)
    assert not rows["DEFAULT_DB"].exists()


@pytest.mark.parametrize("branch", ["", "has space", "main;true", "a" * 101])
def test_invalid_branch_refuses_before_writing(tmp_path, branch):
    rows = load_rows()
    invoke(rows, "repo", "--id", "invalid", "--checkout", tmp_path / "checkout",
           "--landing-branch", branch, status=2)
    assert not rows["DEFAULT_DB"].exists()


NEW_ARGS = {
    "ask": ("--question", "Question?"),
    "grant": ("--action", "worker_restart", "--scope", "scope", "--source", "approval"),
    "work": ("--what", "review", "--where", "tree", "--next", "finish"),
}
QUEUE_ARGS = ("--when", '{"epic_completed":"fixture"}', "--run", '["true"]', "--expires", UNTIL)


def scope(rows, kind, row_id):
    return sql(rows["DEFAULT_DB"], "SELECT repo FROM repo_scope WHERE kind=? AND row_id=?", (kind, row_id))


@pytest.mark.parametrize("kind", NEW_ARGS)
def test_new_rows_require_an_owner_and_use_explicit_environment_then_session(tmp_path, monkeypatch, kind):
    rows = load_rows()
    invoke(rows, kind, "--id", "home", *NEW_ARGS[kind])
    assert scope(rows, kind, "home") == [("ergane",)]
    register(rows, tmp_path)
    invoke(rows, kind, "--id", "ambiguous", *NEW_ARGS[kind], status=2)
    invoke(rows, kind, "--id", "missing", *NEW_ARGS[kind], "--repo", "nosuch", status=1)
    invoke(rows, "prompt", "--session", "session-ps", "--pid", "123", "--repo", "plate-solver")
    invoke(rows, kind, "--id", "session", *NEW_ARGS[kind], "--session", "session-ps")
    assert scope(rows, kind, "session") == [("plate-solver",)]
    # Close earlier grants so the precedence checks do not hit same-action refusals.
    if kind == "grant":
        for grant_id in ("home", "session"):
            invoke(rows, "close-grant", "--id", grant_id, "--state", "spent")
    monkeypatch.setenv("ERGANE_OPERATOR_REPO", "ergane")
    invoke(rows, kind, "--id", "env", *NEW_ARGS[kind], "--session", "session-ps")
    assert scope(rows, kind, "env") == [("ergane",)]
    invoke(rows, kind, "--id", "explicit", *NEW_ARGS[kind], "--repo", "plate-solver", "--session", "session-ps")
    assert scope(rows, kind, "explicit") == [("plate-solver",)]
    # --repo wins even over an invalid inherited name.
    monkeypatch.setenv("ERGANE_OPERATOR_REPO", "nosuch")
    invoke(rows, kind, "--id", "bad-env", *NEW_ARGS[kind], status=1)
    if kind == "grant":
        invoke(rows, "close-grant", "--id", "explicit", "--state", "spent", "--repo", "plate-solver")
    invoke(rows, kind, "--id", "override", *NEW_ARGS[kind], "--repo", "plate-solver")
    assert scope(rows, kind, "override") == [("plate-solver",)]


@pytest.mark.parametrize("kind", ["ask", "grant"])
def test_ids_cannot_be_reused_by_another_repository(tmp_path, kind):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, kind, "--id", "shared", *NEW_ARGS[kind], "--repo", "plate-solver")
    invoke(rows, kind, "--id", "shared", *NEW_ARGS[kind], "--repo", "ergane", status=1)


EXISTING = [
    ("answer", "ask", ("--state", "declined")),
    ("close-grant", "grant", ("--state", "spent")),
    ("close-work", "work", ("--state", "done")),
    ("keep", "ask", ("--kind", "ask", "--until", UNTIL, "--note", "continue")),
    ("keep", "grant", ("--kind", "grant", "--until", UNTIL, "--note", "continue")),
    ("keep", "work", ("--kind", "work", "--until", UNTIL, "--note", "continue")),
    ("work", "work", NEW_ARGS["work"]),
]


@pytest.mark.parametrize("verb,kind,arguments", EXISTING)
def test_existing_rows_refuse_other_repositories_and_need_no_named_owner(tmp_path, capsys, verb, kind, arguments):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, kind, "--id", "ps", *NEW_ARGS[kind], "--repo", "plate-solver")
    invoke(rows, verb, "--id", "ps", *arguments, "--repo", "ergane", status=1)
    assert f"{kind} ps belongs to plate-solver" in capsys.readouterr().err
    invoke(rows, verb, "--id", "ps", *arguments)
    assert scope(rows, kind, "ps") == [("plate-solver",)]
    # Legacy rows with no explicit scope are always Ergane's, even in a shared database.
    invoke(rows, kind, "--id", "legacy", *NEW_ARGS[kind], "--repo", "ergane")
    sql(rows["DEFAULT_DB"], "DELETE FROM repo_scope WHERE row_id='legacy'")
    invoke(rows, verb, "--id", "legacy", *arguments, "--repo", "plate-solver", status=1)
    assert f"{kind} legacy belongs to ergane" in capsys.readouterr().err
    invoke(rows, verb, "--id", "legacy", *arguments)
    assert scope(rows, kind, "legacy") == []


def test_grants_share_the_ask_and_superseded_grants_repository(tmp_path, capsys):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, "ask", "--id", "ps-ask", *NEW_ARGS["ask"], "--repo", "plate-solver")
    invoke(rows, "grant", "--id", "wrong-ask", *NEW_ARGS["grant"], "--ask", "ps-ask", "--repo", "ergane", status=1)
    assert "ask ps-ask belongs to plate-solver" in capsys.readouterr().err
    invoke(rows, "grant", "--id", "ps-grant", *NEW_ARGS["grant"], "--ask", "ps-ask")
    assert scope(rows, "grant", "ps-grant") == [("plate-solver",)]
    assert sql(rows["DEFAULT_DB"], "SELECT state FROM asks WHERE ask_id='ps-ask'") == [("granted",)]
    invoke(rows, "grant", "--id", "cross", *NEW_ARGS["grant"], "--supersedes", "ps-grant", "--repo", "ergane", status=1)
    assert "grant ps-grant belongs to plate-solver" in capsys.readouterr().err
    invoke(rows, "grant", "--id", "replacement", *NEW_ARGS["grant"], "--supersedes", "ps-grant", "--repo", "plate-solver")
    assert sql(rows["DEFAULT_DB"], "SELECT state, superseded_by FROM grants WHERE grant_id='ps-grant'") == [("superseded", "replacement")]
    assert scope(rows, "grant", "replacement") == [("plate-solver",)]


def test_same_action_is_checked_within_one_repository_including_unscoped_grants(tmp_path):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, "grant", "--id", "home", *NEW_ARGS["grant"], "--repo", "ergane")
    sql(rows["DEFAULT_DB"], "DELETE FROM repo_scope WHERE row_id='home'")
    invoke(rows, "grant", "--id", "ps", *NEW_ARGS["grant"], "--repo", "plate-solver")
    invoke(rows, "grant", "--id", "blocked", *NEW_ARGS["grant"], "--repo", "ergane", status=1)
    invoke(rows, "grant", "--id", "next", *NEW_ARGS["grant"], "--repo", "ergane", "--supersedes", "home")
    assert sql(rows["DEFAULT_DB"], "SELECT state FROM grants WHERE grant_id='ps'") == [("active",)]


@pytest.mark.parametrize("verb,arguments", [("prompt", ("--pid", "123")), ("seen", ("--pid", "123")),
                                           ("session-end", ("--reason", "exit"))])
def test_session_verbs_record_explicit_scope_and_reconcile_ignores_it(tmp_path, verb, arguments):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, verb, "--session", "session", *arguments, "--repo", "plate-solver")
    assert scope(rows, "session", "session") == [("plate-solver",)]
    invoke(rows, "ask", "--id", "inherited", *NEW_ARGS["ask"], "--session", "session")
    assert scope(rows, "ask", "inherited") == [("plate-solver",)]
    invoke(rows, "ask", "--id", "explicit-home", *NEW_ARGS["ask"], "--session", "session", "--repo", "ergane")
    assert scope(rows, "ask", "explicit-home") == [("ergane",)]
    if verb != "prompt":
        invoke(rows, "prompt", "--session", "session", "--pid", "123")
    invoke(rows, "reconcile", "--session", "session", "--through", "1", "--repo", "nosuch")
    assert sql(rows["DEFAULT_DB"], "SELECT reconciled_at, reconciled_by FROM prompts") == [(STAMP, "X")]
    assert scope(rows, "session", "session") == [("plate-solver",)]


def test_queue_uses_its_grant_without_scope_and_only_ergane_may_queue(tmp_path, capsys):
    # Since 289 US4 a plate-solver grant queues too, as its grant's repository with no scope row of its own; a named
    # repository other than the grant's is still refused.
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, "grant", "--id", "home-grant", *NEW_ARGS["grant"], "--repo", "ergane")
    invoke(rows, "grant", "--id", "ps-grant", *NEW_ARGS["grant"], "--repo", "plate-solver")
    invoke(rows, "queue", "--id", "queued", "--grant", "home-grant", *QUEUE_ARGS)
    assert records(rows["DEFAULT_DB"], "queue")[0][1] == "home-grant"
    assert scope(rows, "queue", "queued") == []
    invoke(rows, "queue", "--id", "wrong-home", "--grant", "home-grant", *QUEUE_ARGS,
           "--repo", "plate-solver", status=1)
    assert "grant home-grant belongs to ergane" in capsys.readouterr().err
    invoke(rows, "queue", "--id", "wrong-ps", "--grant", "ps-grant", *QUEUE_ARGS,
           "--repo", "ergane", status=1)
    assert "grant ps-grant belongs to plate-solver" in capsys.readouterr().err
    invoke(rows, "queue", "--id", "ps-queue", "--grant", "ps-grant", *QUEUE_ARGS)
    invoke(rows, "queue", "--id", "ps-explicit", "--grant", "ps-grant", *QUEUE_ARGS, "--repo", "plate-solver")
    assert [row[0] for row in records(rows["DEFAULT_DB"], "queue")] == ["ps-explicit", "ps-queue", "queued"]
    assert scope(rows, "queue", "ps-queue") == [] and scope(rows, "queue", "ps-explicit") == []


@pytest.mark.parametrize("turn_repo", [None, "plate-solver"])
def test_turn_owner_applies_to_new_rows_and_existing_work_in_both_directions(tmp_path, monkeypatch, turn_repo):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, "work", "--id", "home-work", *NEW_ARGS["work"], "--repo", "ergane")
    invoke(rows, "work", "--id", "ps-work", *NEW_ARGS["work"], "--repo", "plate-solver")
    invoke(rows, "prompt", "--session", "opposite-session", "--pid", "123", "--repo",
           "plate-solver" if turn_repo is None else "ergane")
    monkeypatch.setenv("ERGANE_TURN_DIR", str(tmp_path / "turn"))
    if turn_repo is not None:
        monkeypatch.setenv("ERGANE_OPERATOR_REPO", turn_repo)
    owner = turn_repo or "ergane"
    other = "ergane" if turn_repo else "plate-solver"
    invoke(rows, "ask", "--id", "turn-ask", *NEW_ARGS["ask"], "--session", "opposite-session")
    assert scope(rows, "ask", "turn-ask") == [(owner,)]
    invoke(rows, "ask", "--id", "matching", *NEW_ARGS["ask"], "--repo", owner)
    invoke(rows, "ask", "--id", "override", *NEW_ARGS["ask"], "--repo", other, status=2)
    invoke(rows, "close-work", "--id", "home-work" if turn_repo else "ps-work", "--state", "done", status=1)
    invoke(rows, "close-work", "--id", "ps-work" if turn_repo else "home-work", "--state", "done")
    register(rows, tmp_path, "new-repo", status=2)
    invoke(rows, "close-repo", "--id", "plate-solver", status=2)
    monkeypatch.setenv("ERGANE_OPERATOR_REPO", "nosuch")
    invoke(rows, "ask", "--id", "invalid-turn", *NEW_ARGS["ask"], status=1)


def packet(tmp_path):
    path = tmp_path / "packet.json"
    path.write_text(json.dumps({
        "authorizations": {"approved": [{"action": "packet_grant", "scope": "allowed"}],
                           "approval_required": [{"action": "packet_ask", "scope": "Question?"}]},
        "next_transition": "review",
    }))
    return path


@pytest.mark.parametrize("repo,env_repo", [("plate-solver", None), (None, "plate-solver"),
                                          ("ergane", "plate-solver"), (None, "nosuch")])
def test_packet_refuses_every_non_home_named_repository(tmp_path, monkeypatch, repo, env_repo):
    rows = load_rows()
    register(rows, tmp_path)
    path = packet(tmp_path)
    if env_repo is not None:
        monkeypatch.setenv("ERGANE_OPERATOR_REPO", env_repo)
    options = ("--repo", repo) if repo else ()
    invoke(rows, "import-packet", "--packet", path, *options, status=2)


def test_packet_stays_unscoped_and_same_action_checks_only_home(tmp_path):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, "grant", "--id", "ps", "--action", "packet_grant", "--scope", "scope",
           "--source", "approval", "--repo", "plate-solver")
    path = packet(tmp_path)
    invoke(rows, "import-packet", "--packet", path, "--repo", "ergane")
    assert records(rows["DEFAULT_DB"], "repo_scope") == [("grant", "ps", "plate-solver")]
    assert sql(rows["DEFAULT_DB"], "SELECT grant_id FROM grants ORDER BY grant_id") == [("packet_grant",), ("ps",)]
    assert sql(rows["DEFAULT_DB"], "SELECT ask_id FROM asks") == [("packet_ask",)]
    assert sql(rows["DEFAULT_DB"], "SELECT work_id FROM work") == [("next_transition",)]
    invoke(rows, "grant", "--id", "blocked", "--action", "packet_grant", "--scope", "scope",
           "--source", "approval", "--repo", "ergane", status=1)


@pytest.mark.parametrize("kind", NEW_ARGS)
def test_non_home_log_labels_precede_summary_and_preserve_time_session_suffix(tmp_path, kind):
    rows = load_rows()
    register(rows, tmp_path)
    line = invoke(rows, kind, "--id", "ps", *NEW_ARGS[kind], "--repo", "plate-solver")
    expected = {"ask": "Question?", "grant": "worker_restart: scope", "work": "review; next: finish"}[kind]
    assert line == f"- 2026-12-12 6:00 AM CST (X): rows {kind} ps (plate-solver): {expected}"
    home = invoke(rows, kind, "--id", "home", *NEW_ARGS[kind], "--repo", "ergane")
    assert home == f"- 2026-12-12 6:00 AM CST (X): rows {kind} home: {expected}"
    invoke(rows, "keep", "--id", "ps", "--kind", kind, "--until", UNTIL, "--note", "continue")
    assert rows["DEFAULT_AWAY_LOG"].read_text().splitlines()[-1].endswith(
        f"rows keep ps (plate-solver): {kind} until {UNTIL}: continue")


def test_repository_label_is_inside_the_cut_and_lifecycle_suffix_is_last(tmp_path):
    rows = load_rows()
    register(rows, tmp_path)
    line = invoke(rows, "ask", "--id", "long", "--question", "x" * 700, "--repo", "plate-solver",
                  "--at", STAMP, "--session", "session")
    assert len(line) == 400
    assert "rows ask long (plate-solver): " in line
    assert line.endswith(f" (at {STAMP}) [session session]")


@pytest.mark.parametrize("version", [1, 2, 4])
def test_failed_write_rolls_back_migration_and_future_version_refuses_unchanged(tmp_path, capsys, version):
    rows = load_rows()
    db = legacy_db(rows["DEFAULT_DB"], min(version, 2))
    if version == 4:
        sql(db, "UPDATE rows_schema_version SET version=4")
        register(rows, tmp_path, status=3)
        error = capsys.readouterr().err
        assert "expected 3" in error and "1 and 2 migrate" in error
    else:
        invoke(rows, "ask", "--id", "shared", *NEW_ARGS["ask"], status=1)
    assert records(db, "rows_schema_version") == [(version,)]
    assert "operator_repos" not in definitions(db)


def files_under(root):
    return {str(path.relative_to(root)): path.read_bytes() if path.is_file() else None
            for path in root.rglob("*")}


@pytest.mark.parametrize("command", [
    ("repo", "--id", "fixture", "--landing-branch", "main"),
    ("close-repo", "--id", "plate-solver"),
    ("ask", "--id", "new", "--question", "Question?", "--repo", "plate-solver"),
])
@pytest.mark.parametrize("existing", [False, True])
def test_turn_path_flags_refuse_every_282_spelling_without_writing(tmp_path, monkeypatch, capsys, command, existing):
    rows = load_rows()
    if existing:
        register(rows, tmp_path)
    monkeypatch.setenv("ERGANE_TURN_DIR", str(tmp_path / "turn"))
    command = (*command, "--checkout", str(tmp_path / "checkout")) if command[0] == "repo" else command
    before = files_under(tmp_path)
    # The same prefixes, separate values and equals forms as 282's path_flags.
    for option in ("--db", "--away-log"):
        path = str(tmp_path / "requested" / option[2:])
        for length in range(3, len(option) + 1):
            prefix = option[:length]
            for flags in ((prefix, path), (f"{prefix}={path}",)):
                assert rows["main"]([*command, *flags, "--by", "X"], now=NOW) == 2
                error = capsys.readouterr().err
                if prefix == option:
                    assert error.strip() == "rows: refused: no path flags inside a turn"
                assert files_under(tmp_path) == before


@pytest.mark.parametrize("verb,arguments", [
    ("repo", ("--checkout", "checkout", "--landing-branch", "main")),
    ("close-repo", ()), ("claim", ()), ("finish", ("--outcome", "done")), ("expire", ()),
])
def test_verbs_with_a_fixed_owner_do_not_accept_repo(tmp_path, verb, arguments):
    rows = load_rows()
    if verb == "repo":
        arguments = ("--checkout", str(tmp_path / "checkout"), "--landing-branch", "main")
    invoke(rows, verb, "--id", "fixture", *arguments, "--repo", "ergane", status=2)
    assert not rows["DEFAULT_DB"].exists()


@pytest.mark.parametrize("verb", ["repo", "close-repo"])
@pytest.mark.parametrize("slug", ["", "Bad", "bad/name", "a" * 65])
def test_repository_ids_follow_the_existing_slug_rule(tmp_path, verb, slug):
    rows = load_rows()
    options = ("--checkout", tmp_path / "checkout", "--landing-branch", "main") if verb == "repo" else ()
    invoke(rows, verb, "--id", slug, *options, status=2)


def test_closed_repositories_are_not_named_owners_but_their_rows_remain(tmp_path, monkeypatch):
    rows = load_rows()
    register(rows, tmp_path)
    invoke(rows, "ask", "--id", "retained", *NEW_ARGS["ask"], "--repo", "plate-solver")
    invoke(rows, "close-repo", "--id", "plate-solver")
    invoke(rows, "ask", "--id", "new", *NEW_ARGS["ask"], "--repo", "plate-solver", status=1)
    monkeypatch.setenv("ERGANE_OPERATOR_REPO", "plate-solver")
    invoke(rows, "ask", "--id", "env-closed", *NEW_ARGS["ask"], status=1)
    monkeypatch.setenv("ERGANE_TURN_DIR", str(tmp_path / "turn"))
    invoke(rows, "ask", "--id", "turn-closed", *NEW_ARGS["ask"], status=1)
    monkeypatch.delenv("ERGANE_TURN_DIR")
    monkeypatch.delenv("ERGANE_OPERATOR_REPO")
    invoke(rows, "answer", "--id", "retained", "--state", "withdrawn")
    invoke(rows, "ask", "--id", "home-default", *NEW_ARGS["ask"])
    assert scope(rows, "ask", "retained") == [("plate-solver",)]
    assert scope(rows, "ask", "home-default") == [("ergane",)]


@pytest.mark.parametrize("version", [None, 1, 2])
def test_file_and_isolated_source_migrate_schema_one_identically(tmp_path, version):
    source = SCRIPT.read_text()
    tree = ast.parse(source)
    imports = {alias.name.split(".")[0] for node in ast.walk(tree)
               if isinstance(node, (ast.Import, ast.ImportFrom))
               for alias in (node.names if isinstance(node, ast.Import) else [ast.alias(name=node.module or "")])}
    assert imports <= sys.stdlib_module_names
    assert "__file__" not in source
    schema_node = next(node.value for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "ROWS_SCHEMA" for target in node.targets))
    assert isinstance(schema_node, ast.Constant)
    assert ast.literal_eval(schema_node).startswith(SCHEMA_2_DDL)
    snapshots, logs = [], []
    for mode in ("file", "source"):
        root = tmp_path / mode
        root.mkdir()
        db, log = root / "operator.db", root / "away-log.md"
        if version is not None:
            legacy_db(db, version)
        old_definitions = definitions(db) if db.exists() else {}
        old_rows = {name: records(db, name) for name in old_definitions if name != "rows_schema_version"}
        argv = ["repo", "--id", "plate-solver", "--checkout", str(tmp_path / "checkout"),
                "--landing-branch", "main", "--by", "X", "--db", str(db), "--away-log", str(log)]
        command = ["python3", "-I", *([str(SCRIPT)] if mode == "file" else ["-c", source]), *argv]
        env = {**os.environ, **{name: str(root / name.lower()) for name in
               ("ERGANE_OPS_DIR", "ERGANE_STATE_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "HOME")}}
        result = subprocess.run(command, env=env, cwd=root, capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
        assert result.stdout == result.stderr == ""
        assert records(db, "rows_schema_version") == [(3,)]
        assert {name: definitions(db)[name] for name in old_definitions} == old_definitions
        assert {name: records(db, name) for name in old_rows} == old_rows
        repo = records(db, "operator_repos")[0]
        assert repo[:4] == ("plate-solver", str(tmp_path / "checkout"), "main", "active")
        assert load_rows()["stored_time"](repo[4])
        assert repo[5:] == ("X", None)
        # Only the new registration's wall clock may differ across real invocations.
        snapshots.append({name: records(db, name) for name in definitions(db) if name != "operator_repos"})
        logs.append(log.read_text().split(": rows ", 1)[1])
    assert snapshots[0] == snapshots[1]
    assert logs[0] == logs[1] == f"repo plate-solver: {tmp_path / 'checkout'} lands on main\n"


def test_readme_documents_repository_commands_and_the_three_plan_sentences():
    section = (ROOT / "operator/README.md").read_text().split("## Rows\n", 1)[1].split("\n## ", 1)[0]
    for sentence in (
        "A row with no repository is Ergane's, and a new row is refused when more than one repository could own it.",
        "Ask, grant and work ids are host-wide: one id names one row across every repository.",
        "Once another repository is active, an ask, grant or work row written outside a turn names its repository with `--repo` or `--session`.",
    ):
        assert sentence in section
    assert "schema 3" in section and "schema 2" in section
    for verb in ("`repo`", "`close-repo`", "`--repo <slug>`"):
        assert verb in section


@pytest.mark.parametrize("home", ["home/.", "unused/../home", "home/"])
def test_home_comparison_uses_normalized_text_without_resolving_paths(tmp_path, monkeypatch, home):
    rows = load_rows()
    monkeypatch.setenv("HOME", str(tmp_path) + "/" + home)
    invoke(rows, "repo", "--id", "home", "--checkout", tmp_path / "home", "--landing-branch", "main", status=2)
    invoke(rows, "repo", "--id", "above", "--checkout", tmp_path, "--landing-branch", "main", status=2)
    # A similar prefix is neither HOME nor an ancestor of it.
    invoke(rows, "repo", "--id", "safe", "--checkout", tmp_path / "home-other", "--landing-branch", "main")


def test_every_writing_verb_refuses_future_schema_without_changing_its_dump(tmp_path):
    rows = load_rows()
    db = legacy_db(rows["DEFAULT_DB"], 2)
    sql(db, "UPDATE rows_schema_version SET version=4")
    commands = [
        ("repo", "--id", "ps", "--checkout", tmp_path / "checkout", "--landing-branch", "main"),
        ("close-repo", "--id", "ps"),
        *((verb, "--id", "new", *args) for verb, args in NEW_ARGS.items()),
        ("answer", "--id", "shared", "--state", "declined"),
        ("close-grant", "--id", "shared", "--state", "spent"),
        ("close-work", "--id", "ongoing", "--state", "done"),
        ("keep", "--kind", "work", "--id", "ongoing", "--until", UNTIL, "--note", "continue"),
        ("queue", "--id", "new", "--grant", "shared", *QUEUE_ARGS),
        ("claim", "--id", "queued"), ("finish", "--id", "queued", "--outcome", "done"),
        ("expire", "--id", "queued"), ("import-packet", "--packet", packet(tmp_path)),
        ("prompt", "--session", "session", "--pid", "123"),
        ("seen", "--session", "session", "--pid", "123"),
        ("session-end", "--session", "session", "--reason", "exit"),
        ("reconcile", "--session", "session", "--through", "1"),
    ]
    for command in commands:
        invoke(rows, *command, status=3)

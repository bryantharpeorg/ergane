"""US4: one wake records repository events and scopes the due rule and brief.

Recorded 280 sources and temporary databases only; no live factory reads.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from tests.test_280_us1_a_wake_records_the_floor import TAKEN, TIP, build_store, is_a_read, node, rows
from tests.test_280_us2_a_change_becomes_an_event import answer, counters, floor, gone, recorded, snapshot

ROOT = Path(__file__).resolve().parents[1]

# Frozen from the assignment base before changing wake.py (plan trap 6).
WAKE_SCHEMA_1_DDL = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wakes (
    wake_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    taken_at      TEXT NOT NULL,           -- UTC, ISO 8601, ends in Z
    outcome       TEXT NOT NULL,           -- 'ok' or 'unavailable: <source>: <message>'
    digest        TEXT,                    -- SHA-256 hex of the canonical snapshot; NULL unless ok
    snapshot      TEXT,                    -- canonical JSON; only when digest differs from the last ok wake's
    noise         INTEGER NOT NULL DEFAULT 0,
    skipped_other INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    event_id  TEXT PRIMARY KEY,            -- SHA-256 hex of kind + "\\n" + subject
    wake_id   INTEGER NOT NULL REFERENCES wakes (wake_id),
    class     TEXT NOT NULL CHECK (class IN ('milestone', 'needs_judgment', 'deadline')),
    kind      TEXT NOT NULL,
    subject   TEXT NOT NULL,
    target    TEXT NOT NULL CHECK (target IN ('ergane', 'unknown')),
    detail    TEXT NOT NULL,               -- JSON object
    would     TEXT NOT NULL
);
"""


def load(name):
    path = ROOT / "operator" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"us4_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    for variable, folder in (("HOME", "home"), ("ERGANE_OPS_DIR", "ops"),
                             ("ERGANE_STATE_HOME", "state"), ("XDG_STATE_HOME", "xdg-state"),
                             ("XDG_RUNTIME_DIR", "runtime")):
        path = tmp_path / folder
        path.mkdir()
        monkeypatch.setenv(variable, str(path))
    for variable in ("ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO", "ERGANE_OPERATOR_EXE"):
        monkeypatch.delenv(variable, raising=False)


def legacy_database(path):
    with sqlite3.connect(path) as conn:
        conn.executescript(WAKE_SCHEMA_1_DDL)
        conn.execute("INSERT INTO schema_version VALUES (1)")
        conn.executemany(
            "INSERT INTO wakes VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(1, "2026-12-08T00:00:00Z", "ok", "old-digest", json.dumps(snapshot()), 3, 4),
             (2, "2026-12-08T00:02:00Z", "unavailable: fixture: stopped", None, None, 0, 0)])
        conn.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
            ("first", 1, "deadline", "escalation_pending", "esc-1", "ergane", '{"epic":"epic-1"}',
             "start a deadline turn"),
            ("second", 1, "needs_judgment", "question_new", "q-1", "unknown", '{}',
             "start an ordinary turn")])
    return path


def test_schema_one_migrates_in_place_without_changing_events_columns_or_wakes(tmp_path):
    wake = load("wake")
    db = legacy_database(tmp_path / "operator.db")
    before_events = rows(db, "SELECT * FROM events ORDER BY rowid")
    before_wakes = rows(db, "SELECT * FROM wakes ORDER BY wake_id")
    before_columns = rows(db, "PRAGMA table_info(events)")

    conn = wake.open_db(db)
    conn.close()

    assert rows(db, "SELECT version FROM schema_version") == [(2,)]
    assert wake.SCHEMA_VERSION == 2
    assert rows(db, "SELECT * FROM events ORDER BY rowid") == before_events
    assert rows(db, "PRAGMA table_info(events)") == before_columns
    assert rows(db, "SELECT * FROM wakes ORDER BY wake_id") == before_wakes
    assert {r[0] for r in rows(db, "SELECT name FROM sqlite_master WHERE type='table'")} == {
        "schema_version", "wakes", "events", "sqlite_sequence"}
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO events VALUES ('third', 1, 'deadline', 'escalation_pending', "
                     "'esc-2', 'plate-solver', '{}', 'start a deadline turn')")
    store = tmp_path / "verification.db"
    build_store(store, escalations={}, questions={})
    sources = wake.CliSources(tmp_path / "tools-checkout", runner=floor(), store_path=store)
    assert wake.wake(sources, db, TAKEN) == 3
    assert rows(db, "SELECT * FROM wakes ORDER BY wake_id")[:2] == before_wakes
    assert rows(db, "SELECT * FROM events ORDER BY rowid")[:2] == before_events


@pytest.mark.parametrize("complete", [False, True], ids=["version-only", "populated"])
def test_schema_three_is_refused_without_changing_the_database(tmp_path, complete):
    wake = load("wake")
    db = tmp_path / "operator.db"
    if complete:
        legacy_database(db)
        with sqlite3.connect(db) as conn:
            conn.execute("UPDATE schema_version SET version=3")
    else:
        with sqlite3.connect(db) as conn:
            conn.executescript("CREATE TABLE schema_version (version INTEGER NOT NULL);"
                               "INSERT INTO schema_version VALUES (3);")
    before = db.read_bytes()
    schema = rows(db, "SELECT name, sql FROM sqlite_master ORDER BY name")

    with pytest.raises(wake.SchemaMismatch, match="schema version 3; this wake speaks 2"):
        wake.open_db(db)

    assert db.read_bytes() == before
    assert rows(db, "SELECT name, sql FROM sqlite_master ORDER BY name") == schema


def test_a_failed_schema_one_rebuild_rolls_back_every_step(tmp_path, monkeypatch):
    wake = load("wake")
    db = legacy_database(tmp_path / "operator.db")
    before = db.read_bytes()
    connect = sqlite3.connect

    def refuse_rename(*args, **kwargs):
        conn = connect(*args, **kwargs)
        conn.set_authorizer(lambda action, *rest: sqlite3.SQLITE_DENY
                            if action == sqlite3.SQLITE_ALTER_TABLE else sqlite3.SQLITE_OK)
        return conn

    # Refuse the last DDL step, after the old events table has been dropped.
    monkeypatch.setattr(wake.sqlite3, "connect", refuse_rename)
    with pytest.raises(sqlite3.DatabaseError):
        wake.open_db(db)
    assert db.read_bytes() == before
    assert rows(db, "SELECT version FROM schema_version") == [(1,)]
    assert not rows(db, "SELECT name FROM sqlite_master WHERE name='events_v2'")


@pytest.mark.parametrize("migrate", [False, True], ids=["fresh", "migrated"])
def test_schema_two_accepts_slugs_but_refuses_empty_and_other_targets(tmp_path, migrate):
    wake = load("wake")
    db = tmp_path / "operator.db"
    if migrate:
        legacy_database(db)
    conn = wake.open_db(db)
    try:
        if not migrate:
            conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES ('fixture', 'ok')")
        for target in ("ergane", "plate-solver", "unknown", "third.repo"):
            conn.execute("INSERT INTO events VALUES (?, 1, 'deadline', 'fixture', ?, ?, '{}', '')",
                         (target, target, target))
        for target in ("", "other", None):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute("INSERT INTO events VALUES ('bad', 1, 'deadline', 'fixture', 'bad', ?, '{}', '')",
                             (target,))
    finally:
        conn.close()
    before = db.read_bytes()
    conn = wake.open_db(db)
    conn.close()
    assert db.read_bytes() == before


class Floor:
    """The 280 recorded runner, with every checkout and store under tmp_path."""

    def __init__(self, root):
        self.root = root
        self.wake = load("wake")
        self.rows = load("rows")
        self.db = root / "ops" / "operator" / "operator.db"
        self.checkout = root / "tools-checkout"
        self.origins = {self.checkout: "https://github.com/o/ergane.git"}
        self.store = root / "verification.db"
        build_store(self.store, escalations={}, questions={})
        self.recorders = []

    def path(self, name, origin):
        path = self.root / name
        path.mkdir(exist_ok=True)
        self.origins[path] = origin
        return path

    def repo(self, slug, checkout, state="active"):
        conn = self.rows.open_rows(self.db)
        try:
            with conn:
                conn.execute("INSERT INTO operator_repos VALUES (?, ?, 'main', ?, ?, 'fixture', NULL)",
                             (slug, str(checkout), state, self.wake.stamp(TAKEN)))
        finally:
            conn.close()

    def identity(self, slug, target):
        """A repository's recorded target, as `rows.py repo --target` records it (289 US5)."""
        conn = self.rows.open_rows(self.db)
        try:
            with conn:
                conn.execute(self.rows.IDENTITY_SCHEMA)
                conn.execute("INSERT INTO repo_identity VALUES (?, NULL, ?, ?, 'fixture')",
                             (slug, str(target), self.wake.stamp(TAKEN)))
        finally:
            conn.close()

    def store_rows(self, **kwargs):
        self.store.unlink()
        build_store(self.store, **kwargs)

    def run(self, **kwargs):
        recorder = floor(origins=[(f"git -C {path} remote get-url origin", origin)
                                  for path, origin in self.origins.items()], **kwargs)
        self.recorders.append(recorder)
        sources = self.wake.CliSources(self.checkout, runner=recorder, store_path=self.store)
        result = self.wake.wake(sources, self.db, TAKEN)
        assert all(is_a_read(argv) for argv, _ in recorder.calls)
        return result


@pytest.fixture
def stage(tmp_path):
    return Floor(tmp_path)


def test_the_next_wake_migrates_schema_one_before_appending_its_record(stage):
    s = stage
    s.db.parent.mkdir(parents=True)
    legacy_database(s.db)
    before_events = rows(s.db, "SELECT * FROM events ORDER BY rowid")
    before_wakes = rows(s.db, "SELECT * FROM wakes ORDER BY wake_id")
    before_columns = rows(s.db, "PRAGMA table_info(events)")

    assert s.run() == 3

    assert rows(s.db, "SELECT version FROM schema_version") == [(2,)]
    assert rows(s.db, "SELECT * FROM events ORDER BY rowid") == before_events
    assert rows(s.db, "PRAGMA table_info(events)") == before_columns
    assert rows(s.db, "SELECT * FROM wakes ORDER BY wake_id")[:2] == before_wakes


def test_epic_events_match_active_origins_and_keep_home_precedence(stage):
    # Since 289 an epic is attributed by its dispatched path against the recorded paths; no origin is read.
    s = stage
    operator_origin = "https://github.com/o/ergane.git"
    home_build = s.path("ergane-build", "https://github.com/o/some-clone.git")
    s.repo("ergane", s.checkout)
    s.identity("ergane", home_build)
    plate = s.path("plate-checkout", operator_origin)  # whatever its origin, a repository's checkout is its own
    s.repo("plate-solver", plate)
    closed = s.path("closed-checkout", "https://github.com/o/closed.git")
    s.repo("closed-repo", closed, "closed")
    unrecorded = s.path("unrecorded", "https://github.com/o/unrecorded.git")
    shared = s.path("shared", "https://github.com/o/shared.git")
    s.repo("shared-a", shared)
    s.repo("shared-b", s.path("shared-b-checkout", "https://github.com/o/shared-b.git"))
    s.identity("shared-b", shared)  # two active repositories record one path; rows.py refuses to, so SQL
    targets = {
        "epic-home": (home_build, "ergane"), "epic-plate": (plate, "plate-solver"),
        "epic-plate-again": (f"{plate}/", "plate-solver"), "epic-closed": (closed, "other"),
        "epic-unrecorded": (unrecorded, "other"), "epic-operator-checkout": (s.checkout, "other"),
        "epic-shared": (shared, "unknown"), "epic-no-path": (None, "unknown"),
    }
    initial = {wf: ("run-1", answer(repo=None if path is None else str(path))) for wf, (path, _) in targets.items()}
    changed = {wf: ("run-1", answer(repo=None if path is None else str(path),
                                    nodes={"us1": node("MERGED", 1, "MERGED", 7)}))
               for wf, (path, _) in targets.items()}

    s.run(epics=initial)
    s.run(epics=changed)

    kept = rows(s.db, "SELECT kind, target, detail FROM events ORDER BY rowid")
    assert [(kind, target, json.loads(detail)["epic"]) for kind, target, detail in kept] == [
        ("node_merged", target, wf) for wf, (_, target) in targets.items() if target != "other"]
    assert counters(s.db) == [("ok", 0, 0), ("ok", 0, 3)]
    assert not [argv for recorder in s.recorders for argv, _ in recorder.calls if argv[0] == "git"]


@pytest.mark.parametrize("target", ["ergane", "plate-solver", "unknown"])
def test_deadline_events_keep_the_deadline_lane_label_for_every_target(stage, target):
    s = stage
    home_build = s.path("ergane-build", "https://github.com/o/some-clone.git")
    s.repo("ergane", s.checkout)
    s.identity("ergane", home_build)
    plate = s.path("plate-checkout", "https://github.com/o/plate-solver.git")
    s.repo("plate-solver", plate)
    epic_path = {"ergane": str(home_build), "plate-solver": str(plate), "unknown": None}[target]
    expiry = (TAKEN + timedelta(minutes=30)).isoformat()
    s.store_rows(escalations={"esc-1": ("12-x", "us1", expiry)},
                 questions={"q-1": ("12-x", "us1", expiry)})

    s.run(epics={"epic-12-x": ("run-1", answer(repo=epic_path))},
          escalations=("esc-1",), questions=("q-1",))

    assert recorded(s.db) == [
        ("deadline", "escalation_pending", "esc-1", target, "start a deadline turn"),
        ("needs_judgment", "question_new", "q-1", target, "start an ordinary turn"),
        ("deadline", "question_near_expiry", "q-1", target, "start a deadline turn")]


def test_ended_epics_use_the_previous_snapshot_origin_and_landing_moves_stay_home(stage):
    s = stage
    plate = s.path("plate-checkout", "https://github.com/o/plate-solver.git")
    s.repo("plate-solver", plate)
    s.run(epics={"epic-12-x": ("run-1", answer(repo=str(plate)))})

    s.run(tip="b" * 40, ended=gone("epic-12-x", "run-1", "WORKFLOW_EXECUTION_STATUS_COMPLETED",
                                  answer(state="COMPLETED", repo=str(plate))))

    assert [(r[1], r[3]) for r in recorded(s.db)] == [
        ("epic_completed", "plate-solver"), ("landing_tip_moved", "ergane")]


def test_without_operator_repos_the_recorded_sources_keep_280_targets_counts_and_events(stage):
    s = stage
    plate = s.path("plate-checkout", "https://github.com/o/plate-solver.git")
    unreadable = s.path("unreadable", RuntimeError("origin unavailable"))
    targets = {"epic-home": s.checkout, "epic-other": plate, "epic-unknown": unreadable}
    s.run(epics={wf: ("run-1", answer(repo=str(path))) for wf, path in targets.items()})
    s.run(epics={wf: ("run-1", answer(repo=str(path), nodes={"us1": node("MERGED", 1, "MERGED", 7)}))
                 for wf, path in targets.items()}, tip="b" * 40)

    assert [(r[1], r[3]) for r in recorded(s.db)] == [
        ("node_merged", "ergane"), ("node_merged", "unknown"), ("landing_tip_moved", "ergane")]
    assert counters(s.db) == [("ok", 0, 0), ("ok", 0, 1)]
    assert not rows(s.db, "SELECT name FROM sqlite_master WHERE name='operator_repos'")


def load_brief(repo="ergane"):
    """The brief also works as isolated source, with no file or sibling imports."""
    namespace = {"__name__": "us4_brief"}
    exec(compile((ROOT / "operator/session-brief.py").read_text(), "<brief source>", "exec"), namespace)
    namespace["REPO"] = repo
    namespace["clock"] = lambda: TAKEN

    def no_live_reads(*args, **kwargs):
        raise AssertionError("the Wake and queue sections must read only their temporary database")

    namespace["run"] = no_live_reads
    return namespace


CONDITIONS = [
    ({"epic": "epic-12-x", "status": "COMPLETED"}, "epic_completed"),
    ({"epic": "epic-12-x", "node": "us1", "state": "MERGED"}, "node_merged"),
    ({"landing_tip_moved": True}, "landing_tip_moved"),
]


def queued_database(stage, repo, when, *, scope_table=True):
    """Decision 9 refuses another repo's queue write, so seed that row with SQL."""
    s = stage
    conn = s.rows.open_rows(s.db)
    try:
        with conn:
            conn.execute("INSERT INTO grants (grant_id, action, scope, source, granted_at, recorded_by, state) "
                         "VALUES ('grant-1', 'observe', 'fixture scope', 'fixture', ?, 'fixture', 'active')",
                         (s.wake.stamp(TAKEN - timedelta(minutes=2)),))
            if repo is not None:
                conn.execute("INSERT INTO repo_scope VALUES ('grant', 'grant-1', ?)", (repo,))
            created = s.wake.stamp(TAKEN - timedelta(minutes=1))
            conn.execute("INSERT INTO queue VALUES ('queue-1', 'grant-1', ?, '[]', '[]', '{}', 'model', "
                         "?, 'pending', ?, 'fixture', ?)",
                         (json.dumps(when), s.wake.stamp(TAKEN + timedelta(hours=1)), created, created))
            if not scope_table:
                conn.execute("DROP TABLE repo_scope")
    finally:
        conn.close()
    conn = s.wake.open_db(s.db)
    conn.close()
    return s.db


def add_event(stage, target, kind="epic_completed", *, at=TAKEN, detail=None, subject="event-1",
              class_="milestone"):
    s = stage
    with sqlite3.connect(s.db) as conn:
        wake_id = conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')",
                               (s.wake.stamp(at),)).lastrowid
        conn.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (s.wake.event_id(kind, subject), wake_id, class_, kind, subject, target,
                      json.dumps({"epic": "epic-12-x", "node": "us1"} if detail is None else detail),
                      s.wake.WOULD[class_]))


@pytest.mark.parametrize("repo,scope_table", [("ergane", True), ("plate-solver", True),
                                            (None, True), (None, False)],
                         ids=["home-scoped", "plate", "unscoped", "legacy"])
@pytest.mark.parametrize("target", ["ergane", "plate-solver", "unknown"])
@pytest.mark.parametrize("when,kind", CONDITIONS[:2], ids=["epic", "node"])
def test_both_due_rules_require_the_grant_repository_or_unknown(stage, repo, scope_table, target, when, kind):
    s = stage
    db = queued_database(s, repo, when, scope_table=scope_table)
    add_event(s, target, kind)
    before = db.read_bytes()
    turns = load("turns")
    brief = load_brief(repo or "ergane")
    expected = {"queue-1"} if target in (repo or "ergane", "unknown") else set()

    assert {row["queue_id"] for row in turns.due_rows(db, TAKEN)} == expected
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        assert brief["pending_due"](conn, TAKEN) == expected
        assert turns.row_repo(conn, "grant", "grant-1") == (repo or "ergane")
        assert turns.row_repo(conn, "queue", "queue-1") == (repo or "ergane")
    body = str(brief["queue_section"](db, TAKEN))
    assert ("queue-1 pending due" in body) == bool(expected)
    assert db.read_bytes() == before


@pytest.mark.parametrize("repo", ["ergane", "plate-solver", None])
def test_the_home_landing_tip_event_never_makes_another_repository_queue_due(stage, repo):
    db = queued_database(stage, repo, {"landing_tip_moved": True})
    add_event(stage, "ergane", "landing_tip_moved")
    expected = {"queue-1"} if repo != "plate-solver" else set()

    assert {row["queue_id"] for row in load("turns").due_rows(db, TAKEN)} == expected
    with sqlite3.connect(db) as conn:
        assert load_brief(repo or "ergane")["pending_due"](conn, TAKEN) == expected


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_both_due_rules_ignore_wrong_repository_events_before_the_eligible_one(stage, repo):
    s = stage
    db = queued_database(s, repo, CONDITIONS[0][0])
    other = "plate-solver" if repo == "ergane" else "ergane"
    add_event(s, other, subject="wrong-repo")
    add_event(s, repo, subject="right-repo")

    due, = load("turns").due_rows(db, TAKEN)
    assert due["queue_id"] == "queue-1" and due["event"]["subject"] == "right-repo"
    with sqlite3.connect(db) as conn:
        assert load_brief(repo)["pending_due"](conn, TAKEN) == {"queue-1"}


@pytest.mark.parametrize("target", ["ergane", "plate-solver", "unknown"])
@pytest.mark.parametrize("detail,at", [({"epic": "epic-other"}, TAKEN),
                                      ({"epic": "epic-12-x"}, TAKEN - timedelta(minutes=1))],
                         ids=["different-epic", "not-after-creation"])
def test_unknown_does_not_bypass_the_due_condition_or_event_time(stage, target, detail, at):
    s = stage
    db = queued_database(s, "plate-solver", CONDITIONS[0][0])
    add_event(s, target, detail=detail, at=at)

    assert load("turns").due_rows(db, TAKEN) == []
    with sqlite3.connect(db) as conn:
        assert load_brief("plate-solver")["pending_due"](conn, TAKEN) == set()


def test_row_repo_reads_work_scope_and_defaults_missing_scope_to_home(stage):
    conn = stage.rows.open_rows(stage.db)
    try:
        with conn:
            conn.execute("INSERT INTO repo_scope VALUES ('work', 'work-1', 'plate-solver')")
        turns = load("turns")
        assert turns.row_repo(conn, "work", "work-1") == "plate-solver"
        assert turns.row_repo(conn, "work", "unscoped") == "ergane"
    finally:
        conn.close()


@pytest.mark.parametrize("repo,counts,total", [
    ("ergane", "milestone 3, deadline 6, needs_judgment 6", 13),
    ("plate-solver", "milestone 2, deadline 5, needs_judgment 8", 14),
])
def test_wake_section_filters_counts_newest_events_and_overflow_by_repository(stage, repo, counts, total):
    s = stage
    conn = s.wake.open_db(s.db)
    conn.close()
    for target in ("ergane", "plate-solver"):
        add_event(s, target, "old", subject=f"old-{target}", class_="deadline",
                  at=TAKEN - timedelta(hours=25))
    # Other repositories' newer events must not consume the five listed slots.
    targets = ("unknown", repo, "plate-solver" if repo == "ergane" else "ergane")
    amounts = {"ergane": (2, 4, 5), "plate-solver": (1, 3, 7), "unknown": (1, 2, 1)}
    expected_events = []
    for target in targets:
        for class_, count in zip(("milestone", "deadline", "needs_judgment"), amounts[target]):
            for i in range(count):
                subject = f"{target}-{class_}-{i}"
                add_event(s, target, "fixture", class_=class_, subject=subject)
                if target in (repo, "unknown") and class_ != "milestone":
                    expected_events.append(
                        f"- {class_} fixture {subject}: would {s.wake.WOULD[class_]}")
    brief = load_brief(repo)
    before = s.db.read_bytes()
    with sqlite3.connect(s.db.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        lines = brief["wake_lines"](conn, s.wake.stamp(TAKEN), "ok", TAKEN)
    assert f"Last 24 h: {counts}." in lines
    assert [line for line in lines if line.startswith("- ")] == list(reversed(expected_events))[:5]

    text = brief["wake_daemon"](s.db, TAKEN)
    listed = [line for line in text.splitlines() if line.startswith("- ")]
    assert 0 < len(listed) <= 5
    assert listed == list(reversed(expected_events))[:len(listed)]
    assert f"Last 24 h: {counts}." in text
    assert int(re.search(r"\+ (\d+) more events;", text)[1]) + len(listed) == total
    assert len(text) <= brief["WAKE_MAX_CHARS"]
    assert s.db.read_bytes() == before


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_wake_section_without_a_target_column_remains_unfiltered(tmp_path, repo):
    path = tmp_path / "old-fixture.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE wakes (wake_id INTEGER PRIMARY KEY, taken_at TEXT, outcome TEXT);"
                           "CREATE TABLE events (wake_id INTEGER, class TEXT, kind TEXT, subject TEXT, would TEXT);")
        conn.execute("INSERT INTO wakes VALUES (1, ?, 'ok')", (load("wake").stamp(TAKEN),))
        conn.executemany("INSERT INTO events VALUES (1, 'deadline', 'fixture', ?, 'start a deadline turn')",
                         [(f"fixture-{i}",) for i in range(8)])
    before = path.read_bytes()

    text = load_brief(repo)["wake_daemon"](path, TAKEN)

    assert "Last 24 h: milestone 0, deadline 8, needs_judgment 0." in text
    listed = [line for line in text.splitlines() if line.startswith("- ")]
    assert listed[0].startswith("- deadline fixture fixture-7:")
    assert int(re.search(r"\+ (\d+) more events;", text)[1]) + len(listed) == 8
    assert path.read_bytes() == before

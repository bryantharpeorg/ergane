"""US3: every operator brief reads complete sections from the shared rows."""

import ast
import importlib.util
import io
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BRIEF = REPO / "operator" / "session-brief.py"
NOW = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)
SECTIONS = ("asks_section", "grants_section", "queue_section", "work_section")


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
    # Since 285, every open ask is shown, with a full count.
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

    assert header == "14 open, oldest first."
    assert len(header) <= 48
    assert len(lines) == 14
    assert lines == [
        (f"- ask-{i:02} ({24 - i} h old): " + "a long question " * 12)[:120]
        for i in range(len(lines))
    ]
    assert all(len(line) == 120 for line in lines)
    assert "answered" not in body


def test_main_lists_the_four_sections_after_bounds_and_before_peer_drops():
    source = BRIEF.read_text()
    main = next(node for node in ast.parse(source).body if getattr(node, "name", "") == "main")
    text = ast.get_source_segment(source, main)
    positions = [text.index(fragment) for fragment in (
        'section(f"Bounds',
        'section("Open asks", asks_section)',
        'section("Grants", grants_section)',
        'section("Queued actions", queue_section)',
        'section("Work in progress", work_section)',
        'section("Peer drops',
    )]
    assert positions == sorted(positions)
    assert 'section("Open asks (packet)", packet_asks)' not in text


@pytest.mark.parametrize("seconds, expected", [
    (0, "0 min"), (59, "0 min"), (119, "1 min"), (3599, "59 min"),
    (3600, "1 h"), (172799, "47 h"), (172800, "2 d"), (345599, "3 d"),
])
def test_ages_round_down_at_the_hour_and_two_day_boundaries(rig, seconds, expected):
    brief, _ = rig
    assert brief.ago(seconds) == expected


def grant(conn, grant_id, *, hours=0, action=None, scope="only the named work",
          state="active", closed_at=None, successor=None):
    conn.execute(
        "INSERT INTO grants (grant_id, action, scope, source, granted_at, recorded_by, state, "
        "closed_at, superseded_by) VALUES (?, ?, ?, 'Bryan said so', ?, 'Bryan', ?, ?, ?)",
        (grant_id, action or grant_id, scope, stamp(hours), state, closed_at, successor),
    )


def test_grants_lead_with_recent_changes_then_count_the_newest_active_rows(rig):
    # Since 285, only active grants show, each with its age.
    brief, db = rig
    scope = "a deliberately long scope " * 10
    with sqlite3.connect(db) as conn:
        for i in reversed(range(9)):
            grant(conn, f"grant-{i}", hours=i, action=f"action-{i}" if i else None, scope=scope)
        grant(conn, "old", state="superseded", closed_at=stamp(2), successor="grant-0")
        grant(conn, "recent-revoke", state="revoked", closed_at=stamp(3))
        grant(conn, "old-revoke", state="revoked", closed_at=stamp(72))
        grant(conn, "spent", state="spent", closed_at=stamp(1))
        grant(conn, "future-change", state="revoked", closed_at=stamp(-1))

    body = brief.grants_section(db, NOW)
    header, *lines = body.splitlines()

    assert header == "9 active, newest first."
    assert len(lines) == 9
    assert lines == [
        (f"- grant-{i} ({str(i) + ' h' if i else '0 min'} old): "
         + (f"action-{i}: " if i else "") + scope)[:140]
        for i in range(9)
    ]
    assert all(len(line) == 140 for line in lines)
    assert not any(text in body for text in ("CHANGED", "- old ", "recent-revoke", "old-revoke", "spent", "future-change"))


def test_grant_changes_alone_cannot_displace_the_count_or_break_the_limit(rig):
    # Since 285, closed grants never displace an active grant.
    brief, db = rig
    with sqlite3.connect(db) as conn:
        grant(conn, "active")
        for i in reversed(range(30)):
            grant(conn, f"revoke-{i:02}", state="revoked", closed_at=stamp(i / 2))

    body = brief.grants_section(db, NOW)
    assert body == "1 active, newest first.\n- active (0 min old): only the named work"
    assert "revoke-" not in body


def queued(conn, queue_id, *, expires, state="pending", grant_id="grant", condition='{"ready":true}',
           holder=None, lease=None):
    conn.execute(
        "INSERT INTO queue (queue_id, grant_id, when_json, requires, run, env, mode, expires_at, "
        "state, created_at, created_by, updated_at) VALUES (?, ?, ?, '[]', '[\"never-run\"]', '{}', "
        "'direct', ?, ?, ?, 'Bryan', ?)",
        (queue_id, grant_id, condition, expires, state, stamp(), stamp()),
    )
    if holder:
        conn.execute(
            "INSERT INTO claims (event_id, claimed_by, claimed_at, lease_until, holder_host) "
            "VALUES (?, ?, ?, ?, 'this-test')", (queue_id, holder, stamp(), lease),
        )


def test_queue_keeps_holder_lease_and_past_expiry_before_a_long_condition(rig):
    # Since 285, the full count replaces the shown count; labels stay intact.
    brief, db = rig
    queue_id, grant_id, holder = "q" * 15, "g" * 27, "h" * 15
    condition = json.dumps({"ready": "x" * 75}, sort_keys=True, separators=(",", ":"))
    assert len(condition) == 87
    with sqlite3.connect(db) as conn:
        grant(conn, grant_id)
        queued(conn, "later", expires=stamp(-2), grant_id=grant_id, condition=condition)
        queued(conn, queue_id, state="claimed", expires=stamp(1), grant_id=grant_id,
               condition=condition, holder=holder, lease=stamp(-1))
        queued(conn, "sooner", expires=stamp(-1), grant_id=grant_id, condition=condition)
        for state in ("done", "failed", "expired"):
            queued(conn, f"finished-{state}", expires=stamp(2), state=state, grant_id=grant_id)

    body = brief.queue_section(db, NOW)
    header, claimed, sooner, later = body.splitlines()

    assert header == "3 pending or claimed, soonest expiry first."
    assert claimed == (
        f"- {queue_id} claimed PAST EXPIRY held by {holder} until 1:00 PM CST Dec 8 "
        f"(grant {grant_id}) expires 11:00 AM CST Dec 8"
    )
    # Less than twenty characters remain for the condition: all labels survive.
    assert " when " not in claimed
    for line, queue_id, hour in ((sooner, "sooner", "1:00"), (later, "later", "2:00")):
        assert line == (f"- {queue_id} pending (grant {grant_id}) expires {hour} PM CST Dec 8 "
                        f"when {condition}")[:170]
        assert "PAST EXPIRY" not in line and "held by" not in line
    assert all(len(line) <= 170 for line in (claimed, sooner, later))
    assert "finished-" not in body


def test_queue_body_drops_the_latest_expiries_and_rebuilds_the_count(rig):
    # Since 285, every pending row is shown in expiry order.
    brief, db = rig
    with sqlite3.connect(db) as conn:
        grant(conn, "grant")
        for i in reversed(range(8)):
            queued(conn, f"queue-{i}", expires=stamp(-i), condition=json.dumps({"ready": "x" * 200}))

    body = brief.queue_section(db, NOW)
    header, *lines = body.splitlines()

    assert header == "8 pending or claimed, soonest expiry first."
    assert len(lines) == 8
    assert [line.split()[1] for line in lines] == [f"queue-{i}" for i in range(len(lines))]
    assert all(len(line) == 170 for line in lines)
    assert "PAST EXPIRY" not in lines[0]  # exactly now is not before now


def test_queue_cuts_labels_at_170_only_when_labels_alone_are_too_long(rig):
    # Since 285, the full count replaces the shown count; long labels still cut at 170.
    brief, db = rig
    with sqlite3.connect(db) as conn:
        grant(conn, "g" * 64)
        queued(conn, "q" * 64, expires=stamp(1), state="claimed", grant_id="g" * 64,
               holder="h" * 64, lease=stamp(-1))

    header, line = brief.queue_section(db, NOW).splitlines()

    assert header == "1 pending or claimed, soonest expiry first."
    assert line == (f"- {'q' * 64} claimed PAST EXPIRY held by {'h' * 64} until 1:00 PM CST Dec 8 "
                    f"(grant {'g' * 64}) expires 11:00 AM CST Dec 8")[:170]
    assert len(line) == 170
    assert " when " not in line


@pytest.mark.parametrize("count", [3, 8])
def test_work_shows_latest_open_rows_with_the_next_step_before_location(rig, count):
    # Since 285, every open work row is shown, latest first.
    brief, db = rig
    location = "branch/" + "w" * 200
    with sqlite3.connect(db) as conn:
        conn.executemany(
            "INSERT INTO work VALUES (?, 'verify rows', ?, 'run the focused checks', ?, ?, 'Bryan')",
            [(f"work-{i}", location, "open", stamp(i + 0.5)) for i in reversed(range(count))]
            + [("finished", "elsewhere", "done", stamp())],
        )

    body = brief.work_section(db, NOW)
    header, *lines = body.splitlines()

    assert header == f"{count} open, latest first."
    assert len(lines) == count
    assert lines == [
        (f"- work-{i} ({'30 min' if i == 0 else str(i) + ' h'} ago, Bryan): "
         f"verify rows; next: run the focused checks @ {location}")[:200]
        for i in range(len(lines))
    ]
    assert all(len(line) == 200 for line in lines)
    assert "finished" not in body


def test_short_work_line_keeps_the_whole_form(rig):
    # Since 285, the fixture is safely under the stale threshold.
    brief, db = rig
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO work VALUES ('review', 'review rows', '#959', 'land', 'open', ?, 'Bryan')",
                     (stamp(48),))
    assert brief.work_section(db, NOW) == (
        "1 open, latest first.\n- review (2 d ago, Bryan): review rows; next: land @ #959"
    )


def files_under(path):
    return {p.relative_to(path): (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
            for p in path.rglob("*")}


@pytest.mark.parametrize("missing", [True, False], ids=["no-database", "no-asks-table"])
def test_before_import_only_asks_fall_back_to_the_packet_and_nothing_is_written(rig, tmp_path, monkeypatch, missing):
    # Since 285, missing rows never read the packet.
    brief, db = rig
    if missing:
        db = tmp_path / "not-created" / "operator.db"
    else:
        with sqlite3.connect(db) as conn:
            conn.execute("DROP TABLE asks")
            conn.execute("CREATE TABLE wakes (wake_id INTEGER PRIMARY KEY, outcome TEXT)")
            conn.execute("INSERT INTO wakes VALUES (1, 'ok')")
    packet = tmp_path / "packet.json"
    packet.write_text(json.dumps({
        "generated_at": stamp(),
        "pending_decision": {"for": "Bryan", "question": "Land it?"},
        "authorizations": {"approval_required": [{"action": "land", "scope": "#959 only"}]},
    }))
    monkeypatch.setattr(brief, "WAKE_DB", db)
    read_text = Path.read_text

    def no_packet_read(path, *args, **kwargs):
        if path == packet:
            pytest.fail("the brief read the frozen packet")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", no_packet_read)
    before = files_under(tmp_path)

    for name in SECTIONS:
        assert getattr(brief, name)(now=NOW) == "no rows yet"

    assert files_under(tmp_path) == before
    if missing:
        assert not db.parent.exists()


def test_an_existing_empty_asks_table_ends_the_packet_fallback(rig, monkeypatch):
    # Since 285, empty tables give zero counts without any packet fallback.
    brief, db = rig

    assert brief.asks_section(db, NOW) == "0 open, oldest first."
    assert brief.grants_section(db, NOW) == "0 active, newest first."
    assert brief.queue_section(db, NOW) == "none pending"
    assert brief.work_section(db, NOW) == "0 open, latest first."


@pytest.mark.parametrize("name", SECTIONS)
def test_each_reader_defaults_to_wake_db_and_opens_it_read_only(rig, tmp_path, monkeypatch, name):
    brief, original = rig
    # URI punctuation must remain part of the file name, not become URI options.
    db = original.with_name("rows ?# read-only.db")
    original.rename(db)
    db.chmod(0o444)
    monkeypatch.setattr(brief, "WAKE_DB", db)
    before = files_under(tmp_path)
    opened = []
    connect = sqlite3.connect

    def checked_connect(database, **kwargs):
        opened.append((database, kwargs))
        conn = connect(database, **kwargs)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE forbidden_write (x)")
        return conn

    monkeypatch.setattr(brief.sqlite3, "connect", checked_connect)
    getattr(brief, name)(now=NOW)

    assert opened
    assert all(uri.startswith("file:") and uri.endswith("?mode=ro") and kwargs.get("uri")
               for uri, kwargs in opened)
    assert files_under(tmp_path) == before
    # Since 285, every injected string stays under the hook limit.
    assert brief.INJECT_LIMIT_CHARS == 9500
    assert brief.HOOK_LIMIT_CHARS == 10000


def test_the_landed_source_can_build_the_sections_without_a_file(rig, tmp_path, monkeypatch, capsys):
    # Since 285, main uses a fixed clock and the full row counts.
    _, db = rig
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO asks (ask_id, question, asked_by, asked_at, state) "
                     "VALUES ('land', 'Land #959?', 'Bryan', ?, 'open')", (stamp(),))
    namespace = {"__name__": "landed_brief"}
    exec(compile(BRIEF.read_text(), "<landed brief>", "exec"), namespace)
    assert "__file__" not in namespace
    namespace["clock"] = lambda: NOW
    # Every external source is stubbed: this test reads only its temporary rows.
    for name in ("seat", "floor", "wake_daemon", "bounds", "peer_drops", "pull_requests",
                 "findings", "specs"):
        namespace[name] = lambda *args: "fixture source"
    monkeypatch.setattr(sys, "argv", ["-c", "--text", "--checkout", str(tmp_path)])
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))

    assert namespace["main"]() == 0

    output = capsys.readouterr().out
    assert "- land (" in output and "): Land #959?" in output
    assert "## Open asks\n1 open, oldest first." in output
    assert "## Grants\n0 active, newest first." in output
    assert "## Queued actions\nnone pending" in output
    assert "## Work in progress\n0 open, latest first." in output
    assert len(output) < 12000


def test_readme_describes_rows_the_operator_import_and_the_remaining_seat_check():
    readme = (REPO / "operator" / "README.md").read_text()
    assert "- `rows.py`" in readme.split("## What stays outside git")[0]
    outside = readme.split("## What stays outside git\n", 1)[1].split("\n## ", 1)[0]
    assert "operator.db" in outside
    rows = readme.split("## Rows\n", 1)[1].split("\n## ", 1)[0]
    for sentence in (
        "`rows.py` is the only writer of the asks, grants, queue, work and claims rows in `operator.db`.",
        "Importing the packet is an Operator step, run once on Bryan's word.",
        "Once the rows exist, the brief no longer reads the packet's asks.",
        "There is no seat: every operator session acts within the bounds.",
    ):
        assert sentence in rows
    assert "The seat check still reads the packet's `ownership`" not in rows
    for verb in ("ask", "answer", "grant", "close-grant", "work", "close-work", "import-packet",
                 "queue", "claim", "finish"):
        assert f"`{verb}`" in rows
    assert 'python3 -I -c "$(git show origin/ergane-buildout:operator/rows.py)" ask --id … --question … --by …' in rows

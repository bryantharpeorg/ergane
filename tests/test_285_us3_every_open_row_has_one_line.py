"""US3: complete open-row sections, counted live summaries and hook membership."""

import ast
import io
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


REPO = Path(__file__).resolve().parents[1]
BRIEF = REPO / "operator" / "session-brief.py"
NOW = datetime(2026, 12, 10, 18, tzinfo=timezone.utc)
ROW_SECTIONS = ("asks_section", "grants_section", "queue_section", "work_section")
LIVE_SECTIONS = ("floor", "wake_daemon", "bounds", "peer_drops", "pull_requests", "findings", "specs")


def stamp(minutes=0):
    return (NOW - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture(autouse=True)
def private_environment(tmp_path, monkeypatch):
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)


def load_brief(tmp_path):
    """The one loader also isolates the folder/process seams of later stories."""
    namespace = {"__name__": "landed_brief_285_us3"}
    exec(compile(BRIEF.read_text(), "<landed brief>", "exec"), namespace)
    fallback = tmp_path / "tmp"
    fallback.mkdir(mode=0o700, exist_ok=True)
    checkout = tmp_path / "checkout"
    checkout.mkdir(exist_ok=True)
    namespace.update(BRIEF_FALLBACK_ROOT=fallback, session_process=lambda: None,
                     clock=lambda: NOW, CHECKOUT=checkout)
    namespace["live_sources"] = {name: namespace[name] for name in LIVE_SECTIONS}
    for name in LIVE_SECTIONS:
        namespace[name] = lambda: "fixture source"

    def no_live_read(*args, **kwargs):
        pytest.fail("a live command was attempted")

    namespace["run"] = no_live_read
    return namespace


@pytest.fixture
def brief(tmp_path):
    return load_brief(tmp_path)


@pytest.fixture
def db(brief):
    # SQL only: no commands, migration or access to the operator's real file.
    tree = ast.parse((REPO / "operator" / "rows.py").read_text())
    schema = next(ast.literal_eval(node.value) for node in tree.body
                  if isinstance(node, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == "ROWS_SCHEMA" for t in node.targets))
    path = brief["WAKE_DB"]
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(schema)
    return path


def test_all_forty_open_asks_have_a_line_oldest_first(brief, db):
    with sqlite3.connect(db) as conn:
        conn.executemany(
            "INSERT INTO asks (ask_id, question, asked_by, asked_at, state) "
            "VALUES (?, ?, 'Bryan', ?, ?)",
            [(f"ask-{i:02}", "q" * 200, stamp(120 - i), "open") for i in reversed(range(40))]
            + [(f"answered-{i}", "finished", stamp(10), state)
               for i, state in enumerate(("granted", "declined"))],
        )
    body = brief["asks_section"](db)
    header, *lines = body.splitlines()
    assert header == "40 open, oldest first."
    assert lines == [(f"- ask-{i:02} ({'2 h' if i == 0 else '1 h'} old): " + "q" * 200)[:120]
                     for i in range(40)]
    assert "answered-" not in body


def seed_grants(conn):
    for i in reversed(range(9)):
        conn.execute(
            "INSERT INTO grants (grant_id, action, scope, source, granted_at, recorded_by, state) "
            "VALUES (?, ?, ?, 'Bryan said so', ?, 'Bryan', 'active')",
            (f"grant-{i}", f"action-{i}" if i else "grant-0", "scope " * 40, stamp(30 + i)),
        )
    for state in ("superseded", "revoked", "spent"):
        conn.execute(
            "INSERT INTO grants (grant_id, action, scope, source, granted_at, recorded_by, state, closed_at) "
            "VALUES (?, 'finished', 'finished', 'Bryan said so', ?, 'Bryan', ?, ?)",
            (f"finished-{state}", stamp(50), state, stamp(10)),
        )


def test_all_nine_active_grants_have_ages_and_closed_grants_never_show(brief, db):
    with sqlite3.connect(db) as conn:
        seed_grants(conn)
    body = brief["grants_section"](db)
    header, *lines = body.splitlines()
    assert header == "9 active, newest first."
    assert lines == [(f"- grant-{i} ({30 + i} min old): "
                      + (f"action-{i}: " if i else "") + "scope " * 40)[:140]
                     for i in range(9)]
    assert "finished-" not in body and "CHANGED" not in body


def test_all_eight_open_work_rows_keep_their_line_form_latest_first(brief, db):
    with sqlite3.connect(db) as conn:
        conn.executemany(
            "INSERT INTO work (work_id, what, location, next_step, state, touched_at, touched_by) "
            "VALUES (?, 'verify', ?, 'focused checks', ?, ?, 'Bryan')",
            [(f"work-{i}", "branch/" + "w" * 200, "open", stamp(10 + i)) for i in reversed(range(8))]
            + [(f"finished-{state}", "elsewhere", state, stamp(5)) for state in ("done", "dropped")],
        )
    body = brief["work_section"](db)
    header, *lines = body.splitlines()
    assert header == "8 open, latest first."
    assert lines == [(f"- work-{i} ({10 + i} min ago, Bryan): verify; next: focused checks @ branch/"
                      + "w" * 200)[:200] for i in range(8)]
    assert "finished-" not in body


def test_all_pending_and_claimed_queue_rows_survive_in_expiry_order(brief, db):
    with sqlite3.connect(db) as conn:
        seed_grants(conn)
        for i, state in enumerate(["claimed", *(["pending"] * 7), "done", "failed", "expired"]):
            conn.execute(
                "INSERT INTO queue (queue_id, grant_id, when_json, requires, run, env, mode, "
                "expires_at, state, created_at, created_by, updated_at) "
                "VALUES (?, 'grant-0', ?, '[]', '[\"never-run\"]', '{}', 'direct', ?, ?, ?, 'Bryan', ?)",
                (f"queue-{i}", json.dumps({"ready": "x" * 200}), stamp(1 - i), state, stamp(20), stamp(10)),
            )
        conn.execute(
            "INSERT INTO claims (event_id, claimed_by, claimed_at, lease_until, holder_host) "
            "VALUES ('queue-0', 'fixture', ?, ?, 'test-host')", (stamp(2), stamp(-5)),
        )
    body = brief["queue_section"](db)
    header, *lines = body.splitlines()
    assert header == "8 pending or claimed, soonest expiry first."
    assert [line.split()[1] for line in lines] == [f"queue-{i}" for i in range(8)]
    assert "claimed PAST EXPIRY held by fixture until" in lines[0]
    assert all(len(line) <= 170 and "(grant grant-0) expires" in line for line in lines)
    assert all(" when " in line for line in lines)
    assert not any(f"queue-{i}" in body for i in (8, 9, 10))


def test_rows_carry_full_short_and_tiny_views_without_shortening_the_text(brief, db):
    with sqlite3.connect(db) as conn:
        seed_grants(conn)
    body = brief["grants_section"](db)
    assert isinstance(body, str) and isinstance(body, brief["Rows"])
    assert body.count_line == body.splitlines()[0]
    assert [row.full for row in body.items] == body.splitlines()[1:]
    for row in body.items:
        assert row.short == row.full[:79] + "…" and len(row.short) == 80
        assert row.tiny == f"- {row.id}"
        assert row.flag == ""
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO asks (ask_id, question, asked_by, asked_at, state) "
                     "VALUES ('short', 'Question?', 'Bryan', ?, 'open')", (stamp(5),))
    row = brief["asks_section"](db).items[0]
    assert row.short == row.full
    assert brief["Item"]("id", "full", "short", "tiny").flag == ""


def snapshot(root):
    return {p.relative_to(root): (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
            for p in root.rglob("*")}


def invoke_main(brief, monkeypatch, capsys, hook, text=False):
    argv = ["-c", "--checkout", str(brief["CHECKOUT"])]
    if text:
        argv.append("--text")
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(hook)))
    assert brief["main"]() == 0
    return capsys.readouterr().out


@pytest.mark.parametrize("missing", [True, False], ids=["no-database", "no-asks-table"])
def test_missing_rows_never_read_the_packet_or_away_log_or_change_a_file(
    brief, tmp_path, monkeypatch, capsys, missing,
):
    path = brief["WAKE_DB"]
    path.parent.mkdir(parents=True)
    if not missing:
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE unrelated (value TEXT)")
            conn.execute("INSERT INTO unrelated VALUES ('leave alone')")
    packet = path.parent / "operator-packet.json"
    packet.write_text('{"pending_decision":{"question":"frozen question"}}')
    log = brief["OPS"] / "away-log.md"
    log.write_text("- 2026-12-10 never read this\n")
    original = Path.open

    def guarded_open(path, *args, **kwargs):
        if path in (packet, log):
            pytest.fail("a frozen source was read")
        return original(path, *args, **kwargs)

    before = snapshot(tmp_path)
    with monkeypatch.context() as guard:
        guard.setattr(Path, "open", guarded_open)
        for name in ROW_SECTIONS:
            assert brief[name]() == "no rows yet"
        output = invoke_main(brief, monkeypatch, capsys, {}, text=True)
    for title in ("Open asks", "Grants", "Queued actions", "Work in progress"):
        assert f"## {title}\nno rows yet" in output
    assert "frozen question" not in output and "## Away-log" not in output
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("name", ROW_SECTIONS)
def test_every_row_section_uses_one_read_only_connection(brief, db, monkeypatch, name):
    with sqlite3.connect(db) as conn:
        seed_grants(conn)
    original = sqlite3.connect
    opened = []
    before = db.read_bytes(), db.stat().st_mtime_ns

    def connect(database, **kwargs):
        opened.append(database)
        assert database == db.resolve().as_uri() + "?mode=ro" and kwargs["uri"]
        conn = original(database, **kwargs)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE forbidden (x)")
        return conn

    monkeypatch.setattr(sqlite3, "connect", connect)
    brief[name]()
    assert len(opened) == 1
    assert (db.read_bytes(), db.stat().st_mtime_ns) == before


def test_main_builds_a_brief_with_rows_stamped_from_the_real_clock(brief, db, monkeypatch, capsys):
    now = datetime.now(timezone.utc)
    brief["clock"] = lambda: now
    with sqlite3.connect(db) as conn:
        conn.execute("INSERT INTO asks (ask_id, question, asked_by, asked_at, state) "
                     "VALUES ('fresh', 'A current question?', 'Bryan', ?, 'open')",
                     ((now - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),))
    output = invoke_main(brief, monkeypatch, capsys,
                         {"cwd": str(brief["CHECKOUT"]), "hook_event_name": "SessionStart"})
    context = json.loads(output)["hookSpecificOutput"]["additionalContext"]
    assert "- fresh (5 min old): A current question?" in context
    for title in ("Operators", "Floor", "Open asks", "Grants", "Queued actions", "Work in progress"):
        assert f"## {title}\n" in context
    assert "## Open asks\n1 open, oldest first." in context
    assert "## Grants\n0 active, newest first." in context
    assert "## Queued actions\nnone pending" in context
    assert "## Work in progress\n0 open, latest first." in context


@pytest.mark.parametrize("cwd,event,project,expected", [
    ("checkout", False, None, True), ("checkout", True, None, True),
    ("checkout/operator", True, "checkout", True),
    ("worktree", True, "checkout", True),
    ("checkout/operator", False, "checkout", False),
    ("worktree", False, "checkout", False),
    ("worktree", True, None, False), ("worktree", True, "wrong", False),
    ("checkout/operator", True, "checkout/operator", False),
])
def test_membership_requires_the_checkout_or_an_explicit_project_hook(
    brief, tmp_path, monkeypatch, capsys, cwd, event, project, expected,
):
    if project is None:
        monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    else:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path / project))
    hook = {"cwd": str(tmp_path / cwd), "source": "startup"}
    if event:
        hook["hook_event_name"] = "SessionStart"
    output = invoke_main(brief, monkeypatch, capsys, hook)
    assert bool(output) == expected
    if expected:
        parsed = json.loads(output)
        assert parsed["hookSpecificOutput"]["hookEventName"] == "SessionStart"
        assert "# Ergane operator brief" in parsed["hookSpecificOutput"]["additionalContext"]


def test_membership_resolves_paths_and_defaults_to_the_working_directory(brief, tmp_path, monkeypatch):
    alias = tmp_path / "checkout-alias"
    alias.symlink_to(brief["CHECKOUT"], target_is_directory=True)
    assert brief["member"]({"cwd": str(alias)})
    monkeypatch.chdir(brief["CHECKOUT"])
    assert brief["member"]({})


@pytest.mark.parametrize("escalations,workflows", [(0, 0), (12, 15), (0, 1000), (10, 990)])
def test_floor_counts_every_listed_workflow_and_marks_the_listing_limit(brief, escalations, workflows):
    running = [
        {"type": {"name": kind}, "execution": {"workflowId": f"{kind}-{i}"}, "startTime": stamp(5)}
        for kind, count in (("EscalationWorkflow", escalations), ("EpicWorkflow", workflows))
        for i in range(count)
    ]
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        if argv[1:3] == ["workflow", "list"]:
            assert argv[argv.index("--limit") + 1] == "1000"
            assert kwargs["env_script"]
            return json.dumps(running)
        if argv[0] == "systemctl":
            return ""
        if argv[:2] == ["gh", "api"]:
            return "abcdef123456"
        if argv[:2] == ["git", "branch"]:
            return "fixture-branch"
        if argv[:2] == ["git", "rev-parse"]:
            return "abcdef12"
        if argv[:2] == ["git", "status"]:
            return ""
        pytest.fail(f"unexpected command: {argv}")

    brief["run"] = run
    body = brief["live_sources"]["floor"]()
    count = "1000+" if len(running) == 1000 else str(len(running))
    assert f"{count} total including escalations" in body
    workflow_count = "1000+" if workflows == 1000 else str(workflows)
    assert f"- Running workflows: {workflow_count}" in body
    if escalations > 10:
        assert f"showing 10 of {escalations}" in body
    if workflows > 12:
        assert f"showing 12 of {workflow_count}" in body
    assert sum(line.startswith("  - EscalationWorkflow-") for line in body.splitlines()) == min(escalations, 10)
    assert sum(line.startswith("  - EpicWorkflow ") for line in body.splitlines()) == min(workflows, 12)
    assert ('- All running workflows: eval "$(scripts/ergane-env.sh)" && '
            '~/.temporalio/bin/temporal workflow list --namespace factory '
            '--query "ExecutionStatus=\'Running\'"') in body
    assert sum(argv[1:3] == ["workflow", "list"] for argv, _ in calls) == 1


@pytest.mark.parametrize("count", [0, 20, 1000])
def test_prs_count_all_open_rows_and_mark_the_listing_limit(brief, count):
    prs = [{"number": i, "title": f"PR {i}", "isDraft": False, "mergeStateStatus": "CLEAN",
            "updatedAt": stamp(10 + i), "isCrossRepository": False} for i in range(count)]

    def run(argv, **kwargs):
        assert argv[:4] == ["gh", "pr", "list", "--state"]
        assert argv[4] == "open" and argv[argv.index("--limit") + 1] == "1000"
        return json.dumps(prs)

    brief["run"] = run
    body = brief["live_sources"]["pull_requests"]()
    number = "1000+" if count == 1000 else str(count)
    assert body.splitlines()[0] == (
        f"{number} open; all: gh pr list --state open --limit 1000 "
        "--json number,title,isCrossRepository "
        "--jq '.[]|select(.isCrossRepository==false)|[.number,.title]|@tsv'. "
        "Touched in the last 30 days, newest first:"
    )
    assert len(body.splitlines()[1:]) == min(count, 10)
    if count:
        assert body.splitlines()[1].startswith("- #0 ")


@pytest.mark.parametrize("empty", [False, True])
def test_findings_count_all_open_findings_and_give_the_complete_command(brief, empty):
    raw = "KEY SEVERITY STATE RECURRENCES AGE\n"
    if not empty:
        raw += "\n".join([f"finding-{i} warning open {i + 1} 1h" for i in range(9)]
                         + ["finished warning closed 99 1h"])

    def run(argv, **kwargs):
        assert argv == ["uv", "run", "--quiet", "ergane", "findings", "list"]
        assert kwargs["env_script"]
        return raw

    brief["run"] = run
    body = brief["live_sources"]["findings"]()
    assert body.startswith(f"{0 if empty else 9} open:")
    assert body.splitlines()[0].endswith(
        '; all: eval "$(scripts/ergane-env.sh)" && uv run ergane findings list')
    assert len(body.splitlines()[1:]) == (0 if empty else 6)
    assert "finished" not in body


@pytest.mark.parametrize("empty", [False, True])
def test_specs_count_every_state_and_name_the_draft_total_and_command(brief, empty):
    raw = "" if empty else "\n".join(
        [f"{i:03}-feature draft" for i in range(1, 20)]
        + [f"{i:03}-feature ready" for i in range(20, 23)]
        + [f"{i:03}-feature landed" for i in range(23, 28)])

    def run(argv, **kwargs):
        assert argv == ["uv", "run", "--quiet", "ergane", "spec", "list", "specs"]
        assert kwargs["env_script"]
        return raw

    brief["run"] = run
    body = brief["live_sources"]["specs"]()
    assert body.splitlines()[0].endswith(
        '; all: eval "$(scripts/ergane-env.sh)" && uv run ergane spec list specs')
    if empty:
        assert body.startswith("Counts: 0;")
    else:
        assert "19 draft, 5 landed, 3 ready" in body.splitlines()[0]
        assert "Draft, the last 15 of 19: " + " ".join(f"{i:03}" for i in range(5, 20)) in body
        assert "Ready (the roadmap dispatches these on its own if it runs): 020 021 022" in body


@pytest.mark.parametrize("count", [0, 12])
def test_peer_drops_count_all_recent_matching_files_and_give_the_folder_command(brief, count):
    folder = brief["PEER_DROPS"]
    folder.mkdir(parents=True)
    for i in range(count):
        prefix = "finding-for-ergane-operator-" if i % 2 == 0 else "handoff-ergane-"
        path = folder / f"{prefix}{i:02}.md"
        path.write_text("fixture")
        at = (NOW - timedelta(minutes=i + 1)).timestamp()
        os.utime(path, (at, at))
    old = folder / "handoff-ergane-too-old.md"
    old.write_text("old")
    at = (NOW - timedelta(days=15)).timestamp()
    os.utime(old, (at, at))
    (folder / "unrelated.md").write_text("unrelated")
    (folder / "handoff-ergane-directory").mkdir()
    body = brief["live_sources"]["peer_drops"]()
    assert body.splitlines()[0] == f"{count} in the last 14 days, newest first; all: ls -lt {folder}"
    lines = body.splitlines()[1:]
    assert len(lines) == min(count, 8)
    for i, line in enumerate(lines):
        assert f"{i:02}.md (" in line
    assert "too-old" not in body and "unrelated" not in body and "handoff-ergane-directory" not in body


def test_source_has_no_packet_fallback_or_away_log_section():
    source = BRIEF.read_text()
    tree = ast.parse(source)
    functions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    assigned = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
    assert not functions.intersection({"packet_asks", "away_log", "rows_body"})
    assert not assigned.intersection({"PACKET", "AWAY_LOG"})
    main = next(node for node in tree.body if getattr(node, "name", "") == "main")
    assert "away_log" not in ast.get_source_segment(source, main)
    assert "Away-log" not in ast.get_source_segment(source, main)

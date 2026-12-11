"""US5: age, explicit keeps and bounded live completion checks in the brief."""

import io
import json
import runpy
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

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


def invoke(brief, monkeypatch, capsys, part=None, mode="--text"):
    argv = ["-c", "--checkout", str(brief["CHECKOUT"])]
    if mode:
        argv.append(mode)
    if part:
        argv += ["--part", part]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cwd": str(brief["CHECKOUT"])})))
    assert brief["main"]() == 0
    text = capsys.readouterr().out
    return text if mode else json.loads(text)["hookSpecificOutput"]["additionalContext"]


def dump(db):
    with sqlite3.connect(db) as conn:
        return tuple(conn.iterdump())


def test_thresholds_are_strict_stale_leads_and_ask_override_is_read(brief, db, monkeypatch):
    for kind, threshold in (("ask", 7), ("grant", 14), ("work", 3)):
        seed(db, kind, "fresh", 1)
        seed(db, kind, "boundary", threshold)
        seed(db, kind, "stale", threshold + 1)
        body = brief[{"ask": "asks_section", "grant": "grants_section", "work": "work_section"}[kind]](db)
        assert body.items[0].id == "stale"
        assert body.items[0].full.startswith("- stale STALE — close or keep (")
        assert {i.id: i.flag for i in body.items} == {"stale": "stale", "fresh": "", "boundary": ""}
    monkeypatch.setenv("ERGANE_BRIEF_STALE_ASK_DAYS", "10")
    assert all(i.flag == "" for i in brief["asks_section"](db).items)
    # It is a strict elapsed-time comparison, down to a second.
    body = brief["work_section"](db, NOW + timedelta(seconds=1))
    assert {i.id: i.flag for i in body.items}["boundary"] == "stale"


@pytest.mark.parametrize("kind,section,days", [
    ("ask", "asks_section", 8), ("grant", "grants_section", 15), ("work", "work_section", 4),
])
def test_kept_until_tomorrow_reappears_after_the_date(brief, db, kind, section, days):
    tomorrow = NOW + timedelta(days=1)
    seed(db, kind, "kept", days, kept=tomorrow.strftime("%Y-%m-%dT%H:%M:%SZ"))
    row = brief[section](db).items[0]
    assert row.flag == "kept" and row.tiny == "- kept"
    assert row.full.startswith("- kept kept to Dec 16 (")
    assert brief[section](db, tomorrow).items[0].flag == "stale"
    assert brief[section](db, tomorrow + timedelta(days=1)).items[0].flag == "stale"


@pytest.mark.parametrize("name,default", list(zip(STALE_KNOBS, (7, 14, 3))))
@pytest.mark.parametrize("raw", ["0", "366", "1.5", "bad"])
def test_invalid_stale_knobs_are_reported_like_warning_knobs(
    brief, monkeypatch, capsys, name, default, raw,
):
    monkeypatch.setenv(name, raw)
    text = invoke(brief, monkeypatch, capsys, "head")
    assert f"Ignored {name}={raw}: an integer from 1 to 365; using {default}." in text
    assert text.index("Ignored ") < text.index("## Operators")
    assert "Ignored " not in invoke(brief, monkeypatch, capsys, mode="--sizes")


def test_each_stale_knob_can_change_its_own_threshold(brief, db, monkeypatch):
    for kind, days, section in (("ask", 8, "asks_section"), ("grant", 15, "grants_section"),
                                 ("work", 4, "work_section")):
        seed(db, kind, "old", days)
        monkeypatch.setenv(f"ERGANE_BRIEF_STALE_{kind.upper()}_DAYS", "365")
        assert brief[section](db).items[0].flag == ""
        monkeypatch.setenv(f"ERGANE_BRIEF_STALE_{kind.upper()}_DAYS", "1")
        assert brief[section](db).items[0].flag == "stale"


def completion_stub(calls):
    def read(argv, timeout, env_script=False):
        calls.append((argv.copy(), timeout, env_script))
        assert 0 < timeout <= 5
        if argv[1:3] == ["workflow", "describe"]:
            assert env_script
            return json.dumps({"workflowExecutionInfo": {"status": "WORKFLOW_EXECUTION_STATUS_COMPLETED"}})
        if argv[1:3] == ["workflow", "result"]:
            assert env_script
            return json.dumps({"result": {"epic_state": "COMPLETED"}})
        if argv[:3] == ["gh", "pr", "view"]:
            return '{"state":"MERGED"}'
        if argv[:2] == ["git", "show"]:
            assert argv[2] == "origin/ergane-buildout:specs/285-example/spec.md"
            return "---\nstate: landed\n---\n# Example\n"
        pytest.fail(f"unexpected read: {argv}")
    return read


def test_three_done_forms_lead_before_stale_without_database_writes(brief, db, monkeypatch, capsys):
    conditions = [{"epic": "epic-285", "status": "COMPLETED"},
                  {"pr": 993, "state": "MERGED"}, {"spec": "285-example", "state": "landed"}]
    for kind in ("grant", "work"):
        seed(db, kind, "fresh", 0)
        seed(db, kind, "stale", 20)
        for i, condition in enumerate(conditions):
            seed(db, kind, f"done-{i}", 30 + i, done=condition, kept=stamp(-1))
    before = dump(db), db.read_bytes(), db.stat().st_mtime_ns
    calls = []
    brief["run"] = completion_stub(calls)
    text = invoke(brief, monkeypatch, capsys)
    assert "6 done and 2 stale items lead their sections." in text
    for section in ("grants_section", "work_section"):
        body = brief[section](db)
        assert [i.id for i in body.items] == ["done-0", "done-1", "done-2", "stale", "fresh"]
        assert all(i.full.startswith(f"- {i.id} DONE — close it (") for i in body.items[:3])
        assert all(i.flag == "done" for i in body.items[:3])
    # The epic has two reads, and the other forms have one each; shared across sections.
    assert len(calls) == 4 and all(timeout == 5 for _, timeout, _ in calls)
    assert [a[2] for a, _, _ in calls if a[1] == "workflow"] == ["describe", "result"]
    assert not any("query" in a for a, _, _ in calls)
    assert before == (dump(db), db.read_bytes(), db.stat().st_mtime_ns)
    invoke(brief, monkeypatch, capsys)
    assert len(calls) == 8  # a new build reads again


def test_killed_and_running_epics_are_not_done_and_running_result_is_never_read(brief, db):
    for epic in ("killed", "running"):
        seed(db, "grant", epic, done={"epic": epic, "status": "COMPLETED"})
    calls = []

    def read(argv, **kwargs):
        calls.append(argv)
        epic = argv[argv.index("-w") + 1]
        if argv[2] == "describe":
            status = "RUNNING" if epic == "running" else "COMPLETED"
            return json.dumps({"workflowExecutionInfo": {"status": "WORKFLOW_EXECUTION_STATUS_" + status}})
        assert argv[2] == "result" and epic == "killed"
        return '{"result":{"epic_state":"KILLED"}}'

    brief["run"] = read
    body = brief["grants_section"](db)
    assert len(body.items) == 2 and all(i.flag == "" for i in body.items)
    assert "could not be read" not in body and len(calls) == 3


@pytest.mark.parametrize("answer", ['{"state":"OPEN"}', '{"state":"CLOSED"}'])
def test_false_checks_leave_the_age_label(brief, db, answer):
    seed(db, "work", "old", 4, done={"pr": 1, "state": "MERGED"})
    brief["run"] = lambda *a, **kw: answer
    body = brief["work_section"](db)
    assert body.items[0].flag == "stale" and "could not be read" not in body


@pytest.mark.parametrize("error", [RuntimeError("unavailable"), ValueError("bad data"),
                                   TimeoutError("the brief's 35-second deadline passed"),
                                   subprocess.TimeoutExpired("read", 5)])
def test_every_read_error_is_local_and_every_row_is_printed(brief, db, error):
    for i in range(3):
        seed(db, "grant", f"grant-{i}", 15 if i == 0 else 1, done={"pr": i + 1, "state": "MERGED"})
    calls = []

    def read(argv, **kwargs):
        calls.append(argv)
        raise error

    brief["run"] = read
    part = brief["section"]("Grants", brief["grants_section"])
    assert "unavailable:" not in part
    assert [i.id for i in part.body.items] == ["grant-0", "grant-1", "grant-2"]
    assert part.body.endswith("3 done checks could not be read.") and len(calls) == 3
    fit = brief["fit_brief"]("# title", [part], 500, ())
    assert "3 done checks could not be read." in fit.text


def test_done_budget_is_shared_across_sections_and_reads_use_the_remainder(brief, db, monkeypatch, capsys):
    seed(db, "grant", "epic", done={"epic": "ended", "status": "COMPLETED"})
    seed(db, "work", "unread-1", done={"pr": 1, "state": "MERGED"})
    seed(db, "work", "unread-2", done={"pr": 2, "state": "MERGED"})
    elapsed, timeouts = [0], []
    brief["time"] = SimpleNamespace(monotonic=lambda: elapsed[0])

    def read(argv, timeout, **kwargs):
        timeouts.append(timeout)
        if argv[2] == "describe":
            elapsed[0] += 4
            return '{"workflowExecutionInfo":{"status":"WORKFLOW_EXECUTION_STATUS_COMPLETED"}}'
        if argv[2] == "result":
            elapsed[0] += 4
            return '{"result":{"epic_state":"COMPLETED"}}'
        elapsed[0] += timeout
        raise subprocess.TimeoutExpired(argv, timeout)

    brief["run"] = read
    text = invoke(brief, monkeypatch, capsys)
    assert elapsed[0] == brief["DONE_READ_SECONDS"] == 10
    assert timeouts == [5, 5, 2]
    assert "- epic DONE" in text
    assert "- unread-1 (" in text and "- unread-2 (" in text
    assert "2 done checks could not be read." in text
    assert "## Specs\nfixture source" in text  # summaries still build


def test_two_hanging_reads_spend_at_most_ten_seconds_and_leave_remaining_checks_unread(brief, db):
    for i in range(4):
        seed(db, "grant", f"g{i}", done={"pr": i + 1, "state": "MERGED"})
    elapsed, calls = [0], []
    brief["time"] = SimpleNamespace(monotonic=lambda: elapsed[0])

    def read(argv, timeout, **kwargs):
        calls.append(timeout)
        elapsed[0] += timeout
        raise subprocess.TimeoutExpired(argv, timeout)

    brief["run"] = read
    body = brief["grants_section"](db)
    assert calls == [5, 5] and elapsed[0] == 10
    assert len(body.items) == 4 and body.endswith("4 done checks could not be read.")


def test_twenty_distinct_conditions_per_build_and_cached_duplicates(brief, db, monkeypatch, capsys):
    for i in range(22):
        seed(db, "grant", f"g-{i:02}", done={"pr": i + 1, "state": "MERGED"})
    seed(db, "work", "duplicate", done={"state": "MERGED", "pr": 1})
    calls = []
    brief["run"] = completion_stub(calls)
    text = invoke(brief, monkeypatch, capsys)
    assert len(calls) == brief["DONE_CHECKS_LIMIT"] == 20
    assert "2 done checks could not be read." in text
    assert "- duplicate DONE — close it" in text
    assert "- g-21 (" in text and "- g-20 (" in text


def test_attention_is_under_title_after_knobs_and_turns_name_no_verbs(brief, db, monkeypatch, capsys):
    seed(db, "ask", "old-ask", 8)
    seed(db, "grant", "done-grant", done={"pr": 1, "state": "MERGED"})
    brief["run"] = completion_stub([])
    monkeypatch.setenv("ERGANE_BRIEF_STALE_WORK_DAYS", "bad")
    text = invoke(brief, monkeypatch, capsys, "head")
    line = next(line for line in text.splitlines() if "items lead their sections" in line)
    assert text.index("Ignored ") < text.index(line) < text.index("## Operators")
    assert line.startswith("1 done and 1 stale") and "on Bryan's word" in line
    assert "rows.py answer, close-grant or close-work" in line
    assert "rows.py keep --kind <ask|grant|work> --id <id> --until <UTC time> --note <why>" in line
    assert line in invoke(brief, monkeypatch, capsys, mode="--sizes")
    monkeypatch.setenv("ERGANE_TURN_DIR", "fixture-turn")
    turn = invoke(brief, monkeypatch, capsys)
    assert next(line for line in turn.splitlines() if "items lead their sections" in line) == (
        "1 done and 1 stale items lead their sections.")


def test_short_and_tiny_fit_tiers_preserve_done_and_stale_beside_ids(brief, db):
    for kind in ("grant", "work"):
        seed(db, kind, "d" * 64, done={"pr": 1, "state": "MERGED"})
        seed(db, kind, "s" * 64, 20)
    brief["run"] = completion_stub([])
    parts = [brief["Part"]("Grants", brief["grants_section"](db)),
             brief["Part"]("Work in progress", brief["work_section"](db))]
    rows = [i for p in parts for i in p.body.items]
    for row in rows:
        assert len(row.short) <= 80
        assert row.short.startswith(f"- {row.id} {row.flag.upper()}")
        assert row.tiny == f"- {row.id} {row.flag.upper()}"
    # Find fitting transitions without assuming notice or path lengths.
    fits = [brief["fit_brief"]("# title", parts, limit, ()) for limit in range(300, 1100)]
    for tier in ("short", "tiny"):
        fit = next(f for f in fits if f.tier == tier and not f.listed)
        assert all(getattr(row, tier) in fit.text for row in rows)


def test_warning_lists_stale_by_kind_and_truncates_at_whole_ids(brief, db, monkeypatch, capsys):
    for kind in ("ask", "grant", "work"):
        seed(db, kind, kind + "-old", 20)
    monkeypatch.setenv("ERGANE_BRIEF_WINDOW_TOKENS", "1000")
    text = invoke(brief, monkeypatch, capsys, "head")
    warning = "\n".join(line for line in text.splitlines() if line.startswith("!!")) + "\n"
    assert len(warning) <= 800
    assert "!! Stale, could be closed: asks ask-old; grants grant-old; work work-old." in warning
    for i in range(100):
        seed(db, "ask", f"long-stale-id-{i:03}", 20)
    text = invoke(brief, monkeypatch, capsys, "head")
    warning = "\n".join(line for line in text.splitlines() if line.startswith("!!")) + "\n"
    assert len(warning) <= 800
    line = next(line for line in warning.splitlines() if line.startswith("!! Stale,"))
    assert "and " in line and line.endswith(" more.")
    # Every listed id is whole and the suffix counts all omitted kinds.
    detail = line.split(": ", 1)[1]
    listed, suffix = detail.rsplit("; and ", 1)
    ids = listed.removeprefix("asks ").split(", ")
    assert set(ids) <= {"ask-old", *(f"long-stale-id-{i:03}" for i in range(100))}
    assert int(suffix.split()[0]) + len(ids) == 103


def test_schema_1_uses_its_own_times_and_has_no_kept_or_done(brief, monkeypatch, capsys):
    db = database(brief, legacy=True)
    for kind, days in (("ask", 8), ("grant", 15), ("work", 4)):
        seed(db, kind, "stale", days)
        seed(db, kind, "fresh", 1)
    before = dump(db)
    text = invoke(brief, monkeypatch, capsys)
    assert "0 done and 3 stale" in text
    assert "DONE" not in text and "kept to" not in text
    for section in ("asks_section", "grants_section", "work_section"):
        body = brief[section](db)
        assert [i.id for i in body.items] == ["stale", "fresh"]
        assert [i.flag for i in body.items] == ["stale", ""]
    assert dump(db) == before

"""US2: prompt metadata survives, and reconciliation is an explicit act."""

import ast
import contextlib
import io
import json
import os
import socket
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
ROWS = REPO / "operator" / "rows.py"
HOOK = REPO / "operator" / "session-hook.py"
SESSION = "fixture-session-285"
NOW = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
STAMP = "2026-12-11T12:00:00Z"
VERBS = {"prompt": ["--pid", "123"], "seen": ["--pid", "123"],
         "session-end": ["--reason", "prompt_input_exit"], "reconcile": ["--through", "10"]}


@pytest.fixture(autouse=True)
def isolated_ops(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)


def hook_input(checkout, event="UserPromptSubmit", **extra):
    return {"session_id": SESSION, "hook_event_name": event, "cwd": str(checkout),
            "transcript_path": str(checkout / "transcript.jsonl"), **extra}


def hook_process(tmp_path, payload, source=False):
    return subprocess.run(
        ["python3", "-I", *(["-c", HOOK.read_text()] if source else [str(HOOK)]),
         "--checkout", str(tmp_path), "--rows-file", str(ROWS)],
        input=json.dumps(payload), text=True, capture_output=True, timeout=20,
        env={"PATH": os.defpath, "ERGANE_OPS_DIR": str(tmp_path / "ops")},
    )


@pytest.mark.parametrize("source", [False, True], ids=["script", "isolated-source"])
def test_each_prompt_is_recorded_without_its_text(tmp_path, source):
    payload = hook_input(tmp_path, prompt="--help me\nland #994", prompt_id="prompt-994")
    before = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    result = hook_process(tmp_path, payload, source=source)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": "This prompt is operator prompt #1 in operator.db.",
    }}
    with sqlite3.connect(tmp_path / "ops" / "operator" / "operator.db") as conn:
        assert conn.execute("SELECT prompt_key, session_id, prompt_id, reconciled_at, reconciled_by "
                            "FROM prompts").fetchall() == [(1, SESSION, "prompt-994", None, None)]
        submitted = conn.execute("SELECT submitted_at FROM prompts").fetchone()[0]
        conn.row_factory = sqlite3.Row
        session = dict(conn.execute("SELECT * FROM sessions").fetchone())
        contents = "\n".join(conn.iterdump())
    assert before <= submitted <= datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert session == {
        "session_id": SESSION, "first_seen_at": submitted, "last_seen_at": submitted,
        "transcript_path": payload["transcript_path"], "holder_host": socket.gethostname(),
        "holder_pid": os.getpid(), "holder_start": parent_start(os.getpid()),
        "paused": 0, "ended_at": None, "end_reason": None,
    }
    assert "--help me" not in contents
    assert "land #994" not in contents
    assert not (tmp_path / "ops" / "away-log.md").exists()


def parent_start(pid):
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    start = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    return f"{boot}:{start}"


def load(path, name):
    namespace = {"__name__": name}
    exec(compile(path.read_text(), f"<{name}>", "exec"), namespace)
    assert "__file__" not in namespace
    return namespace


def invoke_hook(hook, checkout, payload, monkeypatch, *, rows_file=ROWS):
    monkeypatch.setattr(sys, "stdin", io.StringIO(
        payload if isinstance(payload, str) else json.dumps(payload)))
    output, errors = io.StringIO(), io.StringIO()
    argv = ["--checkout", str(checkout)]
    if rows_file is not None:
        argv += ["--rows-file", str(rows_file)]
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        status = hook["main"](argv)
    return status, output.getvalue(), errors.getvalue()


def query(db, sql, args=()):
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(sql, args)]


def contents(db):
    with sqlite3.connect(db) as conn:
        return tuple(conn.iterdump())


def record(rows, verb, *args, session=SESSION, now=NOW, status=0):
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        actual = rows["main"]([verb, "--session", session, "--by", "X", *args], now=now)
    assert actual == status, errors.getvalue()
    return output.getvalue(), errors.getvalue()


@pytest.fixture
def rig(tmp_path):
    rows, hook = load(ROWS, "landed_rows"), load(HOOK, "landed_hook")
    db = rows["DEFAULT_DB"]
    return rows, hook, db


@pytest.mark.parametrize("prompt_id", [None, "", "bad_id", "a" * 65, "--help me", 123,
                                      "valid-9", "a" * 64])
def test_only_valid_prompt_ids_are_passed_to_rows(tmp_path, monkeypatch, rig, prompt_id):
    rows, hook, db = rig
    real_main, calls = rows["main"], []

    def capture(argv):
        calls.append(argv)
        return real_main(argv, now=NOW)

    rows["main"] = capture
    hook["load_rows"] = lambda *args: rows
    payload = hook_input(tmp_path)
    if prompt_id is not None:
        payload["prompt_id"] = prompt_id
    status, stdout, stderr = invoke_hook(hook, tmp_path, payload, monkeypatch)
    assert status == 0 and not stderr
    assert "operator prompt #1" in json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
    valid = prompt_id in ("valid-9", "a" * 64)
    assert ("--prompt-id" in calls[0]) == valid
    assert query(db, "SELECT prompt_id FROM prompts") == [{"prompt_id": prompt_id if valid else ""}]
    assert not rows["DEFAULT_AWAY_LOG"].exists()


@pytest.mark.parametrize("event", ["UserPromptSubmit", "Stop", "SessionEnd"])
@pytest.mark.parametrize("cwd,project,event_named,accepted", [
    ("checkout", None, True, True),
    ("operator", "checkout", True, True),
    ("worktree", "checkout", True, True),
    ("operator", None, True, False),
    ("worktree", None, True, False),
    ("other", "other", True, False),
    ("operator", "checkout", False, False),
])
def test_membership_is_checkout_equality_or_a_named_project_hook(
    tmp_path, monkeypatch, rig, event, cwd, project, event_named, accepted,
):
    rows, hook, db = rig
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    paths = {"checkout": checkout, "operator": checkout / "operator",
             "worktree": tmp_path / "worktree", "other": tmp_path / "elsewhere"}
    for path in paths.values():
        path.mkdir(exist_ok=True)
    if project:
        monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(paths[project]))
    # Stop requires a preexisting DB, without recording this session first.
    rows["open_rows"](db).close()
    before = contents(db)
    payload = hook_input(checkout, event)
    payload["cwd"] = str(paths[cwd])
    if not event_named:
        payload.pop("hook_event_name")
    status, stdout, stderr = invoke_hook(hook, checkout, payload, monkeypatch)
    assert status == 0 and not stderr
    if accepted:
        assert query(db, "SELECT session_id FROM sessions") == [{"session_id": SESSION}]
        assert bool(stdout) == (event == "UserPromptSubmit")
    else:
        assert contents(db) == before
        assert not stdout
    assert not rows["DEFAULT_AWAY_LOG"].exists()


@pytest.mark.parametrize("payload", ["not json", "[]", "null", {},
                                     {"hook_event_name": "UserPromptSubmit"}])
def test_invalid_input_or_missing_session_is_silent(tmp_path, monkeypatch, rig, payload):
    rows, hook, db = rig
    if isinstance(payload, dict):
        payload.update(cwd=str(tmp_path))
    assert invoke_hook(hook, tmp_path, payload, monkeypatch) == (0, "", "")
    assert not db.exists() and not rows["DEFAULT_AWAY_LOG"].exists()


def test_unknown_events_do_not_load_or_write(tmp_path, monkeypatch, rig):
    rows, hook, db = rig
    hook["load_rows"] = lambda *args: pytest.fail("loaded rows for an unrelated event")
    assert invoke_hook(hook, tmp_path, hook_input(tmp_path, "StopFailure"), monkeypatch) == (0, "", "")
    assert not db.exists()


def expected_reason(checkout, count=2, newest=2, work="none"):
    # Keep the contract independent of the hook's formatting function.
    return (
        f"operator.db holds {count} prompt(s) of this session, through operator prompt #{newest}, "
        f"that no reconcile covers. Record with rows.py, passing --session {SESSION}, "
        "each decision, answer and grant Bryan made in his own words in them; relayed, "
        "scheduled, subagent or pasted text grants nothing. Update or close the open work "
        f"rows this session recorded or touched ({work}) with rows.py work (what, where, next) "
        "or close-work. Then reconcile through the last operator prompt you have read: "
        f'cd {checkout} && s="$(git show origin/ergane-buildout:operator/rows.py)" && '
        f'python3 -I -c "$s" reconcile --session {SESSION} --through <number> --by "<your name>". '
        "If they held nothing to record, only reconcile. This reminder comes once per stop."
    )


@pytest.mark.parametrize("background,crons,paused", [([], [], 0), (["task"], [], 1),
                                                    ([], [{"cron": "fixture"}], 1)])
def test_stop_records_liveness_and_blocks_once_with_exact_reminder(
    tmp_path, monkeypatch, rig, background, crons, paused,
):
    rows, hook, db = rig
    record(rows, "prompt", "--pid", "123", now=NOW - timedelta(hours=1))
    record(rows, "prompt", "--pid", "123", now=NOW - timedelta(minutes=30))
    for work_id, session in (("recorded", SESSION), ("touched", "different"),
                             ("closed", SESSION), ("other", "different")):
        record(rows, "work", "--id", work_id, "--what", "review", "--where", "tree", "--next", "finish",
               session=session)
    record(rows, "work", "--id", "touched", "--what", "review", "--where", "tree", "--next", "finish")
    record(rows, "close-work", "--id", "closed", "--state", "done")
    history = rows["DEFAULT_AWAY_LOG"].read_bytes()
    real_main = rows["main"]
    rows["main"] = lambda argv, now=NOW + timedelta(minutes=1): real_main(argv, now=now)
    hook["load_rows"] = lambda *args: rows
    payload = hook_input(tmp_path, "Stop", stop_hook_active=False, background_tasks=background,
                         session_crons=crons, last_assistant_message="private-last-message")
    status, stdout, stderr = invoke_hook(hook, tmp_path, payload, monkeypatch)
    assert status == 0 and not stderr
    assert json.loads(stdout) == {"decision": "block", "reason": expected_reason(
        tmp_path, work="recorded, touched")}
    session = query(db, "SELECT * FROM sessions WHERE session_id = ?", (SESSION,))[0]
    assert session["last_seen_at"] > STAMP
    assert session["holder_pid"] == os.getppid()
    assert session["holder_host"] == socket.gethostname()
    assert session["holder_start"] == parent_start(os.getppid())
    assert session["paused"] == paused
    assert "private-last-message" not in "\n".join(contents(db))
    assert rows["DEFAULT_AWAY_LOG"].read_bytes() == history
    assert query(db, "SELECT reconciled_at FROM prompts") == [{"reconciled_at": None}] * 2
    payload["stop_hook_active"] = True
    assert invoke_hook(hook, tmp_path, payload, monkeypatch) == (0, "", "")
    record(rows, "reconcile", "--through", "2")
    payload["stop_hook_active"] = False
    assert invoke_hook(hook, tmp_path, payload, monkeypatch) == (0, "", "")


@pytest.mark.parametrize("count", [0, 12])
def test_stop_names_no_work_or_at_most_ten_ids(tmp_path, monkeypatch, rig, count):
    rows, hook, db = rig
    record(rows, "prompt", "--pid", "123")
    for number in range(count):
        record(rows, "work", "--id", f"w{number:02}", "--what", "review", "--where", "tree", "--next", "finish")
    _, stdout, stderr = invoke_hook(hook, tmp_path, hook_input(tmp_path, "Stop"), monkeypatch)
    ids = ", ".join(f"w{number:02}" for number in range(10)) + " and 2 more" if count else "none"
    assert json.loads(stdout)["reason"] == expected_reason(tmp_path, count=1, newest=1, work=ids)
    assert not stderr


def test_stop_without_database_creates_nothing(tmp_path, monkeypatch, rig):
    rows, hook, db = rig
    assert invoke_hook(hook, tmp_path, hook_input(tmp_path, "Stop"), monkeypatch) == (0, "", "")
    assert not db.parent.exists() and not rows["DEFAULT_AWAY_LOG"].exists()


def test_failed_stop_write_still_reminds_and_exits_zero(tmp_path, monkeypatch, rig):
    rows, hook, db = rig
    record(rows, "prompt", "--pid", "123")
    before = contents(db)

    def failed(argv):
        print("rows: database: database is locked", file=sys.stderr)
        return 3

    rows["main"] = failed
    hook["load_rows"] = lambda *args: rows
    status, stdout, stderr = invoke_hook(hook, tmp_path, hook_input(tmp_path, "Stop"), monkeypatch)
    assert status == 0
    assert json.loads(stdout)["decision"] == "block"
    assert stderr.splitlines() == ["rows.py exit 3: rows: database: database is locked"]
    assert contents(db) == before


def test_reconcile_is_bounded_explicit_silent_and_refuses_no_change(rig):
    rows, hook, db = rig
    for _ in range(3):
        record(rows, "prompt", "--pid", "123")
    record(rows, "prompt", "--pid", "123", session="another-session")
    record(rows, "ask", "--id", "question", "--question", "Does this reconcile?")
    record(rows, "grant", "--id", "grant", "--action", "review", "--scope", "tree", "--source", "Bryan's words")
    record(rows, "work", "--id", "work", "--what", "review", "--where", "tree", "--next", "finish")
    assert all(row["reconciled_at"] is None for row in query(db, "SELECT * FROM prompts"))
    history = rows["DEFAULT_AWAY_LOG"].read_bytes()
    assert record(rows, "reconcile", "--through", "2") == ("", "")
    assert query(db, "SELECT prompt_key, reconciled_at, reconciled_by FROM prompts") == [
        {"prompt_key": k, "reconciled_at": STAMP if k <= 2 else None,
         "reconciled_by": "X" if k <= 2 else None} for k in range(1, 5)]
    assert rows["DEFAULT_AWAY_LOG"].read_bytes() == history
    before = contents(db)
    stdout, stderr = record(rows, "reconcile", "--through", "2", status=1)
    assert not stdout and "no unreconciled prompts" in stderr
    assert contents(db) == before and rows["DEFAULT_AWAY_LOG"].read_bytes() == history


@pytest.mark.parametrize("reason,stored", [("prompt_input_exit", "prompt_input_exit"),
                                          (None, "other"), ("not an id", "other")])
def test_session_end_keeps_transcript_and_prompt_reopens_session(tmp_path, monkeypatch, rig, reason, stored):
    rows, hook, db = rig
    record(rows, "prompt", "--pid", "123", "--transcript", "first.jsonl")
    payload = hook_input(tmp_path, "SessionEnd", reason=reason)
    payload.pop("transcript_path")
    assert invoke_hook(hook, tmp_path, payload, monkeypatch) == (0, "", "")
    ended = query(db, "SELECT * FROM sessions")[0]
    assert ended["ended_at"] and ended["end_reason"] == stored
    assert ended["transcript_path"] == "first.jsonl"
    record(rows, "prompt", "--pid", "456", "--transcript", "new.jsonl", "--start", "boot:123")
    current = query(db, "SELECT * FROM sessions")[0]
    assert current["ended_at"] is None and current["end_reason"] is None
    assert current["transcript_path"] == "new.jsonl"
    assert current["first_seen_at"] == STAMP
    assert current["holder_pid"] == 456 and current["holder_start"] == "boot:123"
    assert not rows["DEFAULT_AWAY_LOG"].exists()


@pytest.mark.parametrize("verb", VERBS)
def test_session_verbs_require_session_and_reject_text_and_id_options(rig, verb):
    rows, hook, db = rig
    for extra in (["--text", "secret"], ["--prompt", "secret"], ["--message", "secret"],
                  ["--store-text"], ["--id", "id"]):
        record(rows, verb, *VERBS[verb], *extra, status=2)
        assert not db.exists()
    assert rows["main"]([verb, *VERBS[verb], "--by", "X"], now=NOW) == 2
    assert not db.exists()


@pytest.mark.parametrize("verb,args", [
    ("prompt", ["--pid", "0"]), ("seen", ["--pid", "-1"]),
    ("seen", ["--pid", "1", "--paused", "2"]),
    ("session-end", ["--reason", "not valid"]), ("reconcile", ["--through", "0"]),
    ("prompt", ["--pid", "1", "--prompt-id", "a_b"]),
])
def test_invalid_session_arguments_refuse_before_database_creation(rig, verb, args):
    rows, hook, db = rig
    record(rows, verb, *args, status=2)
    assert not db.exists()


@pytest.mark.parametrize("verb", VERBS)
@pytest.mark.parametrize("session", ["", "bad/session", "a" * 129])
def test_session_verbs_refuse_malformed_session_identifiers(rig, verb, session):
    rows, hook, db = rig
    record(rows, verb, *VERBS[verb], session=session, status=2)
    assert not db.exists()


@pytest.mark.parametrize("verb", VERBS)
def test_every_new_verb_refuses_path_flags_and_abbreviations_inside_turn(
    tmp_path, monkeypatch, rig, verb,
):
    rows, hook, db = rig
    rows["open_rows"](db).close()
    before = contents(db)
    monkeypatch.setenv("ERGANE_TURN_DIR", str(tmp_path / "turn"))
    for option in ("--db", "--away-log"):
        for length in range(3, len(option) + 1):
            prefix = option[:length]
            for flags in ([prefix, str(tmp_path / "alternate")],
                          [f"{prefix}={tmp_path / 'alternate'}"]):
                stdout, stderr = record(rows, verb, *VERBS[verb], *flags, status=2)
                assert not stdout
                assert ("no path flags inside a turn" if prefix == option else "unrecognized arguments") in stderr
                assert contents(db) == before
                assert not (tmp_path / "alternate").exists() and not rows["DEFAULT_AWAY_LOG"].exists()


def retention_fixture(rows, db):
    rows["open_rows"](db).close()
    stamp = lambda days: (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with sqlite3.connect(db) as conn:
        for session, days in (("expired", 1), ("recent", 29), ("unreconciled", 90),
                              ("boundary", 30), ("empty-old", 31), ("empty-recent", 29)):
            conn.execute("INSERT INTO sessions (session_id, first_seen_at, last_seen_at) VALUES (?, ?, ?)",
                         (session, stamp(days), stamp(days)))
        for key, session, reconciled in ((1, "expired", stamp(31)), (2, "recent", stamp(29)),
                                         (3, "unreconciled", None), (4, "boundary", stamp(30))):
            conn.execute("INSERT INTO prompts VALUES (?, ?, '', ?, ?, ?)",
                         (key, session, stamp(90), reconciled, "X" if reconciled else None))


@pytest.mark.parametrize("keep,deleted_sessions,deleted_prompts", [
    (30, {"empty-old"}, {1}), (None, set(), set()),
    (28, {"recent", "empty-old", "empty-recent", "boundary"}, {1, 2, 4}),
])
def test_prompt_retention_keeps_unreconciled_and_deletes_only_past_threshold(
    rig, keep, deleted_sessions, deleted_prompts,
):
    rows, hook, db = rig
    retention_fixture(rows, db)
    before_sessions = query(db, "SELECT * FROM sessions ORDER BY session_id")
    before_prompts = query(db, "SELECT * FROM prompts ORDER BY prompt_key")
    rows["PROMPT_KEEP_DAYS"] = keep
    stdout, stderr = record(rows, "prompt", "--pid", "123")
    assert stdout == "5\n" and not stderr
    assert query(db, "SELECT * FROM sessions WHERE session_id != ? ORDER BY session_id", (SESSION,)) == [
        row for row in before_sessions if row["session_id"] not in deleted_sessions]
    assert query(db, "SELECT * FROM prompts WHERE prompt_key < 5 ORDER BY prompt_key") == [
        row for row in before_prompts if row["prompt_key"] not in deleted_prompts]
    assert not rows["DEFAULT_AWAY_LOG"].exists()


@pytest.mark.parametrize("verb,args", [
    ("seen", ["--pid", "123"]), ("session-end", ["--reason", "other"]),
    ("reconcile", ["--through", "3"]),
    ("ask", ["--id", "ask", "--question", "Question?"]),
    ("work", ["--id", "work", "--what", "review", "--where", "tree", "--next", "finish"]),
])
def test_other_verbs_do_not_run_retention(rig, verb, args):
    rows, hook, db = rig
    retention_fixture(rows, db)
    sessions = query(db, "SELECT session_id FROM sessions ORDER BY session_id")
    prompts = query(db, "SELECT prompt_key FROM prompts ORDER BY prompt_key")
    record(rows, verb, *args, session="unreconciled")
    assert query(db, "SELECT session_id FROM sessions ORDER BY session_id") == sessions
    assert query(db, "SELECT prompt_key FROM prompts ORDER BY prompt_key") == prompts


def test_retention_and_new_prompt_rollback_together_on_database_error(rig):
    rows, hook, db = rig
    retention_fixture(rows, db)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TRIGGER refuse_retention BEFORE DELETE ON sessions "
                     "BEGIN SELECT RAISE(ABORT, 'retention fixture failure'); END")
    before = contents(db)
    stdout, stderr = record(rows, "prompt", "--pid", "123", status=3)
    assert not stdout and "retention fixture failure" in stderr
    assert contents(db) == before


@pytest.mark.parametrize("failure", ["status", "exception", "system-exit"])
def test_failed_prompt_main_is_reported_in_context_without_blocking(tmp_path, monkeypatch, rig, failure):
    rows, hook, db = rig

    def failed(argv):
        print("captured output must not leak")
        print("first stderr line", file=sys.stderr)
        if failure == "exception":
            raise RuntimeError("fixture exception\nsecond line")
        if failure == "system-exit":
            raise SystemExit(2)
        print("database is locked", file=sys.stderr)
        return 3

    rows["main"] = failed
    hook["load_rows"] = lambda *args: rows
    status, stdout, stderr = invoke_hook(hook, tmp_path, hook_input(tmp_path), monkeypatch)
    reason = {"status": "rows.py exit 3: database is locked",
              "exception": "RuntimeError: fixture exception second line", "system-exit": "SystemExit: 2"}[failure]
    assert status == 0 and not stderr
    assert json.loads(stdout) == {"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": f"This prompt was not recorded in operator.db: {reason}.",
    }}
    assert len(stdout.splitlines()) == 1 and not db.exists()


def test_real_ten_second_lock_failure_is_reported_without_blocking(tmp_path, rig):
    rows, hook, db = rig
    rows["open_rows"](db).close()
    before = contents(db)
    with contextlib.closing(sqlite3.connect(db, isolation_level=None)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        result = hook_process(tmp_path, hook_input(tmp_path), source=True)
        writer.rollback()
    assert result.returncode == 0 and not result.stderr
    assert json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] == (
        "This prompt was not recorded in operator.db: rows.py exit 3: "
        "rows: database: database is locked.")
    assert contents(db) == before and not rows["DEFAULT_AWAY_LOG"].exists()


@pytest.mark.parametrize("source", [None, "this is invalid Python :"])
def test_rows_load_failure_reports_reason_and_never_blocks(tmp_path, monkeypatch, rig, source):
    rows, hook, db = rig
    path = tmp_path / "bad-rows.py"
    if source is not None:
        path.write_text(source)
    status, stdout, stderr = invoke_hook(hook, tmp_path, hook_input(tmp_path), monkeypatch, rows_file=path)
    context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
    assert context.startswith("This prompt was not recorded in operator.db: rows.py could not be loaded: ")
    assert ("invalid syntax" if source else "No such file") in context
    assert status == 0 and not stderr and not db.exists()


def test_git_show_loads_landed_rows_in_the_declared_checkout(tmp_path, monkeypatch, rig):
    rows, hook, db = rig
    calls = []

    def landed(argv, cwd):
        calls.append((argv, cwd))
        return ROWS.read_text()

    hook["run"] = landed
    status, stdout, stderr = invoke_hook(hook, tmp_path, hook_input(tmp_path), monkeypatch, rows_file=None)
    assert calls == [(["git", "show", "origin/ergane-buildout:operator/rows.py"], tmp_path.resolve())]
    assert status == 0 and not stderr
    assert "operator prompt #1" in json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
    assert query(db, "SELECT session_id FROM prompts") == [{"session_id": SESSION}]


def test_failed_git_show_has_bounded_context(tmp_path, monkeypatch, rig):
    rows, hook, db = rig

    def failed(*args, **kwargs):
        raise RuntimeError("fixture git show failure " + "x" * 300)

    hook["run"] = failed
    status, stdout, stderr = invoke_hook(hook, tmp_path, hook_input(tmp_path), monkeypatch, rows_file=None)
    context = json.loads(stdout)["hookSpecificOutput"]["additionalContext"]
    prefix = "This prompt was not recorded in operator.db: "
    assert context.startswith(prefix + "rows.py could not be loaded: fixture git show failure")
    assert len(context) == len(prefix) + 200 + 1
    assert status == 0 and not stderr and not db.exists()


def test_session_end_failure_is_one_stderr_line_and_exit_one(tmp_path, monkeypatch, rig):
    rows, hook, db = rig

    def failed(argv):
        raise OSError("fixture end failure\nmore detail")

    rows["main"] = failed
    hook["load_rows"] = lambda *args: rows
    assert invoke_hook(hook, tmp_path, hook_input(tmp_path, "SessionEnd"), monkeypatch) == (
        1, "", "OSError: fixture end failure more detail\n")


def test_unreadable_proc_omits_start_argument(tmp_path, monkeypatch, rig):
    rows, hook, db = rig
    hook["process_start"] = lambda pid: ""
    calls, real_main = [], rows["main"]

    def capture(argv):
        calls.append(argv)
        return real_main(argv, now=NOW)

    rows["main"] = capture
    hook["load_rows"] = lambda *args: rows
    assert invoke_hook(hook, tmp_path, hook_input(tmp_path), monkeypatch)[0] == 0
    assert "--start" not in calls[0]
    assert query(db, "SELECT holder_start FROM sessions") == [{"holder_start": ""}]


def test_process_start_reads_boot_and_field_22_or_reports_unavailable(monkeypatch, rig):
    rows, hook, db = rig
    reads = []

    def proc_text(path):
        reads.append(str(path))
        if str(path) == "/proc/sys/kernel/random/boot_id":
            return "fixture-boot\n"
        assert str(path) == "/proc/4321/stat"
        return "4321 (a process ) name) " + " ".join(["S", *map(str, range(4, 23))])

    monkeypatch.setattr(Path, "read_text", proc_text)
    assert hook["process_start"](4321) == "fixture-boot:22"
    assert reads == ["/proc/sys/kernel/random/boot_id", "/proc/4321/stat"]

    def unavailable(path):
        raise OSError("fixture /proc unavailable")

    monkeypatch.setattr(Path, "read_text", unavailable)
    assert hook["process_start"](4321) == ""


def test_hook_source_is_standard_library_and_only_rows_main_writes():
    source = HOOK.read_text()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] in sys.stdlib_module_names for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module.split(".")[0] in sys.stdlib_module_names
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in ("write_text", "write_bytes", "mkdir", "unlink", "replace")
            if node.func.attr == "execute":
                assert isinstance(node.args[0], ast.Constant)
                assert node.args[0].value.lstrip().startswith("SELECT")
    assert "__file__" not in source
    assert 'rows["main"]' in source and '"--by", "session-hook"' in source
    assert "mode=ro" in source
    assert 'hook.get("prompt")' not in source and 'hook["prompt"]' not in source
    assert 'hook.get("last_assistant_message")' not in source
    assert 'hook["last_assistant_message"]' not in source
    assert "--store-text" not in source


def test_readme_documents_three_hooks_and_metadata_without_universal_log_claim():
    readme = (REPO / "operator" / "README.md").read_text()
    assert "- `session-hook.py`" in readme.split("## What stays outside git")[0]
    section = readme.split("## Session hooks\n", 1)[1].split("\n## ", 1)[0]
    for sentence in (
        "`session-hook.py` records each `UserPromptSubmit` in an operator session, reminds the session once before it stops to reconcile its prompts, and records the session's end.",
        "It writes only through `rows.py`.",
        "Wiring these hooks is an Operator step after landing; no story edits a settings file.",
        "A prompt record holds the session, the time and Claude Code's `prompt_id`, never the prompt's text.",
        "Prompt text is not authority: only decisions Bryan made in his own words are recorded from it.",
    ):
        assert sentence in section
    settings = json.loads(section.split("```json\n", 1)[1].split("```", 1)[0])
    assert set(settings["hooks"]) == {"UserPromptSubmit", "Stop", "SessionEnd"}
    for entries in settings["hooks"].values():
        command = entries[0]["hooks"][0]
        assert command["timeout"] == 20
        assert command["command"] == (
            'cd /path/to/ergane && s="$(git show origin/ergane-buildout:operator/session-hook.py)" '
            '&& exec python3 -I -c "$s" --checkout "$PWD"')
    rows_section = readme.split("## Rows\n", 1)[1].split("\n## ", 1)[0]
    assert "schema 2" in rows_section
    for verb in ("keep", *VERBS):
        assert f"`{verb}`" in rows_section
    docstring = ast.get_docstring(ast.parse(ROWS.read_text()))
    assert "all except prompt, seen, session-end and reconcile" in docstring
    assert "Every write commits to operator.db, then appends one away-log line" not in docstring
    assert "for each committed write except" in readme

"""US2: recording, leasing and finishing actions never executes them."""

import hashlib
import importlib.util
import json
import os
import select
import socket
import sqlite3
import subprocess
import sys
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
    monkeypatch.setattr(rows, "alive", lambda pid: False, raising=False)
    return rows, tmp_path / "operator.db", tmp_path / "away-log.md"


@pytest.fixture
def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def utc(value):
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def read_rows(db, table):
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY 1")]


def snapshot(db):
    if not db.exists():
        return ("BEGIN TRANSACTION;", "COMMIT;")
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        return tuple(conn.iterdump())


def call(rig, now, verb, *args, by="X", status=0):
    rows, db, log = rig
    before = snapshot(db)
    history = log.read_bytes() if log.exists() else b""
    result = rows.main(
        [verb, *args, "--by", by, "--db", str(db), "--away-log", str(log)], now=now,
    )
    assert result == status
    after_log = log.read_bytes() if log.exists() else b""
    if status == 0:
        assert after_log.startswith(history)
        addition = after_log[len(history):]
        assert len(addition.splitlines()) == 1 and addition.endswith(b"\n")
        assert len(addition.decode().rstrip("\n")) <= 400
        assert addition.decode().startswith(
            f"- {now.astimezone(rows.CENTRAL).strftime('%Y-%m-%d %-I:%M %p %Z')} ({by}): rows {verb} "
        )
    elif status in (1, 2, 3):
        assert snapshot(db) == before
        assert after_log == history


def grant(rig, now):
    call(rig, now, "grant", "--id", "g1", "--action", "dispatch", "--scope", "epic-275-x",
         "--source", "Bryan: dispatch once")


def queue(rig, now, row_id="q1", status=0, **options):
    values = {"id": row_id, "grant": "g1", "when": '{"status": "COMPLETED", "epic": "epic-275-x"}',
              "run": '["bash", "/x/dispatch.sh"]', "env": '{"GO": "1"}',
              "expires": utc(now + timedelta(days=1))}
    values.update(options)
    args = [value for key, value in values.items() for value in ("--" + key, value)]
    call(rig, now, "queue", *args, status=status)


def test_queue_stores_canonical_json_and_defaults(rig, now):
    grant(rig, now)
    queue(rig, now)
    assert read_rows(rig[1], "queue") == [{
        "queue_id": "q1", "grant_id": "g1", "when_json": '{"epic":"epic-275-x","status":"COMPLETED"}',
        "requires": "[]", "run": '["bash","/x/dispatch.sh"]', "env": '{"GO":"1"}',
        "mode": "model", "expires_at": utc(now + timedelta(days=1)), "state": "pending",
        "created_at": utc(now), "created_by": "X", "updated_at": utc(now),
    }]
    assert rig[2].read_text().splitlines()[-1].endswith(
        'rows queue q1: grant g1, when {"epic":"epic-275-x","status":"COMPLETED"}, '
        f'expires {utc(now + timedelta(days=1))}'
    )
    queue(rig, now, "q2", mode="direct", requires='["g2", "g3"]', env='{"Z": "2", "A": "1"}')
    row = read_rows(rig[1], "queue")[1]
    assert (row["mode"], row["requires"], row["env"]) == ("direct", '["g2","g3"]', '{"A":"1","Z":"2"}')
    call(rig, now, "queue", "--id", "q3", "--grant", "g1", "--when", '{"later": true}',
         "--run", '["true"]', "--expires", utc(now + timedelta(hours=1)))
    assert read_rows(rig[1], "queue")[2]["env"] == "{}"


@pytest.mark.parametrize("field,value", [
    ("when", "{"), ("when", "{}"), ("when", "[]"), ("when", "null"),
    ("run", "["), ("run", "[]"), ("run", '["bash", 1]'), ("run", '"bash"'),
    ("env", "{"), ("env", "[]"), ("env", '{"GO": 1}'),
    ("requires", "["), ("requires", "{}"), ("requires", '["g1", false]'),
    ("when", '{"x": NaN}'), ("expires", "tomorrow"), ("expires", "offset"),
    ("expires", "bad-day"), ("mode", "shell"), ("id", "BAD"),
])
def test_queue_usage_errors_write_nothing(rig, now, field, value):
    grant(rig, now)
    if value == "offset":
        value = utc(now + timedelta(days=1))[:-1] + "+00:00"
    elif value == "bad-day":
        value = f"{now.year:04d}-02-30T00:00:00Z"
    queue(rig, now, status=2, **{field: value})


@pytest.mark.parametrize("state", ["missing", "spent", "revoked", "superseded"])
def test_queue_requires_an_active_grant(rig, now, state, capsys):
    grant(rig, now)
    if state in ("spent", "revoked"):
        call(rig, now, "close-grant", "--id", "g1", "--state", state)
    elif state == "superseded":
        call(rig, now, "grant", "--id", "g2", "--action", "dispatch", "--scope", "new",
             "--source", "Bryan", "--supersedes", "g1")
    queue(rig, now, status=1, grant="missing" if state == "missing" else "g1")
    assert "rows: refused:" in capsys.readouterr().err


def test_queue_refuses_past_expiry_and_duplicate_id(rig, now, capsys):
    grant(rig, now)
    for expiry in (now, now - timedelta(seconds=1)):
        queue(rig, now, status=1, expires=utc(expiry))
        assert "expiry" in capsys.readouterr().err
    queue(rig, now)
    queue(rig, now, status=1)
    assert "already exists" in capsys.readouterr().err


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


def test_live_lease_names_the_holder_and_expiry(rig, now, capsys):
    grant(rig, now)
    queue(rig, now)
    call(rig, now, "claim", "--id", "q1", by="turn A")
    call(rig, now + timedelta(minutes=1), "claim", "--id", "q1", by="turn B", status=1)
    assert f"held by turn A until {utc(now + timedelta(minutes=30))}" in capsys.readouterr().err


@pytest.mark.parametrize("pid", [None, 4242])
def test_lapsed_lease_is_reclaimed_without_or_with_a_gone_pid(rig, now, pid, monkeypatch):
    grant(rig, now)
    queue(rig, now)
    options = [] if pid is None else ["--pid", str(pid)]
    call(rig, now, "claim", "--id", "q1", *options, by="turn A")
    checked = []
    monkeypatch.setattr(rig[0], "alive", lambda value: checked.append(value) or False)
    later = now + timedelta(minutes=30)
    call(rig, later, "claim", "--id", "q1", "--lease-min", "240", "--pid", "5252", by="turn B")
    assert checked == ([] if pid is None else [pid])
    assert read_rows(rig[1], "claims") == [{
        "event_id": "q1", "claimed_by": "turn B", "claimed_at": utc(later),
        "lease_until": utc(later + timedelta(minutes=240)), "holder_host": socket.gethostname(),
        "holder_pid": 5252, "outcome": None, "finished_at": None,
    }]
    assert read_rows(rig[1], "queue")[0]["state"] == "claimed"
    assert read_rows(rig[1], "queue")[0]["updated_at"] == utc(later)
    assert rig[2].read_text().splitlines()[-1].endswith(
        f"rows claim q1: reclaimed from turn A until {utc(later + timedelta(minutes=240))}"
    )
    call(rig, later, "finish", "--id", "q1", "--outcome", "done", by="turn A", status=1)
    call(rig, later, "finish", "--id", "q1", "--outcome", "done", by="turn B")


@pytest.mark.parametrize("remote,pid", [(False, 4242), (True, 4242), (True, None)])
def test_lapsed_lease_refuses_a_live_pid_or_a_remote_host(rig, now, remote, pid, monkeypatch, capsys):
    grant(rig, now)
    queue(rig, now)
    if remote:
        monkeypatch.setattr(rig[0].socket, "gethostname", lambda: "other-host")
    call(rig, now, "claim", "--id", "q1", *([] if pid is None else ["--pid", str(pid)]), by="turn A")
    if remote:
        monkeypatch.setattr(rig[0].socket, "gethostname", lambda: "this-host")
    checked = []
    monkeypatch.setattr(rig[0], "alive", lambda value: checked.append(value) or True)
    call(rig, now + timedelta(minutes=31), "claim", "--id", "q1", by="turn B", status=1)
    message = capsys.readouterr().err
    if remote:
        assert "the lease lapsed, but the holder ran on other-host" in message
        assert checked == []
    else:
        assert "the lease lapsed, but holder pid 4242 is alive" in message
        assert checked == [4242]


@pytest.mark.parametrize("option,value", [("--pid", "0"), ("--pid", "-1"), ("--pid", "x"),
                                        ("--lease-min", "0"), ("--lease-min", "241"), ("--lease-min", "1.5")])
def test_claim_usage_errors_write_nothing(rig, now, option, value):
    call(rig, now, "claim", "--id", "q1", option, value, status=2)


@pytest.mark.parametrize("reclaim", [False, True])
@pytest.mark.parametrize("reason", ["expiry", "spent", "revoked", "superseded", "missing"])
def test_claim_and_reclaim_require_an_unexpired_row_and_active_grant(rig, now, reclaim, reason, capsys):
    grant(rig, now)
    queue(rig, now, expires=utc(now + timedelta(minutes=1)))
    if reclaim:
        call(rig, now, "claim", "--id", "q1", by="turn A")
    if reason in ("spent", "revoked"):
        call(rig, now, "close-grant", "--id", "g1", "--state", reason)
    elif reason == "superseded":
        call(rig, now, "grant", "--id", "g2", "--action", "dispatch", "--scope", "new",
             "--source", "Bryan", "--supersedes", "g1")
    elif reason == "missing":
        with sqlite3.connect(rig[1]) as conn:
            conn.execute("DELETE FROM grants WHERE grant_id = 'g1'")
    later = now + timedelta(minutes=31) if reason == "expiry" else now + timedelta(minutes=30)
    if reason != "expiry":
        # Keep the queued row valid while testing grant eligibility after the lease.
        with sqlite3.connect(rig[1]) as conn:
            conn.execute("UPDATE queue SET expires_at = ?", (utc(now + timedelta(days=1)),))
    call(rig, later, "claim", "--id", "q1", by="turn B", status=1)
    message = capsys.readouterr().err
    assert (f"past its expiry {utc(now + timedelta(minutes=1))}" if reason == "expiry"
            else f"grant g1 is {reason}") in message


@pytest.mark.parametrize("state", ["claimed", "done", "failed", "expired"])
def test_new_claim_requires_a_pending_row(rig, now, state, capsys):
    grant(rig, now)
    queue(rig, now)
    with sqlite3.connect(rig[1]) as conn:
        conn.execute("UPDATE queue SET state = ? WHERE queue_id = 'q1'", (state,))
    call(rig, now, "claim", "--id", "q1", status=1)
    assert f"queued row is {state}" in capsys.readouterr().err


def test_claim_rolls_back_if_the_queue_update_fails(rig, now):
    grant(rig, now)
    queue(rig, now)
    with sqlite3.connect(rig[1]) as conn:
        conn.executescript("""
            CREATE TRIGGER refuse_claim BEFORE UPDATE OF state ON queue
            WHEN NEW.state = 'claimed' BEGIN SELECT RAISE(ABORT, 'test queue failure'); END;
        """)
    call(rig, now, "claim", "--id", "q1", status=3)


@pytest.mark.parametrize("exception,expected", [(None, True), (ProcessLookupError, False), (PermissionError, True)])
def test_alive_uses_signal_zero(rig, monkeypatch, exception, expected):
    rows = load_module(SCRIPT, "rows_281_alive")
    calls = []

    def kill(pid, signal):
        calls.append((pid, signal))
        if exception:
            raise exception()

    monkeypatch.setattr(os, "kill", kill)
    assert rows.alive(4242) is expected
    assert calls == [(4242, 0)]


@pytest.mark.parametrize("outcome,note", [("done", ""), ("failed", "exit 4"), ("done", "all clear")])
def test_finish_records_the_outcome_and_moves_the_queue(rig, now, outcome, note, capsys):
    grant(rig, now)
    queue(rig, now)
    call(rig, now, "claim", "--id", "q1", by="turn A")
    later = now + timedelta(minutes=1)
    call(rig, later, "finish", "--id", "q1", "--outcome", outcome,
         *(["--note", note] if note else []), by="turn A")
    claim = read_rows(rig[1], "claims")[0]
    expected = outcome + (f": {note}" if note else "")
    assert claim["outcome"] == expected
    assert claim["finished_at"] == utc(later)
    assert claim["claimed_by"] == "turn A" and claim["claimed_at"] == utc(now)
    queued = read_rows(rig[1], "queue")[0]
    assert queued["state"] == outcome and queued["updated_at"] == utc(later)
    assert rig[2].read_text().splitlines()[-1].endswith(f"rows finish q1: {expected}")
    call(rig, later, "finish", "--id", "q1", "--outcome", outcome, by="turn A", status=1)
    assert "already finished" in capsys.readouterr().err
    call(rig, later + timedelta(hours=1), "claim", "--id", "q1", by="turn B", status=1)
    assert f"already finished: {expected}" in capsys.readouterr().err


def test_finish_refuses_a_different_holder_and_missing_claim(rig, now, capsys):
    grant(rig, now)
    queue(rig, now)
    call(rig, now, "finish", "--id", "q1", "--outcome", "done", status=1)
    assert "unknown claim" in capsys.readouterr().err
    call(rig, now, "claim", "--id", "q1", by="turn A")
    call(rig, now, "finish", "--id", "q1", "--outcome", "done", by="turn B", status=1)
    assert "held by turn A" in capsys.readouterr().err


def test_finish_rolls_back_if_queue_update_fails(rig, now):
    grant(rig, now)
    queue(rig, now)
    call(rig, now, "claim", "--id", "q1")
    with sqlite3.connect(rig[1]) as conn:
        conn.executescript("""
            CREATE TRIGGER refuse_finish BEFORE UPDATE OF state ON queue
            WHEN NEW.state = 'done' BEGIN SELECT RAISE(ABORT, 'test finish failure'); END;
        """)
    call(rig, now, "finish", "--id", "q1", "--outcome", "done", status=3)


def test_wake_event_is_claimed_reclaimed_and_finished_without_changing_other_rows(rig, now):
    wake = load_module(REPO / "operator" / "wake.py", "wake_281_us2")
    event_id = hashlib.sha256(b"milestone\nepic-275-x").hexdigest()
    with sqlite3.connect(rig[1]) as conn:
        conn.executescript(wake.SCHEMA)
        conn.execute("INSERT INTO schema_version VALUES (?)", (wake.SCHEMA_VERSION,))
        conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (utc(now),))
        conn.execute("INSERT INTO events VALUES (?, 1, 'milestone', 'test', 'epic-275-x', 'ergane', '{}', 'read')",
                     (event_id,))
    grant(rig, now)
    queue(rig, now)
    tables = ("queue", "grants", "asks", "work", "schema_version", "wakes", "events", "sqlite_sequence")
    before = {table: read_rows(rig[1], table) for table in tables}
    call(rig, now, "claim", "--id", event_id, by="turn A")
    claim = read_rows(rig[1], "claims")[0]
    assert claim["event_id"] == event_id and claim["claimed_by"] == "turn A"
    assert claim["holder_pid"] is None and claim["outcome"] is None
    later = now + timedelta(minutes=31)
    call(rig, later, "claim", "--id", event_id, by="turn B")
    call(rig, later, "finish", "--id", event_id, "--outcome", "done", by="turn B")
    assert read_rows(rig[1], "claims")[0]["outcome"] == "done"
    assert {table: read_rows(rig[1], table) for table in tables} == before
    with sqlite3.connect(rig[1]) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)
    assert not Path(str(rig[1]) + "-wal").exists()
    assert not Path(str(rig[1]) + "-shm").exists()


@pytest.mark.parametrize("with_events", [False, True])
def test_unknown_claim_is_refused_with_or_without_the_events_table(rig, now, with_events, capsys):
    if with_events:
        wake = load_module(REPO / "operator" / "wake.py", "wake_281_us2_unknown")
        with sqlite3.connect(rig[1]) as conn:
            conn.executescript(wake.SCHEMA)
    call(rig, now, "claim", "--id", "unknown", status=1)
    assert "rows: refused: unknown id" in capsys.readouterr().err


def test_several_simultaneous_claimers_have_exactly_one_winner(rig, now, tmp_path):
    grant(rig, now)
    queue(rig, now)
    before_log = rig[2].read_bytes()
    # All isolated interpreters load the actual script and wait before main.
    runner = """
import runpy, sys
main = runpy.run_path(sys.argv[1])['main']
print('ready', flush=True)
sys.stdin.readline()
sys.exit(main(sys.argv[2:]))
"""
    env = {**os.environ, "ERGANE_OPS_DIR": str(tmp_path)}
    processes = []
    results = []
    try:
        for index in range(4):
            processes.append(subprocess.Popen(
                [sys.executable, "-I", "-c", runner, str(SCRIPT), "claim", "--id", "q1",
                 "--by", f"turn {index}", "--db", str(rig[1]), "--away-log", str(rig[2])],
                env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            ))
        for process in processes:
            assert select.select([process.stdout], [], [], 10)[0], "claimer did not become ready"
            assert process.stdout.readline() == "ready\n"
        for process in processes:
            process.stdin.write("go\n")
            process.stdin.flush()
        for process in processes:
            stdout, stderr = process.communicate(timeout=20)
            results.append((process.returncode, stdout, stderr))
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
            process.wait()
    assert sorted(result[0] for result in results) == [0, 1, 1, 1], results
    claims = read_rows(rig[1], "claims")
    assert len(claims) == 1
    holder = claims[0]["claimed_by"]
    assert holder == f"turn {next(index for index, result in enumerate(results) if result[0] == 0)}"
    for code, stdout, stderr in results:
        assert stdout == ""
        assert stderr == ("" if code == 0 else
                          f"rows: refused: held by {holder} until {claims[0]['lease_until']}\n")
    assert read_rows(rig[1], "queue")[0]["state"] == "claimed"
    assert rig[2].read_bytes().startswith(before_log)
    assert len(rig[2].read_bytes()[len(before_log):].splitlines()) == 1


@pytest.mark.parametrize("source", [False, True])
def test_subprocess_reclaims_a_pid_of_a_child_that_was_waited_for(rig, now, tmp_path, source):
    env = {**os.environ, "ERGANE_OPS_DIR": str(tmp_path)}
    with subprocess.Popen([sys.executable, "-I", "-c", "pass"], env=env) as child:
        assert child.wait(timeout=10) == 0
        gone_pid = child.pid
    earlier = now - timedelta(hours=1)
    grant(rig, earlier)
    queue(rig, earlier)
    call(rig, earlier, "claim", "--id", "q1", "--pid", str(gone_pid), by="turn A")
    before_log = rig[2].read_bytes()
    invocation = ["-c", SCRIPT.read_text()] if source else [str(SCRIPT)]
    result = subprocess.run(
        [sys.executable, "-I", *invocation, "claim", "--id", "q1", "--by", "turn B",
         "--db", str(rig[1]), "--away-log", str(rig[2])],
        env=env, capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stderr
    claim = read_rows(rig[1], "claims")[0]
    assert claim["claimed_by"] == "turn B" and claim["holder_pid"] is None
    assert rig[2].read_bytes().startswith(before_log)
    appended = rig[2].read_bytes()[len(before_log):].decode().splitlines()
    assert len(appended) == 1 and "reclaimed from turn A until" in appended[0]


def test_queue_claim_and_finish_never_run_the_argv_or_evaluate_conditions(rig, now, tmp_path):
    grant(rig, now)
    marker = tmp_path / "must-not-run"
    argv = [sys.executable, "-c", f"from pathlib import Path; Path({str(marker)!r}).touch()"]
    queue(rig, now, mode="direct", run=json.dumps(argv), requires='["nonexistent"]',
          when='{"unknown_condition": {"requires_reading_the_floor": true}}')
    call(rig, now, "claim", "--id", "q1")
    call(rig, now, "finish", "--id", "q1", "--outcome", "done")
    assert not marker.exists()


@pytest.mark.parametrize("verb", ["claim", "finish"])
def test_committed_claim_or_finish_survives_a_log_failure(rig, now, verb, capsys):
    grant(rig, now)
    queue(rig, now)
    if verb == "finish":
        call(rig, now, "claim", "--id", "q1")
    options = ["--outcome", "done"] if verb == "finish" else []
    # A missing log parent must fail after the successful commit.
    broken_log = rig[1].parent
    call((rig[0], rig[1], broken_log / "missing" / "away-log.md"), now,
         verb, "--id", "q1", *options, status=5)
    assert "row committed, but away-log append failed" in capsys.readouterr().err
    assert read_rows(rig[1], "queue")[0]["state"] == ("done" if verb == "finish" else "claimed")
    assert read_rows(rig[1], "claims")[0]["outcome"] == ("done" if verb == "finish" else None)

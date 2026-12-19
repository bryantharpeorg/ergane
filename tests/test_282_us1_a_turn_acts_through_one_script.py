"""US1: every action is checked, with no real floor or ops state in reach."""

import ast
import base64
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from factory.verify import store as verify_store

REPO = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
ESC = "012345abcdef"
QUESTION = "abcdef012345"
EPIC = "282-example"
TIP = "a" * 40
WORKER = "abcdef12"
ROW_ARGV = ["/bin/bash", "/declared/run.sh", "a; $(no shell)\nsecond line"]
BOUNDS = """version: 1
allowed_unattended:
  - action: escalation_buttons
  - action: answer_spec_interpretation_questions
  - action: run_granted_queued_row
always_ask:
  - other
"""


def load(name):
    spec = importlib.util.spec_from_file_location("us1_282_" + name, REPO / "operator" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sql(path, statement, values=()):
    with sqlite3.connect(path) as conn:
        return conn.execute(statement, values).fetchall()


class Recorder:
    """Record all argv; only rows.py runs for real, against this rig's ops."""

    def __init__(self, root):
        self.calls = []
        self.root = root
        self.responses = {}
        self.before_row = None

    @staticmethod
    def kind(argv):
        if len(argv) > 2 and argv[2] == str(REPO / "operator/rows.py"):
            return "finish"
        if Path(argv[0]).name == "ergane":
            return "cli"
        if argv[0] == "git":
            return "origin-checkout" if argv[2].endswith("checkout") else "origin-target"
        if argv[0] == "gh":
            return "bounds" if "contents/" in argv[2] else "tip"
        if Path(argv[0]).name == "temporal":
            return "worker" if argv[1] == "worker" else "list" if argv[2] == "list" else "query"
        return "row"

    def __call__(self, argv, **kwargs):
        assert isinstance(argv, list)
        assert "shell" not in kwargs
        self.calls.append((argv, kwargs))
        kind = self.kind(argv)
        if kind == "row" and self.before_row:
            self.before_row()
        if kind in self.responses:
            value = self.responses[kind]
            if isinstance(value, Exception):
                raise value
            return value if isinstance(value, subprocess.CompletedProcess) else subprocess.CompletedProcess(argv, 0, value, "")
        if kind == "finish":
            env = {**os.environ, "ERGANE_OPS_DIR": str(self.root)}
            return subprocess.run(argv, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=15)
        answers = {"bounds": base64.b64encode(BOUNDS.encode()).decode(), "tip": TIP,
                   "worker": "Deployment ergane-worker\nCurrentVersionBuildID  " + WORKER + "\n",
                   "list": json.dumps([{"execution": {"workflowId": "epic-" + EPIC, "runId": "run-1"}}]),
                   "query": json.dumps({"queryResult": [{"target_repo": "/declared/target", "worker_revision": WORKER}]}),
                   "origin-target": "git@github.com:bryantharpeorg/ergane.git\n",
                   "origin-checkout": "https://github.com/bryantharpeorg/ergane\n", "cli": "", "row": "ran\n"}
        return subprocess.CompletedProcess(argv, 0, answers[kind], "")


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    store = tmp_path / "verification.db"
    monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", str(store))
    monkeypatch.setenv("ERGANE_OPERATOR_CHECKOUT", str(tmp_path / "checkout"))
    db = tmp_path / "operator" / "operator.db"
    db.parent.mkdir()
    wake, rows = load("wake"), load("rows")
    with sqlite3.connect(db) as conn:
        conn.executescript(wake.SCHEMA + rows.ROWS_SCHEMA + rows.IDENTITY_SCHEMA)
        # ergane's identity as `rows.py repo --github --target` records it: the target_repo its epics are dispatched with.
        conn.execute("INSERT INTO repo_identity VALUES ('ergane', 'o/ergane', '/declared/target', 'x', 'fixture')")
        conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (NOW.isoformat(),))
        conn.execute("INSERT INTO events VALUES (?, 1, 'deadline', 'escalation_pending', ?, 'ergane', '{}', '')",
                     ("a" * 64, "waiting-escalation"))
    with sqlite3.connect(store) as conn:
        conn.executescript(verify_store._SCHEMA_DDL)
        conn.execute("INSERT INTO escalations (escalation_id, workflow_id, epic_id, node_id, "
                     "choices, history_summary, sent_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (ESC, "waiting-escalation", EPIC, "us1", '["RETRY", "KILL"]', "past attempts", "x", "2099-01-01T00:00:00Z"))
    act = load("act")
    # Every gh read act.py makes builds its environment with login_home, which raises where there is no password
    # database, as in the gate's sandbox and the builder's; the rig's own is kept for the one test of it.
    own_login_home, act.login_home = act.login_home, lambda: tmp_path / "home"
    return SimpleNamespace(act=act, db=db, store=store, log=tmp_path / "away-log.md",
                           root=tmp_path, runner=Recorder(tmp_path), own_login_home=own_login_home)


def gh_environment(rig):
    """The whole environment a gh read gets since 289: the rig's login_home and the uid's session bus."""
    uid = os.getuid()
    return {"PATH": "/usr/bin:/bin", "HOME": str(rig.root / "home"), "XDG_RUNTIME_DIR": f"/run/user/{uid}",
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}


def bounds_read(rig, github="o/ergane", branch="ergane-buildout"):
    """The one landed-bounds read a press or answer makes since 289, as the runner records it."""
    return (["gh", "api", f"repos/{github}/contents/operator/bounds.yaml?ref={branch}", "--jq", ".content"],
            {"env_script": False, "fixed_env": gh_environment(rig)})


def invoke(rig, *argv):
    return rig.act.main([*argv, "--db", str(rig.db), "--store", str(rig.store),
                         "--away-log", str(rig.log)], now=NOW, runner=rig.runner)


def inside_turn(rig, monkeypatch, claim, turn_id=9):
    """Run as turn `turn_id`'s own process: its unit in a fixture cgroup file, its row running for `claim`.

    Since 289 act.py finds its turn through its cgroup, so this points CGROUP at a file under the rig's root and
    replaces login_home, as no test may read the host's /proc or password database. Both are assigned as attributes
    of the rig's own act.py, which each test loads afresh, because monkeypatch.setattr refuses an attribute that
    the module lacks.
    """
    unit = f"ergane-operator-turn-{turn_id}-0123abcd"
    cgroup = rig.root / "cgroup"
    cgroup.write_text(f"0::/user.slice/user-1000.slice/user@1000.service/app.slice/{unit}.service\n")
    home = rig.root / "home"
    monkeypatch.setenv("HOME", str(home))
    for name in ("ERGANE_OPERATOR_CHECKOUT", "ERGANE_VERIFICATION_DB_PATH"):
        monkeypatch.delenv(name, raising=False)  # the rig set both; act.py read them when it loaded
    rig.act.CGROUP = cgroup
    rig.act.login_home = lambda: home
    with sqlite3.connect(rig.db) as conn:
        conn.executescript(load("turns").SCHEMA)
        conn.execute("INSERT INTO turns (turn_id, lane, claim_id, claimed_as, unit, session_id, started_at, outcome) "
                     "VALUES (?, 'ordinary', ?, ?, ?, 'session', 'x', 'running')",
                     (turn_id, claim, f"daemon turn {turn_id}", unit))
    folder = rig.root / "turns" / str(turn_id)
    folder.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("ERGANE_TURN_DIR", str(folder))
    return folder


def test_press_runs_only_the_deployed_resolve_and_logs_it(rig):
    # Since 289 the one bounds read, of Ergane's recorded GitHub repository, comes before the resolve.
    assert invoke(rig, "press", ESC, "RETRY", "--by", "daemon turn 7") == 0
    assert rig.runner.calls == [
        bounds_read(rig),
        ([str(REPO / ".venv/bin/ergane"), "build", "resolve", EPIC, ESC, "RETRY"],
         {"env_script": True, "extra_env": {"ERGANE_VERIFICATION_DB_PATH": str(rig.store)}})
    ]
    lines = rig.log.read_text().splitlines()
    assert len(lines) == 1
    assert f"act press {ESC}: {EPIC}/us1 RETRY: exit 0" in lines[0]


def state(rig):
    def dump(path):
        with sqlite3.connect(path) as conn:
            return tuple(conn.iterdump())
    return dump(rig.db), dump(rig.store), rig.log.read_bytes() if rig.log.exists() else b""


@pytest.mark.parametrize("offered,choice,code,message", [
    (["RETRY", "KILL"], "KILL", 1, "RETRY is offered"),
    (["KILL"], "RETRY", 1, "KILL only when"),
    (["KILL"], "KILL", 0, ""),
    ([], "RETRY", 1, "bounds allow"),
    (["KILL_EPIC"], "KILL", 1, "bounds allow"),
    (["RETRY"], "KILL_EPIC", 2, "invalid choice"),
    (["RETRY"], "PAUSE_EPIC", 2, "invalid choice"),
    (["RETRY"], "anything", 2, "invalid choice"),
])
def test_choice_bound(rig, capsys, offered, choice, code, message):
    sql(rig.store, "UPDATE escalations SET choices = ?", (json.dumps(offered),))
    before = state(rig)
    assert invoke(rig, "press", ESC, choice, "--by", "X") == code
    assert message in capsys.readouterr().err
    if code:
        assert state(rig) == before
        assert rig.runner.calls == []
    else:
        # Since 289 the resolve follows one bounds read; every refusal above still calls no runner.
        assert rig.runner.calls[0] == bounds_read(rig)
        assert len(rig.runner.calls) == 2 and rig.runner.calls[-1][0][-1] == choice


@pytest.mark.parametrize("defect,message", [("resolved", "resolved"), ("missing", "not in the store"),
                                            ("event", "no escalation_pending"), ("subject", "no escalation_pending")])
def test_press_requires_unresolved_row_and_its_workflow_event(rig, capsys, defect, message):
    if defect == "resolved":
        sql(rig.store, "UPDATE escalations SET resolution = 'KILL', resolved_at = 'x'")
    elif defect == "missing":
        sql(rig.store, "DELETE FROM escalations")
    elif defect == "event":
        sql(rig.db, "UPDATE events SET kind = 'question_new'")
    else:
        sql(rig.db, "UPDATE events SET subject = ?", (ESC,))
    before = state(rig)
    assert invoke(rig, "press", ESC, "RETRY", "--by", "X") == 1
    assert message in capsys.readouterr().err
    assert rig.runner.calls == []
    assert state(rig) == before


@pytest.mark.parametrize("defect", [None, "trailing", "different", "unrecorded", "failed-query",
                                    "missing-target", "bad-json"])
def test_unknown_target_is_resolved_from_the_epics_own_repository(rig, capsys, defect):
    # Since 289 the epic's own dispatched path is matched against ergane's recorded target; no origin is read.
    sql(rig.db, "UPDATE events SET target = 'unknown'")
    if defect in ("trailing", "different"):
        path = {"trailing": "/declared/target/", "different": "/declared/other"}[defect]
        rig.runner.responses["query"] = json.dumps({"queryResult": [{"target_repo": path}]})
    elif defect == "unrecorded":
        sql(rig.db, "UPDATE repo_identity SET target = NULL WHERE slug = 'ergane'")
    elif defect == "failed-query":
        rig.runner.responses["query"] = subprocess.TimeoutExpired([], 60)
    elif defect == "missing-target":
        rig.runner.responses["query"] = '{"queryResult":[{}]}'
    elif defect == "bad-json":
        rig.runner.responses["query"] = "not JSON"
    before = state(rig)
    assert invoke(rig, "press", ESC, "RETRY", "--by", "X") == (0 if defect in (None, "trailing") else 1)
    assert all(argv[0] != "git" for argv, _ in rig.runner.calls)
    if defect == "unrecorded":
        assert rig.runner.calls == []  # the record is read before the query
    else:
        query, options = rig.runner.calls[0]
        assert query == [str(rig.act.TEMPORAL), "workflow", "query", "-w", "epic-" + EPIC,
                         "--type", "epic_status", "--namespace", "factory", "-o", "json"]
        assert options["env_script"] is True
    if defect in (None, "trailing"):
        assert Recorder.kind(rig.runner.calls[-1][0]) == "cli"
    else:
        assert "refused" in capsys.readouterr().err
        assert all(Recorder.kind(argv) != "cli" for argv, _ in rig.runner.calls)
        assert state(rig) == before


def question(rig):
    sql(rig.store, "INSERT INTO questions (question_id, workflow_id, epic_id, node_id, attempt, "
        "question_text, sent_at, expires_at) VALUES (?, 'waiting-question', ?, 'us2', 2, 'Which scope?', 'x', '2099-01-01T00:00:00Z')",
        (QUESTION, EPIC))
    sql(rig.db, "INSERT INTO events VALUES (?, 1, 'needs_judgment', 'question_new', 'waiting-question', 'ergane', '{}', '')",
        ("b" * 64,))


@pytest.mark.parametrize("text", ["  literal ; $(command) 'quoted'\nanswer  ", "x" * 4000], ids=["literal", "4000-chars"])
def test_answer_is_one_stripped_argument_and_logs_first_200_characters(rig, text):
    question(rig)
    assert invoke(rig, "answer", QUESTION, text, "--by", "X") == 0
    # Since 289 the answer follows one bounds read.
    assert rig.runner.calls == [bounds_read(rig), (rig.act.ergane("build", "answer", EPIC, QUESTION, text.strip()),
                                {"env_script": True, "extra_env": {"ERGANE_VERIFICATION_DB_PATH": str(rig.store)}})]
    line, = rig.log.read_text().splitlines()
    assert " ".join(text.strip()[:200].split()) in line
    assert f"act answer {QUESTION}: {EPIC}/us2 exit 0:" in line


@pytest.mark.parametrize("defect", ["empty", "long", "resolved", "missing", "event", "unknown", "subject"])
def test_answer_refuses_before_any_action(rig, defect):
    question(rig)
    text = "answer"
    if defect in ("empty", "long"):
        text = " \n\t" if defect == "empty" else "x" * 4001
    elif defect == "resolved":
        sql(rig.store, "UPDATE questions SET resolution = 'EXPIRED', resolved_at = 'x'")
    elif defect == "missing":
        sql(rig.store, "DELETE FROM questions")
    elif defect == "event":
        sql(rig.db, "UPDATE events SET kind = 'question_near_expiry' WHERE kind = 'question_new'")
    elif defect == "unknown":
        sql(rig.db, "UPDATE events SET target = 'unknown' WHERE kind = 'question_new'")
    else:
        sql(rig.db, "UPDATE events SET subject = ? WHERE kind = 'question_new'", (QUESTION,))
    before = state(rig)
    assert invoke(rig, "answer", QUESTION, text, "--by", "X") in (1, 2)
    assert state(rig) == before
    assert rig.runner.calls == []


def test_status_pending_show_only_read_and_print_their_sources(rig, capsys):
    question(rig)
    before = state(rig)
    rig.runner.responses["cli"] = "RUNNING us1"
    assert invoke(rig, "status", EPIC) == 0
    assert capsys.readouterr().out == "RUNNING us1\n"
    assert rig.runner.calls[0][0] == rig.act.ergane("build", "status", EPIC)
    for argv in [("pending",), ("show", ESC), ("show", QUESTION)]:
        assert invoke(rig, *argv) == 0
        output = json.loads(capsys.readouterr().out)
        if argv[0] == "pending":
            assert output["escalations"][0]["escalation_id"] == ESC
            assert output["questions"][0]["question_id"] == QUESTION
        elif argv[1] == ESC:
            assert output["choices"] == '["RETRY", "KILL"]'
            assert output["history_summary"] == "past attempts"
            assert output["node_id"] == "us1"
        else:
            assert output["question_text"] == "Which scope?" and output["attempt"] == 2
    assert invoke(rig, "show", "000000000000") == 1
    assert len(rig.runner.calls) == 1
    assert state(rig) == before


def queued(rig, **changes):
    sql(rig.db, "INSERT INTO grants (grant_id, action, scope, source, granted_at, recorded_by, state) "
        "VALUES ('g1', 'dispatch', 'one epic', 'Bryan', 'x', 'X', 'active')")
    row = {"queue_id": "q1", "grant_id": "g1", "when_json": '{"landing_tip_moved":true}',
           "requires": '["no_draining_pinned_epics"]', "run": json.dumps(ROW_ARGV),
           "env": '{"TIP":"@landing_tip","WORKER":"@current_worker","LITERAL":"a; $(echo x)"}',
           "mode": "model", "expires_at": "2099-01-01T00:00:00Z", "state": "claimed",
           "created_at": "x", "created_by": "X", "updated_at": "x", **changes}
    sql(rig.db, f"INSERT INTO queue ({','.join(row)}) VALUES ({','.join('?' for _ in row)})", tuple(row.values()))
    sql(rig.db, "INSERT INTO claims (event_id, claimed_by, claimed_at, lease_until, holder_host) "
        "VALUES ('q1', 'daemon turn 9', 'x', '2099-01-01T00:00:00Z', 'test-host')")


def run_queued(rig, by="daemon turn 9"):
    return invoke(rig, "run-row", "q1", "--by", by)


def test_run_row_checks_in_order_marks_before_start_and_finishes_for_real(rig):
    queued(rig)
    marker = rig.root / "turns/ran/q1"
    def before_row():
        assert marker.is_file()
        # finish can obtain its write lock: act holds no transaction here.
        with sqlite3.connect(rig.db, timeout=0) as conn:
            conn.execute("BEGIN IMMEDIATE")
    rig.runner.before_row = before_row
    assert run_queued(rig) == 0
    assert [Recorder.kind(argv) for argv, _ in rig.runner.calls] == [
        "bounds", "worker", "list", "query", "tip", "row", "finish"]
    row_argv, options = rig.runner.calls[-2]
    assert row_argv == ROW_ARGV
    assert options == {"extra_env": {"TIP": TIP, "WORKER": WORKER, "LITERAL": "a; $(echo x)"}, "timeout": 1200}
    finish, _ = rig.runner.calls[-1]
    assert finish == ["python3", "-I", str(REPO / "operator/rows.py"), "finish", "--id", "q1",
                      "--by", "daemon turn 9", "--outcome", "done", "--note", "exit 0",
                      "--db", str(rig.db), "--away-log", str(rig.log)]
    assert sql(rig.db, "SELECT state FROM queue WHERE queue_id = 'q1'") == [("done",)]
    assert sql(rig.db, "SELECT outcome FROM claims WHERE event_id = 'q1'") == [("done: exit 0",)]
    lines = rig.log.read_text().splitlines()
    assert len(lines) == 2
    assert "rows finish q1: done: exit 0" in lines[0]
    assert "act run-row q1: run.sh exit 0" in lines[1]
    assert sorted(p.name for p in rig.db.parent.iterdir()) == ["operator.db"]


@pytest.mark.parametrize("defect,message", [
    ("no-claim", "no claim"), ("holder", "held by"), ("finished", "finished"),
    ("missing", "missing"), ("state", "not claimed"), ("grant", "grant"),
    ("no-grant", "grant"), ("expired", "expiry"), ("expiry-now", "expiry"),
    ("bound", "bounds"), ("candidate-bound", "bounds"), ("failed-bounds", "read failed"),
    ("bad-bounds", "bounds"), ("worker", "worker"), ("failed-worker", "read failed"),
    ("unknown-requires", "requires unknown"), ("draining", "no_draining_pinned_epics"),
    ("missing-revision", "no_draining_pinned_epics"), ("failed-list", "read failed"),
    ("bad-list", "running epics"), ("failed-query", "read failed"),
    ("tilde", "~"), ("unknown-env", "unknown @"), ("bad-tip", "landing tip"),
    ("failed-tip", "read failed"), ("marker", "already ran"),
])
def test_run_row_refusals_leave_claim_and_row_untouched(rig, capsys, defect, message):
    queued(rig)
    if defect == "no-claim":
        sql(rig.db, "DELETE FROM claims")
    elif defect == "holder":
        sql(rig.db, "UPDATE claims SET claimed_by = 'another session'")
    elif defect == "finished":
        sql(rig.db, "UPDATE claims SET outcome = 'done: earlier'")
    elif defect == "missing":
        sql(rig.db, "DELETE FROM queue")
    elif defect == "state":
        sql(rig.db, "UPDATE queue SET state = 'pending'")
    elif defect == "grant":
        sql(rig.db, "UPDATE grants SET state = 'revoked'")
    elif defect == "no-grant":
        sql(rig.db, "DELETE FROM grants")
    elif defect in ("expired", "expiry-now"):
        sql(rig.db, "UPDATE queue SET expires_at = ?", ("2000-01-01T00:00:00Z" if defect == "expired" else NOW.isoformat(),))
    elif defect in ("bound", "candidate-bound"):
        bounds = BOUNDS.replace("run_granted_queued_row", "observe")
        if defect == "candidate-bound":
            bounds += "candidates:\n  - action: run_granted_queued_row\n"
        rig.runner.responses["bounds"] = base64.b64encode(bounds.encode()).decode()
    elif defect == "bad-bounds":
        rig.runner.responses["bounds"] = "x"
    elif defect.startswith("failed-"):
        kind = defect.removeprefix("failed-")
        rig.runner.responses[kind] = subprocess.CompletedProcess([], 1, "", kind + " failed")
    elif defect == "worker":
        rig.runner.responses["worker"] = "CurrentVersionBuildID\n"
    elif defect == "unknown-requires":
        sql(rig.db, "UPDATE queue SET requires = '[\"unknown\"]'")
    elif defect in ("draining", "missing-revision"):
        revision = {"worker_revision": "oldold12"} if defect == "draining" else {}
        rig.runner.responses["query"] = json.dumps({"queryResult": [revision]})
    elif defect == "bad-list":
        rig.runner.responses["list"] = "{}"
    elif defect == "tilde":
        sql(rig.db, "UPDATE queue SET run = '[\"/bin/bash\",\"~/run.sh\"]'")
    elif defect == "unknown-env":
        sql(rig.db, "UPDATE queue SET env = '{\"X\":\"@who\"}'")
    elif defect == "bad-tip":
        rig.runner.responses["tip"] = "not a sha"
    elif defect == "marker":
        marker = rig.root / "turns/ran/q1"
        marker.parent.mkdir(parents=True)
        marker.write_text("previous run")
    before = state(rig)
    assert run_queued(rig) == 1
    assert message in capsys.readouterr().err
    assert state(rig) == before
    assert all(Recorder.kind(argv) not in ("row", "finish") for argv, _ in rig.runner.calls)
    if defect != "marker":
        assert not (rig.root / "turns/ran/q1").exists()


@pytest.mark.parametrize("result,note,code", [
    (subprocess.CompletedProcess([], 7, "", "failed"), "failed: exit 7", 1),
    (subprocess.TimeoutExpired(ROW_ARGV, 1200), "failed: timeout", 1),
    (FileNotFoundError("missing executable"), "failed: not started: missing executable", 1),
    (OSError("cannot start"), "failed: not started: cannot start", 1),
    (ValueError("embedded null byte"), "failed: not started: embedded null byte", 1),
])
def test_row_failures_are_finished_and_logged_without_retry(rig, result, note, code):
    queued(rig)
    rig.runner.responses["row"] = result
    assert run_queued(rig) == code
    assert sql(rig.db, "SELECT outcome FROM claims") == [(note,)]
    assert sql(rig.db, "SELECT state FROM queue") == [("failed",)]
    assert (rig.root / "turns/ran/q1").is_file()
    assert "act run-row q1: run.sh " in rig.log.read_text()
    assert ("not started" if "not started" in note else "exit ") in rig.log.read_text().splitlines()[-1]
    calls = len(rig.runner.calls)
    assert run_queued(rig) == 1
    assert len(rig.runner.calls) == calls


def test_lost_finish_is_not_run_a_second_time(rig):
    queued(rig, requires="[]", env="{}")
    rig.runner.responses["finish"] = subprocess.CompletedProcess([], 3, "", "database locked")
    assert run_queued(rig) == 3
    assert sql(rig.db, "SELECT outcome FROM claims") == [(None,)]
    assert (rig.root / "turns/ran/q1").is_file()
    assert run_queued(rig) == 1
    assert sum(Recorder.kind(argv) == "row" for argv, _ in rig.runner.calls) == 1


@pytest.mark.parametrize("bad_db", ["operator.db", "elsewhere/operator.db", "operator/other.db"])
def test_run_row_requires_the_shared_database_layout(rig, bad_db):
    before = state(rig)
    assert rig.act.main(["run-row", "q1", "--by", "X", "--db", str(rig.root / bad_db)],
                        now=NOW, runner=rig.runner) == 2
    assert state(rig) == before
    assert rig.runner.calls == []


def test_marker_creation_failure_runs_nothing_and_keeps_claim(rig):
    queued(rig)
    (rig.root / "turns").write_text("not a directory")
    before = state(rig)
    assert run_queued(rig) == 3
    assert state(rig) == before
    assert all(Recorder.kind(argv) not in ("row", "finish") for argv, _ in rig.runner.calls)


VERBS = [("press", ESC, "RETRY", "--by", "X"), ("answer", QUESTION, "text", "--by", "X"),
         ("run-row", "q1", "--by", "daemon turn 9"), ("defer", QUESTION, "--reason", "ask", "--by", "X"),
         ("status", EPIC), ("pending",), ("show", ESC)]


@pytest.mark.parametrize("argv", VERBS)
@pytest.mark.parametrize("flags", [("--db", "x"), ("--store", "x"), ("--away-log", "x"),
                                  ("--db=x",), ("--store=x",), ("--away-log=x",), ("--away", "x")])
def test_every_verb_refuses_all_path_spellings_inside_turn(rig, monkeypatch, argv, flags):
    monkeypatch.setenv("ERGANE_TURN_DIR", str(rig.root / "turns/9"))
    before = state(rig)
    assert rig.act.main([*argv, *flags], now=NOW, runner=rig.runner) == 2
    assert rig.runner.calls == []
    assert state(rig) == before
    assert not (rig.root / "turns/9/handled.json").exists()


def test_run_row_inside_turn_uses_its_own_claim_and_default_paths(rig, monkeypatch):
    # Since 289 the turn is entered through its unit and its row, not an environment variable alone.
    queued(rig)
    inside_turn(rig, monkeypatch, "q1")
    before = state(rig)
    assert rig.act.main(["run-row", "q1", "--by", "daemon turn 8"], now=NOW, runner=rig.runner) == 1
    assert state(rig) == before and rig.runner.calls == []
    assert rig.act.main(["run-row", "q1", "--by", "daemon turn 9"], now=NOW, runner=rig.runner) == 0
    finish = rig.runner.calls[-1][0]
    assert "--db" not in finish and "--away-log" not in finish
    assert sql(rig.db, "SELECT outcome FROM claims") == [("done: exit 0",)]


def test_defer_is_only_inside_a_turn_and_records_handled_id_and_reason(rig, monkeypatch):
    # Since 289 the turn is entered through its unit and its row, and its --by is its own name.
    question(rig)
    argv = ["defer", QUESTION, "--reason", "  ask-42\nneeds Bryan  ", "--by", "daemon turn 9"]
    before = state(rig)
    assert rig.act.main(argv, now=NOW, runner=rig.runner) == 2
    assert state(rig) == before
    turn_dir = inside_turn(rig, monkeypatch, "b" * 64)
    assert rig.act.main(argv, now=NOW, runner=rig.runner) == 0
    assert json.loads((turn_dir / "handled.json").read_text()) == {"id": QUESTION, "reason": "ask-42\nneeds Bryan"}
    line, = rig.log.read_text().splitlines()
    assert "act defer " + QUESTION + ": deferred: ask-42 needs Bryan" in line
    assert rig.runner.calls == []


@pytest.mark.parametrize("offered,resolved,code", [(["RETRY"], False, 1), (["KILL"], False, 1),
                                                  (["KILL_EPIC"], False, 0), (["RETRY"], True, 0)])
def test_defer_cannot_abandon_an_escalation_the_bounds_answer(rig, monkeypatch, capsys, offered, resolved, code):
    sql(rig.store, "UPDATE escalations SET choices = ?", (json.dumps(offered),))
    if resolved:
        sql(rig.store, "UPDATE escalations SET resolution = 'RETRY', resolved_at = 'x'")
    # Since 289 the turn is entered through its unit and its row, and its --by is its own name.
    turn = inside_turn(rig, monkeypatch, "a" * 64)
    before = state(rig)
    assert rig.act.main(["defer", ESC, "--reason", "ask", "--by", "daemon turn 9"], now=NOW, runner=rig.runner) == code
    if code:
        assert "press it" in capsys.readouterr().err
        assert state(rig) == before and not (turn / "handled.json").exists()
    else:
        assert json.loads((turn / "handled.json").read_text())["id"] == ESC
    # Since 289 an unresolved escalation offering RETRY, or KILL and not RETRY, costs one bounds read; no other
    # escalation does.
    assert rig.runner.calls == ([bounds_read(rig)] if offered in (["RETRY"], ["KILL"]) and not resolved else [])


@pytest.mark.parametrize("reason", [" \n\t", "x" * 401], ids=["empty", "too-long"])
def test_defer_requires_a_bounded_reason(rig, monkeypatch, reason):
    # Since 289 the turn is entered through its unit and its row, so the host's cgroup file is never read.
    inside_turn(rig, monkeypatch, "b" * 64)
    before = state(rig)
    assert rig.act.main(["defer", QUESTION, "--reason", reason, "--by", "daemon turn 9"],
                        now=NOW, runner=rig.runner) == 1
    assert state(rig) == before


@pytest.mark.parametrize("verb", ["press", "answer", "defer"])
def test_untrusted_log_fields_cannot_forge_lines_and_are_cut_to_400(rig, monkeypatch, verb):
    question(rig)
    by = "X\n\t- forged line " + "x" * 410
    if verb == "press":
        code = invoke(rig, "press", ESC, "RETRY", "--by", by)
    elif verb == "answer":
        code = invoke(rig, "answer", QUESTION, "answer\n\t- forged answer", "--by", by)
    else:
        # Since 289 inside a turn --by is the turn's own name, so the forged text goes in --reason: at most 400
        # characters, and still carrying the line past 400.
        inside_turn(rig, monkeypatch, "b" * 64)
        reason = "ask\n\t- forged reason " + "x" * 370
        code = rig.act.main(["defer", QUESTION, "--reason", reason, "--by", "daemon turn 9"],
                            now=NOW, runner=rig.runner)
    assert code == 0
    text = rig.log.read_text()
    assert len(text) == 401 and text.endswith("\n")
    assert len(text.splitlines()) == 1
    assert "\t" not in text and "  " not in text


@pytest.mark.parametrize("verb", ["press", "answer"])
def test_failed_floor_actions_still_append_one_log_line(rig, verb):
    question(rig)
    rig.runner.responses["cli"] = subprocess.CompletedProcess([], 8, "", "action failed")
    argv = ("press", ESC, "RETRY") if verb == "press" else ("answer", QUESTION, "text")
    assert invoke(rig, *argv, "--by", "X") == 1
    assert len(rig.log.read_text().splitlines()) == 1
    assert "exit 8" in rig.log.read_text()


def test_away_log_failure_is_distinct_from_action_failure(rig):
    rig.log.mkdir()
    assert invoke(rig, "press", ESC, "RETRY", "--by", "X") == 5
    assert len(rig.runner.calls) == 2  # since 289 the bounds read and the resolve


@pytest.mark.parametrize("path", ["db", "store"])
def test_missing_database_is_not_created_and_returns_3(rig, path):
    missing = rig.root / "missing.db"
    argv = ["press", ESC, "RETRY", "--by", "X", "--db", str(missing if path == "db" else rig.db),
            "--store", str(missing if path == "store" else rig.store), "--away-log", str(rig.log)]
    assert rig.act.main(argv, now=NOW, runner=rig.runner) == 3
    assert not missing.exists() and not rig.log.exists()
    assert rig.runner.calls == []


def test_reads_quote_database_uri_metacharacters(rig):
    for name in ("db", "store"):
        old = getattr(rig, name)
        new = old.with_name("question?hash#" + old.name)
        old.rename(new)
        setattr(rig, name, new)
    assert invoke(rig, "press", ESC, "RETRY", "--by", "X") == 0


def test_runner_uses_a_fixed_wrapper_with_positional_argv_and_updates_env(rig, monkeypatch):
    calls = []
    def record(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, "", "")
    monkeypatch.setattr(rig.act.subprocess, "run", record)
    argv = ["/deployed/command", "literal ; $(touch bad)\nnext"]
    for wrapped in (False, True):
        rig.act.run(argv, env_script=wrapped, extra_env={"TURN_TEST": "literal"}, timeout=12)
    assert calls[0][0] == argv
    assert calls[1][0] == ["bash", "-c", 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"', "_", *argv]
    for _, options in calls:
        assert "shell" not in options
        assert options["cwd"] == rig.act.CHECKOUT
        assert options["stdin"] == subprocess.DEVNULL
        assert options["env"]["TURN_TEST"] == "literal"
        assert options["env"]["ERGANE_OPS_DIR"] == str(rig.root)
        assert options["timeout"] == 12


def test_module_imports_only_standard_library_and_loads_wake_only_lazily(rig, monkeypatch):
    tree = ast.parse((REPO / "operator/act.py").read_text())
    imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    for node in imports:
        names = [node.module] if isinstance(node, ast.ImportFrom) else [item.name for item in node.names]
        assert all(name.split(".")[0] in sys.stdlib_module_names for name in names)
    def forbidden(*args, **kwargs):
        pytest.fail("importing act.py must not load wake.py")
    spec = importlib.util.spec_from_file_location("act_lazy_control", REPO / "operator/act.py")
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(importlib.util, "spec_from_file_location", forbidden)
    spec.loader.exec_module(module)
    assert module.TREE == REPO
    assert module.ergane("build", "status", EPIC)[0] == str(REPO / ".venv/bin/ergane")


@pytest.mark.parametrize("execution", [{"workflowId": None}, {"workflowId": 7},
                                       {"workflowId": ""}, {"workflowId": "epic-x", "runId": 7}])
def test_unreadable_running_epic_identity_refuses_without_running_row(rig, execution):
    queued(rig)
    rig.runner.responses["list"] = json.dumps([{"execution": execution}])
    before = state(rig)
    assert run_queued(rig) == 1
    assert state(rig) == before
    assert all(Recorder.kind(argv) not in ("row", "finish") for argv, _ in rig.runner.calls)


def test_an_empty_turn_variable_cannot_bypass_the_path_guard(rig, monkeypatch):
    monkeypatch.setenv("ERGANE_TURN_DIR", "")
    before = state(rig)
    assert invoke(rig, "press", ESC, "RETRY", "--by", "X") == 2
    assert rig.runner.calls == [] and state(rig) == before


def test_real_runner_keeps_shell_syntax_literal_and_evaluates_only_the_fixed_env_script(rig):
    checkout = rig.act.CHECKOUT
    (checkout / "scripts").mkdir(parents=True)
    env_script = checkout / "scripts/ergane-env.sh"
    env_script.write_text("#!/bin/sh\necho 'export WRAPPED_TEST=from-script'\n")
    env_script.chmod(0o755)
    receiver = rig.root / "receive.py"
    receiver.write_text("import json, os, sys\nprint(json.dumps([sys.argv[1:], os.environ['WRAPPED_TEST'], os.environ['EXTRA_TEST']]))\n")
    unwanted = rig.root / "injected"
    argument = f"literal ; $(touch {unwanted})\n'quoted'"
    result = rig.act.run([sys.executable, "-I", str(receiver), argument], env_script=True,
                         extra_env={"EXTRA_TEST": "one literal value"})
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [[argument], "from-script", "one literal value"]
    assert not unwanted.exists()

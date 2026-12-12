"""Bounded turns: real rows.py writes, fake units and Claude, temporary state only."""

import importlib.util
import json
import os
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc).replace(microsecond=0)


def load(name):
    spec = importlib.util.spec_from_file_location("operator_282_" + name, REPO / "operator" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stamp(moment):
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


class Rig:
    def __init__(self, root):
        self.root, self.db = root, root / "operator" / "operator.db"
        self.wake = load("wake")
        self.wake.open_db(self.db).close()
        load("rows").open_rows(self.db).close()
        self.calls = []
        self.units = {}
        self.usage = "Current week (all models): 49% used"
        self.claim_exit = self.launch_exit = 0
        self.checkout = root / "checkout"
        self.checkout.mkdir()
        self.store = root / "verification.db"
        with sqlite3.connect(self.store) as conn:
            for table in ("escalations", "questions"):
                conn.execute(f"CREATE TABLE {table} (workflow_id TEXT, resolution TEXT)")
        self.transcripts = root / "transcripts"
        self.transcripts.mkdir()

    def sql(self, sql, args=()):
        with sqlite3.connect(self.db) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(sql, args)]

    def event(self, kind="escalation_pending", cls="deadline", target="ergane", age=0):
        subject = f"waiting-{len(self.sql('SELECT * FROM events'))}"
        event_id = self.wake.event_id(kind, subject)
        last = self.sql("SELECT snapshot FROM wakes WHERE snapshot IS NOT NULL ORDER BY wake_id DESC LIMIT 1")
        pending = json.loads(last[0]["snapshot"]) if last else {"escalations": {}, "questions": {}}
        if kind in ("escalation_pending", "question_new", "question_near_expiry"):
            pending["escalations" if kind == "escalation_pending" else "questions"][subject] = {}
        with sqlite3.connect(self.db) as conn:
            wake_id = conn.execute("INSERT INTO wakes (taken_at, outcome, snapshot) VALUES (?, 'ok', ?)",
                                   (stamp(NOW - timedelta(seconds=age)), json.dumps(pending))).lastrowid
            conn.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (event_id, wake_id, cls, kind, subject, target,
                          json.dumps({"epic": "epic-x", "node": "us1", "text": "detail"}), "turn"))
        return event_id

    def runner(self, argv, *, env_script=False, timeout=60):
        self.calls.append((list(argv), env_script, timeout))
        if len(argv) > 2 and str(argv[2]).endswith("/rows.py"):
            if argv[3] == "claim":
                starting, = self.sql("SELECT * FROM turns WHERE outcome='starting' ORDER BY turn_id DESC LIMIT 1")
                assert starting["claim_id"] == argv[argv.index("--id") + 1]
                if self.claim_exit not in (0, 5):
                    return subprocess.CompletedProcess(argv, self.claim_exit, "", "fixture claim error")
            env = {**os.environ, "ERGANE_OPS_DIR": str(self.root)}
            env.pop("ERGANE_TURN_DIR", None)
            result = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout)
            if argv[3] == "claim" and self.claim_exit == 5:
                assert result.returncode == 0
                return subprocess.CompletedProcess(argv, 5, "", "fixture log failure after commit")
            return result
        if argv[0] == "systemd-run":
            if not self.launch_exit:
                self.units[argv[argv.index("--unit") + 1]] = "active"
            return subprocess.CompletedProcess(argv, self.launch_exit, "", "fixture launch error" if self.launch_exit else "")
        if argv[0] == "systemctl":
            state = self.units.get(argv[-1], "inactive")
            return subprocess.CompletedProcess(argv, 0 if state == "active" else 3, state, "")
        if argv[1:3] == ["-p", "/usage"]:
            if isinstance(self.usage, Exception):
                raise self.usage
            return subprocess.CompletedProcess(argv, 0, self.usage, "")
        raise AssertionError(f"unexpected external command: {argv}")

    def act(self, lanes=("deadline",), now=NOW):
        load("turns").act_on(self.db, now, set(lanes), runner=self.runner, ops=self.root,
                             tree=REPO, checkout=self.checkout, store=self.store, transcripts=self.transcripts)

    def turns(self):
        return self.sql("SELECT * FROM turns ORDER BY turn_id")

    def stop(self, turn, result=None):
        self.units[turn["unit"]] = "inactive"
        if result is not None:
            (self.root / "turns" / str(turn["turn_id"]) / "result.json").write_text(json.dumps(result))

    def resolve(self, event_id, resolution):
        event, = self.sql("SELECT * FROM events WHERE event_id=?", (event_id,))
        table = "escalations" if event["kind"] == "escalation_pending" else "questions"
        with sqlite3.connect(self.store) as conn:
            conn.execute(f"DELETE FROM {table} WHERE workflow_id=?", (event["subject"],))
            conn.execute(f"INSERT INTO {table} VALUES (?, ?)", (event["subject"], resolution))

    def lapse(self, event_id):
        self.sql("UPDATE claims SET lease_until=? WHERE event_id=?",
                 (stamp(datetime.now(timezone.utc) - timedelta(days=1)), event_id))

    def history(self, count, age):
        self.act(lanes=())  # Create only turns schema.
        for n in range(count):
            self.sql("INSERT INTO turns (lane, claim_id, claimed_as, unit, session_id, started_at, ended_at, outcome) "
                     "VALUES ('ordinary', ?, 'fixture', 'old-unit', 'old-session', ?, ?, 'done')",
                     (f"history-{n}", stamp(NOW - timedelta(seconds=age)), stamp(NOW - timedelta(seconds=age))))


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)
    return Rig(tmp_path)


def test_a_fresh_deadline_claims_then_starts_a_bounded_unit(rig):
    event = rig.event()
    before = len(rig.sql("SELECT * FROM claims"))
    rig.act()
    turn, = rig.sql("SELECT * FROM turns")
    assert (turn["lane"], turn["claim_id"], turn["outcome"]) == ("deadline", event, "running")
    assert len(rig.sql("SELECT * FROM claims")) == before + 1
    claim, = rig.sql("SELECT * FROM claims WHERE event_id = ?", (event,))
    assert claim["claimed_by"] == f"daemon turn {turn['turn_id']}" and claim["holder_pid"] is None
    assert datetime.fromisoformat(claim["lease_until"]) - datetime.fromisoformat(claim["claimed_at"]) == timedelta(minutes=12)
    argv = next(c[0] for c in rig.calls if c[0][0] == "systemd-run")
    assert "RuntimeMaxSec=600" in argv
    assert not any(c[0][1:3] == ["-p", "/usage"] for c in rig.calls)


def test_main_records_the_same_wake_then_acts(rig, monkeypatch, capsys):
    from importlib.machinery import ModuleSpec

    seen = []
    wake = rig.wake

    def record(sources, db, now):
        assert str(db) == str(rig.db)
        seen.append("wake")
        with sqlite3.connect(db) as conn:
            return conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (stamp(now),)).lastrowid

    def act(db, now, lanes, **kwargs):
        assert seen[-1] == "wake"
        assert lanes == {"deadline", "judgment"}
        assert kwargs == {"ops": rig.root, "checkout": rig.checkout}
        assert rig.sql("SELECT * FROM wakes")[-1]["outcome"] == "ok"
        seen.append("act")

    class Loader:
        def create_module(self, spec):
            return None

        def exec_module(self, module):
            module.act_on = act

    monkeypatch.setattr(wake, "wake", record)
    monkeypatch.setattr(wake, "CliSources", lambda checkout: checkout)
    monkeypatch.setattr(importlib.util, "spec_from_file_location",
                        lambda name, path: ModuleSpec(name, Loader(), origin=str(path)))
    assert wake.main(["--dry-run", "--checkout", str(rig.checkout), "--db", str(rig.db)]) == 0
    assert seen == ["wake"]
    assert wake.main(["--act", "deadline,judgment", "--checkout", str(rig.checkout), "--db", str(rig.db)]) == 0
    assert seen == ["wake", "wake", "act"]

    def bad_act(*args, **kwargs):
        raise RuntimeError("fixture act error")

    act = bad_act
    assert wake.main(["--act", "deadline,judgment", "--checkout", str(rig.checkout), "--db", str(rig.db)]) == 6
    assert "fixture act error" in capsys.readouterr().err
    before = len(rig.sql("SELECT * FROM wakes"))
    monkeypatch.setattr(wake, "wake", lambda *args: rig.sql(
        "INSERT INTO wakes (taken_at, outcome) VALUES (?, 'unavailable: fixture') RETURNING wake_id", (stamp(NOW),))[0]["wake_id"])
    assert wake.main(["--act", "deadline", "--checkout", str(rig.checkout), "--db", str(rig.db)]) == 0
    assert len(rig.sql("SELECT * FROM wakes")) == before + 1


@pytest.mark.parametrize("args,source", [([], False), (["--act", "bogus"], False),
    (["--act", "deadline", "--db", "bad.db"], False), (["--act", "deadline"], True)])
def test_invalid_act_writes_nothing(tmp_path, args, source):
    db = tmp_path / "operator" / "operator.db"
    script = REPO / "operator/wake.py"
    command = ["python3", "-I", "-c", script.read_text()] if source else ["python3", "-I", str(script)]
    result = subprocess.run([*command, "--checkout", str(tmp_path), "--db", str(db), *args],
                            capture_output=True, text=True, timeout=10)
    assert result.returncode == 2, result.stderr
    assert not db.exists() and not (tmp_path / "operator").exists()
    if not args:
        assert "--dry-run" in result.stderr and "--act" in result.stderr
    if source:
        assert "--act runs only from the deployed file" in result.stderr


def test_the_brief_adds_turns_after_counts_under_the_original_title(rig):
    brief = load("session-brief")
    rig.event()
    before = brief.wake_daemon(rig.db, NOW)
    rig.act()
    rig.sql("INSERT INTO holds VALUES ('fixture', 'held: cap 6/h', ?, ?)", (stamp(NOW), stamp(NOW)))
    body = brief.wake_daemon(rig.db, NOW)
    lines = body.splitlines()
    counts = next(i for i, line in enumerate(lines) if line.startswith("Last 24 h:"))
    assert lines[counts + 1] == "Turns: 1 running; last 24 h: deadline running 1; latest hold: held: cap 6/h (0 min ago)."
    assert "Turns:" not in before and len(body) <= 700 and len(lines[counts + 1]) <= 300
    assert 'section("Wake daemon (dry-run)"' in (REPO / "operator/session-brief.py").read_text()


def test_the_unit_uses_the_declared_command_and_rendered_settings(rig):
    # Since 287, the system prompt is rendered into the turn's directory beside settings.
    event = rig.event()
    rig.sql("UPDATE events SET detail=? WHERE event_id=?", ('{"text":"$(touch /forbidden); x"}', event))
    rig.act()
    turn, = rig.turns()
    argv = next(c[0] for c in rig.calls if c[0][0] == "systemd-run")
    directory = rig.root / "turns" / str(turn["turn_id"])
    claude = load("turns").CLAUDE
    prompt = argv[argv.index("-p") + 1]
    assert prompt.startswith(f"Lane: deadline. Claimed as: daemon turn {turn['turn_id']}.")
    assert "deadline escalation_pending waiting-0 (target ergane)" in prompt
    assert 'Detail: {"text":"$(touch /forbidden); x"}' in prompt and len(prompt) <= 2000
    assert argv == [
        "systemd-run", "--user", "--quiet", "--collect", "--unit", turn["unit"],
        "--property", "RuntimeMaxSec=600", "--working-directory", str(rig.checkout),
        "--setenv", f"ERGANE_OPS_DIR={rig.root}", "--setenv", f"ERGANE_TURN_DIR={directory}",
        "--setenv", "BASH_DEFAULT_TIMEOUT_MS=1800000", "--setenv", "BASH_MAX_TIMEOUT_MS=1800000",
        "--", "/bin/sh", "-c", 'exec "$0" "$@" >"$ERGANE_TURN_DIR/result.json" 2>"$ERGANE_TURN_DIR/stderr.txt"',
        str(claude), "-p", prompt, "--model", "claude-opus-5-5", "--effort", "xhigh",
        "--permission-mode", "dontAsk", "--permission-prompts", "none", "--setting-sources", "",
        "--settings", str(directory / "settings.json"), "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--append-system-prompt-file", str(directory / "turn.md"), "--max-turns", "40",
        "--output-format", "json", "--session-id", turn["session_id"]]
    import uuid

    assert str(uuid.UUID(turn["session_id"])) == turn["session_id"]
    assert turn["unit"] == f"ergane-operator-turn-{turn['turn_id']}-{turn['session_id'][:8]}"
    settings = json.loads((directory / "settings.json").read_text())
    assert settings["permissions"]["defaultMode"] == "dontAsk"
    assert f"Read(/{rig.checkout}/**)" in settings["permissions"]["allow"]
    assert f"Bash(python3 -I {REPO}/operator/act.py press *)" in settings["permissions"]["allow"]
    assert settings["hooks"]["SessionStart"][0]["hooks"][0]["command"].endswith(str(rig.checkout))
    assert sorted(p.name for p in rig.db.parent.iterdir()) == ["operator.db"]


def test_deadlines_bypass_a_running_ordinary_turn_and_judgment_waits_then_runs(rig):
    first = rig.event("node_failed", "needs_judgment")
    rig.act(("judgment",))
    ordinary, = rig.turns()
    assert ordinary["lane"] == "ordinary"
    command = next(c[0] for c in rig.calls if c[0][0] == "systemd-run")
    assert "RuntimeMaxSec=1800" in command
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (first,))
    assert datetime.fromisoformat(claim["lease_until"]) - datetime.fromisoformat(claim["claimed_at"]) == timedelta(minutes=35)
    deadline = rig.event()
    waiting = rig.event("node_failed", "needs_judgment")
    before = len(rig.turns())
    rig.usage = "unreadable"
    rig.calls.clear()
    rig.act(("deadline", "judgment"))
    assert len(rig.turns()) == before + 1
    assert rig.turns()[-1]["claim_id"] == deadline
    hold, = rig.sql("SELECT * FROM holds WHERE subject=?", (waiting,))
    assert hold["reason"] == "held: an ordinary turn is running"
    assert not any(c[0][1:3] == ["-p", "/usage"] for c in rig.calls)
    rig.stop(ordinary, {"is_error": False})
    rig.act(("judgment",), now=NOW + timedelta(seconds=1))
    assert len(rig.turns()) == before + 2
    assert rig.turns()[-1]["claim_id"] == waiting
    assert len(rig.sql("SELECT * FROM holds WHERE subject=?", (waiting,))) == 0


@pytest.mark.parametrize("count,age,reason", [(6, 3590, "held: cap 6/h"), (60, 86390, "held: cap 60/24h")])
def test_caps_hold_ordinary_but_never_deadlines_and_later_release(rig, count, age, reason):
    rig.history(count, age)
    event = rig.event("node_failed", "needs_judgment")
    deadline = rig.event()
    before = len(rig.turns())
    rig.act(("deadline", "judgment"))
    assert len(rig.turns()) == before + 1 and rig.turns()[-1]["claim_id"] == deadline
    assert rig.sql("SELECT reason FROM holds WHERE subject=?", (event,))[0]["reason"] == reason
    assert not any(c[0][1:3] == ["-p", "/usage"] for c in rig.calls)
    rig.act(("judgment",), now=NOW + timedelta(seconds=11))
    assert len(rig.turns()) == before + 2 and rig.turns()[-1]["claim_id"] == event


@pytest.mark.parametrize("text,reason", [
    ("Current week (all models): 50% used", "held: usage 50%"),
    ("Current week (all models): 73% used", "held: usage 73%"),
    ("Current week (Fable): 1% used", "held: usage unreadable"),
    (subprocess.TimeoutExpired("claude", 20), "held: usage unreadable")])
def test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed(rig, text, reason):
    event = rig.event("node_failed", "needs_judgment")
    rig.usage = text
    rig.act(lanes=())
    before = len(rig.turns())
    rig.act(("judgment",))
    assert len(rig.turns()) == before
    hold, = rig.sql("SELECT * FROM holds WHERE subject=?", (event,))
    assert hold["reason"] == reason
    reads = [c for c in rig.calls if c[0][1:3] == ["-p", "/usage"]]
    assert len(reads) == 1 and reads[0][2] == 20
    assert reads[0][0][1:] == ["-p", "/usage", "--setting-sources", "", "--strict-mcp-config",
        "--mcp-config", '{"mcpServers":{}}', "--permission-mode", "dontAsk", "--permission-prompts", "none",
        "--no-session-persistence"]
    rig.usage = "Current week (all models): 49% used\nCurrent week (all models): 99% used"
    rig.act(("judgment",), now=NOW + timedelta(seconds=599))
    assert len(rig.turns()) == before
    cached, = rig.sql("SELECT * FROM usage_reads")
    assert cached["percent"] == (int(reason.split()[-1][:-1]) if reason.endswith("%") else None)
    again, = rig.sql("SELECT * FROM holds WHERE subject=?", (event,))
    assert again["first_at"] == hold["first_at"] and again["last_at"] != hold["last_at"]
    assert len([c for c in rig.calls if c[0][1:3] == ["-p", "/usage"]]) == 1
    rig.act(("judgment",), now=NOW + timedelta(seconds=600))
    assert len(rig.turns()) == before + 1 and rig.turns()[-1]["claim_id"] == event
    assert len(rig.sql("SELECT * FROM usage_reads")) == 2
    assert len(rig.sql("SELECT * FROM holds WHERE subject=?", (event,))) == 0


def test_a_successful_usage_read_is_reused_for_the_next_ordinary_turn(rig):
    rig.event("node_failed", "needs_judgment")
    rig.act(("judgment",))
    first, = rig.turns()
    rig.stop(first, {"is_error": False})
    rig.event("node_failed", "needs_judgment")
    rig.usage = "Current week (all models): 100% used"
    rig.act(("judgment",), now=NOW + timedelta(seconds=599))
    assert len(rig.turns()) == 2 and rig.turns()[-1]["outcome"] == "running"
    assert len([c for c in rig.calls if c[0][1:3] == ["-p", "/usage"]]) == 1


@pytest.mark.parametrize("kind,cls,resolution,defer", [
    ("escalation_pending", "deadline", "RETRY", False),
    ("question_near_expiry", "deadline", "answered", False),
    ("question_new", "needs_judgment", None, True),
    ("node_failed", "needs_judgment", None, False)])
def test_reap_records_handled_results_finishes_claims_and_copies_transcripts(rig, kind, cls, resolution, defer):
    event = rig.event(kind, cls)
    rig.act(("deadline", "judgment"))
    turn, = rig.turns()
    directory = rig.root / "turns" / str(turn["turn_id"])
    if kind in ("escalation_pending", "question_new", "question_near_expiry"):
        rig.resolve(event, resolution)
    if defer:
        subject = rig.sql("SELECT subject FROM events WHERE event_id=?", (event,))[0]["subject"]
        (directory / "handled.json").write_text(json.dumps({"id": subject, "reason": "ask-1"}))
    transcript = '{"type":"assistant","message":"handled"}\n'
    (rig.transcripts / f"{turn['session_id']}.jsonl").write_text(transcript)
    rig.stop(turn, {"is_error": False, "session_id": turn["session_id"], "permission_denials": [{}, {}],
        "usage": {"input_tokens": 123, "output_tokens": 45, "cache_read_input_tokens": 67, "cache_creation_input_tokens": 89}})
    # is-active returns 3 for this stopped unit; it must still be reaped.
    rig.act(lanes=(), now=NOW + timedelta(seconds=10))
    ended, = rig.turns()
    assert ended["ended_at"] == stamp(NOW + timedelta(seconds=10)) and ended["outcome"] == "done"
    assert ended["session_id"] == turn["session_id"]
    assert [ended[k] for k in ("denials", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")] == [2, 123, 45, 67, 89]
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
    assert claim["outcome"].startswith("done")
    assert (directory / "transcript.jsonl").read_text() == transcript
    finish = next(c[0] for c in rig.calls if len(c[0]) > 3 and c[0][3] == "finish")
    assert finish[finish.index("--by") + 1] == turn["claimed_as"]


@pytest.mark.parametrize("result,resolution,expected", [
    (None, None, "killed"), ({"is_error": True, "subtype": "error_max_turns"}, None, "failed"),
    ({"is_error": False}, None, "unhandled"), ({"is_error": False}, "EXPIRED", "unhandled")])
def test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed(rig, result, resolution, expected):
    event = rig.event()
    rig.resolve(event, resolution)
    rig.act()
    first, = rig.turns()
    rig.stop(first, result)
    rig.act(lanes=())
    ended, = rig.turns()
    assert ended["outcome"] == expected and ended["ended_at"] == stamp(NOW)
    if expected == "failed":
        assert ended["note"] == "error_max_turns"
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
    assert claim["outcome"] is None
    before = len(rig.turns())
    rig.act()  # A stopped unit alone does not release its lease.
    assert len(rig.turns()) == before
    rig.lapse(event)
    rig.act()
    second = rig.turns()[-1]
    assert len(rig.turns()) == before + 1 and second["claimed_as"] != first["claimed_as"]
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
    assert claim["claimed_by"] == second["claimed_as"]
    rig.stop(second, result)
    rig.act(lanes=())
    assert rig.turns()[-1]["outcome"] == expected
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
    assert claim["outcome"].startswith("failed")
    assert rig.sql("SELECT reason FROM holds WHERE subject=?", (event,))[0]["reason"] == "held: 2 turns did not handle it"
    rig.lapse(event)
    rig.act()
    assert len(rig.turns()) == before + 1


@pytest.mark.parametrize("text", ["not json", "[]", '{"type":"result"}'])
def test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event(rig, text):
    event = rig.event()
    rig.act()
    first, = rig.turns()
    directory = rig.root / "turns" / str(first["turn_id"])
    rig.stop(first)
    (directory / "result.json").write_text(text)
    rig.act(lanes=())
    assert rig.turns()[0]["outcome"] == "killed"
    rig.lapse(event)
    rig.act()
    second = rig.turns()[-1]
    rig.stop(second, {"is_error": False})
    (rig.root / "turns" / str(second["turn_id"]) / "handled.json").write_text('{"id":"wrong-subject"}')
    rig.resolve(event, None)
    rig.act(lanes=())
    assert rig.turns()[-1]["outcome"] == "unhandled"


def test_a_starting_unit_gets_five_minutes_and_never_started_does_not_spend_a_retry(rig):
    event = rig.event()
    rig.resolve(event, None)
    rig.act()
    first, = rig.turns()
    rig.units[first["unit"]] = "activating"
    rig.act(lanes=())
    assert rig.turns()[0]["outcome"] == "running"
    rig.units[first["unit"]] = "inactive"
    rig.sql("UPDATE turns SET outcome='starting' WHERE turn_id=?", (first["turn_id"],))
    rig.act(lanes=(), now=NOW + timedelta(seconds=300))
    assert rig.turns()[0]["outcome"] == "starting"
    rig.act(lanes=(), now=NOW + timedelta(seconds=301))
    assert rig.turns()[0]["outcome"] == "killed" and rig.turns()[0]["note"] == "never started"
    rig.lapse(event)
    rig.act()
    second = rig.turns()[-1]
    rig.stop(second, {"is_error": False})
    rig.act(lanes=())
    assert rig.sql("SELECT outcome FROM claims WHERE event_id=?", (event,))[0]["outcome"] is None
    rig.lapse(event)
    rig.act()
    third = rig.turns()[-1]
    assert len(rig.turns()) == 3
    rig.stop(third, {"is_error": False})
    rig.act(lanes=())
    assert rig.sql("SELECT outcome FROM claims WHERE event_id=?", (event,))[0]["outcome"].startswith("failed")


@pytest.mark.parametrize("code,starts,reason", [(1, False, None), (3, False, "held: claim exit 3"), (5, True, None)])
def test_claim_exit_status_controls_starting_and_refusals_leave_no_turn(rig, code, starts, reason):
    event = rig.event()
    rig.act(lanes=())
    before = len(rig.turns())
    rig.claim_exit = code
    rig.act()
    assert len(rig.turns()) == before + int(starts)
    assert len([c for c in rig.calls if c[0][0] == "systemd-run"]) == int(starts)
    if reason:
        assert rig.sql("SELECT reason FROM holds WHERE subject=?", (event,))[0]["reason"] == reason
    if starts:
        assert rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))[0]["claimed_by"] == rig.turns()[-1]["claimed_as"]


def test_a_failed_systemd_launch_records_the_error_and_can_be_retried(rig):
    event = rig.event()
    rig.launch_exit = 1
    rig.act()
    first, = rig.turns()
    assert first["outcome"] == "failed" and first["note"] == "never started: fixture launch error"
    rig.lapse(event)
    rig.launch_exit = 0
    rig.act()
    assert len(rig.turns()) == 2 and rig.turns()[-1]["outcome"] == "running"


def test_candidates_filter_targets_age_pending_and_finished_or_live_claims(rig):
    # Since 286, the freshness window applies only to kinds without a waiting table.
    old = rig.event("node_failed", "needs_judgment", "ergane", age=3601)
    unknown_question = rig.event("question_new", "needs_judgment", "unknown")
    unknown_node = rig.event("node_failed", "needs_judgment", "unknown")
    answered_question = rig.event("question_near_expiry")
    answered_escalation = rig.event()
    live = rig.event()
    finished = rig.event()
    # Remove pending subjects from the last stored floor, followed by an ok
    # wake with no snapshot. Reaping must use the last *stored* floor.
    snapshot = json.loads(rig.sql("SELECT snapshot FROM wakes ORDER BY wake_id DESC LIMIT 1")[0]["snapshot"])
    for event in (answered_question, answered_escalation):
        subject = rig.sql("SELECT subject FROM events WHERE event_id=?", (event,))[0]["subject"]
        for table in ("escalations", "questions"):
            snapshot[table].pop(subject, None)
    rig.sql("UPDATE wakes SET snapshot=? WHERE wake_id=(SELECT max(wake_id) FROM wakes)", (json.dumps(snapshot),))
    rig.sql("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (stamp(NOW),))
    for event in (live, finished):
        assert load("rows").main(["claim", "--id", event, "--by", "session", "--db", str(rig.db),
                                  "--away-log", str(rig.root / "away-log.md")]) == 0
    rig.sql("UPDATE claims SET outcome='done: handled' WHERE event_id=?", (finished,))
    rig.act(lanes=())
    before = len(rig.turns())
    rig.act(("deadline", "judgment"))
    assert len(rig.turns()) == before
    assert {r["subject"] for r in rig.sql("SELECT * FROM holds")} == {unknown_question, unknown_node}
    for event in (old, answered_question, answered_escalation):
        assert len(rig.sql("SELECT * FROM holds WHERE subject=?", (event,))) == 0
    unknown_escalation = rig.event(target="unknown")
    fresh_boundary = rig.event("node_failed", "needs_judgment", "ergane", age=3600)
    rig.act(("deadline", "judgment"))
    assert len(rig.turns()) == before + 2
    assert {t["claim_id"] for t in rig.turns()} == {unknown_escalation, fresh_boundary}


def test_each_deadline_starts_before_the_oldest_ordinary_candidate(rig):
    newer = rig.event("node_failed", "needs_judgment")
    older = rig.event("node_failed", "needs_judgment", age=30)
    deadlines = {rig.event(), rig.event("question_near_expiry")}
    rig.act(("deadline", "judgment"))
    turns = rig.turns()
    assert {t["claim_id"] for t in turns[:2]} == deadlines
    assert turns[-1]["claim_id"] == older
    assert rig.sql("SELECT reason FROM holds WHERE subject=?", (newer,))[0]["reason"] == "held: an ordinary turn is running"


@pytest.mark.parametrize("lanes", [None, "", "deadline,judgment"])
def test_launcher_selects_act_only_for_nonempty_lanes(tmp_path, lanes):
    checkout, deployment, binaries = (tmp_path / name for name in ("checkout", "deployments", "bin"))
    (checkout / "scripts").mkdir(parents=True)
    (checkout / "scripts/ergane-env.sh").write_text('echo "export FIXTURE=1"\n')
    (checkout / "scripts/ergane-env.sh").chmod(0o755)
    deployed = deployment / "abcd1234/tree/operator/wake.py"
    deployed.parent.mkdir(parents=True)
    deployed.write_text("# fixture\n")
    binaries.mkdir()
    temporal = binaries / "temporal"
    temporal.write_text('#!/bin/sh\nprintf "CurrentVersionBuildID  abcd1234\\n"\n')
    temporal.chmod(0o755)
    # python3 is a recording executable; no deployed Python or real units run.
    python = binaries / "python3"
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$RECORD"\n')
    python.chmod(0o755)
    env = {"PATH": f"{binaries}:/usr/bin:/bin", "HOME": str(tmp_path), "RECORD": str(tmp_path / "argv"),
           "ERGANE_OPERATOR_CHECKOUT": str(checkout), "ERGANE_DEPLOYMENTS_DIR": str(deployment),
           "ERGANE_TEMPORAL_BIN": str(temporal)}
    if lanes is not None:
        env["ERGANE_OPERATOR_LANES"] = lanes
    result = subprocess.run([str(REPO / "operator/wake-current.sh")], env=env, capture_output=True, text=True, timeout=10)
    assert (result.returncode, result.stderr) == (0, "")
    assert (tmp_path / "argv").read_text().splitlines() == ["-I", str(deployed),
        *(["--act", lanes] if lanes else ["--dry-run"]), "--checkout", str(checkout)]


def test_finish_failure_keeps_a_turn_reapable(rig):
    event = rig.event()
    rig.act()
    first, = rig.turns()
    rig.resolve(event, "RETRY")
    rig.stop(first, {"is_error": False})
    original = rig.runner

    def runner(argv, **kwargs):
        if len(argv) > 3 and argv[3] == "finish":
            return subprocess.CompletedProcess(argv, 3, "", "fixture database locked")
        return original(argv, **kwargs)

    rig.runner = runner
    with pytest.raises(RuntimeError, match="finish exit 3"):
        rig.act(lanes=())
    assert rig.turns()[0]["outcome"] == "running"
    rig.runner = original
    rig.act(lanes=())
    assert rig.turns()[0]["outcome"] == "done"
    assert rig.sql("SELECT outcome FROM claims WHERE event_id=?", (event,))[0]["outcome"].startswith("done")


def test_default_runner_uses_the_named_checkout_and_fixed_env_wrapper(rig, monkeypatch):
    turns = load("turns")
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 3, "inactive", "")

    monkeypatch.setattr(subprocess, "run", run)
    result = turns.run(["example", "$(touch ignored)", "a b"], env_script=True, timeout=15, checkout=rig.checkout)
    argv, kwargs = calls[-1]
    assert argv == ["bash", "-c", 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"',
                    "_", "example", "$(touch ignored)", "a b"]
    assert kwargs["cwd"] == rig.checkout and kwargs["timeout"] == 15 and kwargs["stdin"] == subprocess.DEVNULL
    assert not kwargs.get("shell") and result.returncode == 3

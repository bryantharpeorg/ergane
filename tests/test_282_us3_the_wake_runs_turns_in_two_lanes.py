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
        pending = {"escalations": {}, "questions": {}}
        for row in self.sql("SELECT kind, subject FROM events") + [{"kind": kind, "subject": subject}]:
            table = "escalations" if row["kind"] == "escalation_pending" else "questions"
            pending[table][row["subject"]] = {}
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
            env = {**os.environ, "ERGANE_OPS_DIR": str(self.root)}
            env.pop("ERGANE_TURN_DIR", None)
            return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout)
        if argv[0] == "systemd-run":
            self.units[argv[argv.index("--unit") + 1]] = "active"
            return subprocess.CompletedProcess(argv, 0, "", "")
        if argv[0] == "systemctl":
            state = self.units.get(argv[-1], "inactive")
            return subprocess.CompletedProcess(argv, 0 if state == "active" else 3, state, "")
        if argv[1:3] == ["-p", "/usage"]:
            return subprocess.CompletedProcess(argv, 0, self.usage, "")
        raise AssertionError(f"unexpected external command: {argv}")

    def act(self, lanes=("deadline",), now=NOW):
        load("turns").act_on(self.db, now, set(lanes), runner=self.runner, ops=self.root,
                             tree=REPO, checkout=self.checkout, store=self.store, transcripts=self.transcripts)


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

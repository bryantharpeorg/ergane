"""Queue scheduling uses real rows.py writes and the US3 hybrid runner."""

import json
import sqlite3
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from tests.test_282_us3_the_wake_runs_turns_in_two_lanes import NOW, REPO, Rig, load, stamp


class QueueRig(Rig):
    def __init__(self, root):
        super().__init__(root)
        self.worker = "abcd1234"
        self.revisions = {"epic-first": "abcd1234", "epic-second": "abcd1234"}
        self.temporal_error = None

    def runner(self, argv, *, env_script=False, timeout=60):
        if Path(argv[0]).name != "temporal":
            return super().runner(argv, env_script=env_script, timeout=timeout)
        self.calls.append((list(argv), env_script, timeout))
        assert env_script and timeout == 15
        if isinstance(self.temporal_error, Exception):
            raise self.temporal_error
        if self.temporal_error is not None:
            return subprocess.CompletedProcess(argv, 0, self.temporal_error, "")
        if argv[1:4] == ["worker", "deployment", "describe"]:
            text = "CurrentVersionBuildID  " + self.worker
        elif argv[1:3] == ["workflow", "list"]:
            text = json.dumps([{"execution": {"workflowId": epic, "runId": "run-" + epic}}
                               for epic in self.revisions])
        elif argv[1:3] == ["workflow", "query"]:
            epic = argv[argv.index("-w") + 1]
            assert argv[argv.index("--run-id") + 1] == "run-" + epic
            text = json.dumps({"queryResult": [{"worker_revision": self.revisions[epic]}]})
        else:
            raise AssertionError(argv)
        return subprocess.CompletedProcess(argv, 0, text, "")

    def rows(self, verb, row_id, *args, now=None, by="Bryan"):
        return load("rows").main([verb, "--id", row_id, "--by", by, *args,
                                 "--db", str(self.db), "--away-log", str(self.root / "away-log.md")],
                                now=now or NOW)

    def queue(self, queue_id="dispatch-281", when=None, requires=(), expires=None):
        created = NOW - timedelta(minutes=2)
        assert self.rows("grant", queue_id, "--action", queue_id, "--scope", "dispatch 281",
                         "--source", "Bryan said so", now=created) == 0
        assert self.rows("queue", queue_id, "--grant", queue_id, "--when",
                         json.dumps(when if when is not None else {"epic": "epic-280-x", "status": "COMPLETED"}),
                         "--requires", json.dumps(requires), "--run", '["dispatch.py", "281"]',
                         "--expires", stamp(expires or NOW + timedelta(hours=4)), now=created) == 0
        return queue_id

    def floor_event(self, kind="epic_completed", *, epic="epic-280-x", node="us3", at=NOW):
        subject = f"{epic}/run-{len(self.sql('SELECT * FROM events'))}/{node}"
        event_id = self.wake.event_id(kind, subject)
        with sqlite3.connect(self.db) as conn:
            wake_id = conn.execute("INSERT INTO wakes (taken_at, outcome, snapshot) VALUES (?, 'ok', '{}')",
                                   (stamp(at),)).lastrowid
            conn.execute("INSERT INTO events VALUES (?, ?, 'milestone', ?, ?, 'ergane', ?, '')",
                         (event_id, wake_id, kind, subject, json.dumps({"epic": epic, "node": node})))
        return event_id

    def state(self, queue_id):
        return self.sql("SELECT state FROM queue WHERE queue_id=?", (queue_id,))[0]["state"]

    def hold(self, queue_id):
        return self.sql("SELECT reason FROM holds WHERE subject=?", (queue_id,))[0]["reason"]

    def due(self):
        return load("turns").due_rows(self.db, NOW)


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)
    return QueueRig(tmp_path)


def test_a_later_epic_completion_makes_the_pending_row_due(rig):
    queue_id = rig.queue()
    event_id = rig.floor_event()
    due = load("turns").due_rows(rig.db, NOW)
    assert [row["queue_id"] for row in due] == [queue_id]
    assert due[0]["event"]["event_id"] == event_id


def test_expire_transitions_only_a_past_pending_row_and_logs_once(rig):
    queue_id = rig.queue(expires=NOW - timedelta(seconds=1))
    before = (rig.root / "away-log.md").read_text()
    assert rig.rows("expire", queue_id, by="daemon") == 0
    row, = rig.sql("SELECT * FROM queue WHERE queue_id=?", (queue_id,))
    assert row["state"] == "expired" and row["updated_at"] == stamp(NOW)
    lines = (rig.root / "away-log.md").read_text()[len(before):].splitlines()
    assert len(lines) == 1
    assert f"(daemon): rows expire {queue_id}: expired at {row['expires_at']}" in lines[0]


@pytest.mark.parametrize("state,past", [("pending", False), ("claimed", True), ("done", True),
                                        ("failed", True), ("expired", True)])
def test_expire_refuses_without_writing(rig, state, past):
    queue_id = rig.queue(expires=NOW + timedelta(seconds=-1 if past else 1))
    rig.sql("UPDATE queue SET state=? WHERE queue_id=?", (state, queue_id))
    before_db, before_log = rig.db.read_bytes(), (rig.root / "away-log.md").read_bytes()
    assert rig.rows("expire", queue_id, by="daemon") == 1
    assert rig.db.read_bytes() == before_db
    assert (rig.root / "away-log.md").read_bytes() == before_log


def test_due_queue_claims_and_starts_an_ordinary_turn_with_the_exact_command(rig):
    queue_id = rig.queue()
    event_id = rig.floor_event()
    rig.act(("queue",))
    turn, = rig.turns()
    assert (turn["lane"], turn["claim_id"], turn["outcome"]) == ("ordinary", queue_id, "running")
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (queue_id,))
    assert claim["claimed_by"] == turn["claimed_as"] == f"daemon turn {turn['turn_id']}"
    assert rig.sql("SELECT state FROM queue WHERE queue_id=?", (queue_id,))[0]["state"] == "claimed"
    argv = next(c[0] for c in rig.calls if c[0][0] == "systemd-run")
    prompt = argv[argv.index("-p") + 1]
    event, = rig.sql("SELECT * FROM events WHERE event_id=?", (event_id,))
    assert f"Queued row {queue_id} is due:" in prompt
    assert f"epic_completed {event['subject']}" in prompt
    assert f"Grant {queue_id}: {queue_id}: dispatch 281." in prompt
    assert f'Run it with: python3 -I {REPO}/operator/act.py run-row {queue_id} --by "{turn["claimed_as"]}"' in prompt
    assert "RuntimeMaxSec=1800" in argv and len(prompt) <= 2000
    assert len(rig.sql("SELECT * FROM usage_reads")) == 1


def test_queue_lane_expires_pending_without_starting_a_turn(rig):
    queue_id = rig.queue(expires=NOW - timedelta(seconds=1))
    rig.floor_event()
    before = (rig.root / "away-log.md").read_text()
    rig.act(("queue",))
    assert rig.sql("SELECT state FROM queue WHERE queue_id=?", (queue_id,))[0]["state"] == "expired"
    assert len((rig.root / "away-log.md").read_text()[len(before):].splitlines()) == 1
    assert any(c[0][3:4] == ["expire"] for c in rig.calls)
    assert not rig.turns()


def test_without_queue_lane_the_brief_labels_due_through_one_read_only_connection(rig, monkeypatch):
    queue_id = rig.queue()
    rig.floor_event()
    rig.act(("deadline", "judgment"))
    assert not rig.turns()
    assert not rig.sql("SELECT * FROM claims WHERE event_id=?", (queue_id,))
    # URI quoting and exactly one connection also hold for a path with ? and #.
    renamed = rig.db.with_name("operator?#.db")
    rig.db.rename(renamed)
    brief = load("session-brief")
    original, connections = sqlite3.connect, []

    def connect(path, **kwargs):
        connections.append((path, kwargs))
        assert str(path) == renamed.resolve().as_uri() + "?mode=ro" and kwargs["uri"]
        return original(path, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", connect)
    body = brief.queue_section(renamed, NOW)
    assert f"- {queue_id} pending due (grant" in body
    assert len(connections) == 1


EPIC_WHEN = {"epic": "epic-280-x", "status": "COMPLETED"}
NODE_WHEN = {"epic": "epic-280-x", "node": "us3", "state": "MERGED"}
LANDING_WHEN = {"landing_tip_moved": True}


@pytest.mark.parametrize("when,kind,epic,node,offset,due", [
    (EPIC_WHEN, "epic_completed", "epic-280-x", "us3", 0, True),
    (NODE_WHEN, "node_merged", "epic-280-x", "us3", 0, True),
    (LANDING_WHEN, "landing_tip_moved", "epic-280-x", "us3", 0, True),
    (EPIC_WHEN, None, "epic-280-x", "us3", 0, False),
    (EPIC_WHEN, "epic_completed", "epic-other", "us3", 0, False),
    (NODE_WHEN, "node_merged", "epic-280-x", "us4", 0, False),
    (NODE_WHEN, "node_merged", "epic-other", "us3", 0, False),
    (NODE_WHEN, "node_failed", "epic-280-x", "us3", 0, False),
    (EPIC_WHEN, "epic_killed", "epic-280-x", "us3", 0, False),
    (LANDING_WHEN, "epic_completed", "epic-280-x", "us3", 0, False),
    (EPIC_WHEN, "epic_completed", "epic-280-x", "us3", -121, False),
    (EPIC_WHEN, "epic_completed", "epic-280-x", "us3", -120, False),
    (NODE_WHEN, "node_merged", "epic-280-x", "us3", -120, False),
    (LANDING_WHEN, "landing_tip_moved", "epic-280-x", "us3", -120, False),
], ids=["epic", "node", "landing", "no-event", "wrong-epic", "wrong-node", "node-wrong-epic",
        "wrong-node-state", "wrong-epic-status", "wrong-kind", "older", "same-epic", "same-node", "same-landing"])
def test_pending_due_and_the_brief_agree_over_the_same_events(rig, when, kind, epic, node, offset, due):
    queue_id = rig.queue(when=when)
    if kind:
        rig.floor_event(kind, epic=epic, node=node, at=NOW + timedelta(seconds=offset))
    assert load("turns").known_when(when)
    assert [row["queue_id"] for row in rig.due()] == ([queue_id] if due else [])
    assert (f"- {queue_id} pending due " in load("session-brief").queue_section(rig.db, NOW)) is due


@pytest.mark.parametrize("when", [
    {"ready": True}, {**EPIC_WHEN, "extra": True}, {"epic": "epic-280-x", "status": "FAILED"},
    {"epic": "epic-280-x", "state": "MERGED"}, {**NODE_WHEN, "status": "COMPLETED"},
    {"landing_tip_moved": 1}, {"landing_tip_moved": False}, {"landing_tip_moved": "true"},
    {"epic": 3, "status": "COMPLETED"}, {**NODE_WHEN, "node": 3},
], ids=["unknown", "extra", "status", "missing-node", "combination", "integer", "false", "string", "epic-type", "node-type"])
def test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label(rig, when):
    queue_id = rig.queue(when=when)
    for kind in ("epic_completed", "node_merged", "landing_tip_moved"):
        rig.floor_event(kind)
    assert not load("turns").known_when(when)
    assert not rig.due()
    rig.act(("queue",))
    assert rig.hold(queue_id) == "held: unreadable when" and rig.state(queue_id) == "pending"
    assert not rig.turns() and not rig.sql("SELECT * FROM claims WHERE event_id=?", (queue_id,))
    assert " pending due " not in load("session-brief").queue_section(rig.db, NOW)


@pytest.mark.parametrize("missing", ["events", "wakes"])
def test_missing_event_tables_leave_the_brief_as_it_was(rig, missing):
    queue_id = rig.queue()
    rig.floor_event()
    rig.sql(f"DROP TABLE {missing}")
    assert not rig.due()
    body = load("session-brief").queue_section(rig.db, NOW)
    assert f"- {queue_id} pending (grant" in body and " pending due " not in body


def test_running_turn_suppresses_only_its_own_due_label(rig):
    queue_id = rig.queue()
    other = rig.queue("other")
    rig.floor_event()
    turns = load("turns")
    turns.open_turns(rig.db).close()
    rig.sql("INSERT INTO turns (lane, claim_id, claimed_as, unit, session_id, started_at, outcome) "
            "VALUES ('ordinary', ?, 'daemon turn 1', 'fixture', 'fixture', ?, 'starting')", (queue_id, stamp(NOW)))
    body = load("session-brief").queue_section(rig.db, NOW)
    assert f"- {queue_id} pending due " not in body and f"- {other} pending due " in body


@pytest.mark.parametrize("state", ["spent", "revoked", "superseded"])
def test_inactive_grants_hold_due_rows_without_claiming(rig, state):
    queue_id = rig.queue()
    rig.floor_event()
    rig.sql("UPDATE grants SET state=? WHERE grant_id=?", (state, queue_id))
    rig.act(("queue",))
    assert rig.hold(queue_id) == f"held: grant {state}" and rig.state(queue_id) == "pending"
    assert not rig.turns() and not rig.sql("SELECT * FROM claims WHERE event_id=?", (queue_id,))


def test_requirements_are_read_once_per_wake_and_a_drained_floor_releases_rows(rig):
    ids = [rig.queue(name, requires=["no_draining_pinned_epics"]) for name in ("first", "second")]
    rig.floor_event()
    rig.revisions["epic-first"] = "oldold12"
    before = rig.sql("SELECT * FROM queue ORDER BY queue_id")
    rig.act(("queue",))
    assert rig.sql("SELECT * FROM queue ORDER BY queue_id") == before
    assert not rig.turns() and not rig.sql("SELECT * FROM claims")
    assert all(rig.hold(q) == "held: requires no_draining_pinned_epics" for q in ids)
    calls = [c for c in rig.calls if Path(c[0][0]).name == "temporal"]
    assert len(calls) == 4  # One worker, one list, one query per running epic.
    assert all(c[1] and c[2] == 15 for c in calls)
    rig.revisions["epic-first"] = rig.worker
    rig.act(("queue",))
    turn, = rig.turns()
    assert turn["claim_id"] == ids[0] and rig.state(ids[0]) == "claimed"
    assert not rig.sql("SELECT * FROM holds WHERE subject=?", (ids[0],))
    assert rig.hold(ids[1]) == "held: an ordinary turn is running"
    assert len([c for c in rig.calls if Path(c[0][0]).name == "temporal"]) == 8


@pytest.mark.parametrize("error", ["unreadable", subprocess.TimeoutExpired("fixture", 15), OSError("fixture")],
                         ids=["unreadable", "timeout", "oserror"])
def test_unreadable_requirements_hold_without_claiming(rig, error):
    queue_id = rig.queue(requires=["no_draining_pinned_epics"])
    rig.floor_event()
    rig.temporal_error = error
    rig.act(("queue",))
    assert rig.hold(queue_id) == "held: requires no_draining_pinned_epics"
    assert rig.state(queue_id) == "pending" and not rig.sql("SELECT * FROM claims")


def test_unknown_requirements_hold_without_reading_or_claiming_and_are_bounded(rig):
    entry = "future_" + "x" * 200
    queue_id = rig.queue(requires=["no_draining_pinned_epics", entry])
    rig.floor_event()
    before = rig.sql("SELECT * FROM queue")
    rig.act(("queue",))
    assert rig.hold(queue_id) == ("held: requires unknown " + entry)[:80]
    assert rig.sql("SELECT * FROM queue") == before and not rig.turns()
    assert not rig.sql("SELECT * FROM claims")
    assert not any(Path(c[0][0]).name == "temporal" for c in rig.calls)


@pytest.mark.parametrize("count,age,reason", [(6, 3590, "held: cap 6/h"), (60, 86390, "held: cap 60/24h")])
def test_queue_uses_the_ordinary_lane_caps(rig, count, age, reason):
    queue_id = rig.queue()
    rig.floor_event()
    rig.history(count, age)
    rig.act(("queue",))
    assert len(rig.turns()) == count and rig.hold(queue_id) == reason
    assert rig.state(queue_id) == "pending" and not rig.sql("SELECT * FROM claims")
    assert not any(c[0][1:3] == ["-p", "/usage"] for c in rig.calls)


@pytest.mark.parametrize("usage,reason", [("Current week (all models): 50% used", "held: usage 50%"),
                                         ("unknown", "held: usage unreadable")])
def test_queue_uses_the_ordinary_usage_ceiling(rig, usage, reason):
    queue_id = rig.queue()
    rig.floor_event()
    rig.usage = usage
    rig.act(("queue",))
    assert rig.hold(queue_id) == reason and rig.state(queue_id) == "pending"
    assert not rig.turns() and not rig.sql("SELECT * FROM claims")


def test_judgment_runs_before_queued_actions_and_queue_starts_count_against_caps(rig):
    queue_id = rig.queue()
    rig.floor_event()
    event = rig.event("node_failed", "needs_judgment")
    rig.act(("queue", "judgment"))
    turn, = rig.turns()
    assert turn["claim_id"] == event and rig.hold(queue_id) == "held: an ordinary turn is running"
    rig.stop(turn, {"is_error": False})
    rig.act(("queue",))
    assert rig.turns()[-1]["claim_id"] == queue_id
    assert rig.sql("SELECT count(*) AS n FROM turns WHERE lane='ordinary'")[0]["n"] == 2


def test_unhandled_queue_turn_retries_once_after_lease_then_fails(rig):
    queue_id = rig.queue()
    rig.floor_event()
    rig.act(("queue",))
    first, = rig.turns()
    rig.stop(first, {"is_error": False})
    rig.act(())
    assert rig.turns()[0]["outcome"] == "unhandled" and rig.state(queue_id) == "claimed"
    assert rig.sql("SELECT outcome FROM claims WHERE event_id=?", (queue_id,))[0]["outcome"] is None
    assert not rig.due()  # The lease still holds.
    rig.lapse(queue_id)
    # A retry need not rediscover the old condition or the event that met it.
    rig.sql("DELETE FROM events")
    assert [row["queue_id"] for row in rig.due()] == [queue_id]
    rig.act(("queue",))
    second = rig.turns()[-1]
    assert len(rig.turns()) == 2 and second["turn_id"] != first["turn_id"]
    assert rig.sql("SELECT claimed_by FROM claims WHERE event_id=?", (queue_id,))[0]["claimed_by"] == second["claimed_as"]
    argv = [c[0] for c in rig.calls if c[0][0] == "systemd-run"][-1]
    prompt = argv[argv.index("-p") + 1]
    assert f"Queued row {queue_id} is due again: an earlier turn ended before run-row, and nothing ran." in prompt
    assert f'run-row {queue_id} --by "{second["claimed_as"]}"' in prompt
    rig.stop(second, {"is_error": False})
    rig.act(("queue",))
    assert [t["outcome"] for t in rig.turns()] == ["unhandled", "unhandled"]
    assert rig.state(queue_id) == "failed"
    assert rig.sql("SELECT outcome FROM claims WHERE event_id=?", (queue_id,))[0]["outcome"] == "failed: turn ended without run-row"
    assert rig.hold(queue_id) == "held: 2 turns did not handle it"
    rig.lapse(queue_id)
    rig.act(("queue",))
    assert not rig.due() and len(rig.turns()) == 2


@pytest.mark.parametrize("result", [{"is_error": False}, {"is_error": True, "subtype": "error"}, None],
                         ids=["unhandled", "failed", "killed"])
def test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane(rig, result):
    queue_id = rig.queue()
    rig.floor_event()
    rig.act(("queue",))
    turn, = rig.turns()
    marker = rig.root / "turns" / "ran" / queue_id
    marker.parent.mkdir()
    marker.touch()
    rig.stop(turn, result)
    rig.act(())  # Ran-marker recovery applies to every reap.
    assert rig.state(queue_id) == "failed" and marker.exists()
    assert rig.sql("SELECT outcome FROM claims WHERE event_id=?", (queue_id,))[0]["outcome"] == "failed: ran, outcome not recorded"
    assert rig.hold(queue_id) == "held: ran, outcome not recorded"
    rig.lapse(queue_id)
    rig.act(("queue",))
    assert not rig.due() and len(rig.turns()) == 1


@pytest.mark.parametrize("outcome", ["done", "failed"])
def test_run_row_finished_claim_is_handled_and_never_finished_twice(rig, outcome):
    queue_id = rig.queue()
    rig.floor_event()
    rig.act(("queue",))
    turn, = rig.turns()
    assert rig.rows("finish", queue_id, "--outcome", outcome, "--note", "argv finished", by=turn["claimed_as"]) == 0
    rig.stop(turn, {"is_error": False})
    rig.calls.clear()
    rig.act(("queue",))
    assert rig.turns()[0]["outcome"] == "done" and rig.state(queue_id) == outcome
    assert not rig.due() and not any(c[0][3:4] == ["finish"] for c in rig.calls)


def test_manual_claims_are_never_retried(rig):
    queue_id = rig.queue()
    rig.floor_event()
    assert rig.rows("claim", queue_id, by="interactive session") == 0
    rig.lapse(queue_id)
    before = rig.sql("SELECT * FROM claims")
    assert not rig.due()
    rig.act(("queue",))
    assert not rig.turns() and rig.state(queue_id) == "claimed"
    assert rig.sql("SELECT * FROM claims") == before


def test_expired_claim_is_left_live_until_lease_lapses_then_finished_failed(rig):
    queue_id = rig.queue()
    rig.floor_event()
    rig.act(("queue",))
    turn, = rig.turns()
    rig.stop(turn, {"is_error": False})
    rig.sql("UPDATE queue SET expires_at=? WHERE queue_id=?", (stamp(NOW - timedelta(seconds=1)), queue_id))
    rig.act(("queue",))
    assert rig.state(queue_id) == "claimed" and not rig.due()
    rig.lapse(queue_id)
    rig.act(("queue",))
    assert rig.state(queue_id) == "failed"
    assert rig.sql("SELECT outcome FROM claims WHERE event_id=?", (queue_id,))[0]["outcome"] == "failed: expired while claimed"
    assert len(rig.turns()) == 1


def test_ran_claim_is_not_due_and_never_started_turns_do_not_spend_retries(rig):
    queue_id = rig.queue()
    rig.floor_event()
    rig.launch_exit = 1
    rig.act(("queue",))
    assert rig.turns()[0]["note"].startswith("never started")
    rig.lapse(queue_id)
    marker = rig.root / "turns" / "ran" / queue_id
    marker.parent.mkdir()
    marker.touch()
    assert not rig.due()
    # This is a synthetic marker testing due_rows, not run-row's durable marker.
    marker.unlink()
    assert [row["queue_id"] for row in rig.due()] == [queue_id]
    rig.launch_exit = 0
    rig.act(("queue",))
    turn = rig.turns()[-1]
    rig.stop(turn, {"is_error": False})
    rig.act(())
    rig.lapse(queue_id)
    assert [row["queue_id"] for row in rig.due()] == [queue_id]
    rig.act(("queue",))
    assert len(rig.turns()) == 3
    last = rig.turns()[-1]
    rig.stop(last, {"is_error": False})
    rig.act(())
    assert rig.state(queue_id) == "failed"


def test_long_grant_scope_never_truncates_the_run_row_command(rig):
    queue_id = rig.queue()
    rig.floor_event()
    rig.sql("UPDATE grants SET scope=? WHERE grant_id=?", ("large scope " * 1000, queue_id))
    rig.act(("queue",))
    turn, = rig.turns()
    argv = next(c[0] for c in rig.calls if c[0][0] == "systemd-run")
    prompt = argv[argv.index("-p") + 1]
    assert len(prompt) == 2000
    assert prompt.endswith(f'python3 -I {REPO}/operator/act.py run-row {queue_id} --by "{turn["claimed_as"]}"')

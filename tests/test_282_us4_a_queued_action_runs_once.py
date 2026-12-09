"""Queue scheduling uses real rows.py writes and the US3 hybrid runner."""

import json
import sqlite3
from datetime import timedelta

import pytest

from tests.test_282_us3_the_wake_runs_turns_in_two_lanes import NOW, REPO, Rig, load, stamp


class QueueRig(Rig):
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

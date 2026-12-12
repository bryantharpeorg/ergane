"""Collected turn units are reaped through the US3 rig, without real systemd."""

import subprocess

import pytest

from tests.test_282_us3_the_wake_runs_turns_in_two_lanes import NOW, Rig, stamp


class CollectedRig(Rig):
    def __init__(self, root):
        super().__init__(root)
        self.collected = "inactive"
        self.status = None

    def runner(self, argv, *, env_script=False, timeout=60):
        if argv[:3] != ["systemctl", "--user", "is-active"]:
            return super().runner(argv, env_script=env_script, timeout=timeout)
        self.calls.append((list(argv), env_script, timeout))
        if self.status is not None:
            code, text, error = self.status
        elif self.units.get(argv[-1]) == "active":
            code, text, error = 0, "active", ""
        else:
            code, text, error = 4, self.collected, ""
        return subprocess.CompletedProcess(argv, code, text, error)


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)
    return CollectedRig(tmp_path)


def test_a_collected_ordinary_turn_finishes_an_answered_question_with_a_lapsed_lease(rig):
    event = rig.event("question_new", "needs_judgment")
    rig.act(("judgment",))
    turn, = rig.turns()
    assert (turn["lane"], turn["outcome"]) == ("ordinary", "running")
    rig.resolve(event, "ANSWERED")
    rig.stop(turn, {"is_error": False, "session_id": turn["session_id"],
                    "permission_denials": [{} for _ in range(11)]})
    rig.lapse(event)
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
    assert claim["lease_until"] < stamp(NOW) and claim["outcome"] is None

    rig.act(lanes=())

    ended, = rig.turns()
    assert (ended["ended_at"], ended["outcome"], ended["denials"]) == (stamp(NOW), "done", 11)
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
    assert claim["outcome"].startswith("done")
    finish, = [call[0] for call in rig.calls if call[0][3:4] == ["finish"]]
    assert finish[finish.index("--by") + 1] == f"daemon turn {turn['turn_id']}"

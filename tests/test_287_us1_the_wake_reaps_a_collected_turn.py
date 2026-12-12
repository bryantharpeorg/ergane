"""Collected turn units are reaped through the US3 rig, without real systemd."""

import configparser
import subprocess
from datetime import timedelta
from pathlib import Path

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
    assert not (rig.root / "turns" / str(turn["turn_id"]) / "handled.json").exists()

    rig.act(lanes=())

    ended, = rig.turns()
    assert (ended["ended_at"], ended["outcome"], ended["denials"]) == (stamp(NOW), "done", 11)
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
    assert claim["outcome"].startswith("done")
    finish, = [call[0] for call in rig.calls if call[0][3:4] == ["finish"]]
    assert finish[finish.index("--by") + 1] == f"daemon turn {turn['turn_id']}"


@pytest.mark.parametrize("text", ["inactive", "", "active", "activating"])
def test_a_collected_turn_without_a_result_is_killed_regardless_of_stdout(rig, text):
    rig.collected = text
    event = rig.event()
    rig.act()
    turn, = rig.turns()
    assert turn["outcome"] == "running"
    rig.stop(turn)
    assert not (rig.root / "turns" / str(turn["turn_id"]) / "result.json").exists()

    rig.act(lanes=())

    ended, = rig.turns()
    assert (ended["outcome"], ended["ended_at"]) == ("killed", stamp(NOW))
    claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
    assert claim["outcome"] is None and claim["finished_at"] is None


def test_an_unknown_starting_unit_older_than_five_minutes_is_never_started(rig):
    event = rig.event()
    rig.act(lanes=())  # Create the turns schema without starting a unit.
    rig.sql("INSERT INTO turns (lane, claim_id, claimed_as, unit, session_id, started_at, outcome) "
            "VALUES ('deadline', ?, 'daemon turn 1', 'unseen-unit', 'fixture-session', ?, 'starting')",
            (event, stamp(NOW - timedelta(minutes=6))))
    assert "unseen-unit" not in rig.units

    rig.act(lanes=())

    ended, = rig.turns()
    assert (ended["outcome"], ended["note"], ended["ended_at"]) == ("killed", "never started", stamp(NOW))


def test_an_is_active_error_preserves_the_turn_and_an_active_unit_is_not_reaped(rig):
    rig.event()
    rig.act()
    turn, = rig.turns()
    assert turn["outcome"] == "running" and turn["ended_at"] is None
    rig.status = (1, "", "fixture bus error")

    with pytest.raises(RuntimeError, match="systemctl is-active exit 1"):
        rig.act(lanes=())

    assert rig.turns() == [turn]
    rig.status = (0, "active", "")
    rig.act(lanes=())
    assert rig.turns() == [turn]


def test_the_wake_oneshot_uses_a_start_timeout_and_the_readme_explains_it():
    repo = Path(__file__).resolve().parents[1]
    parser = configparser.ConfigParser(interpolation=None)
    assert parser.read(repo / "operator/systemd/ergane-operator-wake.service")
    service = parser["Service"]
    assert service["type"] == "oneshot"
    assert service["timeoutstartsec"] == "90"
    assert service["execstart"] == (
        "/usr/bin/flock -n %t/ergane-operator-wake.lock %h/.local/libexec/ergane-operator-wake")
    assert "runtimemaxsec" not in service
    readme = (repo / "operator/README.md").read_text()
    assert "systemd stops a wake after 90 seconds (`TimeoutStartSec=90`)" in readme
    assert "ignores `RuntimeMaxSec`" in readme
    assert "A oneshot service ignores `RuntimeMaxSec`" in " ".join(readme.split())
    assert "(`RuntimeMaxSec=90`)" not in readme

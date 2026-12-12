"""Repository turns use declared checkouts and share the existing lane limits."""

import json
from datetime import datetime, timezone

import pytest

from tests import test_282_us3_the_wake_runs_turns_in_two_lanes as turns_base

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    for name, folder in (
        ("HOME", "home"), ("ERGANE_OPS_DIR", "ops"),
        ("ERGANE_STATE_HOME", "state"), ("XDG_STATE_HOME", "xdg-state"),
        ("XDG_RUNTIME_DIR", "runtime"),
    ):
        path = tmp_path / folder
        path.mkdir()
        monkeypatch.setenv(name, str(path))
    for name in ("ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO", "ERGANE_OPERATOR_EXE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(turns_base, "NOW", NOW)


def repository(rig, slug, state="active", checkout=None):
    checkout = checkout or rig.root / slug
    checkout.mkdir(exist_ok=True)
    rig.sql("INSERT INTO operator_repos VALUES (?, ?, 'main', ?, ?, 'fixture', NULL)",
            (slug, str(checkout), state, turns_base.stamp(NOW)))
    return checkout


@pytest.fixture
def rig(tmp_path):
    return turns_base.Rig(tmp_path)


def test_deadline_events_start_only_for_home_and_active_repositories(rig):
    repository(rig, "plate-solver")
    repository(rig, "old-repo", "closed")
    home = rig.event()
    active = rig.event(target="plate-solver")
    closed = rig.event(target="old-repo")
    missing = rig.event(target="nosuch")
    rig.act(now=NOW)
    assert {turn["claim_id"] for turn in rig.turns()} == {home, active}
    holds = {row["subject"]: row["reason"] for row in rig.sql("SELECT * FROM holds")}
    assert holds == {closed: "held: repository old-repo is not active",
                     missing: "held: repository nosuch is not active"}

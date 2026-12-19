"""Repository turns use declared checkouts and share the existing lane limits."""

import base64
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests import test_282_us3_the_wake_runs_turns_in_two_lanes as turns_base
from tests import test_282_us1_a_turn_acts_through_one_script as acts_base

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
    for turn in rig.turns():
        assert turn["lane"] == "deadline"
        argv = launch(rig, turn)
        assert argv[argv.index("--property") + 1] == "RuntimeMaxSec=600"
        assert argv[argv.index("-p") + 1].startswith("Lane: deadline.")
        claim_call = next(call[0] for call in rig.calls
                          if call[0][3:4] == ["claim"] and turn["claim_id"] in call[0])
        assert claim_call[claim_call.index("--lease-min") + 1] == "12"
        claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (turn["claim_id"],))
        assert datetime.fromisoformat(claim["lease_until"]) - datetime.fromisoformat(claim["claimed_at"]) == timedelta(minutes=12)
    assert not rig.sql("SELECT * FROM usage_reads")
    assert not any(call[0][1:3] == ["-p", "/usage"] for call in rig.calls)


def launch(rig, turn):
    return next(call[0] for call in rig.calls
                if call[0][0] == "systemd-run" and turn["unit"] in call[0])


def settings(rig, turn):
    return json.loads((rig.root / "turns" / str(turn["turn_id"]) / "settings.json").read_text())


def test_turn_uses_its_repository_and_reaps_its_dot_checkout_after_close(rig):
    checkout = repository(rig, "plate-solver", checkout=rig.root / "plate.solver")
    event = rig.event(target="plate-solver")
    rig.sql("UPDATE events SET detail=? WHERE event_id=?", (json.dumps({"text": "x" * 4000}), event))
    rig.act(now=NOW)
    turn, = rig.turns()
    argv = launch(rig, turn)
    assert argv[argv.index("--working-directory") + 1] == str(checkout)
    env_index = argv.index("ERGANE_TURN_DIR=" + str(rig.root / "turns" / str(turn["turn_id"])))
    assert argv[env_index + 1:env_index + 3] == ["--setenv", "ERGANE_OPERATOR_REPO=plate-solver"]
    prompt = argv[argv.index("-p") + 1]
    assert prompt.endswith(f"\nRepository: plate-solver ({checkout}).")
    assert len(prompt) <= 2000
    rendered = settings(rig, turn)
    assert f"Read(/{checkout}/**)" in rendered["permissions"]["allow"]
    assert rendered["hooks"]["SessionStart"][0]["hooks"][0]["command"] == (
        f"python3 -I {turns_base.REPO}/operator/session-brief.py --repo plate-solver --checkout {rig.checkout}")
    project = Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(checkout))
    project.mkdir(parents=True)
    (project / (turn["session_id"] + ".jsonl")).write_text("repository transcript\n")
    (rig.transcripts / (turn["session_id"] + ".jsonl")).write_text("wrong checkout\n")
    rig.sql("UPDATE operator_repos SET state='closed' WHERE slug='plate-solver'")
    rig.resolve(event, "RETRY")
    rig.stop(turn, {"is_error": False})
    rig.act(lanes=(), now=NOW)
    assert (rig.root / "turns" / str(turn["turn_id"]) / "transcript.jsonl").read_text() == "repository transcript\n"


def test_unknown_escalation_uses_home_settings_environment_and_prompt(rig):
    home = rig.event()
    unknown = rig.event(target="unknown")
    rig.act(now=NOW)
    first, second = rig.turns()
    assert [first["claim_id"], second["claim_id"]] == [home, unknown]
    assert settings(rig, first) == settings(rig, second)
    for turn in (first, second):
        argv = launch(rig, turn)
        assert argv[argv.index("--working-directory") + 1] == str(rig.checkout)
        assert not any("ERGANE_OPERATOR_REPO" in value for value in argv)
        assert "Repository:" not in argv[argv.index("-p") + 1]
    command = settings(rig, second)["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    assert command.endswith(f"--repo ergane --checkout {rig.checkout}")
    for event, turn in ((home, first), (unknown, second)):
        (rig.transcripts / (turn["session_id"] + ".jsonl")).write_text("home transcript\n")
        rig.resolve(event, "RETRY")
        rig.stop(turn, {"is_error": False})
    rig.act(lanes=(), now=NOW)
    for turn in rig.turns():
        assert (rig.root / "turns" / str(turn["turn_id"]) / "transcript.jsonl").read_text() == "home transcript\n"


def test_settings_substitution_cannot_change_json_structure(rig):
    # SQL deliberately bypasses rows.py's checkout validation.
    checkout = repository(rig, "plate-solver", checkout=rig.root / 'plate"solver')
    rig.event(target="plate-solver")
    rig.act(now=NOW)
    turn, = rig.turns()
    template = json.loads((turns_base.REPO / "operator/turn-settings.json").read_text())
    values = {"tree": turns_base.REPO, "checkout": rig.checkout, "ops": rig.root,
              "repo": "plate-solver", "repo_checkout": checkout}
    for kind in ("allow", "deny"):
        expected = template["permissions"][kind]
        for name, value in values.items():
            expected = [rule.replace("{" + name + "}", str(value)) for rule in expected]
        assert settings(rig, turn)["permissions"][kind] == expected


@pytest.fixture
def act_rig(tmp_path, monkeypatch):
    return acts_base.rig.__wrapped__(tmp_path, monkeypatch)


def act_repository(rig, monkeypatch, slug="plate-solver", state="active"):
    acts_base.sql(rig.db, "INSERT INTO operator_repos VALUES (?, ?, 'main', ?, ?, 'fixture', NULL)",
                  (slug, str(rig.root / slug), state, turns_base.stamp(NOW)))
    monkeypatch.setenv("ERGANE_OPERATOR_REPO", slug)
    rig.act = acts_base.load("act")
    # As the rig does: no gh read may reach the password database, which the gate's sandbox lacks.
    rig.own_login_home, rig.act.login_home = rig.act.login_home, lambda: rig.root / "home"


def in_turn(rig, monkeypatch):
    """Turn 9 for plate-solver, claiming a queued row of that repository inserted with SQL, never an event.

    These tests update and delete every event row, which would change an event claim's repository. Since 289 the
    turn is entered through its unit and its row, and its --by is its own name.
    """
    acts_base.queued(rig)
    acts_base.sql(rig.db, "INSERT INTO repo_scope VALUES ('grant', 'g1', 'plate-solver')")
    return acts_base.inside_turn(rig, monkeypatch, "q1")


@pytest.mark.parametrize("argv", [
    ["press", acts_base.ESC, "RETRY"], ["answer", acts_base.QUESTION, "text"], ["run-row", "q1"],
])
def test_other_repository_cannot_act_or_read_the_store(act_rig, monkeypatch, capsys, argv):
    # Since 289 press, answer and run-row refuse a plate-solver with no recorded GitHub repository before any read
    # of bounds; press and answer read the store first, run-row reads a plate-solver queued row (inserted with SQL,
    # its grant scoped to plate-solver) and leaves the claim, the row and the ran marker as they were.
    act_repository(act_rig, monkeypatch)
    if argv[0] == "run-row":
        monkeypatch.setattr(act_rig.act, "stored", lambda *args: pytest.fail("run-row reads no store"))
        acts_base.queued(act_rig)
        acts_base.sql(act_rig.db, "INSERT INTO repo_scope VALUES ('grant', 'g1', 'plate-solver')")
        before = acts_base.state(act_rig)
        assert acts_base.invoke(act_rig, *argv, "--by", "daemon turn 9") == 1
        assert "plate-solver has no recorded GitHub repository" in capsys.readouterr().err
        assert act_rig.runner.calls == [] and acts_base.state(act_rig) == before
        assert not (act_rig.root / "turns/ran/q1").exists()
        return
    acts_base.question(act_rig)
    acts_base.sql(act_rig.db, "UPDATE events SET target='plate-solver'")
    read = []
    stored = act_rig.act.stored
    monkeypatch.setattr(act_rig.act, "stored", lambda *args: read.append(args[1]) or stored(*args))
    before = acts_base.state(act_rig)
    assert acts_base.invoke(act_rig, *argv, "--by", "X") == 1
    assert "plate-solver has no recorded GitHub repository" in capsys.readouterr().err
    assert read == ["escalations" if argv[0] == "press" else "questions"]
    assert act_rig.runner.calls == [] and acts_base.state(act_rig) == before


@pytest.mark.parametrize("subject", ["escalation", "question"])
def test_other_repository_defers_and_logs_without_pressing(act_rig, monkeypatch, subject):
    act_repository(act_rig, monkeypatch)
    acts_base.question(act_rig)
    acts_base.sql(act_rig.db, "UPDATE events SET target='plate-solver'")
    if subject == "question":
        # Questions need no recorded target, unlike escalations.
        acts_base.sql(act_rig.db, "DELETE FROM events WHERE kind='question_new'")
    directory = in_turn(act_rig, monkeypatch)
    row_id = acts_base.ESC if subject == "escalation" else acts_base.QUESTION
    assert act_rig.act.main(["defer", row_id, "--reason", "ask-286", "--by", "daemon turn 9"],
                            now=NOW, runner=act_rig.runner) == 0
    assert json.loads((directory / "handled.json").read_text()) == {"id": row_id, "reason": "ask-286"}
    assert f"act defer {row_id} (plate-solver): deferred: ask-286" in act_rig.log.read_text()
    assert act_rig.runner.calls == []


@pytest.mark.parametrize("defect,message", [
    ("other-target", "escalation_pending event's target is not plate-solver"),
    ("no-event", "no escalation_pending event"), ("no-row", "neither an escalation nor a question"),
    ("empty-reason", "reason must be 1 to 400 characters"),
    ("long-reason", "reason must be 1 to 400 characters"),
])
def test_other_repository_deferral_requires_its_recorded_escalation_or_a_question(
    act_rig, monkeypatch, capsys, defect, message,
):
    act_repository(act_rig, monkeypatch)
    acts_base.sql(act_rig.db, "UPDATE events SET target='plate-solver'")
    if defect == "other-target":
        acts_base.sql(act_rig.db, "UPDATE events SET target='ergane'")
    elif defect == "no-event":
        acts_base.sql(act_rig.db, "DELETE FROM events")
    elif defect == "no-row":
        acts_base.sql(act_rig.store, "DELETE FROM escalations")
    reason = " " if defect == "empty-reason" else "x" * 401 if defect == "long-reason" else "ask-286"
    directory = in_turn(act_rig, monkeypatch)
    before = acts_base.state(act_rig)
    assert act_rig.act.main(["defer", acts_base.ESC, "--reason", reason, "--by", "daemon turn 9"],
                            now=NOW, runner=act_rig.runner) == 1
    assert message in capsys.readouterr().err
    assert not (directory / "handled.json").exists()
    assert acts_base.state(act_rig) == before and act_rig.runner.calls == []


def test_home_refuses_a_sql_inserted_foreign_queued_row(act_rig, capsys):
    acts_base.queued(act_rig)
    acts_base.sql(act_rig.db, "INSERT INTO repo_scope VALUES ('grant', 'g1', 'plate-solver')")
    before = acts_base.state(act_rig)
    assert acts_base.run_queued(act_rig) == 1
    assert "queued row q1 belongs to plate-solver" in capsys.readouterr().err
    assert acts_base.state(act_rig) == before and act_rig.runner.calls == []


BAD_BOUNDS = [
    ("${NOSUCH}", "set", "set", "unknown placeholder ${NOSUCH}"),
    ("$HOME", "set", "set", "a $ that begins no placeholder"),
    ("${HOME}", "", "set", "HOME is not set"),
    ("${ERGANE_OPS_DIR}", "", None, "HOME is not set"),
]


@pytest.mark.parametrize("comment", [False, True], ids=["body", "comment"])
@pytest.mark.parametrize("text,home,ops,cause", BAD_BOUNDS)
def test_run_row_rejects_unavailable_bounds_before_running_anything(
    act_rig, monkeypatch, capsys, comment, text, home, ops, cause,
):
    acts_base.queued(act_rig)
    monkeypatch.setenv("HOME", str(act_rig.root / "home") if home else "")
    if ops is None:
        monkeypatch.delenv("ERGANE_OPS_DIR")
    bounds = acts_base.BOUNDS + ("# " if comment else "path: ") + text + "\n"
    act_rig.runner.responses["bounds"] = base64.b64encode(bounds.encode()).decode()
    before = acts_base.state(act_rig)
    assert acts_base.run_queued(act_rig) == 1
    assert "landed bounds unavailable: " + cause in capsys.readouterr().err
    assert acts_base.state(act_rig) == before
    assert [acts_base.Recorder.kind(argv) for argv, _ in act_rig.runner.calls] == ["bounds"]
    assert not (act_rig.root / "turns/ran/q1").exists()


@pytest.mark.parametrize("ops", ["set", "", None], ids=["set", "empty", "unset"])
def test_run_row_accepts_filled_ops_placeholder(act_rig, monkeypatch, ops):
    acts_base.queued(act_rig)
    monkeypatch.setenv("HOME", str(act_rig.root / "home"))
    if ops is None:
        monkeypatch.delenv("ERGANE_OPS_DIR")
    else:
        monkeypatch.setenv("ERGANE_OPS_DIR", str(act_rig.root) if ops else "")
    bounds = acts_base.BOUNDS + "# ${ERGANE_OPS_DIR}\n"
    act_rig.runner.responses["bounds"] = base64.b64encode(bounds.encode()).decode()
    assert acts_base.run_queued(act_rig) == 0
    assert acts_base.sql(act_rig.db, "SELECT outcome FROM claims") == [("done: exit 0",)]


@pytest.mark.parametrize("hold,owner", [("running", "plate-solver"), ("hourly", "plate-solver"),
                                        ("running", "ergane"), ("hourly", "ergane")],
                         ids=["running", "hourly", "running-ergane", "hourly-ergane"])
def test_foreign_deadlines_bypass_shared_ordinary_holds_without_usage(rig, hold, owner):
    # Since 289 each repository holds only itself: only a running turn or six turns of the same repository hold.
    repository(rig, "plate-solver")
    if hold == "running":
        first = rig.event("node_failed", "needs_judgment", owner)
        rig.act(("judgment",), now=NOW)
        assert rig.turns()[0]["claim_id"] == first
    else:
        rig.history(6, age=10)
        if owner != "ergane":
            old = rig.event("epic_completed", "milestone", owner, age=7200)
            rig.sql("UPDATE turns SET claim_id=?", (old,))
    rig.calls.clear()
    rig.sql("DELETE FROM usage_reads")
    deadline = rig.event(target="plate-solver")
    ordinary = rig.event("node_failed", "needs_judgment", "plate-solver")
    rig.act(("deadline", "judgment"), now=NOW)
    turn, = rig.sql("SELECT * FROM turns WHERE claim_id=?", (deadline,))
    assert turn["lane"] == "deadline"
    assert launch(rig, turn)[launch(rig, turn).index("-p") + 1].startswith("Lane: deadline.")
    reads = [index for index, call in enumerate(rig.calls) if call[0][1:3] == ["-p", "/usage"]]
    if owner == "plate-solver":
        reason = "held: an ordinary turn is running" if hold == "running" else "held: cap 6/h"
        assert rig.sql("SELECT reason FROM holds WHERE subject=?", (ordinary,)) == [{"reason": f"{reason} (plate-solver)"}]
        assert not rig.sql("SELECT * FROM turns WHERE claim_id=?", (ordinary,))
        assert not reads and not rig.sql("SELECT * FROM usage_reads")
    else:
        assert [(row["lane"], row["outcome"]) for row in rig.sql("SELECT * FROM turns WHERE claim_id=?", (ordinary,))] == [
            ("ordinary", "running")]
        assert not rig.sql("SELECT * FROM holds")
        launched = next(index for index, call in enumerate(rig.calls)
                        if call[0][0] == "systemd-run" and turn["unit"] in call[0])
        assert len(reads) == 1 and launched < reads[0] and len(rig.sql("SELECT * FROM usage_reads")) == 1


def test_judgment_switch_does_not_enable_a_foreign_deadline(rig):
    repository(rig, "plate-solver")
    rig.event(target="plate-solver")
    rig.act(("judgment",), now=NOW)
    assert not rig.turns()
    assert not rig.sql("SELECT * FROM claims")
    assert not rig.sql("SELECT * FROM usage_reads")


WAITING_CASES = [
    ("escalation_pending", "deadline", "ergane"),
    ("escalation_pending", "deadline", "plate-solver"),
    ("question_new", "needs_judgment", "ergane"),
    ("question_near_expiry", "deadline", "plate-solver"),
]


@pytest.mark.parametrize("kind,cls,repo", WAITING_CASES)
@pytest.mark.parametrize("state", ["waiting", "gone", "spent", "never-started", "finished", "leased"])
def test_waiting_events_keep_their_candidates_but_not_unlimited_turns(rig, kind, cls, repo, state):
    repository(rig, "plate-solver")
    event = rig.event(kind, cls, repo, age=7200)
    if state == "gone":
        rig.sql("INSERT INTO wakes (taken_at, outcome, snapshot) VALUES (?, 'ok', ?)",
                (turns_base.stamp(NOW), json.dumps({"escalations": {}, "questions": {}})))
        rig.sql("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (turns_base.stamp(NOW),))
    elif state in ("spent", "never-started"):
        rig.history(2, age=7000)
        rig.sql("UPDATE turns SET claim_id=?", (event,))
        if state == "never-started":
            rig.sql("UPDATE turns SET note='never started: fixture launcher' WHERE turn_id=1")
    elif state in ("finished", "leased"):
        rig.sql("INSERT INTO claims (event_id, claimed_by, claimed_at, lease_until, holder_host, outcome) "
                "VALUES (?, 'fixture', ?, ?, 'fixture', ?)",
                (event, turns_base.stamp(NOW), turns_base.stamp(NOW + timedelta(minutes=12)),
                 "done: handled" if state == "finished" else None))
    rig.act(("deadline",) if cls == "deadline" else ("judgment",), now=NOW)
    running = rig.sql("SELECT * FROM turns WHERE outcome='running'")
    if state in ("waiting", "never-started"):
        turn, = running
        assert turn["claim_id"] == event
        assert turn["lane"] == ("deadline" if cls == "deadline" else "ordinary")
    else:
        assert not running
    assert not rig.sql("SELECT * FROM holds")
    if cls == "deadline":
        assert not rig.sql("SELECT * FROM usage_reads")


def test_nonwaiting_facts_still_age_out_without_a_hold(rig):
    event = rig.event("node_failed", "needs_judgment", age=3601)
    rig.act(("judgment",), now=NOW)
    assert not rig.turns()
    assert not rig.sql("SELECT * FROM holds WHERE subject=?", (event,))
    assert not rig.sql("SELECT * FROM usage_reads")


@pytest.mark.parametrize("target", ["ergane", "plate-solver", "unknown"])
def test_starting_a_turn_reads_no_repository_bounds(rig, monkeypatch, target):
    repository(rig, "plate-solver")
    rig.event(target=target)
    read_text = Path.read_text

    def without_bounds(path, *args, **kwargs):
        assert path.name != "bounds.yaml", "bounds read before starting a turn"
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", without_bounds)
    rig.act(now=NOW)
    assert len(rig.turns()) == 1
    # The rig refuses every external command except rows, units and usage.
    assert not any(call[0][0] in ("git", "gh") for call in rig.calls)


def test_foreign_queued_turn_uses_its_grants_repository_for_launch_and_reap(rig):
    checkout = repository(rig, "plate-solver")
    # Decision 9 refuses queueing these through rows.py, so seed historical data.
    acts_base.queued(rig, state="pending", requires="[]", env="{}",
                     when_json='{"epic":"epic-x","status":"COMPLETED"}',
                     created_at=turns_base.stamp(NOW - timedelta(minutes=2)))
    rig.sql("DELETE FROM claims")
    rig.sql("INSERT INTO repo_scope VALUES ('grant', 'g1', 'plate-solver')")
    rig.event("epic_completed", "milestone", "plate-solver")
    rig.act(("queue",), now=NOW)
    turn, = rig.turns()
    assert turn["claim_id"] == "q1"
    argv = launch(rig, turn)
    assert argv[argv.index("--working-directory") + 1] == str(checkout)
    assert "ERGANE_OPERATOR_REPO=plate-solver" in argv
    assert settings(rig, turn)["hooks"]["SessionStart"][0]["hooks"][0]["command"].endswith(
        f"--repo plate-solver --checkout {rig.checkout}")
    project = Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(checkout))
    project.mkdir(parents=True)
    (project / (turn["session_id"] + ".jsonl")).write_text("queue transcript\n")
    rig.sql("UPDATE operator_repos SET state='closed' WHERE slug='plate-solver'")
    rig.sql("UPDATE claims SET outcome='done: fixture' WHERE event_id='q1'")
    rig.stop(turn, {"is_error": False})
    rig.act(lanes=(), now=NOW)
    assert (rig.root / "turns" / str(turn["turn_id"]) / "transcript.jsonl").read_text() == "queue transcript\n"


@pytest.mark.parametrize("state", ["closed", "missing", "no-table"])
def test_act_refuses_a_repository_without_an_active_row(act_rig, monkeypatch, capsys, state):
    act_repository(act_rig, monkeypatch, state="closed" if state == "closed" else "active")
    if state == "missing":
        acts_base.sql(act_rig.db, "DELETE FROM operator_repos")
    elif state == "no-table":
        acts_base.sql(act_rig.db, "DROP TABLE operator_repos")
    act_rig.store.unlink()
    assert acts_base.invoke(act_rig, "pending") == 1
    assert "repository plate-solver is not active" in capsys.readouterr().err
    assert not act_rig.store.exists() and act_rig.runner.calls == []


def test_other_repository_observations_keep_the_existing_read_behavior(act_rig, monkeypatch, capsys):
    act_repository(act_rig, monkeypatch)
    # Reuse 282's exact output, argv and unchanged-state assertions.
    acts_base.test_status_pending_show_only_read_and_print_their_sources(act_rig, capsys)


@pytest.mark.parametrize("choices,resolution", [("[\"KILL\"]", None), ("not JSON", "RETRY")])
def test_foreign_deferral_adds_no_choices_or_resolution_refusal(act_rig, monkeypatch, choices, resolution):
    act_repository(act_rig, monkeypatch)
    acts_base.sql(act_rig.db, "UPDATE events SET target='plate-solver'")
    acts_base.sql(act_rig.store, "UPDATE escalations SET choices=?, resolution=?, resolved_at=?",
                  (choices, resolution, turns_base.stamp(NOW) if resolution else None))
    in_turn(act_rig, monkeypatch)
    assert act_rig.act.main(["defer", acts_base.ESC, "--reason", "ask-286", "--by", "daemon turn 9"],
                            now=NOW, runner=act_rig.runner) == 0
    assert act_rig.runner.calls == []


@pytest.mark.parametrize("verb", ["press", "answer"])
def test_home_press_and_answer_never_read_bounds(act_rig, monkeypatch, verb):
    # Since 289 an ergane press and answer each read Ergane's landed bounds once, through filled_bounds, last
    # before the action.
    acts_base.question(act_rig)
    filled, fill = [], act_rig.act.filled_bounds
    monkeypatch.setattr(act_rig.act, "filled_bounds", lambda text: filled.append(text) or fill(text))
    args = ["press", acts_base.ESC, "RETRY"] if verb == "press" else ["answer", acts_base.QUESTION, "text"]
    assert acts_base.invoke(act_rig, *args, "--by", "X") == 0
    assert [acts_base.Recorder.kind(argv) for argv, _ in act_rig.runner.calls] == ["bounds", "cli"]
    assert act_rig.runner.calls[0] == acts_base.bounds_read(act_rig)
    assert filled == [acts_base.BOUNDS]


def test_both_placeholder_rules_agree_on_values_errors_and_source_order(tmp_path, monkeypatch):
    act = acts_base.load("act")
    namespace = {"__name__": "isolated_brief"}
    exec(compile((turns_base.REPO / "operator/session-brief.py").read_text(), "<brief>", "exec"), namespace)
    assert act.BOUND_PLACEHOLDERS == namespace["BOUND_PLACEHOLDERS"] == ("HOME", "ERGANE_OPS_DIR")
    cases = [
        ("plain text # no placeholders", None),
        ("${HOME}", None), ("${ERGANE_OPS_DIR}", None),
        ("# ${HOME}\npath: ${ERGANE_OPS_DIR}/${HOME}", None),
        ("${NOSUCH}", "unknown placeholder ${NOSUCH}"),
        ("# ${FOO}", "unknown placeholder ${FOO}"),
        ("$HOME", "a $ that begins no placeholder"),
        ("$", "a $ that begins no placeholder"),
        ("$$", "a $ that begins no placeholder"),
        ("${}", "a $ that begins no placeholder"),
        ("${X-Y}", "a $ that begins no placeholder"),
        ("${home}", "unknown placeholder ${home}"),
        ("$5 ${HOME}", "a $ that begins no placeholder"),
        ("${FOO} $", "unknown placeholder ${FOO}"),
        ("$ ${FOO}", "a $ that begins no placeholder"),
        ("${HOME} ${NOSUCH}", "unknown placeholder ${NOSUCH}"),
        ("${HOME}\n# $HOME", "a $ that begins no placeholder"),
    ]
    for home in (str(tmp_path / "home"), "", None):
        for ops in (str(tmp_path / "ops"), "", None):
            for name, value in (("HOME", home), ("ERGANE_OPS_DIR", ops)):
                if value is None:
                    monkeypatch.delenv(name, raising=False)
                else:
                    monkeypatch.setenv(name, value)
            for text, error in cases:
                cause = error or ("HOME is not set" if "${" in text and not home else None)
                for fill in (act.filled_bounds, namespace["filled_bounds"]):
                    if cause:
                        with pytest.raises(ValueError) as caught:
                            fill(text)
                        assert str(caught.value) == cause, (home, ops, text)
                    else:
                        expected = text.replace("${HOME}", home or "").replace(
                            "${ERGANE_OPS_DIR}", ops or (home or "") + "/ergane-ops")
                        assert fill(text) == expected, (home, ops, text)


def test_prompt_adds_the_two_exact_sentences_in_one_paragraph():
    # Since 289 US4 the paragraph is 289's checking sentence, 286's unavailable-bounds sentence and 289's refusal
    # sentence, joined by single spaces.
    paragraphs = [" ".join(part.split()) for part in (turns_base.REPO / "operator/turn.md").read_text().split("\n\n")]
    first = (
        "A turn for another repository, a deadline turn included, runs in its checkout and records its rows there; "
        "act.py checks every press, answer and queued row against the landed bounds of the repository the wake "
        "started you for, never another repository's."
    )
    second = (
        "When the brief shows the bounds as unavailable, act on nothing, a deadline turn included: do not "
        "press, answer or run a queued row; record an ask with the `ask` command for what you would have done, "
        "run the `defer` command for your event with the ask id as its reason, and stop if act.py refuses it."
    )
    third = (
        "If act.py refuses a press, an answer or a queued row because those bounds lack it or cannot be read, do "
        "not try another choice: record an ask with the `ask` command for what you would have done, run the "
        "`defer` command for your escalation or question with the ask id as its reason, and stop."
    )
    index = next(n for n, paragraph in enumerate(paragraphs) if paragraph.startswith("**An ordinary turn**"))
    assert paragraphs[index].endswith("with the ask id as its reason.")
    assert paragraphs[index + 1] == " ".join((first, second, third))
    assert paragraphs[index + 2].startswith("You never record a grant.")

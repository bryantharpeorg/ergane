"""US2: a turn's repository is the turn the wake started, read through the unit it runs in.

`act.py` comes from 282 US1's rig, in-process, with its recording runner. Every turn here is entered through
`inside_turn`, which points `CGROUP` at a file under `tmp_path` and replaces `login_home`; no test opens a real
`/proc` file or reaches the password database, and none runs git, gh or systemd. Only what this story owns is
asserted of `press`, `answer`, `run-row` and `defer` outside a turn: US3 and US4 change their other results.
"""

import json
import os
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import test_282_us1_a_turn_acts_through_one_script as acts_base
from tests import test_286_us5_turns_run_in_their_repository as turns_five

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
TURN = 7
UNIT = f"ergane-operator-turn-{TURN}-0123abcd"
BY = f"daemon turn {TURN}"
ERGANE_EVENT, QUESTION_EVENT, PLATE_EVENT, UNKNOWN_EVENT = "a" * 64, "b" * 64, "c" * 64, "d" * 64
#: Every verb with arguments that would pass its own checks, `--by` being the turn's own name.
VERBS = [("status", acts_base.EPIC), ("pending",), ("show", acts_base.ESC),
         ("press", acts_base.ESC, "RETRY", "--by", BY), ("answer", acts_base.QUESTION, "text", "--by", BY),
         ("run-row", "q1", "--by", BY), ("defer", acts_base.ESC, "--reason", "ask", "--by", BY)]
BY_VERBS = [argv for argv in VERBS if "--by" in argv]


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    for name, folder in (("HOME", "home"), ("ERGANE_STATE_HOME", "state"), ("XDG_STATE_HOME", "xdg-state"),
                         ("XDG_RUNTIME_DIR", "runtime")):
        path = tmp_path / folder
        path.mkdir()
        monkeypatch.setenv(name, str(path))
    for name in ("ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO", "ERGANE_OPERATOR_EXE"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def rig(tmp_path, monkeypatch):
    return acts_base.rig.__wrapped__(tmp_path, monkeypatch)


def add_event(rig, event_id, target):
    acts_base.sql(rig.db, "INSERT INTO events VALUES (?, 1, 'deadline', 'escalation_pending', ?, ?, '{}', '')",
                  (event_id, "waiting-" + event_id[:4], target))


def record_plate_solver(rig):
    """plate-solver recorded with `rows.py repo` at a folder below HOME, and one event of its own."""
    checkout = rig.root / "home" / "plate-solver"
    checkout.mkdir()
    assert acts_base.load("rows").main(
        ["repo", "--id", "plate-solver", "--checkout", str(checkout), "--landing-branch", "main", "--by", "fixture",
         "--db", str(rig.db), "--away-log", str(rig.log)], now=NOW) == 0
    add_event(rig, PLATE_EVENT, "plate-solver")


def enter(rig, monkeypatch, claim=PLATE_EVENT, repo="plate-solver"):
    """Turn 7 for `claim`, its environment naming `repo` as the wake's launch does (None leaves it unset)."""
    folder = acts_base.inside_turn(rig, monkeypatch, claim, turn_id=TURN)
    if repo:
        monkeypatch.setenv("ERGANE_OPERATOR_REPO", repo)
    return folder


def refused(rig, capsys, argv, *causes):
    """One refused verb: exit 1 naming each cause, no runner call, and nothing changed."""
    before = acts_base.state(rig)
    assert rig.act.main(list(argv), now=NOW, runner=rig.runner) == 1, argv
    err = capsys.readouterr().err
    assert "act: refused: " in err and all(cause in err for cause in causes), (argv, err)
    assert rig.runner.calls == [], argv
    assert acts_base.state(rig) == before, argv
    assert not [path for path in (rig.root / "turns").rglob("*") if path.is_file()], argv


def refuses_every_verb(rig, capsys, *causes, verbs=VERBS):
    for argv in verbs:
        refused(rig, capsys, argv, *causes)


def test_a_turn_for_plate_solver_is_refused_when_its_environment_names_ergane(rig, monkeypatch, capsys):
    # The control written first (T015): on the unchanged base `status` ran, because the repository came from
    # the environment the turn can set rather than from the unit it runs in.
    record_plate_solver(rig)
    acts_base.inside_turn(rig, monkeypatch, PLATE_EVENT, turn_id=TURN)
    before = acts_base.state(rig)
    assert rig.act.main(["status", acts_base.EPIC], now=NOW, runner=rig.runner) == 1
    assert "act: refused: turn 7 is for plate-solver" in capsys.readouterr().err
    assert rig.runner.calls == [] and acts_base.state(rig) == before


# --- US2-S1: the turn's repository is its claim's ---------------------------------------------------------------

def test_a_plate_solver_turn_reads_as_286_left_it(rig, monkeypatch, capsys):
    record_plate_solver(rig)
    acts_base.question(rig)
    enter(rig, monkeypatch)
    before = acts_base.state(rig)
    rig.runner.responses["cli"] = "RUNNING us1"
    assert rig.act.main(["status", acts_base.EPIC], now=NOW, runner=rig.runner) == 0
    assert capsys.readouterr().out == "RUNNING us1\n"
    assert rig.runner.calls == [(rig.act.ergane("build", "status", acts_base.EPIC),
                                 {"env_script": True, "extra_env": {"ERGANE_VERIFICATION_DB_PATH": str(rig.store)}})]
    assert rig.act.main(["pending"], now=NOW, runner=rig.runner) == 0
    pending = json.loads(capsys.readouterr().out)
    assert pending["escalations"][0]["escalation_id"] == acts_base.ESC
    assert pending["questions"][0]["question_id"] == acts_base.QUESTION
    assert rig.act.main(["show", acts_base.ESC], now=NOW, runner=rig.runner) == 0
    assert json.loads(capsys.readouterr().out)["node_id"] == "us1"
    assert len(rig.runner.calls) == 1 and acts_base.state(rig) == before


@pytest.mark.parametrize("repo", [None, "ergane"], ids=["unset", "ergane"])
def test_every_verb_refuses_a_turn_whose_environment_names_another_repository(rig, monkeypatch, capsys, repo):
    record_plate_solver(rig)
    enter(rig, monkeypatch, repo=repo)
    refuses_every_verb(rig, capsys, "turn 7 is for plate-solver")


def test_a_plate_solver_turn_logs_the_repository_its_unit_names(rig, monkeypatch):
    record_plate_solver(rig)
    acts_base.question(rig)
    folder = enter(rig, monkeypatch)
    assert rig.act.REPO == "ergane"  # the module's own load-time value is not what a turn acts as
    assert rig.act.main(["defer", acts_base.QUESTION, "--reason", "ask-289", "--by", BY],
                        now=NOW, runner=rig.runner) == 0
    assert json.loads((folder / "handled.json").read_text()) == {"id": acts_base.QUESTION, "reason": "ask-289"}
    assert f"act defer {acts_base.QUESTION} (plate-solver): deferred: ask-289" in rig.log.read_text().splitlines()[-1]
    assert rig.runner.calls == []


@pytest.mark.parametrize("outcome", ["starting", "running"])
def test_a_starting_or_running_turn_is_accepted(rig, monkeypatch, outcome):
    record_plate_solver(rig)
    enter(rig, monkeypatch)
    acts_base.sql(rig.db, "UPDATE turns SET outcome = ?", (outcome,))
    assert rig.act.main(["pending"], now=NOW, runner=rig.runner) == 0


# --- US2-S2: the folder and the row must agree with the unit ----------------------------------------------------

@pytest.mark.parametrize("defect,cause", [
    ("other-turn", "ERGANE_TURN_DIR does not name turn 7's folder"),
    ("outside-ops", "ERGANE_TURN_DIR does not name turn 7's folder"),
    ("no-row", "turn 7 has no row for its unit"),
    ("other-unit", "turn 7 has no row for its unit"),
    ("no-table", "turn 7 has no row for its unit"),
    ("done", "turn 7 is done"), ("failed", "turn 7 is failed"),
    ("killed", "turn 7 is killed"), ("unhandled", "turn 7 is unhandled"),
])
def test_every_verb_refuses_a_folder_or_row_that_does_not_match_the_unit(rig, monkeypatch, capsys, defect, cause):
    record_plate_solver(rig)
    enter(rig, monkeypatch)
    if defect == "other-turn":
        monkeypatch.setenv("ERGANE_TURN_DIR", str(rig.root / "turns" / "8"))
    elif defect == "outside-ops":
        outside = rig.root.parent / (rig.root.name + "-elsewhere") / "turns" / str(TURN)
        monkeypatch.setenv("ERGANE_TURN_DIR", str(outside))
    elif defect == "no-row":
        acts_base.sql(rig.db, "DELETE FROM turns")
    elif defect == "other-unit":
        acts_base.sql(rig.db, "UPDATE turns SET unit = 'ergane-operator-turn-7-ffffffff'")
    elif defect == "no-table":
        acts_base.sql(rig.db, "DROP TABLE turns")
    else:
        acts_base.sql(rig.db, "UPDATE turns SET outcome = ?", (defect,))
    refuses_every_verb(rig, capsys, cause)


# --- US2-S3: a turn whose unit cannot be seen acts on nothing ---------------------------------------------------

@pytest.mark.parametrize("cgroup,cause", [
    (None, "cannot read"),
    ("0::/user.slice/user-1000.slice/user@1000.service/app.slice/tmux-spawn-1.scope\n", "no turn unit"),
    ("0::/user.slice/user-1000.slice/user@1000.service/app.slice/ergane-worker@abcdef12.service\n", "no turn unit"),
    ("", "no turn unit"), ("not a cgroup line\n", "no turn unit"),
], ids=["missing", "tmux-scope", "worker-service", "empty", "garbage"])
def test_every_verb_refuses_when_the_unit_cannot_be_seen_and_never_falls_back_to_the_environment(
    rig, monkeypatch, capsys, cgroup, cause,
):
    record_plate_solver(rig)
    enter(rig, monkeypatch)  # ERGANE_OPERATOR_REPO=plate-solver, which would name a repository it must not use
    rig.act.CGROUP = rig.root / "unseen-cgroup"
    if cgroup is not None:
        rig.act.CGROUP.write_text(cgroup)
    refuses_every_verb(rig, capsys, cause)


# --- US2-S4: --by is the turn's own name ------------------------------------------------------------------------

@pytest.mark.parametrize("by", ["X", "daemon turn 8", "daemon turn 70", "daemon turn 7 ", "", "daemon turn"])
def test_by_other_than_the_turns_own_name_is_refused(rig, monkeypatch, capsys, by):
    record_plate_solver(rig)
    enter(rig, monkeypatch)
    verbs = [[by if value == BY else value for value in argv] for argv in BY_VERBS]
    refuses_every_verb(rig, capsys, "daemon turn 7", verbs=verbs)


# --- US2-S5: what a turn's own commands can set -----------------------------------------------------------------

@pytest.mark.parametrize("variable", ["ERGANE_OPERATOR_CHECKOUT", "ERGANE_VERIFICATION_DB_PATH"])
@pytest.mark.parametrize("value", ["a-path", ""], ids=["path", "empty"])
def test_every_verb_refuses_a_turn_that_set_a_path_the_wake_does_not(rig, monkeypatch, capsys, variable, value):
    record_plate_solver(rig)
    enter(rig, monkeypatch)
    monkeypatch.setenv(variable, value)
    refuses_every_verb(rig, capsys, variable)


@pytest.mark.parametrize("home", ["elsewhere", "", None], ids=["other", "empty", "unset"])
def test_every_verb_refuses_a_home_other_than_the_accounts(rig, monkeypatch, capsys, home):
    record_plate_solver(rig)
    enter(rig, monkeypatch)
    if home is None:
        monkeypatch.delenv("HOME")
    else:
        monkeypatch.setenv("HOME", str(rig.root / home) if home else "")
    refuses_every_verb(rig, capsys, "HOME")


def no_password_entry(monkeypatch, rig):
    def missing(uid):
        raise KeyError(f"getpwuid(): uid not found: {uid}")
    monkeypatch.setattr(rig.act.pwd, "getpwuid", missing)
    rig.act.login_home = rig.own_login_home  # the rig's replacement is for every other test


@pytest.mark.parametrize("home", ["account", "elsewhere", None], ids=["accounts", "other", "unset"])
def test_every_verb_in_a_unit_refuses_for_want_of_a_password_entry_whatever_home_holds(
    rig, monkeypatch, capsys, home,
):
    record_plate_solver(rig)
    enter(rig, monkeypatch)
    no_password_entry(monkeypatch, rig)
    if home is None:
        monkeypatch.delenv("HOME")
    else:
        monkeypatch.setenv("HOME", str(rig.root / home) if home != "account" else str(rig.root / "home"))
    refuses_every_verb(rig, capsys, "password database")


def test_outside_a_turn_a_row_that_reaches_its_bounds_read_refuses_and_calls_no_gh(rig, monkeypatch, capsys):
    acts_base.queued(rig)
    no_password_entry(monkeypatch, rig)
    before = acts_base.state(rig)
    assert acts_base.run_queued(rig) == 1
    err = capsys.readouterr().err
    assert "act: refused: " in err and "password database" in err
    assert rig.runner.calls == [] and acts_base.state(rig) == before
    assert not (rig.root / "turns/ran/q1").exists()


def test_login_home_is_the_password_databases_entry_for_the_process_uid_and_nothing_else(rig, monkeypatch):
    asked = []
    monkeypatch.setattr(rig.act.pwd, "getpwuid", lambda uid: asked.append(uid) or SimpleNamespace(pw_dir="/account/home"))
    monkeypatch.setenv("HOME", str(rig.root / "not-the-accounts"))
    monkeypatch.setattr(Path, "home", lambda: pytest.fail("login_home must not ask Path.home()"))
    assert rig.own_login_home() == Path("/account/home") and asked == [os.getuid()]


# --- US2-S6: outside a turn the repository is the environment's -------------------------------------------------

def refuse_a_cgroup_read(rig, monkeypatch):
    rig.act.CGROUP = rig.root / "no-such-cgroup"
    monkeypatch.setattr(rig.act, "own_turn", lambda: pytest.fail("the cgroup file was read outside a turn"))


def test_outside_a_turn_no_verb_opens_the_cgroup_file_or_is_refused_for_it(rig, monkeypatch, capsys):
    acts_base.question(rig)
    acts_base.queued(rig)
    refuse_a_cgroup_read(rig, monkeypatch)
    for argv in [("status", acts_base.EPIC), ("pending",), ("show", acts_base.ESC),
                 ("press", acts_base.ESC, "RETRY", "--by", "X"), ("answer", acts_base.QUESTION, "text", "--by", "X"),
                 ("run-row", "q1", "--by", "daemon turn 9"), ("defer", acts_base.QUESTION, "--reason", "ask", "--by", "X")]:
        acts_base.invoke(rig, *argv)  # what it does is held by the 282 and 286 modules, and by US3 and US4
        err = capsys.readouterr().err
        assert "cannot read" not in err and "no turn unit" not in err, argv


@pytest.mark.parametrize("defect", ["closed", "missing", "no-table"])
def test_outside_a_turn_an_inactive_repository_refuses_every_verb_but_defer(rig, monkeypatch, capsys, defect):
    acts_base.question(rig)
    acts_base.queued(rig)
    turns_five.act_repository(rig, monkeypatch, state="closed" if defect == "closed" else "active")
    if defect == "missing":
        acts_base.sql(rig.db, "DELETE FROM operator_repos")
    elif defect == "no-table":
        acts_base.sql(rig.db, "DROP TABLE operator_repos")
    refuse_a_cgroup_read(rig, monkeypatch)
    before = acts_base.state(rig)
    for argv in [("status", acts_base.EPIC), ("pending",), ("show", acts_base.ESC),
                 ("press", acts_base.ESC, "RETRY", "--by", "X"), ("answer", acts_base.QUESTION, "text", "--by", "X"),
                 ("run-row", "q1", "--by", "daemon turn 9")]:
        assert acts_base.invoke(rig, *argv) == 1, argv
        assert "act: refused: repository plate-solver is not active" in capsys.readouterr().err
    assert rig.runner.calls == [] and acts_base.state(rig) == before


def test_outside_a_turn_observations_read_for_the_environments_repository_or_ergane(
    tmp_path, monkeypatch, capsys,
):
    # 282's own test, as 286 US5's test of the same name calls it; it asserts exactly one runner call, so each
    # call takes its own rig, and the second is built with the variable unset.
    first = acts_base.rig.__wrapped__(tmp_path, monkeypatch)
    turns_five.act_repository(first, monkeypatch)
    refuse_a_cgroup_read(first, monkeypatch)
    acts_base.test_status_pending_show_only_read_and_print_their_sources(first, capsys)
    monkeypatch.delenv("ERGANE_OPERATOR_REPO")
    (tmp_path / "second").mkdir()
    second = acts_base.rig.__wrapped__(tmp_path / "second", monkeypatch)
    refuse_a_cgroup_read(second, monkeypatch)
    acts_base.test_status_pending_show_only_read_and_print_their_sources(second, capsys)


# --- US2-S7: a turn for Ergane's work defers as Ergane's turn does ----------------------------------------------

@pytest.mark.parametrize("claim", ["ergane-event", "unknown-event", "unscoped-queued-row"])
def test_a_turn_claiming_ergane_work_defers_a_question_as_ergane(rig, monkeypatch, claim):
    acts_base.question(rig)
    add_event(rig, UNKNOWN_EVENT, "unknown")
    acts_base.queued(rig)
    folder = enter(rig, monkeypatch, repo=None,
                   claim={"ergane-event": ERGANE_EVENT, "unknown-event": UNKNOWN_EVENT, "unscoped-queued-row": "q1"}[claim])
    assert rig.act.main(["defer", acts_base.QUESTION, "--reason", "ask-7", "--by", BY],
                        now=NOW, runner=rig.runner) == 0
    assert json.loads((folder / "handled.json").read_text()) == {"id": acts_base.QUESTION, "reason": "ask-7"}
    line, = rig.log.read_text().splitlines()
    assert f"act defer {acts_base.QUESTION}: deferred: ask-7" in line  # no repository suffix, as for ergane
    assert rig.runner.calls == []


# --- US2-S8: the unit's name -------------------------------------------------------------------------------------

CGROUP_PATH = "0::/user.slice/user-1000.slice/user@1000.service/app.slice/"


@pytest.mark.parametrize("name,turn", [
    (UNIT + ".service", 7), ("ergane-operator-turn-12-ffffffff.service", 12),
    (UNIT + ".scope", None), ("ergane-operator-turn-7-0123ABCD.service", None),
    ("ergane-operator-turn-x-0123abcd.service", None), ("ergane-operator-turn--0123abcd.service", None),
    ("my-" + UNIT + ".service", None), (UNIT + ".service.d", None), (UNIT + ".servicex", None),
    ("ergane-operator-turn-7-0123abcde.service", None), ("ergane-operator-turn-7-0123abc.service", None),
    (UNIT, None),
])
def test_turn_unit_matches_only_a_whole_component_of_the_exact_form(rig, name, turn):
    match = rig.act.TURN_UNIT.fullmatch(name)
    assert (int(match.group(1)) if match else None) == turn
    rig.act.CGROUP = rig.root / "cgroup-under-test"
    rig.act.CGROUP.write_text(CGROUP_PATH + name + "\n")
    assert rig.act.own_turn() == ((turn, name.removesuffix(".service")) if turn else None)


def test_own_turn_finds_the_unit_among_hierarchies_and_in_a_parent_of_the_cgroup(rig):
    rig.act.CGROUP = rig.root / "cgroup-under-test"
    rig.act.CGROUP.write_text(f"1:name=systemd:/user.slice/tmux-spawn-1.scope\n"
                              f"0::/user.slice/app.slice/{UNIT}.service/child-group\n")
    assert rig.act.own_turn() == (TURN, UNIT)


# --- US2-S9: every gh read runs in an environment act.py builds -------------------------------------------------

GH_VARIABLES = ("GH_TOKEN", "GH_HOST", "GH_REPO", "GH_CONFIG_DIR", "GH_ENTERPRISE_TOKEN", "XDG_CONFIG_HOME",
                "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")


def test_the_gh_reads_carry_a_fixed_environment_and_the_row_carries_none(rig, monkeypatch, tmp_path):
    acts_base.queued(rig)
    acts_base.sql(rig.db, "UPDATE claims SET claimed_by = ?", (BY,))  # `queued` claims as turn 9
    enter(rig, monkeypatch, claim="q1", repo=None)
    forged = {name: str(tmp_path / "forged" / name) for name in GH_VARIABLES}
    for name, value in forged.items():
        monkeypatch.setenv(name, value)
    planted = tmp_path / "planted-bin"
    planted.mkdir()
    # Prepended, never replaced: run-row reaches the rig's real rows.py finish, found as python3 through PATH.
    monkeypatch.setenv("PATH", os.pathsep.join([str(planted), os.environ["PATH"]]))
    assert rig.act.main(["run-row", "q1", "--by", BY], now=NOW, runner=rig.runner) == 0
    by_kind = {acts_base.Recorder.kind(argv): kwargs for argv, kwargs in rig.runner.calls}
    assert sorted(by_kind) == ["bounds", "finish", "list", "query", "row", "tip", "worker"]
    uid = os.getuid()
    expected = {"PATH": "/usr/bin:/bin", "HOME": str(rig.root / "home"), "XDG_RUNTIME_DIR": f"/run/user/{uid}",
                "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}
    for kind in ("bounds", "tip"):
        assert by_kind[kind]["fixed_env"] == expected
        assert not set(forged.values()) & set(by_kind[kind]["fixed_env"].values())
        assert str(planted) not in by_kind[kind]["fixed_env"]["PATH"]
    for kind in ("row", "worker", "list", "query", "finish"):
        assert "fixed_env" not in by_kind[kind], kind


def test_run_passes_fixed_env_alone_and_without_it_keeps_the_callers_environment(rig, monkeypatch):
    calls = []
    monkeypatch.setattr(rig.act.subprocess, "run",
                        lambda argv, **kwargs: calls.append((argv, kwargs)) or subprocess.CompletedProcess(argv, 0, "", ""))
    monkeypatch.setenv("FROM_THE_CALLER", "yes")
    # A git setting in either mapping loses to SAFE_GIT_ENV, which is last on both paths (spec 291).
    fixed = {"PATH": "/usr/bin:/bin", "ONLY_FIXED": "1", "GIT_CONFIG_COUNT": "99"}
    extra = {"EXTRA": "x", "GIT_CONFIG_COUNT": "7"}
    rig.act.run(["gh", "api"], fixed_env=fixed, extra_env=extra, timeout=12)
    rig.act.run(["/command"], extra_env=extra)
    (fixed_argv, with_fixed), (plain_argv, without) = calls
    assert fixed_argv == ["gh", "api"] and plain_argv == ["/command"]
    assert with_fixed["env"] == {**fixed, **rig.act.SAFE_GIT_ENV}
    assert "FROM_THE_CALLER" not in with_fixed["env"] and "EXTRA" not in with_fixed["env"]
    assert without["env"] == {**os.environ, **extra, **rig.act.SAFE_GIT_ENV}
    assert without["env"]["FROM_THE_CALLER"] == "yes"
    for options in (with_fixed, without):
        assert "shell" not in options and options["cwd"] == rig.act.CHECKOUT
    assert with_fixed["timeout"] == 12


# --- US2-S10: both claim_repos give the same answers ------------------------------------------------------------

def test_act_and_turns_give_a_claim_the_same_repository(rig):
    turns = acts_base.load("turns")
    add_event(rig, PLATE_EVENT, "plate-solver")
    add_event(rig, UNKNOWN_EVENT, "unknown")
    for queue_id, grant_id in (("qa", "ga"), ("qb", "gb"), ("qc", "gc")):
        acts_base.sql(rig.db, "INSERT INTO grants (grant_id, action, scope, source, granted_at, recorded_by, state) "
                      "VALUES (?, 'dispatch', 'one epic', 'Bryan', 'x', 'X', 'active')", (grant_id,))
        acts_base.sql(rig.db, "INSERT INTO queue (queue_id, grant_id, when_json, requires, run, env, mode, expires_at, "
                      "state, created_at, created_by, updated_at) VALUES (?, ?, '{}', '[]', '[\"x\"]', '{}', 'model', "
                      "'2099-01-01T00:00:00Z', 'pending', 'x', 'X', 'x')", (queue_id, grant_id))
    acts_base.sql(rig.db, "INSERT INTO repo_scope VALUES ('grant', 'ga', 'plate-solver')")
    acts_base.sql(rig.db, "INSERT INTO repo_scope VALUES ('grant', 'gb', 'unknown')")
    expected = {ERGANE_EVENT: "ergane", UNKNOWN_EVENT: "ergane", PLATE_EVENT: "plate-solver",
                "qa": "plate-solver", "qb": "ergane", "qc": "ergane", "names-nothing": "ergane"}

    def answers(*dropped):
        for table in dropped:
            acts_base.sql(rig.db, f"DROP TABLE {table}")
        with rig.act.read_db(rig.db) as read, sqlite3.connect(rig.db) as plain:
            return ({claim: rig.act.claim_repo(read, claim) for claim in expected},
                    {claim: turns.claim_repo(plain, claim) for claim in expected})

    mine, theirs = answers()
    assert mine == theirs == expected
    # A database that lacks a table the rule reads gives the same answers too.
    for table, queued_repo in (("repo_scope", "ergane"), ("queue", "ergane"), ("events", "ergane")):
        mine, theirs = answers(table)
        assert mine == theirs
        assert mine["qa"] == queued_repo
    assert set(mine.values()) == {"ergane"}

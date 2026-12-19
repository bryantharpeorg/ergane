"""US4: a queued row runs only as its own repository's landed bounds allow, and `rows.py queue` accepts its grants.

`act.py` comes from 282 US1's rig, in-process, with `Served`, US3's recorder that answers each repository's bounds
read from its own GitHub repository. Every turn is entered through `inside_turn`, which points `CGROUP` at a file
under `tmp_path` and replaces `login_home`, so no test opens a real `/proc` file, reaches the password database or
runs git, gh or systemd. `rows.py` runs in-process against a database under `tmp_path`. What `act.py` and `rows.py`
write is asserted, never what a tool would say (trap 9).
"""

import json
import os
import sqlite3
from datetime import datetime, timezone

import pytest

from tests import test_282_us1_a_turn_acts_through_one_script as acts_base
from tests import test_287_us2_a_turn_is_told_the_commands_it_may_run as told
from tests import test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow as presses
from tests.test_287_us2_a_turn_is_told_the_commands_it_may_run import rendered_turn, started_turn  # noqa: F401

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
UNTIL = "2026-12-13T12:00:00Z"
BY = "daemon turn 9"  # `queued` claims q1 as turn 9, and `inside_turn`'s default turn is 9
ERGANE, PLATE = "o/ergane", "o/plate-solver"
GRANTING = presses.encode(presses.bounds("run_granted_queued_row"))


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
    """282 US1's rig (ergane recorded as o/ergane), plate-solver recorded with its GitHub repository, and both
    repositories' bounds served granting `run_granted_queued_row`."""
    rig = acts_base.rig.__wrapped__(tmp_path, monkeypatch)
    checkout = tmp_path / "home" / "plate-solver"
    checkout.mkdir()
    assert acts_base.load("rows").main(
        ["repo", "--id", "plate-solver", "--checkout", str(checkout), "--landing-branch", "main", "--github", PLATE,
         "--by", "fixture", "--db", str(rig.db), "--away-log", str(tmp_path / "rows-away-log.md")], now=NOW) == 0
    rig.runner = presses.Served(tmp_path, {ERGANE: GRANTING, PLATE: GRANTING})
    return rig


def queued_for(rig, repo):
    """The 282 queued row q1, claimed as turn 9; for another repository its grant has a `repo_scope` row, inserted
    with SQL as `rows.py queue` could not write it before this story (plan trap 16)."""
    acts_base.queued(rig)
    if repo != "ergane":
        acts_base.sql(rig.db, "INSERT INTO repo_scope VALUES ('grant', 'g1', ?)", (repo,))


def enter(rig, monkeypatch, repo, claim="q1"):
    """Turn 9 for `repo`, bound as US2 binds it: its unit, its row for `claim`, and the environment the wake sets."""
    acts_base.inside_turn(rig, monkeypatch, claim)
    if repo != "ergane":
        monkeypatch.setenv("ERGANE_OPERATOR_REPO", repo)


def run_row(rig, capsys):
    code = rig.act.main(["run-row", "q1", "--by", BY], now=NOW, runner=rig.runner)
    return code, capsys.readouterr().err


def kinds(rig):
    return [acts_base.Recorder.kind(argv) for argv, _ in rig.runner.calls]


# --- US4-S1: a plate-solver turn runs a plate-solver row as plate-solver's bounds allow -------------------------

def test_a_plate_solver_turn_runs_its_row_as_282_runs_it_with_the_tip_of_its_own_repository(
    rig, monkeypatch, capsys, tmp_path,
):
    # The control written first (T028): on the unchanged base 286's refusal came before any read.
    queued_for(rig, "plate-solver")
    enter(rig, monkeypatch, "plate-solver")
    monkeypatch.setenv("GH_HOST", "example.invalid")
    planted = tmp_path / "planted-bin"
    planted.mkdir()
    # Prepended, never replaced: run-row reaches the rig's real rows.py finish, found as python3 through PATH.
    monkeypatch.setenv("PATH", os.pathsep.join([str(planted), os.environ["PATH"]]))
    code, err = run_row(rig, capsys)
    assert code == 0, err
    assert kinds(rig) == ["bounds", "worker", "list", "query", "tip", "row", "finish"]
    uid = os.getuid()
    expected = {"PATH": "/usr/bin:/bin", "HOME": str(rig.root / "home"), "XDG_RUNTIME_DIR": f"/run/user/{uid}",
                "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}
    reads = {acts_base.Recorder.kind(argv): (argv, kwargs) for argv, kwargs in rig.runner.calls}
    assert reads["bounds"][0] == ["gh", "api", "repos/o/plate-solver/contents/operator/bounds.yaml?ref=main",
                                  "--jq", ".content"]
    assert reads["tip"][0] == ["gh", "api", "repos/o/plate-solver/branches/main", "--jq", ".commit.sha"]
    for kind in ("bounds", "tip"):
        assert reads[kind][1] == {"env_script": False, "fixed_env": expected}
        assert str(planted) not in reads[kind][1]["fixed_env"]["PATH"] and "GH_HOST" not in reads[kind][1]["fixed_env"]
    row_argv, row_kwargs = reads["row"]
    assert row_argv == acts_base.ROW_ARGV
    assert row_kwargs == {"extra_env": {"TIP": acts_base.TIP, "WORKER": acts_base.WORKER,
                                        "LITERAL": "a; $(echo x)"}, "timeout": 1200}
    assert acts_base.sql(rig.db, "SELECT state FROM queue") == [("done",)]
    assert acts_base.sql(rig.db, "SELECT outcome FROM claims") == [("done: exit 0",)]
    assert (rig.root / "turns/ran/q1").is_file()


def refuses(rig, capsys, *causes, calls):
    """`run-row` exits 1 naming each cause, makes exactly `calls`, and leaves the claim, the row, both databases, the
    away-log and the ran marker as it found them."""
    before = acts_base.state(rig)
    code, err = run_row(rig, capsys)
    assert code == 1 and err.startswith("act: refused: ") and all(cause in err for cause in causes), err
    assert rig.runner.calls == calls
    assert acts_base.state(rig) == before and not (rig.root / "turns/ran/q1").exists()


def test_a_plate_solver_row_is_refused_naming_the_entry_its_bounds_lack(rig, monkeypatch, capsys):
    rig.runner.served[PLATE] = presses.encode(presses.bounds("escalation_retry", "observe"))
    queued_for(rig, "plate-solver")
    enter(rig, monkeypatch, "plate-solver")
    refuses(rig, capsys, "run_granted_queued_row", calls=[acts_base.bounds_read(rig, PLATE, "main")])


@pytest.mark.parametrize("turn_repo,row_repo", [("ergane", "plate-solver"), ("plate-solver", "ergane")])
def test_a_turn_refuses_another_repositorys_row_before_any_bounds_read(rig, monkeypatch, capsys, turn_repo, row_repo):
    acts_base.sql(rig.db, "INSERT INTO events VALUES (?, 1, 'needs_judgment', 'node_failed', 'claim-ps', "
                  "'plate-solver', '{}', '')", ("c" * 64,))
    queued_for(rig, row_repo)
    enter(rig, monkeypatch, turn_repo, claim="a" * 64 if turn_repo == "ergane" else "c" * 64)
    refuses(rig, capsys, f"queued row q1 belongs to {row_repo}", calls=[])


# --- US4-S2: an ergane row reads ergane's own recorded repository, and the grammar is US3's ------------------------

def test_an_ergane_row_reads_its_recorded_repository_at_its_landing_branch(rig, capsys):
    queued_for(rig, "ergane")
    assert acts_base.run_queued(rig) == 0
    reads = {acts_base.Recorder.kind(argv): (argv, kwargs) for argv, kwargs in rig.runner.calls}
    assert reads["bounds"] == acts_base.bounds_read(rig, ERGANE, "ergane-buildout")
    assert reads["tip"] == (["gh", "api", "repos/o/ergane/branches/ergane-buildout", "--jq", ".commit.sha"],
                            {"env_script": False, "fixed_env": acts_base.gh_environment(rig)})
    assert reads["row"][1] == {"extra_env": {"TIP": acts_base.TIP, "WORKER": acts_base.WORKER,
                                             "LITERAL": "a; $(echo x)"}, "timeout": 1200}


@pytest.mark.parametrize("comment", ["# a comment at column 0", "  # an indented comment"])
def test_a_comment_line_inside_allowed_unattended_does_not_end_the_block(rig, capsys, comment):
    text = f"version: 1\nallowed_unattended:\n{comment}\n  - action: run_granted_queued_row\nalways_ask:\n  - other\n"
    rig.runner.served[ERGANE] = presses.encode(text)
    queued_for(rig, "ergane")
    assert acts_base.run_queued(rig) == 0
    assert "act: refused" not in capsys.readouterr().err


@pytest.mark.parametrize("text,cause", [
    ("allowed_unattended:\n  - action: run_granted_queued_row\n", "name no version"),
    ("version: 2\nallowed_unattended:\n  - action: run_granted_queued_row\n", "version '2'"),
    ("version: 1\nroot: ${NOSUCH}\nallowed_unattended:\n  - action: run_granted_queued_row\n", "unavailable"),
    ("version: 1\nalways_ask:\n  - action: run_granted_queued_row\n", "lack run_granted_queued_row"),
], ids=["no-version", "other-version", "unknown-placeholder", "entry-outside-the-block"])
def test_bounds_that_are_not_version_1_or_cannot_be_filled_or_lack_the_entry_refuse_the_row(rig, capsys, text, cause):
    rig.runner.served[ERGANE] = presses.encode(text)
    queued_for(rig, "ergane")
    refuses(rig, capsys, cause, calls=[acts_base.bounds_read(rig, ERGANE, "ergane-buildout")])


@pytest.mark.parametrize("record", ["no-row", "no-github", "no-table"])
def test_a_repository_with_no_recorded_github_repository_refuses_its_row_before_any_gh_read(rig, capsys, record):
    acts_base.sql(rig.db, {"no-row": "DELETE FROM repo_identity WHERE slug = 'ergane'",
                           "no-github": "UPDATE repo_identity SET github = NULL WHERE slug = 'ergane'",
                           "no-table": "DROP TABLE repo_identity"}[record])
    queued_for(rig, "ergane")
    refuses(rig, capsys, "ergane has no recorded GitHub repository", calls=[])


# --- US4-S3 and US4-S4: rows.py queue accepts another repository's grant --------------------------------------------

EPIC_WHEN = '{"epic":"fixture","status":"COMPLETED"}'
NODE_WHEN = '{"epic":"fixture","node":"us1","state":"MERGED"}'
TIP_WHEN = '{"landing_tip_moved":true}'


def queue(rig, rows, row, grant, when, *extra):
    return rows.main(["queue", "--id", row, "--grant", grant, "--when", when, "--run", '["true"]', "--expires", UNTIL,
                      *extra, "--by", "X", "--db", str(rig.db), "--away-log", str(rig.log)], now=NOW)


@pytest.fixture
def grants(rig):
    rows = acts_base.load("rows")
    for grant, repo in (("home-grant", "ergane"), ("ps-grant", "plate-solver")):
        assert rows.main(["grant", "--id", grant, "--action", "worker_restart", "--scope", "scope", "--source",
                          "approval", "--repo", repo, "--by", "X", "--db", str(rig.db),
                          "--away-log", str(rig.log)], now=NOW) == 0
    return rows


def test_a_plate_solver_grant_queues_an_epic_or_node_row_as_its_grants(rig, grants):
    assert queue(rig, grants, "ps-epic", "ps-grant", EPIC_WHEN) == 0
    assert queue(rig, grants, "ps-node", "ps-grant", NODE_WHEN, "--repo", "plate-solver") == 0
    assert acts_base.sql(rig.db, "SELECT queue_id, grant_id FROM queue ORDER BY queue_id") == [
        ("ps-epic", "ps-grant"), ("ps-node", "ps-grant")]
    # No scope row of its own: the row is its grant's, which the wake and run-row both read.
    assert acts_base.sql(rig.db, "SELECT * FROM repo_scope WHERE kind = 'queue'") == []
    with rig.act.read_db(rig.db) as conn:
        assert {rig.act.claim_repo(conn, row) for row in ("ps-epic", "ps-node")} == {"plate-solver"}
    assert grants.ROWS_SCHEMA_VERSION == 3


@pytest.mark.parametrize("when", [TIP_WHEN, '{"landing_tip_moved":false}', '{"epic":"fixture","landing_tip_moved":true}'])
def test_a_plate_solver_row_cannot_wait_on_the_landing_tip(rig, grants, capsys, when):
    before = acts_base.state(rig)
    assert queue(rig, grants, "ps-tip", "ps-grant", when) == 1
    assert "plate-solver's queued rows wait on an epic or a node; landing_tip_moved is ergane's" in capsys.readouterr().err
    assert acts_base.state(rig) == before


def test_a_plate_solver_grant_is_refused_to_a_named_ergane_and_writes_nothing(rig, grants, capsys):
    before = acts_base.state(rig)
    assert queue(rig, grants, "wrong-ps", "ps-grant", EPIC_WHEN, "--repo", "ergane") == 1
    assert "grant ps-grant belongs to plate-solver" in capsys.readouterr().err
    assert acts_base.state(rig) == before


def test_an_ergane_grant_queues_on_either_condition_as_286_left_it(rig, grants):
    assert queue(rig, grants, "home-epic", "home-grant", EPIC_WHEN) == 0
    assert queue(rig, grants, "home-tip", "home-grant", TIP_WHEN) == 0
    assert [row[0] for row in acts_base.sql(rig.db, "SELECT queue_id FROM queue ORDER BY queue_id")] == [
        "home-epic", "home-tip"]
    assert acts_base.sql(rig.db, "SELECT * FROM repo_scope WHERE kind = 'queue'") == []


def readme_section(name):
    text = (acts_base.REPO / "operator/README.md").read_text(encoding="utf-8")
    return " ".join(text.split(f"## {name}\n", 1)[1].split("\n## ", 1)[0].split())


RUN_ROW_ROWS = ("`import-packet` remains Ergane's, and imports add no scope rows; a queued row is its grant's "
                "repository's, and `act.py run-row` runs it only as that repository's landed bounds allow.")
REPO_FLAGS = ("`repo` also takes `--github <owner>/<name>`, the GitHub repository a repository's landed bounds are "
              "read from, and `--target <absolute-path>`, the path its epics are dispatched with, and records them "
              "in a `repo_identity` table that the first such `repo` creates without changing the rows schema; an "
              "omitted flag keeps the recorded value.")


def test_readme_rows_says_a_queued_row_is_its_grants_and_documents_the_repo_flags():
    rows = readme_section("Rows")
    assert RUN_ROW_ROWS in rows
    assert "Queued actions and `import-packet` remain Ergane's; imports add no scope rows." not in rows
    assert f"{RUN_ROW_ROWS} {REPO_FLAGS}" in rows


# --- US4-S5: turn.md ----------------------------------------------------------------------------------------------

TURN_FIRST = ("A turn for another repository, a deadline turn included, runs in its checkout and records its rows "
              "there; act.py checks every press, answer and queued row against the landed bounds of the repository "
              "the wake started you for, never another repository's.")
TURN_UNAVAILABLE = ("When the brief shows the bounds as unavailable, act on nothing, a deadline turn included: do "
                    "not press, answer or run a queued row; record an ask with the `ask` command for what you "
                    "would have done, run the `defer` command for your event with the ask id as its reason, and "
                    "stop if act.py refuses it.")
TURN_REFUSED = ("If act.py refuses a press, an answer or a queued row because those bounds lack it or cannot be "
                "read, do not try another choice: record an ask with the `ask` command for what you would have "
                "done, run the `defer` command for your escalation or question with the ask id as its reason, "
                "and stop.")


def test_turn_md_replaces_286s_observe_and_ask_sentence_and_adds_the_refusal_sentence():
    flat = " ".join((acts_base.REPO / "operator/turn.md").read_text().split())
    assert f"{TURN_FIRST} {TURN_UNAVAILABLE} {TURN_REFUSED}" in flat
    assert "runs in its checkout, records its rows there, and observes and asks" not in flat
    assert "act.py does not press, answer or run a queued row for it" not in flat


def test_a_started_turns_rendered_turn_md_keeps_287s_checks(started_turn, rendered_turn):
    rig, directory = started_turn
    text, _ = rendered_turn
    template = (acts_base.REPO / "operator/turn.md").read_text()
    assert (directory / "turn.md").read_text() == told.render(template, rig)
    assert " ".join(TURN_FIRST.split()) in " ".join(text.split())
    assert len(told.prompt_commands(text)) == 12
    assert len(told.render(template, rig, tree="/" + "t" * 127)) <= 6000  # a 128-character tree path
    told.test_each_command_matches_one_allow_and_no_deny_and_has_no_shell_operator(rendered_turn)
    told.test_every_script_verb_is_preceded_by_the_whole_deployed_command(rendered_turn)
    told.test_the_commands_cover_exactly_the_allowlisted_script_verbs(rendered_turn)
    told.test_the_prompt_bounds_length_and_requires_exact_commands_and_plain_words(started_turn)


# --- US4-S6: README Turns -------------------------------------------------------------------------------------------

LANDED_BOUND = ("The `run_granted_queued_row` bound must land in `bounds.yaml` before the `queue` lane can run "
                "anything.")
TURNS_SENTENCES = (
    "`act.py` checks every press and answer against the landed `operator/bounds.yaml` of the turn's own "
    "repository, read through `gh api` from the GitHub repository the Operator recorded for it with `rows.py repo "
    "--github`, at its landing branch, never from a checkout.",
    "Three entries under `allowed_unattended` are checked in code for them: `escalation_buttons` allows RETRY while "
    "it is offered and a node-only KILL when it is not, `escalation_retry` allows only that RETRY, and "
    "`answer_spec_interpretation_questions` allows an answer.",
    "Each is an `- action: <name>` line indented two spaces with nothing after the name; any other entry grants "
    "nothing, and bounds that cannot be read or filled, or are not version 1, refuse every press and answer.",
    "`act.py run-row` reads the turn's own repository's landed `operator/bounds.yaml` the same way for a queued "
    "row, whose grant's repository must be the turn's own, and runs the row only when that file grants a fourth "
    "entry, `run_granted_queued_row`, by such a line; bounds that cannot be read or filled, or are not version 1, "
    "refuse every queued row.",
    "An epic is a repository's only when its dispatched target path is the one the Operator recorded for it with "
    "`rows.py repo --target`, or, for a repository other than Ergane, its checkout when none is recorded, and a "
    "turn's repository is read from the turn's own unit, so no repository's bounds widen another's.",
    "While Ergane is installed with no target recorded with `rows.py repo --target`, every wake is unavailable and "
    "says so, and no repository's turn starts or is reaped until that target is recorded.",
)
DEADLINE_LANE = ("An escalation or near-expiry question of another repository Ergane builds starts a deadline turn "
                 "on the same terms while the deadline lane is on, and that turn presses or answers only as its own "
                 "repository's landed bounds allow, recording an ask and deferring its event otherwise.")


def test_readme_turns_names_the_checked_entries_the_read_and_the_deadline_lane_in_order():
    turns = readme_section("Turns")
    assert f"{LANDED_BOUND} {' '.join(TURNS_SENTENCES)}" in turns
    start = turns.index("Deadline turns have a 10-minute hard limit")
    hard_limit = turns[start:turns.index(".", start) + 1]
    assert turns[start + len(hard_limit):].startswith(f" {DEADLINE_LANE}")
    assert "that turn presses, answers and runs nothing" not in turns

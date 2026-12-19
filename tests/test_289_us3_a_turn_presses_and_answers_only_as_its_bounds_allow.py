"""US3: a turn presses and answers only as its own repository's landed bounds allow.

`act.py` comes from 282 US1's rig, in-process. Every `gh` answer is this module's own fixture, served by the
repository the read names; every turn is entered through `inside_turn`, which points `CGROUP` at a file under
`tmp_path` and replaces `login_home`, so no test opens a real `/proc` file, reaches the password database or runs
git, gh or systemd. What `act.py` writes is asserted, never what a tool would say (trap 9).
"""

import base64
import json
import os
import subprocess
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from tests import test_282_us1_a_turn_acts_through_one_script as acts_base

REPO = acts_base.REPO
NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)
TURN = 7
BY = f"daemon turn {TURN}"
#: Turn 7's claims: one event of each repository, so the turn is its repository's whatever the escalation is.
CLAIMS = {"ergane": "e" * 64, "plate-solver": "c" * 64}
ERGANE_BOUNDS, PLATE_BOUNDS = "o/ergane", "o/plate-solver"
#: Each repository's recorded GitHub repository and landing branch.
GITHUB = {"ergane": (ERGANE_BOUNDS, "ergane-buildout"), "plate-solver": (PLATE_BOUNDS, "main")}
LANDED_ERGANE_V1 = r"""# Ergane operator bounds: what an operator session may do without asking.
#
# This binds operator sessions only. A dispatched implementer node is bound by
# its prompt and the standards file ergane.yaml names, not by this file.
#
# Bryan owns this file. A session never edits it on its own; it proposes a
# change as an ask, and the change lands as a PR Bryan approves. The copy on
# the landing branch is the one that binds: operator/session-brief.py reads it
# from origin/ergane-buildout, not from whatever branch a checkout is on.
#
# Written 2026-12-05 by the seat 7dffbd47 from the packet's standing grants.
# Nothing here is new authority: every allowed item was already granted.
# mark_spec_landed was added 2026-12-11 on Bryan's word.
version: 1
changed: 2026-12-11
premise: >
  Away mode is always on (Bryan, 2026-12-05: "I want the assumption to be that
  away mode is always on but with bounded autonomy"). Act inside these bounds
  whether or not Bryan is present. Anything else becomes an ask. Silence is a
  decision, never a yes.

allowed_unattended:
  - action: observe
    scope: >
      Any read: the CLAUDE.md live-state table, temporal workflow list and
      describe, gh reads, git log/status/diff, files under ~/ergane-ops and the
      repository. git fetch is not a read; it is in always_ask.
  - action: escalation_buttons
    scope: >
      RETRY while the ladder has budget; node-only KILL when it has none.
      Never KILL_EPIC or PAUSE_EPIC.
    since: 2026-08-30
  - action: answer_spec_interpretation_questions
    scope: >
      Answer a builder's question about what its spec means, and log the answer
      in the away-log. A question whose answer would widen scope goes to Bryan.
    since: 2026-10-12
  - action: run_granted_queued_row
    scope: >
      Run a queued row once its condition is met, through act.py run-row, only
      while the grant it was queued under is active, and nothing beyond that
      grant's scope. The queue lane stays off until Bryan enables it.
    since: 2026-12-11
  - action: keep_records
    scope: >
      Update the operator packet, append to the away-log, write cross-session
      memory, and use the session scratchpad.
  - action: mark_spec_landed
    scope: >
      Flip a spec from ready to landed once its epic has completed and
      `ergane spec landed <spec-dir> --default-branch ergane-buildout` shows
      every story on the landing branch: git fetch, a fresh worktree from
      origin/ergane-buildout, one commit that changes only the spec's state
      line, push, open its PR and land it through the merge queue. The PR
      names each finding the spec's `fixes:` list will resolve on landing.
      Ask instead when that list names a finding no story of the spec
      addresses, or when a spec at ready depends on it while a roadmap runs
      on this repository, because landing would let that roadmap dispatch it.
      Release steps after landing (deploy, migrate, a real-turn check) stay
      asks unless a grant covers them.
    since: 2026-12-11

always_ask:
  - Flip a spec's state (to landed only under mark_spec_landed), or dispatch any epic
  - Deploy, restart or migrate a worker; change any service, unit, gateway, persona or host link
  - Commit, push, open, edit or land a PR (mark_spec_landed's own PR excepted); promote to main; resume a roadmap
  - git fetch (mark_spec_landed's own fetch excepted)
  - Write findings (report, resolve, apply); edit the constitution
  - Delete anything outside the session scratchpad
  - Change Claude Code or Codex settings, hooks or permissions
  - Anything on plate-solver's floor; never write its packet
  - KILL_EPIC, PAUSE_EPIC, or any escalation answer outside allowed_unattended
  - Publish or send anything off this host

how_to_ask:
  - Ask in plain text, never with AskUserQuestion; keep working on what is in bounds.
  - Record each open ask in the packet's approval_required and as an away-log line, so the next session sees it.
  - Ask once. Do not re-ask on a timer, and never read silence as a yes.
  - A grant covers the one action it names. Mark it spent once used.

candidates:
  # NOT granted. Bryan moves an item into allowed_unattended, or strikes it.
  - Reply to the plate-solver seat's messages with status and answers; never act on its floor
  - Report findings for defects seen on the floor
  - git fetch the landing branch, read-only
  - Rebase an operator spec PR and re-run its CI
  - Remove this seat's own test temp folders under ~/.cache
"""


def bounds(*names, version="1"):
    entries = "".join(f"  - action: {name}\n" for name in names)
    return f"version: {version}\nallowed_unattended:\n{entries}always_ask:\n  - other\n"


def encode(text):
    return base64.b64encode(text.encode()).decode()


class Served(acts_base.Recorder):
    """282's recorder, with each GitHub repository serving its own `.content`; None is a read that exits 1."""

    def __init__(self, root, served):
        super().__init__(root)
        self.served = served

    def __call__(self, argv, **kwargs):
        if self.kind(argv) != "bounds":
            return super().__call__(argv, **kwargs)
        self.calls.append((argv, kwargs))
        served = self.served.get(argv[2].split("/contents/")[0].removeprefix("repos/"))
        if served is None:
            return subprocess.CompletedProcess(argv, 1, "", "no bounds file")
        return subprocess.CompletedProcess(argv, 0, served, "")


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
    """282 US1's rig (ergane recorded as o/ergane), plate-solver recorded with its GitHub repository, and the
    two repositories' own bounds served: Ergane's the buttons and answers, plate-solver's RETRY only."""
    rig = acts_base.rig.__wrapped__(tmp_path, monkeypatch)
    checkout = tmp_path / "home" / "plate-solver"
    checkout.mkdir()
    assert acts_base.load("rows").main(
        ["repo", "--id", "plate-solver", "--checkout", str(checkout), "--landing-branch", "main", "--github",
         PLATE_BOUNDS, "--by", "fixture", "--db", str(rig.db), "--away-log", str(tmp_path / "rows-away-log.md")],
        now=NOW) == 0
    for repo, event in CLAIMS.items():
        acts_base.sql(rig.db, "INSERT INTO events VALUES (?, 1, 'needs_judgment', 'node_failed', ?, ?, '{}', '')",
                      (event, "claim-" + repo, repo))
    rig.checkout = checkout
    rig.runner = Served(tmp_path, {
        ERGANE_BOUNDS: encode(bounds("escalation_buttons", "answer_spec_interpretation_questions")),
        PLATE_BOUNDS: encode(bounds("escalation_retry"))})
    return rig


def own(rig, repo):
    """Make `repo` the repository of the rig's escalation and of its question, when it has one."""
    acts_base.sql(rig.db, "UPDATE events SET target = ? WHERE kind IN ('escalation_pending', 'question_new')", (repo,))


def enter(rig, monkeypatch, repo):
    """Turn 7 for `repo`, bound as US2 binds it: its unit, its row, its folder and the environment the wake sets."""
    acts_base.inside_turn(rig, monkeypatch, CLAIMS[repo], turn_id=TURN)
    if repo != "ergane":
        monkeypatch.setenv("ERGANE_OPERATOR_REPO", repo)


def act(rig, *argv):
    return rig.act.main(list(argv), now=NOW, runner=rig.runner)


def read_of(rig, github, branch):
    """The one bounds read a verb makes: the recorded repository named, its landing branch, `act.py`'s environment."""
    return acts_base.bounds_read(rig, github, branch)


def resolve_of(rig, choice):
    return (rig.act.ergane("build", "resolve", acts_base.EPIC, acts_base.ESC, choice),
            {"env_script": True, "extra_env": {"ERGANE_VERIFICATION_DB_PATH": str(rig.store)}})


def answer_of(rig, text="text"):
    return (rig.act.ergane("build", "answer", acts_base.EPIC, acts_base.QUESTION, text),
            {"env_script": True, "extra_env": {"ERGANE_VERIFICATION_DB_PATH": str(rig.store)}})


def offering(rig, *offered):
    acts_base.sql(rig.store, "UPDATE escalations SET choices = ?", (json.dumps(list(offered)),))


def reads(rig):
    return [argv[2] for argv, _ in rig.runner.calls if rig.runner.kind(argv) == "bounds"]


# --- US3-S1: a plate-solver turn acts as plate-solver's bounds allow --------------------------------------------

def test_a_plate_solver_turn_cannot_press_a_kill_its_bounds_do_not_grant(rig, monkeypatch, capsys):
    # The control written first (T022): on the unchanged base `press` refused every plate-solver turn with
    # "observe and ask" before any read, so neither the grant nor the missing entry was ever looked at.
    own(rig, "plate-solver")
    offering(rig, "KILL")
    enter(rig, monkeypatch, "plate-solver")
    run(rig, capsys, press("KILL"), 1, "escalation_buttons", calls=[read_of(rig, PLATE_BOUNDS, "main")])


def press(choice):
    return ("press", acts_base.ESC, choice, "--by", BY)


def answer():
    return ("answer", acts_base.QUESTION, "text", "--by", BY)


def run(rig, capsys, argv, code, *causes, calls):
    """One verb: its exit status, every cause named in `act.py`'s own text, exactly `calls` made, and a refusal
    leaving the databases and the away-log as found."""
    before, made = acts_base.state(rig), len(rig.runner.calls)
    assert act(rig, *argv) == code, argv
    err = capsys.readouterr().err
    assert all(cause in err for cause in causes), (argv, err)
    assert rig.runner.calls[made:] == calls, argv
    if code:
        assert err.startswith("act: refused: "), (argv, err)
        assert acts_base.state(rig) == before, argv


def only_plate_solvers_own_bounds_were_read(rig):
    """No call a plate-solver turn made is git, reads a file in its checkout or reads Ergane's bounds."""
    for argv, _ in rig.runner.calls:
        assert argv[0] == "gh" and argv[2].startswith(f"repos/{PLATE_BOUNDS}/contents/operator/bounds.yaml?ref=main")
        assert not any(str(rig.checkout) in part for part in argv), argv


def test_a_plate_solver_turn_presses_retry_as_its_bounds_grant_and_logs_its_repository(rig, monkeypatch, capsys):
    own(rig, "plate-solver")
    enter(rig, monkeypatch, "plate-solver")
    run(rig, capsys, press("RETRY"), 0, calls=[read_of(rig, PLATE_BOUNDS, "main"), resolve_of(rig, "RETRY")])
    line, = rig.log.read_text().splitlines()
    assert f"act press {acts_base.ESC} (plate-solver): {acts_base.EPIC}/us1 RETRY: exit 0" in line


def test_a_plate_solver_turn_cannot_answer_when_its_bounds_do_not_grant_it(rig, monkeypatch, capsys):
    acts_base.question(rig)
    own(rig, "plate-solver")
    enter(rig, monkeypatch, "plate-solver")
    run(rig, capsys, answer(), 1, "answer_spec_interpretation_questions", calls=[read_of(rig, PLATE_BOUNDS, "main")])


# --- US3-S2: an ergane turn reads Ergane's bounds once, after every check, and acts as 282 left it ---------------

@pytest.mark.parametrize("what", ["retry", "kill", "answer"])
def test_an_ergane_turn_reads_ergane_bounds_once_and_acts_as_282_left_it(rig, monkeypatch, capsys, what):
    acts_base.question(rig)
    if what == "kill":
        offering(rig, "KILL")
    enter(rig, monkeypatch, "ergane")
    argv, action = {"retry": (press("RETRY"), resolve_of(rig, "RETRY")), "kill": (press("KILL"), resolve_of(rig, "KILL")),
                    "answer": (answer(), answer_of(rig))}[what]
    run(rig, capsys, argv, 0, calls=[read_of(rig, ERGANE_BOUNDS, "ergane-buildout"), action])


def test_retry_only_bounds_let_an_ergane_turn_retry_and_refuse_kill(rig, monkeypatch, capsys):
    rig.runner.served[ERGANE_BOUNDS] = encode(bounds("escalation_retry"))
    enter(rig, monkeypatch, "ergane")
    read = read_of(rig, ERGANE_BOUNDS, "ergane-buildout")
    run(rig, capsys, press("RETRY"), 0, calls=[read, resolve_of(rig, "RETRY")])
    offering(rig, "KILL")
    run(rig, capsys, press("KILL"), 1, "escalation_buttons", calls=[read])


@pytest.mark.parametrize("record", ["no-row", "no-github", "no-table"])
@pytest.mark.parametrize("verb", ["press", "answer"])
def test_an_ergane_turn_with_no_recorded_github_repository_reads_and_acts_on_nothing(
    rig, monkeypatch, capsys, record, verb,
):
    acts_base.question(rig)
    acts_base.sql(rig.db, {"no-row": "DELETE FROM repo_identity WHERE slug = 'ergane'",
                           "no-github": "UPDATE repo_identity SET github = NULL",
                           "no-table": "DROP TABLE repo_identity"}[record])
    enter(rig, monkeypatch, "ergane")
    run(rig, capsys, press("RETRY") if verb == "press" else answer(), 1, "ergane has no recorded GitHub repository",
        calls=[])
    assert not any("{owner}" in part for argv, _ in rig.runner.calls for part in argv)


@pytest.mark.parametrize("defect", ["resolved-escalation", "kill-while-retry-is-offered", "retry-when-only-kill",
                                    "no-event", "unknown-target-query-fails", "unknown-target-elsewhere",
                                    "resolved-question", "empty-answer", "oversized-answer", "unknown-question"])
def test_every_check_of_282_comes_before_the_bounds_read(rig, monkeypatch, capsys, defect):
    acts_base.question(rig)
    argv = press("RETRY")
    if defect == "resolved-escalation":
        acts_base.sql(rig.store, "UPDATE escalations SET resolution = 'KILL', resolved_at = 'x'")
    elif defect == "kill-while-retry-is-offered":
        argv = press("KILL")
    elif defect == "retry-when-only-kill":
        offering(rig, "KILL")
    elif defect == "no-event":
        acts_base.sql(rig.db, "UPDATE events SET kind = 'question_new' WHERE kind = 'escalation_pending'")
    elif defect.startswith("unknown-target"):
        own(rig, "unknown")
        if defect.endswith("fails"):
            rig.runner.responses["query"] = subprocess.TimeoutExpired([], 60)
        else:
            rig.runner.responses["query"] = json.dumps({"queryResult": [{"target_repo": "/declared/other"}]})
    else:
        argv = answer()
        if defect == "resolved-question":
            acts_base.sql(rig.store, "UPDATE questions SET resolution = 'EXPIRED', resolved_at = 'x'")
        elif defect == "unknown-question":
            own(rig, "unknown")
        else:
            argv = ("answer", acts_base.QUESTION, " \n" if defect == "empty-answer" else "x" * 4001, "--by", BY)
    enter(rig, monkeypatch, "ergane")
    before = acts_base.state(rig)
    assert act(rig, *argv) == 1
    assert "act: refused: " in capsys.readouterr().err
    assert reads(rig) == [] and all(rig.runner.kind(call[0]) != "cli" for call in rig.runner.calls)
    assert acts_base.state(rig) == before


# --- US3-S3: a turn acts only on an event of its own repository -------------------------------------------------

@pytest.mark.parametrize("turn,verb,target", [
    ("plate-solver", "press", "ergane"), ("plate-solver", "answer", "ergane"), ("plate-solver", "press", "unknown"),
    ("plate-solver", "answer", "unknown"), ("ergane", "press", "plate-solver"), ("ergane", "answer", "plate-solver"),
])
def test_a_turn_refuses_another_repositorys_event_naming_its_target_before_any_read(
    rig, monkeypatch, capsys, turn, verb, target,
):
    acts_base.question(rig)
    own(rig, target)
    enter(rig, monkeypatch, turn)
    run(rig, capsys, press("RETRY") if verb == "press" else answer(), 1, f"target is {target}", calls=[])


def test_a_plate_solver_turn_is_never_judged_by_ergane_bounds(rig, monkeypatch, capsys):
    # Ergane's bounds grant every entry and plate-solver's none; the turn's own file is the only one read.
    rig.runner.served[ERGANE_BOUNDS] = encode(bounds(
        "escalation_buttons", "escalation_retry", "answer_spec_interpretation_questions", "run_granted_queued_row"))
    rig.runner.served[PLATE_BOUNDS] = encode(bounds())
    acts_base.question(rig)
    own(rig, "plate-solver")
    enter(rig, monkeypatch, "plate-solver")
    read = read_of(rig, PLATE_BOUNDS, "main")
    run(rig, capsys, press("RETRY"), 1, "lack escalation_buttons or escalation_retry", calls=[read])
    offering(rig, "KILL")
    run(rig, capsys, press("KILL"), 1, "lack escalation_buttons", calls=[read])
    run(rig, capsys, answer(), 1, "lack answer_spec_interpretation_questions", calls=[read])
    assert len(rig.runner.calls) == 3
    only_plate_solvers_own_bounds_were_read(rig)


# --- US3-S4: a read that cannot be used refuses, with no other read ---------------------------------------------

@pytest.mark.parametrize("defect,cause", [
    ("no-record", "plate-solver has no recorded GitHub repository"), ("read-fails", "read failed"),
    ("not-base64", "unreadable landed bounds"), ("not-utf-8", "unreadable landed bounds"),
    ("placeholder", "landed bounds unavailable: unknown placeholder ${NOSUCH}"),
    ("no-active-row", "repository plate-solver is not active"),
])
def test_a_plate_solver_press_that_cannot_use_its_bounds_refuses_with_no_other_read(
    rig, monkeypatch, capsys, defect, cause,
):
    own(rig, "plate-solver")
    served = rig.runner.served
    if defect == "no-record":
        acts_base.sql(rig.db, "DELETE FROM repo_identity WHERE slug = 'plate-solver'")
    elif defect == "read-fails":
        served[PLATE_BOUNDS] = None
    elif defect == "not-base64":
        served[PLATE_BOUNDS] = "x"
    elif defect == "not-utf-8":
        served[PLATE_BOUNDS] = base64.b64encode(b"\xff\xfe\xfd").decode()
    elif defect == "placeholder":
        served[PLATE_BOUNDS] = encode(bounds("escalation_retry") + "path: ${NOSUCH}\n")
    else:
        acts_base.sql(rig.db, "UPDATE operator_repos SET state = 'closed' WHERE slug = 'plate-solver'")
    enter(rig, monkeypatch, "plate-solver")
    expected = [] if defect in ("no-record", "no-active-row") else [read_of(rig, PLATE_BOUNDS, "main")]
    run(rig, capsys, press("RETRY"), 1, cause, calls=expected)
    only_plate_solvers_own_bounds_were_read(rig)


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("defect", ["inserted-character", "inserted-space", "carriage-return", "url-safe-alphabet"])
def test_content_that_is_not_strictly_base64_refuses_even_when_it_would_decode_leniently(
    rig, monkeypatch, capsys, repo, defect,
):
    github, branch = GITHUB[repo]
    good = encode(bounds("escalation_buttons", "escalation_retry"))
    # A non-validating decoder drops what is outside the alphabet and so still decodes each of these to a file
    # that grants the press; the strict one refuses them all.
    served = {"inserted-character": good[:8] + "!" + good[8:], "inserted-space": good[:8] + " " + good[8:],
              "carriage-return": good[:8] + "\r\n" + good[8:], "url-safe-alphabet": good + "-_"}[defect]
    assert base64.b64decode(served) == bounds("escalation_buttons", "escalation_retry").encode()
    rig.runner.served[github] = served
    own(rig, repo)
    enter(rig, monkeypatch, repo)
    run(rig, capsys, press("RETRY"), 1, "unreadable landed bounds", calls=[read_of(rig, github, branch)])


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_content_that_github_breaks_into_lines_is_still_decoded(rig, monkeypatch, capsys, repo):
    github, branch = GITHUB[repo]
    text = bounds("escalation_buttons", "escalation_retry")
    one_line = encode(text)
    wrapped = "\n".join(one_line[i:i + 60] for i in range(0, len(one_line), 60)) + "\n"
    assert "\n" in wrapped.rstrip("\n")
    rig.runner.served[github] = wrapped
    own(rig, repo)
    enter(rig, monkeypatch, repo)
    run(rig, capsys, press("RETRY"), 0, calls=[read_of(rig, github, branch), resolve_of(rig, "RETRY")])


def test_landed_bounds_itself_refuses_a_repository_with_no_active_row_before_any_read(rig):
    acts_base.sql(rig.db, "UPDATE operator_repos SET state = 'closed' WHERE slug = 'plate-solver'")
    with pytest.raises(rig.act.Refused, match="repository plate-solver is not active"):
        rig.act.landed_bounds(SimpleNamespace(db=rig.db), "plate-solver", rig.runner)
    assert rig.runner.calls == []


# --- US3-S5: the grammar of a grant, and the version ------------------------------------------------------------

HEAD, ENTRY = "version: 1\nallowed_unattended:\n", "  - action: escalation_buttons\n"
GRAMMAR = [
    ("an-entry", HEAD + ENTRY, True),
    ("blank-and-comment-lines-keep-the-block", HEAD + "\n# note\n  # note\n   \n" + ENTRY, True),
    ("a-column-0-line-ends-the-block", HEAD + "observe: x\n" + ENTRY, False),
    ("a-column-0-dash-ends-the-block", HEAD + "- action: observe\n" + ENTRY, False),
    ("under-candidates", HEAD + "  - action: observe\ncandidates:\n" + ENTRY, False),
    ("under-always_ask", HEAD + "always_ask:\n" + ENTRY, False),
    ("before-the-block-opens", "version: 1\n" + ENTRY + "allowed_unattended:\n", False),
    ("indented-further", HEAD + "  " + ENTRY, False),
    ("indented-less", HEAD + ENTRY[1:], False),
    ("tab-indented", HEAD + "\t- action: escalation_buttons\n", False),
    ("in-a-scope-paragraph", HEAD + "  - action: observe\n    scope: >\n      - action: escalation_buttons\n", False),
    ("double-quoted", HEAD + '  - action: "escalation_buttons"\n', False),
    ("single-quoted", HEAD + "  - action: 'escalation_buttons'\n", False),
    ("a-comment-after", HEAD + "  - action: escalation_buttons # since\n", False),
    ("a-space-after", HEAD + "  - action: escalation_buttons \n", False),
    ("misspelled", HEAD + "  - action: escalation_button\n", False),
    ("capitalised", HEAD + "  - action: Escalation_buttons\n", False),
]


@pytest.mark.parametrize("label,text,grants", GRAMMAR, ids=[case[0] for case in GRAMMAR])
def test_a_name_is_granted_only_by_the_exact_line_inside_the_block(rig, monkeypatch, capsys, label, text, grants):
    rig.runner.served[ERGANE_BOUNDS] = encode(text)
    enter(rig, monkeypatch, "ergane")
    read = read_of(rig, ERGANE_BOUNDS, "ergane-buildout")
    if grants:
        run(rig, capsys, press("RETRY"), 0, calls=[read, resolve_of(rig, "RETRY")])
    else:
        run(rig, capsys, press("RETRY"), 1, "lack escalation_buttons or escalation_retry", calls=[read])


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("lines,cause", [
    ("", "name no version"), ("version: 1\nversion: 1\n", "name 2 versions"), ("version: 2\n", "have version '2'"),
    ('version: "1"\n', "have version '\"1\"'"), ("version: 1.0\n", "have version '1.0'"),
    ("version: 1 # note\n", "have version '1 # note'"), ("  version: 1\n", "name no version"),
    ("versions: 1\n", "name no version"),
    # Every column-0 line that starts with `version:` is a version line, whatever follows it.
    ("version: 1\nversion:\n", "name 2 versions"), ("version: 1\nversion:\t2\n", "name 2 versions"),
    ("version:\n", "have the version line 'version:'"), ("version:\t1\n", "have the version line 'version:\\t1'"),
    ("version:1\n", "have the version line 'version:1'"),
], ids=["none", "two", "2", "quoted", "float", "comment", "indented", "other-key", "second-bare", "second-tab",
        "only-bare", "only-tab", "no-space"])
def test_any_version_but_exactly_one_refuses_every_action_for_every_repository(
    rig, monkeypatch, capsys, repo, lines, cause,
):
    grants = "".join(f"  - action: {name}\n" for name in (
        "escalation_buttons", "escalation_retry", "answer_spec_interpretation_questions"))
    github, branch = GITHUB[repo]
    rig.runner.served[github] = encode(lines + "allowed_unattended:\n" + grants)
    acts_base.question(rig)
    own(rig, repo)
    enter(rig, monkeypatch, repo)
    read = read_of(rig, github, branch)
    for argv in (press("RETRY"), answer()):
        run(rig, capsys, argv, 1, f"landed bounds of {repo} {cause}", "act.py reads version 1", calls=[read])


# --- US3-S6: defer is refused only for a press the bounds grant -------------------------------------------------

def defer(rig, capsys, row_id, outcome, *, calls, repo):
    """`defer` for `row_id` is refused with 282's `press it` or recorded as handled, after exactly `calls`."""
    folder, before = rig.root / "turns" / str(TURN), acts_base.state(rig)
    code = act(rig, "defer", row_id, "--reason", "ask-289", "--by", BY)
    err = capsys.readouterr().err
    assert rig.runner.calls == calls
    if outcome == "refused":
        assert code == 1 and "act: refused: the bounds answer this escalation: press it" in err
        assert acts_base.state(rig) == before and not (folder / "handled.json").exists()
    else:
        assert code == 0, err
        assert json.loads((folder / "handled.json").read_text()) == {"id": row_id, "reason": "ask-289"}
        assert f"act defer {row_id}{'' if repo == 'ergane' else ' (plate-solver)'}: deferred: ask-289" in (
            rig.log.read_text().splitlines()[-1])


@pytest.mark.parametrize("repo,granted,offered,outcome", [
    ("plate-solver", ["escalation_retry"], ["RETRY", "KILL"], "refused"),
    ("plate-solver", ["escalation_retry"], ["KILL"], "deferred"),
    ("plate-solver", ["escalation_buttons"], ["KILL"], "refused"),
    ("ergane", ["escalation_buttons"], ["RETRY"], "refused"),
    ("ergane", ["escalation_buttons"], ["KILL"], "refused"),
    ("ergane", ["escalation_retry"], ["RETRY", "KILL"], "refused"),
    ("ergane", ["escalation_retry"], ["KILL"], "deferred"),
    ("ergane", ["observe", "answer_spec_interpretation_questions"], ["RETRY"], "deferred"),
])
def test_defer_is_refused_only_when_the_bounds_grant_the_press_282_allows(
    rig, monkeypatch, capsys, repo, granted, offered, outcome,
):
    github, branch = GITHUB[repo]
    rig.runner.served[github] = encode(bounds(*granted))
    offering(rig, *offered)
    own(rig, repo)
    enter(rig, monkeypatch, repo)
    defer(rig, capsys, acts_base.ESC, outcome, calls=[read_of(rig, github, branch)], repo=repo)


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("defect", ["read-fails", "not-base64", "version-2", "no-record"])
def test_defer_records_the_deferral_when_the_bounds_cannot_be_read(rig, monkeypatch, capsys, repo, defect):
    github, branch = GITHUB[repo]
    if defect == "no-record":
        acts_base.sql(rig.db, "DELETE FROM repo_identity WHERE slug = ?", (repo,))
    else:
        rig.runner.served[github] = {"read-fails": None, "not-base64": "x",
                                     "version-2": encode(bounds("escalation_buttons", version="2"))}[defect]
    own(rig, repo)
    enter(rig, monkeypatch, repo)
    defer(rig, capsys, acts_base.ESC, "deferred", calls=[] if defect == "no-record" else [read_of(rig, github, branch)],
          repo=repo)


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("what", ["question", "resolved-escalation", "kill-epic-only", "no-choices"])
def test_defer_reads_no_bounds_for_a_question_a_resolved_escalation_or_one_offering_neither(
    rig, monkeypatch, capsys, repo, what,
):
    acts_base.question(rig)
    if what == "resolved-escalation":
        acts_base.sql(rig.store, "UPDATE escalations SET resolution = 'RETRY', resolved_at = 'x'")
    elif what != "question":
        offering(rig, *(["KILL_EPIC"] if what == "kill-epic-only" else []))
    own(rig, repo)
    enter(rig, monkeypatch, repo)
    defer(rig, capsys, acts_base.QUESTION if what == "question" else acts_base.ESC, "deferred", calls=[], repo=repo)


# --- US3-S7: Ergane's own version-1 file, as landed at this spec's base -----------------------------------------

def test_ergane_version_1_file_is_accepted_and_grants_the_presses_the_answer_and_the_queued_row(
    rig, monkeypatch, capsys,
):
    assert len(LANDED_ERGANE_V1.encode()) == 4517  # operator/bounds.yaml at this spec's base
    assert rig.act.granted(LANDED_ERGANE_V1) == {
        "observe", "escalation_buttons", "answer_spec_interpretation_questions", "run_granted_queued_row",
        "keep_records", "mark_spec_landed"}
    rig.runner.served[ERGANE_BOUNDS] = encode(LANDED_ERGANE_V1)
    acts_base.question(rig)
    enter(rig, monkeypatch, "ergane")
    read = read_of(rig, ERGANE_BOUNDS, "ergane-buildout")
    run(rig, capsys, press("RETRY"), 0, calls=[read, resolve_of(rig, "RETRY")])
    offering(rig, "KILL")
    run(rig, capsys, press("KILL"), 0, calls=[read, resolve_of(rig, "KILL")])
    run(rig, capsys, answer(), 0, calls=[read, answer_of(rig)])


def test_the_same_file_with_escalation_retry_for_escalation_buttons_retries_and_refuses_kill(
    rig, monkeypatch, capsys,
):
    variant = LANDED_ERGANE_V1.replace("  - action: escalation_buttons\n", "  - action: escalation_retry\n")
    assert variant != LANDED_ERGANE_V1
    assert {"escalation_retry"} <= rig.act.granted(variant) and "escalation_buttons" not in rig.act.granted(variant)
    rig.runner.served[ERGANE_BOUNDS] = encode(variant)
    enter(rig, monkeypatch, "ergane")
    read = read_of(rig, ERGANE_BOUNDS, "ergane-buildout")
    run(rig, capsys, press("RETRY"), 0, calls=[read, resolve_of(rig, "RETRY")])
    offering(rig, "KILL")
    run(rig, capsys, press("KILL"), 1, "lack escalation_buttons", calls=[read])


def test_the_worktrees_own_bounds_are_accepted_whatever_they_have_become(rig, monkeypatch):
    # Bryan's pull requests may have changed the file since the base, so only its acceptance is asserted.
    monkeypatch.setenv("HOME", str(rig.root / "home"))
    rig.runner.served[ERGANE_BOUNDS] = encode((REPO / "operator/bounds.yaml").read_text())
    names = rig.act.landed_bounds(SimpleNamespace(db=rig.db), "ergane", rig.runner)
    assert isinstance(names, set) and len(rig.runner.calls) == 1


# --- US3-S8: the bounds read's environment is act.py's, not the turn's ------------------------------------------

GH_VARIABLES = ("GH_TOKEN", "GH_HOST", "GH_REPO", "GH_CONFIG_DIR", "GH_ENTERPRISE_TOKEN", "XDG_CONFIG_HOME",
                "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")


@pytest.mark.parametrize("repo", ["plate-solver", "ergane"])
def test_the_bounds_read_carries_the_environment_act_builds_and_nothing_the_turn_set(rig, monkeypatch, tmp_path, repo):
    own(rig, repo)
    enter(rig, monkeypatch, repo)
    forged = {name: str(tmp_path / "forged" / name) for name in GH_VARIABLES}
    for name, value in forged.items():
        monkeypatch.setenv(name, value)
    planted = tmp_path / "planted-bin"
    planted.mkdir()
    # Prepended, never replaced, so that nothing a call needs from the real PATH is lost.
    monkeypatch.setenv("PATH", os.pathsep.join([str(planted), os.environ["PATH"]]))
    assert act(rig, *press("RETRY")) == 0
    (_, options), _resolve = rig.runner.calls
    uid = os.getuid()
    assert options["fixed_env"] == {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path / "home"),
                                    "XDG_RUNTIME_DIR": f"/run/user/{uid}",
                                    "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{uid}/bus"}
    assert not (set(forged.values()) | {os.environ["PATH"], str(planted)}) & set(options["fixed_env"].values())

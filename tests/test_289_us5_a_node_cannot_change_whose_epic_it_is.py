"""US5: whose epic it is comes from the path it was dispatched with and the operator's own record.

The wake runs on 280's recorded sources over temporary databases, `rows.py` runs
in-process on temporary databases, and `act.py` comes from 282 US1's rig. No
test reads a live floor, runs git, or touches real operator state.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from tests import test_282_us1_a_turn_acts_through_one_script as acts_base
from tests.test_280_us1_a_wake_records_the_floor import TAKEN, build_store, is_a_read, node, rows
from tests.test_280_us2_a_change_becomes_an_event import answer, counters, floor, recorded

ROOT = Path(__file__).resolve().parents[1]
#: What the recorded sources answer for the operator checkout's origin, and for any path made to share it.
OPERATOR_ORIGIN = "https://github.com/o/ergane.git"
MERGED = {"us1": node("MERGED", 1, "MERGED", 7)}
GAP = ("unavailable: identity: ergane has no recorded target; no repository's turn starts or is reaped "
       "until the Operator records it with rows.py repo --target")
#: sha-256 of `ROWS_SCHEMA` as spec 286 left it, frozen from this story's base.
ROWS_SCHEMA_DIGEST = "98d94028d3f63ba738e4c4d5e69277c051d9ce35542526824cdf72b3bf67e80e"


def load(name):
    spec = importlib.util.spec_from_file_location(f"us5_289_{name}", ROOT / "operator" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    for variable, folder in (("HOME", "home"), ("ERGANE_OPS_DIR", "ops"), ("ERGANE_STATE_HOME", "state"),
                             ("XDG_STATE_HOME", "xdg-state"), ("XDG_RUNTIME_DIR", "runtime")):
        path = tmp_path / folder
        path.mkdir()
        monkeypatch.setenv(variable, str(path))
    for variable in ("ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO", "ERGANE_OPERATOR_EXE"):
        monkeypatch.delenv(variable, raising=False)


class Stage:
    """The operator's database and 280's recorded runner, every folder under the test's HOME."""

    def __init__(self, root):
        self.root = root
        self.home = root / "home"
        self.wake, self.rows = load("wake"), load("rows")
        self.db = root / "ops" / "operator" / "operator.db"
        self.log = root / "ops" / "away-log.md"
        self.checkout = root / "tools-checkout"  # the operator checkout the wake's sources are built on
        self.origins = {self.checkout: OPERATOR_ORIGIN}
        self.store = root / "verification.db"
        build_store(self.store, escalations={}, questions={})
        self.recorders = []
        # The away-log cuts a line at 400 characters, which a long temporary path would reach, so the
        # summary rows.py hands to its log is read where it is handed over.
        self.summaries, append = [], self.rows.append_log

        def spy(path, now, by, verb, row_id, summary, *more):
            self.summaries.append(summary)
            return append(path, now, by, verb, row_id, summary, *more)

        self.rows.append_log = spy

    def path(self, name, origin=OPERATOR_ORIGIN):
        """A folder under HOME, as `rows.py` takes a checkout, and what its origin would answer."""
        path = self.home / name
        path.mkdir(parents=True, exist_ok=True)
        self.origins[path] = origin
        return path

    def repo(self, slug, checkout, *flags, branch="main"):
        """`rows.py repo`, in-process, outside a turn. Returns its exit status."""
        return self.rows.main(["repo", "--id", slug, "--checkout", str(checkout), "--landing-branch", branch,
                               "--by", "fixture", "--db", str(self.db), "--away-log", str(self.log),
                               *map(str, flags)], now=TAKEN)

    def identity(self, slug, target=None, github=None):
        """A recorded identity written with SQL, as `rows.py repo` itself would refuse to."""
        conn = self.rows.open_rows(self.db)
        try:
            with conn:
                conn.execute(self.rows.IDENTITY_SCHEMA)
                conn.execute("INSERT OR REPLACE INTO repo_identity VALUES (?, ?, ?, 'x', 'fixture')",
                             (slug, github, None if target is None else str(target)))
        finally:
            conn.close()

    def store_rows(self, **kwargs):
        self.store.unlink()
        build_store(self.store, **kwargs)

    def state(self):
        """Every table's rows and the away-log: what a refused command must leave as it found it."""
        tables = {}
        if self.db.exists():
            with sqlite3.connect(self.db) as conn:
                for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall():
                    tables[name] = conn.execute(f"SELECT * FROM {name} ORDER BY rowid").fetchall()
        return tables, self.log.read_text() if self.log.exists() else ""

    def run(self, **kwargs):
        recorder = floor(origins=[(f"git -C {path} remote get-url origin", origin)
                                  for path, origin in self.origins.items()], **kwargs)
        self.recorders.append(recorder)
        sources = self.wake.CliSources(self.checkout, runner=recorder, store_path=self.store)
        result = self.wake.wake(sources, self.db, TAKEN)
        assert all(is_a_read(argv) for argv, _ in recorder.calls)
        return result

    def merged(self, **paths):
        """Two wakes over epics at these paths, the second merging a node of each. Returns the second's events."""
        self.run(epics={wf: ("run-1", answer(repo=path)) for wf, path in paths.items()})
        self.run(epics={wf: ("run-1", answer(repo=path, nodes=MERGED)) for wf, path in paths.items()})
        return [(json.loads(detail)["epic"], target) for detail, target in rows(
            self.db, "SELECT detail, target FROM events WHERE kind = 'node_merged' ORDER BY rowid")]

    def git_calls(self):
        return [argv for recorder in self.recorders for argv, _ in recorder.calls if argv[0] == "git"]


@pytest.fixture
def stage(tmp_path):
    return Stage(tmp_path)


def test_an_epic_at_a_repositorys_checkout_stays_its_own_whatever_its_origin(stage):
    # The control written first (T009): an epic at plate-solver's checkout whose origin the recorded
    # sources answer with the operator checkout's own was recorded as ergane's by the origin rule.
    s = stage
    plate = s.path("plate-checkout")
    assert s.repo("plate-solver", plate) == 0

    assert s.merged(**{"epic-plate": str(plate)}) == [("epic-plate", "plate-solver")]


def test_epics_are_attributed_by_their_dispatched_path_and_the_wake_runs_no_git(stage):
    s = stage
    built, plate, elsewhere = (s.path(name) for name in ("ergane-build", "plate-checkout", "elsewhere"))
    assert s.repo("ergane", s.path("ergane-checkout"), "--target", built, branch="ergane-buildout") == 0
    assert s.repo("plate-solver", plate) == 0  # no target recorded: its checkout is its path

    kept = s.merged(**{"epic-plate": str(plate), "epic-plate-slash": f"{plate}/", "epic-ergane": str(built),
                       "epic-elsewhere": str(elsewhere)})

    # Every one of these paths answers the operator checkout's origin, which the origin rule called ergane's.
    assert kept == [("epic-plate", "plate-solver"), ("epic-plate-slash", "plate-solver"), ("epic-ergane", "ergane")]
    assert counters(s.db) == [("ok", 0, 0), ("ok", 0, 1)]
    assert s.git_calls() == []


def test_a_wake_with_no_ergane_target_is_unavailable_and_the_next_one_loses_no_escalation(stage):
    s = stage
    built = s.path("ergane-build")
    expiry = (TAKEN + timedelta(hours=2)).isoformat()
    epics = {"epic-12-x": ("run-1", answer(repo=str(built)))}
    s.run(epics=epics)  # an ok wake before any repository is recorded: the base the gap must leave alone
    base = rows(s.db, "SELECT wake_id, outcome, digest, snapshot FROM wakes")
    assert s.repo("ergane", s.path("ergane-checkout"), branch="ergane-buildout") == 0  # as install records it
    s.store_rows(escalations={"esc-1": ("12-x", "us1", expiry)}, questions={})

    first, second = s.run(epics=epics, escalations=("esc-1",)), s.run(epics=epics, escalations=("esc-1",))

    assert rows(s.db, "SELECT wake_id, outcome, digest, snapshot, noise, skipped_other FROM wakes "
                      "WHERE wake_id > 1") == [(first, GAP, None, None, 0, 0), (second, GAP, None, None, 0, 0)]
    assert rows(s.db, "SELECT wake_id, outcome, digest, snapshot FROM wakes WHERE wake_id = 1") == base
    assert rows(s.db, "SELECT * FROM events") == []
    assert [recorder.calls for recorder in s.recorders[1:]] == [[], []]  # no source was called

    assert s.repo("ergane", s.path("ergane-checkout"), "--target", built, branch="ergane-buildout") == 0
    s.run(epics=epics, escalations=("esc-1",))

    assert recorded(s.db) == [("deadline", "escalation_pending", "esc-1", "ergane", "start a deadline turn")]
    assert rows(s.db, "SELECT outcome FROM wakes ORDER BY wake_id")[-1] == ("ok",)


@pytest.mark.parametrize("plate_solver", ["active", "closed", "absent"])
def test_the_gap_does_not_depend_on_plate_solver(stage, plate_solver):
    s = stage
    assert s.repo("ergane", s.path("ergane-checkout"), branch="ergane-buildout") == 0
    if plate_solver != "absent":
        assert s.repo("plate-solver", s.path("plate-checkout")) == 0
    if plate_solver == "closed":
        assert s.rows.main(["close-repo", "--id", "plate-solver", "--by", "fixture", "--db", str(s.db),
                            "--away-log", str(s.log)], now=TAKEN) == 0

    s.run()

    assert rows(s.db, "SELECT outcome, digest, snapshot FROM wakes") == [(GAP, None, None)]
    assert rows(s.db, "SELECT * FROM events") == [] and s.recorders[0].calls == []


def test_only_an_active_ergane_row_with_no_target_opens_the_gap(stage):
    s = stage
    checkout = s.path("ergane-checkout")
    s.repo("ergane", checkout, "--github", "o/ergane", branch="ergane-buildout")  # a GitHub name is no target
    s.run()
    with sqlite3.connect(s.db) as conn:  # close-repo refuses ergane, so SQL: a closed row opens no gap
        conn.execute("UPDATE operator_repos SET state = 'closed' WHERE slug = 'ergane'")
    s.run()
    assert rows(s.db, "SELECT outcome FROM wakes ORDER BY wake_id") == [(GAP,), ("ok",)]


def test_with_only_plate_solver_active_an_epic_is_its_own_by_path_unknown_or_skipped(stage):
    s = stage
    plate, elsewhere = s.path("plate-checkout"), s.path("elsewhere")  # elsewhere has the operator checkout's origin
    assert s.repo("plate-solver", plate) == 0

    kept = s.merged(**{"epic-plate": str(plate), "epic-elsewhere": str(elsewhere), "epic-no-path": None})

    assert kept == [("epic-plate", "plate-solver"), ("epic-no-path", "unknown")]
    assert counters(s.db) == [("ok", 0, 0), ("ok", 0, 1)]
    assert s.git_calls() == []


def test_an_epic_at_a_path_two_active_repositories_record_is_unknown(stage):
    s = stage
    plate, second = s.path("plate-checkout"), s.path("second-checkout")
    assert s.repo("plate-solver", plate) == 0
    assert s.repo("second", second) == 0
    s.identity("second", target=plate)  # rows.py refuses this; SQL writes it

    kept = s.merged(**{"epic-plate": str(plate), "epic-second-checkout": str(second)})

    assert kept == [("epic-plate", "unknown")]  # second's checkout is no recorded path once it has a target
    assert counters(s.db) == [("ok", 0, 0), ("ok", 0, 1)] and s.git_calls() == []


@pytest.mark.parametrize("rows_held", ["none", "closed"])
def test_a_table_with_no_active_row_attributes_no_epic_to_any_repository(stage, rows_held):
    s = stage
    other = s.path("elsewhere")
    if rows_held == "closed":
        assert s.repo("plate-solver", other) == 0
        with sqlite3.connect(s.db) as conn:
            conn.execute("UPDATE operator_repos SET state = 'closed'")
    else:
        s.rows.open_rows(s.db).close()

    kept = s.merged(**{"epic-operator-checkout": str(s.checkout), "epic-elsewhere": str(other), "epic-no-path": None})

    assert kept == [("epic-no-path", "unknown")]
    assert counters(s.db) == [("ok", 0, 0), ("ok", 0, 2)] and s.git_calls() == []


def test_with_no_operator_repos_table_the_origin_rule_of_spec_280_holds(stage):
    s = stage
    same = s.path("same-origin")
    different = s.path("other-origin", "https://github.com/o/plate-solver.git")

    assert s.merged(**{"epic-same": str(same), "epic-different": str(different)}) == [("epic-same", "ergane")]
    assert counters(s.db) == [("ok", 0, 0), ("ok", 0, 1)]
    assert s.git_calls()  # this rule reads origins
    assert not rows(s.db, "SELECT name FROM sqlite_master WHERE name IN ('operator_repos', 'repo_identity')")


def identity_rows(s):
    return rows(s.db, "SELECT slug, github, target, recorded_at, recorded_by FROM repo_identity ORDER BY slug")


def test_repo_records_each_value_given_and_names_only_what_is_recorded(stage):
    s = stage
    plate, home, built = s.path("plate-checkout"), s.path("ergane-checkout"), s.path("ergane-build")

    assert s.repo("plate-solver", plate, "--github", "bryantharpeorg/plate-solver") == 0
    assert s.repo("ergane", home, "--github", "o/ergane", "--target", built, branch="ergane-buildout") == 0

    assert identity_rows(s) == [
        ("ergane", "o/ergane", str(built), "2026-12-08T01:02:03Z", "fixture"),
        ("plate-solver", "bryantharpeorg/plate-solver", None, "2026-12-08T01:02:03Z", "fixture")]
    assert s.summaries == [f"{plate} lands on main; GitHub bryantharpeorg/plate-solver",
                           f"{home} lands on ergane-buildout; GitHub o/ergane; epics at {built}"]
    assert len(s.log.read_text().splitlines()) == 2


def test_the_same_repo_command_again_writes_nothing_and_appends_no_line(stage):
    s = stage
    flags = ("--github", "o/ergane", "--target", s.path("ergane-build"))
    assert s.repo("ergane", s.path("ergane-checkout"), *flags, branch="ergane-buildout") == 0
    before = s.state()

    assert s.repo("ergane", s.path("ergane-checkout"), *flags, branch="ergane-buildout") == 0

    assert s.state() == before


def test_repo_with_neither_flag_keeps_the_recorded_values_and_one_flag_keeps_the_other(stage):
    s = stage
    home, built = s.path("ergane-checkout"), s.path("ergane-build")
    assert s.repo("ergane", home, "--target", built, branch="ergane-buildout") == 0
    assert s.repo("ergane", home, "--github", "o/ergane", branch="ergane-buildout") == 0
    assert identity_rows(s)[0][1:3] == ("o/ergane", str(built))
    recorded_at = identity_rows(s)[0][3]

    assert s.repo("ergane", home, branch="moved") == 0  # a changed branch writes, and the identity stays

    assert identity_rows(s)[0][1:4] == ("o/ergane", str(built), recorded_at)
    assert rows(s.db, "SELECT landing_branch FROM operator_repos") == [("moved",)]
    assert s.summaries[-1] == f"{home} lands on moved; GitHub o/ergane; epics at {built}"


@pytest.mark.parametrize("flags,branch", [
    (("--github", "Owner/name"), "main"), (("--github", "owner"), "main"), (("--github", "owner/."), "main"),
    (("--github", "owner/.."), "main"), (("--github", "owner/a b"), "main"),
    ((), "a/../b"), ((), "./main"), ((), ".."), ((), "a/./b"),
    (("--target", "relative/path"), "main"), (("--target", "/a/../b"), "main"),
], ids=lambda value: str(value))
def test_a_malformed_value_exits_2_and_writes_nothing(stage, flags, branch):
    s = stage
    home, built = s.path("ergane-checkout"), s.path("ergane-build")
    assert s.repo("ergane", home, "--target", built, branch="ergane-buildout") == 0
    before = s.state()

    assert s.repo("plate-solver", s.path("plate-checkout"), *flags, branch=branch) == 2

    assert s.state() == before


def test_a_target_that_checkout_rule_refuses_exits_2(stage):
    s = stage
    for path in (s.home, s.root):  # HOME itself and a folder above it
        assert s.repo("plate-solver", s.path("plate-checkout"), "--target", path) == 2
    assert s.state() == ({}, "")


@pytest.mark.parametrize("case", ["target-is-ergane-target", "target-is-a-checkout", "checkout-moves-onto-target",
                                  "new-repository-onto-target"])
def test_a_path_another_active_repository_records_exits_1_and_writes_nothing(stage, case):
    s = stage
    home, built, plate = s.path("ergane-checkout"), s.path("ergane-build"), s.path("plate-checkout")
    assert s.repo("ergane", home, "--target", built, branch="ergane-buildout") == 0
    assert s.repo("plate-solver", plate) == 0
    before = s.state()

    if case == "target-is-ergane-target":
        code = s.repo("plate-solver", plate, "--target", built)
    elif case == "target-is-a-checkout":
        code = s.repo("ergane", home, "--target", plate, branch="ergane-buildout")
    elif case == "checkout-moves-onto-target":  # plate-solver has no target, so its checkout is its path
        code = s.repo("plate-solver", built)
    else:
        code = s.repo("third", s.path("third-checkout"), "--target", built)

    assert code == 1
    assert s.state() == before


def test_a_refused_first_identity_leaves_no_table(stage):
    s = stage
    home, plate = s.path("ergane-checkout"), s.path("plate-checkout")
    assert s.repo("plate-solver", plate) == 0
    before = s.state()

    assert s.repo("ergane", home, "--target", plate, branch="ergane-buildout") == 1

    assert s.state() == before
    assert not rows(s.db, "SELECT name FROM sqlite_master WHERE name = 'repo_identity'")


@pytest.mark.parametrize("flags", [("--github", "o/ergane"), ("--target", "{target}")])
def test_inside_a_turn_repo_with_either_flag_exits_2_and_writes_nothing(stage, monkeypatch, capsys, flags):
    s = stage
    monkeypatch.setenv("ERGANE_TURN_DIR", str(s.root / "turns" / "9"))
    flags = [str(s.path("ergane-build")) if value == "{target}" else value for value in flags]
    # A turn is given no path flags, so this runs against the ops folder the module was loaded with.
    code = s.rows.main(["repo", "--id", "ergane", "--checkout", str(s.path("ergane-checkout")),
                        "--landing-branch", "ergane-buildout", "--by", "daemon turn 9", *flags], now=TAKEN)

    assert code == 2
    assert "inside a turn" in capsys.readouterr().err
    assert not s.db.exists() and not s.log.exists()


def test_rows_schema_and_version_are_as_286_left_them_and_identity_schema_has_its_columns():
    rows_module = load("rows")
    assert rows_module.ROWS_SCHEMA_VERSION == 3
    assert hashlib.sha256(rows_module.ROWS_SCHEMA.encode()).hexdigest() == ROWS_SCHEMA_DIGEST
    assert "repo_identity" not in rows_module.ROWS_SCHEMA
    with sqlite3.connect(":memory:") as conn:
        conn.execute(rows_module.IDENTITY_SCHEMA)
        columns = [row[1] for row in conn.execute("PRAGMA table_info(repo_identity)")]
    assert columns == ["slug", "github", "target", "recorded_at", "recorded_by"]


def test_a_schema_3_database_gains_repo_identity_only_from_a_repo_that_records_one(stage):
    s = stage
    assert s.rows.main(["ask", "--id", "an-ask", "--question", "why", "--by", "fixture", "--db", str(s.db),
                        "--away-log", str(s.log)], now=TAKEN) == 0
    assert s.repo("plate-solver", s.path("plate-checkout")) == 0  # no flag: no table
    assert s.repo("plate-solver", s.path("plate-checkout"), branch="elsewhere") == 0
    before = s.state()[0]
    assert "repo_identity" not in before and before["rows_schema_version"] == [(3,)]

    assert s.repo("plate-solver", s.path("plate-checkout"), "--github", "o/plate-solver", branch="elsewhere") == 0

    after = s.state()[0]
    assert set(after) == set(before) | {"repo_identity"}
    assert {name: table for name, table in after.items() if name != "repo_identity"} == before
    assert after["rows_schema_version"] == [(3,)]


@pytest.fixture
def act_rig(tmp_path, monkeypatch):
    """282 US1's rig and its `act.py`, never a `load` of the module's own, outside a turn."""
    return acts_base.rig.__wrapped__(tmp_path, monkeypatch)


def press_unknown(rig, target_repo):
    """An `unknown` escalation whose epic answers `epic_status` with this `target_repo`."""
    acts_base.sql(rig.db, "UPDATE events SET target = 'unknown'")
    rig.runner.responses["query"] = json.dumps({"queryResult": [{"target_repo": target_repo}]})
    return acts_base.invoke(rig, "press", acts_base.ESC, "RETRY", "--by", "X")


@pytest.mark.parametrize("spelling", ["/declared/target", "/declared/target/", "/declared/target/."])
def test_an_unknown_escalation_is_pressed_for_an_epic_at_ergane_s_recorded_target(act_rig, monkeypatch, spelling):
    rig = act_rig

    def no_loading(*args, **kwargs):
        pytest.fail("act.py must load no other script")

    monkeypatch.setattr(importlib.util, "spec_from_file_location", no_loading)

    assert press_unknown(rig, spelling) == 0

    first, last = rig.runner.calls[0][0], rig.runner.calls[-1][0]
    assert first == [str(rig.act.TEMPORAL), "workflow", "query", "-w", "epic-" + acts_base.EPIC,
                     "--type", "epic_status", "--namespace", "factory", "-o", "json"]
    assert last == rig.act.ergane("build", "resolve", acts_base.EPIC, acts_base.ESC, "RETRY")
    assert all(argv[0] != "git" for argv, _ in rig.runner.calls)  # no origin is read


@pytest.mark.parametrize("defect", ["another-path", "no-target-repo", "no-recorded-target", "no-identity-table"])
def test_an_unknown_escalation_is_refused_unless_the_path_is_the_recorded_target(act_rig, capsys, defect):
    rig = act_rig
    if defect == "no-recorded-target":
        acts_base.sql(rig.db, "UPDATE repo_identity SET target = NULL WHERE slug = 'ergane'")
    elif defect == "no-identity-table":
        acts_base.sql(rig.db, "DROP TABLE repo_identity")
    acts_base.sql(rig.db, "UPDATE events SET target = 'unknown'")
    rig.runner.responses["query"] = (json.dumps({"queryResult": [{"target_repo": "/declared/other"}]})
                                     if defect == "another-path" else '{"queryResult":[{}]}')
    before = acts_base.state(rig)

    assert acts_base.invoke(rig, "press", acts_base.ESC, "RETRY", "--by", "X") == 1

    assert "act: refused:" in capsys.readouterr().err
    assert all(acts_base.Recorder.kind(argv) != "cli" and argv[0] != "git" for argv, _ in rig.runner.calls)
    if defect in ("no-recorded-target", "no-identity-table"):
        assert rig.runner.calls == []  # the record is read before the epic is asked
    assert acts_base.state(rig) == before


def test_recorded_identity_reads_the_operator_database_read_only(act_rig, tmp_path):
    rig = act_rig
    assert rig.act.recorded_identity(rig.db, "ergane") == {"github": "o/ergane", "target": "/declared/target"}
    assert rig.act.recorded_identity(rig.db, "plate-solver") == {"github": None, "target": None}
    odd = tmp_path / "odd?name#" / "operator.db"  # a path holding ? and #, which read_db quotes
    odd.parent.mkdir()
    odd.write_bytes(rig.db.read_bytes())
    assert rig.act.recorded_identity(odd, "ergane")["github"] == "o/ergane"
    acts_base.sql(rig.db, "DROP TABLE repo_identity")
    assert rig.act.recorded_identity(rig.db, "ergane") == {"github": None, "target": None}

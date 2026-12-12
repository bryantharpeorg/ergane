"""US1 of spec 280: one wake records the floor, and touches nothing else.

Every source is fake (plan trap 9): a recording runner answers from a table,
the verification store is a small SQLite file beside the database's directory,
and the checkout holds only scripts/ergane-env.sh. Nothing here runs temporal,
gh or ergane, and nothing writes outside tmp_path.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import textwrap
from datetime import datetime, timezone
from pathlib import Path

import pytest

from factory.verify import store as verify_store

REPO = Path(__file__).resolve().parents[1]
WAKE = REPO / "operator" / "wake.py"
MODULE = "wake_280_us1"
TAKEN = datetime(2026, 12, 8, 1, 2, 3, tzinfo=timezone.utc)
TAKEN_AT = "2026-12-08T01:02:03Z"
TIP = "a" * 40
PENDING = {"d6e134bc0df6": ("275-an-antigravity-builder", "us1", "2026-12-08T02:00:00+00:00")}
OPEN_QUESTION = {"665100ce1f3e": ("271-a-spec", "us4", "2026-12-08T09:00:00+00:00")}


def execution(workflow_id: str, kind: str = "EpicWorkflow", run_id: str = "run-1") -> dict:
    return {"execution": {"workflowId": workflow_id, "runId": run_id}, "type": {"name": kind}}


def node(state: str = "RUNNING", attempt: int = 1, landing_state=None, pr_number=None) -> dict:
    return {"state": state, "attempt": attempt, "branch": "factory/x/us1",
            "landing_state": landing_state, "pr_number": pr_number}


def epic(answer: dict) -> str:
    return json.dumps({"queryResult": [answer]})


def describe() -> str:
    return json.dumps({"workflowExecutionInfo": {"status": "WORKFLOW_EXECUTION_STATUS_RUNNING"}})


class Recorder:
    """A runner that answers from (needle, answer) pairs; the first needle in the command wins.

    An answer raises when it is an exception, and an unknown command gets "".
    """

    def __init__(self, *table):
        self.table, self.calls = table, []

    def __call__(self, argv, *, env_script):
        self.calls.append((list(argv), env_script))
        text = " ".join(argv)
        for needle, answer in self.table:
            if needle in text:
                if isinstance(answer, Exception):
                    raise answer
                return answer
        return ""


def build_store(path: Path, escalations=PENDING, questions=OPEN_QUESTION) -> None:
    """A verification store with the store's own DDL, holding the given unresolved rows."""
    conn = sqlite3.connect(path)
    conn.executescript(verify_store._SCHEMA_DDL)
    for table, key, needed in (
        ("escalations", "escalation_id", {"choices": "[]", "history_summary": "[]", "sent_at": "x"}),
        ("questions", "question_id", {"question_text": "?", "attempt": 1, "sent_at": "x"}),
    ):
        for i, (epic_id, node_id, expires_at) in {"escalations": escalations, "questions": questions}[table].items():
            row = {key: i, "workflow_id": i, "epic_id": epic_id, "node_id": node_id, "expires_at": expires_at, **needed}
            conn.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join(':' + c for c in row)})", row)
    conn.commit()
    conn.close()


def rows(db: Path, sql: str) -> list[tuple]:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def wakes(db: Path) -> list[tuple]:
    return rows(db, "SELECT wake_id, taken_at, outcome, digest, snapshot FROM wakes ORDER BY wake_id")


def tree(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): p.read_text() for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.fixture
def rig(tmp_path, monkeypatch):
    """The loaded module, a fake floor, and a database directory of its own."""
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path / "ops"))
    spec = importlib.util.spec_from_file_location(MODULE, WAKE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    checkout = tmp_path / "checkout"
    (checkout / "scripts").mkdir(parents=True)
    env_script = checkout / "scripts" / "ergane-env.sh"
    env_script.write_text('echo "export ERGANE_TEST=1"\n')  # prints export lines, as the real one does
    env_script.chmod(0o755)
    (tmp_path / "store").mkdir()
    build_store(tmp_path / "store" / "verification.db")
    return module, checkout, tmp_path / "store" / "verification.db", tmp_path / "db" / "operator.db"


def two_epics(workflow_id: str = "epic-276-x", run_id: str = "run-1") -> list[dict]:
    return [execution(workflow_id, run_id=run_id), execution("epic-999-plate-solver", run_id="run-9"),
            execution("d6e134bc0df6", kind="EscalationWorkflow")]


def answers(workflow_id: str = "epic-276-x", run_id: str = "run-1") -> Recorder:
    return Recorder(
        ("workflow list", json.dumps(two_epics(workflow_id, run_id))),
        (f"-w {workflow_id} ", epic({
            "epic_state": "RUNNING", "target_repo": "bryantharpeorg/ergane", "worker_revision": "be2bdf68",
            "nodes": {"us1": node(), "us2": node("PASSED", 2, "OPEN", 12)}})),
        ("-w epic-999-plate-solver ", epic({
            "epic_state": "PAUSED", "target_repo": "bryantharpeorg/plate-solver", "worker_revision": "0f0f0f0f",
            "nodes": {"us1": node("FAILED", 3), "us3": node("MERGED", 1, "MERGED", 7)}})),
        ("branches/ergane-buildout", TIP + "\n"),
        ("workflow describe", describe()),
        ("remote get-url origin", "https://github.com/bryantharpeorg/ergane.git\n"),
    )


def sources(wake, recorder, rig, store_path=None):
    _, checkout, store, _ = rig
    return wake.CliSources(checkout, runner=recorder, store_path=store_path or store)


def test_a_wake_records_the_floor(rig):
    wake, _, _, db = rig
    recorder = answers()

    assert wake.wake(sources(wake, recorder, rig), db, TAKEN) == 1

    snapshot = {
        "landing_tip": TIP,
        "epics": {
            "epic-276-x": {"run_id": "run-1", "epic_state": "RUNNING",
                           "target_repo": "bryantharpeorg/ergane", "worker_revision": "be2bdf68",
                           "nodes": {"us1": {"state": "RUNNING", "attempt": 1, "landing_state": None, "pr_number": None},
                                     "us2": {"state": "PASSED", "attempt": 2, "landing_state": "OPEN", "pr_number": 12}}},
            "epic-999-plate-solver": {"run_id": "run-9", "epic_state": "PAUSED",
                                      "target_repo": "bryantharpeorg/plate-solver", "worker_revision": "0f0f0f0f",
                                      "nodes": {"us1": {"state": "FAILED", "attempt": 3, "landing_state": None, "pr_number": None},
                                                "us3": {"state": "MERGED", "attempt": 1, "landing_state": "MERGED", "pr_number": 7}}},
        },
        "escalations": {"d6e134bc0df6": {"epic": "epic-275-an-antigravity-builder", "node": "us1",
                                          "expires_at": "2026-12-08T02:00:00+00:00"}},
        "questions": {},
    }
    text = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
    assert wakes(db) == [(1, TAKEN_AT, "ok", hashlib.sha256(text.encode()).hexdigest(), text)]
    assert len(wakes(db)[0][3]) == 64 and set(wakes(db)[0][3]) <= set("0123456789abcdef")
    # The first ok wake records only what waits on the operator: the pending escalation,
    # whose epic is not running, so its target is unknown (US2-S9, FR-007).
    assert rows(db, "SELECT wake_id, class, kind, subject, target, would FROM events") == [
        (1, "deadline", "escalation_pending", "d6e134bc0df6", "unknown", "start a deadline turn")]
    assert rows(db, "SELECT event_id FROM events") == [
        (hashlib.sha256(b"escalation_pending\nd6e134bc0df6").hexdigest(),)]


def test_an_unchanged_floor_keeps_the_digest_and_stores_no_snapshot(rig):
    wake, _, _, db = rig
    wake.wake(sources(wake, answers(), rig), db, TAKEN)
    before = rows(db, "SELECT count(*) FROM events")[0][0]

    assert wake.wake(sources(wake, answers(), rig), db, TAKEN) == 2

    first, second = wakes(db)
    assert second[:4] == (2, TAKEN_AT, "ok", first[3]) and second[4] is None
    assert rows(db, "SELECT count(*) FROM events")[0][0] == before == 1


def test_a_changed_floor_stores_its_snapshot(rig):
    wake, _, _, db = rig
    wake.wake(sources(wake, answers(), rig), db, TAKEN)

    wake.wake(sources(wake, answers(run_id="run-2"), rig), db, TAKEN)

    first, second = wakes(db)
    assert second[3] != first[3] and json.loads(second[4])["epics"]["epic-276-x"]["run_id"] == "run-2"


def test_a_failed_source_is_unavailable_and_never_a_comparison_base(rig, tmp_path):
    wake, _, _, db = rig
    wake.wake(sources(wake, answers(), rig), db, TAKEN)  # the last ok wake, the base from here on
    base = wakes(db)[0][3]

    def failing(source, answer=None, store=None):
        recorder = answers()
        if source == "verification store":
            store = tmp_path / "store" / "absent.db"
        else:
            recorder.table = ((source, answer),) + recorder.table
        return sources(wake, recorder, rig, store_path=store)

    for source, answer, needle in [
        ("workflow list", RuntimeError("Error: connection refused"), "workflow list"),
        ("-w epic-276-x ", subprocess.TimeoutExpired("temporal", 15), "epic_status"),
        ("verification store", None, "verification store"),
    ]:
        before = rows(db, "SELECT count(*) FROM events")[0][0]
        wake.wake(failing(source, answer), db, TAKEN)
        outcome, digest, snapshot = rows(db, "SELECT outcome, digest, snapshot FROM wakes ORDER BY wake_id DESC LIMIT 1")[0]
        assert outcome.startswith("unavailable: ") and needle in outcome, outcome
        assert digest is None and snapshot is None
        assert rows(db, "SELECT count(*) FROM events")[0][0] == before

    # The floor is as it was, and the failed wakes in between are never a base: no snapshot is stored.
    assert wake.wake(sources(wake, answers(), rig), db, TAKEN) == 5
    assert wakes(db)[-1][3:] == (base, None)
    assert [w[1] for w in wakes(db)] == [TAKEN_AT] * 5

    # The outcome is one line, whatever the source said.
    class Shouting:
        def running(self):
            raise wake.SourceUnavailable("workflow list", "\n" + "x" * 300 + "\nstill down\n")

    wake.wake(Shouting(), db, TAKEN)
    outcome = wakes(db)[-1][2]
    assert outcome == "unavailable: workflow list: " + "still down" and "\n" not in outcome
    class Rambling(Shouting):
        def running(self):
            raise wake.SourceUnavailable("epic_status", "y" * 400)

    wake.wake(Rambling(), db, TAKEN)
    assert len(wakes(db)[-1][2]) == len("unavailable: epic_status: ") + 200


def test_a_workflow_with_no_store_row_is_kept_and_a_row_with_no_workflow_is_not(rig, tmp_path):
    wake, checkout, _, db = rig
    store = tmp_path / "store" / "other.db"
    build_store(store, escalations={
        "dddd4444dddd": ("4-d-spec", "us1", "2026-12-08T04:00:00+00:00"),  # no workflow
    }, questions={
        "eeee5555eeee": ("5-e-spec", "us1", "2026-12-08T05:00:00+00:00"),  # no workflow
    })
    recorder = answers()
    recorder.table = (
        ("workflow list", json.dumps([
            execution("bbbb1111bbbb", kind="EscalationWorkflow"),  # no store row
            execution("cccc3333cccc", kind="QuestionWorkflow"),  # no store row
        ])),
    ) + recorder.table[1:]

    wake.wake(wake.CliSources(checkout, runner=recorder, store_path=store), db, TAKEN)

    snapshot = json.loads(wakes(db)[0][4])
    assert snapshot["epics"] == {}
    nulls = {"epic": None, "node": None, "expires_at": None}
    assert snapshot["escalations"] == {"bbbb1111bbbb": nulls}
    assert snapshot["questions"] == {"cccc3333cccc": nulls}


def test_the_first_wake_creates_the_database_and_the_schema_once(rig):
    # Since 286, the wake writes schema 2 and refuses schema 3.
    wake, _, _, db = rig
    assert not db.parent.exists()

    wake.wake(sources(wake, answers(), rig), db, TAKEN)

    assert db.is_file() and db.parent.is_dir()
    assert rows(db, "SELECT version FROM schema_version") == [(2,)]
    assert wake.SCHEMA_VERSION == 2
    assert {r[0] for r in rows(db, "SELECT name FROM sqlite_master WHERE type = 'table'")} == {
        "schema_version", "wakes", "events", "sqlite_sequence"}  # the sequence serves AUTOINCREMENT
    before = rows(db, "SELECT sql FROM sqlite_master ORDER BY name")
    first = wakes(db)

    wake.wake(sources(wake, answers(run_id="run-2"), rig), db, TAKEN)

    assert rows(db, "SELECT sql FROM sqlite_master ORDER BY name") == before
    assert wakes(db)[:1] == first and len(wakes(db)) == 2

    conn = sqlite3.connect(db)
    conn.execute("UPDATE schema_version SET version = 3")
    conn.commit()
    conn.close()
    with pytest.raises(wake.SchemaMismatch):
        wake.open_db(db)


def test_without_dry_run_the_command_refuses_before_writing_anything(rig, tmp_path):
    wake, _, _, _ = rig
    for given, home in ((["--db", str(tmp_path / "named" / "operator.db")], tmp_path / "home-a"),
                        ([], tmp_path / "home-b")):
        env = {k: v for k, v in os.environ.items() if k != "ERGANE_OPS_DIR"} | {"HOME": str(home)}
        result = subprocess.run([sys.executable, "-I", str(WAKE), *given], env=env,
                                capture_output=True, text=True, timeout=30)
        assert result.returncode == 2, result.stderr
        assert "--dry-run" in result.stderr and "--act" in result.stderr
        assert result.stdout == "" and not (tmp_path / "named").exists() and not home.exists()
    assert wake.main(["--db", str(tmp_path / "operator.db")]) == 2
    assert not (tmp_path / "operator.db").exists()


def test_the_database_defaults_under_the_ops_dir_and_db_overrides_it(rig, tmp_path, monkeypatch, capsys):
    wake, checkout, _, _ = rig
    read = textwrap.dedent("""
        import importlib.util, sys
        spec = importlib.util.spec_from_file_location("wake_280_us1", sys.argv[1])
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        print(module.DEFAULT_DB)
    """)
    homes = tmp_path / "homes"
    for ops, expected in ((str(tmp_path / "ops-a"), tmp_path / "ops-a" / "operator" / "operator.db"),
                          (None, homes / "ergane-ops" / "operator" / "operator.db")):
        env = {"HOME": str(homes), "PATH": os.environ["PATH"]} | ({"ERGANE_OPS_DIR": ops} if ops else {})
        out = subprocess.run([sys.executable, "-I", "-c", read, str(WAKE)], env=env,
                             capture_output=True, text=True, timeout=30).stdout
        assert out == f"{expected}\n"

    # main hands --db to the wake; the sources are fakes because main has no seam for them.
    seen = {}
    real = wake.CliSources

    def fake_sources(checkout):
        seen["checkout"] = checkout
        return real(checkout, runner=answers(), store_path=rig[2])
    monkeypatch.setattr(wake, "CliSources", fake_sources)
    named = tmp_path / "named" / "operator.db"
    assert wake.main(["--dry-run", "--checkout", str(checkout), "--db", str(named)]) == 0
    assert seen == {"checkout": checkout.resolve()} and not tmp_ops(rig).exists()
    assert wakes(named)[0][2] == "ok"

    blocked = tmp_path / "blocked"
    blocked.mkdir()
    assert wake.main(["--dry-run", "--checkout", str(checkout), "--db", str(blocked)]) == 3
    assert "cannot write" in capsys.readouterr().err


def test_every_command_is_a_read_and_nothing_else_is_written(rig):
    wake, checkout, _, db = rig
    before = tree(checkout)
    recorder = answers()
    floor = sources(wake, recorder, rig)
    wake.wake(floor, db, TAKEN)
    wake.wake(floor, db, TAKEN)
    assert floor.describe("epic-1-old", run_id="run-0")["status"] == "WORKFLOW_EXECUTION_STATUS_RUNNING"
    assert floor.remote_url(checkout) == "https://github.com/bryantharpeorg/ergane.git"

    # Each wake reads the list and the tip once and each epic once, then the
    # operator checkout's origin and each running epic's `target_repo` origin
    # once (FR-007); then describe and origin.
    floor_reads = [["workflow", "list"], ["workflow", "query"], ["workflow", "query"],
                   ["api", "repos/{owner}/{repo}/branches/ergane-buildout"]]
    origins = [["remote", "get-url"]] * 3
    assert [a[1:3] if a[0] != "git" else a[3:5] for a, _ in recorder.calls] == (
        floor_reads + origins) * 2 + [["workflow", "describe"], ["remote", "get-url"]]
    for argv, env_script in recorder.calls:
        assert is_a_read(argv), argv
        if argv[0].endswith("temporal"):
            assert "--namespace" in argv and argv[argv.index("--namespace") + 1] == "factory", argv
            assert "-o" in argv and argv[argv.index("-o") + 1] == "json", argv
            assert env_script
        else:
            assert not env_script
    assert tree(checkout) == before
    assert [p.name for p in db.parent.iterdir()] == ["operator.db"]
    assert not tmp_ops(rig).exists()  # no packet and no away-log


def tmp_ops(rig) -> Path:
    return Path(os.environ["ERGANE_OPS_DIR"])


#: Each temporal read the wake may run, whole. The value after -w and after
#: --run-id is removed before the comparison, so a workflow id and its run id
#: are the only free values.
READS = {
    ("workflow", "list", "--query", "ExecutionStatus='Running'", "--limit", "500",
     "--namespace", "factory", "-o", "json"),
    ("workflow", "query", "-w", "--type", "epic_status", "--namespace", "factory", "-o", "json"),
    ("workflow", "query", "-w", "--type", "epic_status", "--namespace", "factory", "--run-id", "-o", "json"),
    ("workflow", "describe", "-w", "--namespace", "factory", "-o", "json"),
    ("workflow", "describe", "-w", "--namespace", "factory", "--run-id", "-o", "json"),
}


def is_a_read(argv: list[str]) -> bool:
    """US1-S7's allowlist: the workflow list, the epic_status query, describe, a plain gh api, origin.

    A verb alone is not enough: each temporal command must be exactly one of
    these shapes, so nothing rides along behind a read-only verb. A workflow
    id and its run id are the only free values.
    """
    if argv[0].endswith("temporal"):
        shape = list(argv[1:])
        for flag in ("-w", "--run-id"):  # the value after each of these is free
            if flag in shape:
                at = shape.index(flag)
                del shape[at + 1]
        return tuple(shape) in READS
    if argv[0] == "gh":
        writing = {"-X", "--method", "-F", "-f", "--field", "--raw-field", "--input"}
        return argv[1:3] == ["api", "repos/{owner}/{repo}/branches/ergane-buildout"] and not writing & set(argv)
    return argv[:2] == ["git", "-C"] and argv[3:] == ["remote", "get-url", "origin"]


def test_the_read_allowlist_refuses_everything_but_the_reads():
    temporal = ["/where/temporal"]
    tail = ["--namespace", "factory", "-o", "json"]
    reads = [
        temporal + ["workflow", "list", "--query", "ExecutionStatus='Running'", "--limit", "500"] + tail,
        temporal + ["workflow", "query", "-w", "epic-1", "--type", "epic_status"] + tail,
        temporal + ["workflow", "query", "-w", "epic-1", "--type", "epic_status", "--namespace", "factory",
                    "--run-id", "run-1", "-o", "json"],
        temporal + ["workflow", "describe", "-w", "epic-1", "--namespace", "factory", "--run-id", "run-1", "-o", "json"],
        ["gh", "api", "repos/{owner}/{repo}/branches/ergane-buildout", "--jq", ".commit.sha"],
        ["git", "-C", "/a/checkout", "remote", "get-url", "origin"],
    ]
    refused = [
        # a flag riding along behind a read-only verb
        temporal + ["workflow", "query", "-w", "epic-1", "--signal", "s", "--type", "epic_status"] + tail,
        temporal + ["workflow", "query", "-w", "epic-1", "--type", "epic_status"] + tail + ["--yes"],
        # another query, or a verb that writes
        temporal + ["workflow", "query", "-w", "epic-1", "--type", "escalation_status"] + tail,
        temporal + ["workflow", "signal", "-w", "epic-1"] + tail,
        temporal + ["workflow", "terminate", "-w", "epic-1"] + tail,
        temporal + ["workflow", "reset", "-w", "epic-1"] + tail,
        temporal + ["workflow", "list"] + tail,  # without the running-only query
        # gh with a method, a field, or another endpoint
        ["gh", "api", "repos/{owner}/{repo}/branches/ergane-buildout", "-X", "POST"],
        ["gh", "api", "repos/{owner}/{repo}/branches/ergane-buildout", "--method", "DELETE"],
        ["gh", "api", "repos/{owner}/{repo}/branches/ergane-buildout", "-f", "state=closed"],
        ["gh", "api", "repos/{owner}/{repo}/merge-queues", "--jq", ".queues"],
        ["gh", "pr", "merge", "7"],
        # git or ergane doing anything else
        ["git", "-C", "/a/checkout", "fetch", "origin"],
        ["git", "-C", "/a/checkout", "remote", "get-url", "upstream"],
        ["ergane", "spec", "list"],
        ["sh", "-c", "temporal workflow list"],
    ]
    assert all(is_a_read(argv) for argv in reads), [argv for argv in reads if not is_a_read(argv)]
    assert not any(is_a_read(argv) for argv in refused), [argv for argv in refused if is_a_read(argv)]


def test_the_default_runner_reads_in_the_checkout_through_the_env_script(rig, monkeypatch):
    wake, checkout, _, _ = rig
    fake = checkout / "temporal"
    fake.write_text('#!/bin/sh\necho "Error: query refused" >&2\nexit 1\n')
    fake.chmod(0o755)
    monkeypatch.setattr(wake, "TEMPORAL", fake)
    floor = wake.CliSources(checkout, store_path=rig[2])  # never the host's own store
    script = (checkout / "scripts" / "ergane-env.sh").read_text()
    assert floor.runner(["cat", "scripts/ergane-env.sh"], env_script=False) == script
    assert floor.runner(["sh", "-c", 'echo "$ERGANE_TEST"'], env_script=True) == "1\n"
    with pytest.raises(wake.SourceUnavailable) as refused:
        floor.epic_status("epic-1")
    assert refused.value.source == "epic_status" and refused.value.message == "Error: query refused"


def test_the_module_imports_alone_with_only_the_standard_library():
    probe = textwrap.dedent("""
        import importlib.util, sys
        before = set(sys.modules)  # what the interpreter started with is not the wake's doing
        spec = importlib.util.spec_from_file_location("wake_280_us1", sys.argv[1])
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded = set(sys.modules) - before - {"wake_280_us1"}
        print(sorted(m for m in loaded if m.partition(".")[0] not in sys.stdlib_module_names))
    """)
    result = subprocess.run([sys.executable, "-I", "-c", probe, str(WAKE)],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout == "[]\n"

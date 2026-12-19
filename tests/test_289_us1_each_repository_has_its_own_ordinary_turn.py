"""Each repository's ordinary turn, limits and deadline slots, under one usage ceiling."""

import sqlite3
from datetime import timedelta

import pytest

from tests.test_282_us3_the_wake_runs_turns_in_two_lanes import NOW, REPO, Rig, load, stamp

USAGE = ["-p", "/usage"]
REASONS = {"ergane": "", "plate-solver": " (plate-solver)"}
README = REPO / "operator" / "README.md"


@pytest.fixture
def rig(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
    for name in ("ERGANE_TURN_DIR", "ERGANE_OPERATOR_REPO"):
        monkeypatch.delenv(name, raising=False)
    (home / "plate-solver").mkdir()
    rig = Rig(tmp_path)
    assert load("rows").main(["repo", "--id", "plate-solver", "--checkout", str(home / "plate-solver"),
                              "--landing-branch", "main", "--by", "fixture", "--db", str(rig.db),
                              "--away-log", str(tmp_path / "away-log.md")]) == 0
    return rig


def reads(rig):
    return [call for call in rig.calls if call[0][1:3] == USAGE]


def judgment(rig, repo):
    return rig.event("node_failed", "needs_judgment", repo)


def past(rig, repo, count, age, *, lane="ordinary", outcome="done", note=""):
    """Turns of `repo` that started `age` seconds ago, each claimed on an old milestone of its own."""
    rig.act(lanes=())
    for n in range(count):
        claim = rig.event("epic_completed", "milestone", repo, age=7200)
        unit = f"old-unit-{repo}-{lane}-{claim}"
        if outcome == "running":
            rig.units[unit] = "active"
        rig.sql("INSERT INTO turns (lane, claim_id, claimed_as, unit, session_id, started_at, ended_at, "
                "outcome, note) VALUES (?, ?, 'fixture', ?, 'old-session', ?, ?, ?, ?)",
                (lane, claim, unit, stamp(NOW - timedelta(seconds=age)),
                 None if outcome == "running" else stamp(NOW - timedelta(seconds=age)), outcome, note))


def held(rig, event):
    return [row["reason"] for row in rig.sql("SELECT reason FROM holds WHERE subject=?", (event,))]


def started(rig, event):
    return [turn["lane"] for turn in rig.turns() if turn["claim_id"] == event and turn["outcome"] == "running"]


def queued(rig, name, repo, ago=120):
    """A due, pending queued row of the repository's grant, inserted with SQL, plus the event that makes it due."""
    grant = f"grant-{name}"
    rig.sql("INSERT INTO grants (grant_id, action, scope, source, granted_at, recorded_by, state) "
            "VALUES (?, 'dispatch', 'one epic', 'Bryan', ?, 'fixture', 'active')", (grant, stamp(NOW)))
    if repo != "ergane":
        rig.sql("INSERT INTO repo_scope VALUES ('grant', ?, ?)", (grant, repo))
    rig.sql("INSERT INTO queue (queue_id, grant_id, when_json, requires, run, env, mode, expires_at, state, "
            "created_at, created_by, updated_at) VALUES (?, ?, ?, '[]', '[\"/bin/true\"]', '{}', 'model', "
            "'2099-01-01T00:00:00Z', 'pending', ?, 'fixture', ?)",
            (name, grant, '{"epic":"epic-x","status":"COMPLETED"}', stamp(NOW - timedelta(seconds=ago)),
             stamp(NOW - timedelta(seconds=ago))))
    rig.event("epic_completed", "milestone", repo)


@pytest.mark.parametrize("busy,free", [("ergane", "plate-solver"), ("plate-solver", "ergane")])
def test_an_ordinary_turn_running_holds_only_its_own_repository(rig, busy, free):
    first = judgment(rig, busy)
    rig.act(("judgment",))
    assert started(rig, first) == ["ordinary"]
    second, other = judgment(rig, busy), judgment(rig, free)
    rig.act(("judgment",))
    assert held(rig, second) == [f"held: an ordinary turn is running{REASONS[busy]}"]
    assert started(rig, other) == ["ordinary"] and not held(rig, other)
    assert [turn["claim_id"] for turn in rig.turns()] == [first, other]


@pytest.mark.parametrize("busy,free", [("ergane", "plate-solver"), ("plate-solver", "ergane")])
@pytest.mark.parametrize("count,age,reason", [(6, 3590, "held: cap 6/h"), (60, 86390, "held: cap 60/24h")])
def test_each_repository_counts_only_its_own_ordinary_turns(rig, busy, free, count, age, reason):
    if busy == "ergane":
        rig.history(count, age)  # Claims that name no event and no queued row are ergane's.
    else:
        past(rig, busy, count, age)
    candidates = judgment(rig, busy), judgment(rig, free)
    rig.act(("judgment",))
    assert held(rig, candidates[0]) == [reason + REASONS[busy]]
    assert started(rig, candidates[1]) == ["ordinary"]
    assert not started(rig, candidates[0])


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
@pytest.mark.parametrize("count,age", [(6, 3590), (60, 86390)])
def test_a_turn_that_never_started_counts_for_no_repository(rig, repo, count, age):
    past(rig, repo, count, age, outcome="failed", note="never started: fixture launcher")
    candidate = judgment(rig, repo)
    rig.act(("judgment",))
    assert started(rig, candidate) == ["ordinary"] and not held(rig, candidate)


@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_deadline_turns_count_toward_no_ordinary_limit(rig, repo):
    past(rig, repo, 5, 10)
    past(rig, repo, 3, 10, lane="deadline")
    past(rig, repo, 1, 10, lane="deadline", outcome="running")
    candidate = judgment(rig, repo)
    rig.act(("judgment",))
    assert started(rig, candidate) == ["ordinary"] and not held(rig, candidate)


@pytest.mark.parametrize("text,reason", [("Current week (all models): 50% used", "held: usage 50%"),
                                         ("Current week (Fable): 1% used", "held: usage unreadable")])
def test_one_usage_ceiling_holds_every_repository_with_one_read(rig, text, reason):
    rig.usage = text
    home, other = judgment(rig, "ergane"), judgment(rig, "plate-solver")
    rig.act(("judgment",))
    assert held(rig, home) == [reason] and held(rig, other) == [reason + " (plate-solver)"]
    assert not rig.turns() and len(reads(rig)) == 1
    assert len(rig.sql("SELECT * FROM usage_reads")) == 1


def test_a_queued_row_runs_under_its_grants_repository_and_counts_for_it(rig):
    running = judgment(rig, "ergane")
    rig.act(("judgment",))
    queued(rig, "ps-row", "plate-solver")
    queued(rig, "home-row", "ergane")
    rig.act(("queue",))
    assert held(rig, "home-row") == ["held: an ordinary turn is running"]
    assert [turn["claim_id"] for turn in rig.turns()] == [running, "ps-row"]
    assert rig.turns()[-1]["lane"] == "ordinary" and not held(rig, "ps-row")
    # The queued row's own turn is plate-solver's sixth in the last hour, so a seventh row waits.
    rig.sql("UPDATE turns SET outcome='done', ended_at=started_at")
    past(rig, "plate-solver", 5, 10)
    queued(rig, "second", "plate-solver")
    rig.act(("queue",), now=NOW + timedelta(seconds=1))
    assert held(rig, "second") == ["held: cap 6/h (plate-solver)"]


def test_deadline_turns_wait_on_neither_the_usage_ceiling_nor_an_ordinary_limit(rig):
    for repo in ("ergane", "plate-solver"):
        past(rig, repo, 5, 10)
        past(rig, repo, 1, 10, outcome="running")
    rig.usage = "Current week (all models): 99% used"
    events = [rig.event(target="ergane"), rig.event(target="plate-solver")]
    rig.act(("deadline",))
    assert [started(rig, event) for event in events] == [["deadline"], ["deadline"]]
    assert not reads(rig) and not rig.sql("SELECT * FROM usage_reads") and not rig.sql("SELECT * FROM holds")


@pytest.mark.parametrize("busy,targets,free", [
    ("ergane", ("ergane", "ergane"), "plate-solver"),
    ("ergane", ("ergane", "unknown"), "plate-solver"),
    ("plate-solver", ("plate-solver", "plate-solver"), "ergane")])
def test_each_repository_runs_at_most_two_deadline_turns_at_a_time(rig, busy, targets, free):
    first, second = (rig.event(target=target) for target in targets)
    third, other = rig.event(target=busy), rig.event(target=free)
    rig.act(("deadline",))
    assert [started(rig, event) for event in (first, second, other)] == [["deadline"]] * 3
    assert held(rig, third) == [f"held: deadline turns running{REASONS[busy]}"] and not started(rig, third)
    assert not reads(rig)
    rig.calls.clear()
    rig.stop(rig.turns()[0], {"is_error": False})
    rig.act(("deadline",), now=NOW + timedelta(seconds=1))
    assert started(rig, third) == ["deadline"] and not held(rig, third)
    assert not reads(rig) and not rig.sql("SELECT * FROM usage_reads")


def test_the_limits_are_module_constants_that_the_labels_follow(rig):
    turns = load("turns")
    assert (turns.ORDINARY_SLOTS, turns.DEADLINE_SLOTS, turns.CAP_HOUR, turns.CAP_DAY,
            turns.USAGE_CEILING) == (1, 2, 6, 60, 50)
    turns.CAP_HOUR = 2
    rig.history(2, 10)
    event = judgment(rig, "ergane")
    turns.act_on(rig.db, NOW, {"judgment"}, runner=rig.runner, ops=rig.root, tree=REPO,
                 checkout=rig.checkout, store=rig.store, transcripts=rig.transcripts)
    assert held(rig, event) == ["held: cap 2/h"] and not reads(rig)


def test_no_table_column_or_version_is_added(rig):
    def schema():
        with sqlite3.connect(rig.db) as conn:
            names = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            return {name: [row[1] for row in conn.execute(f"PRAGMA table_info({name})")] for name in names}

    before = schema()
    rig.act(lanes=())
    after = schema()
    assert all(after[name] == before[name] for name in before)
    assert {name: after[name] for name in after.keys() - before.keys()} == {
        "turns_schema_version": ["version"],
        "turns": ["turn_id", "lane", "claim_id", "claimed_as", "unit", "session_id", "started_at", "ended_at",
                  "outcome", "note", "denials", "input_tokens", "output_tokens", "cache_read_tokens",
                  "cache_write_tokens"],
        "holds": ["subject", "reason", "first_at", "last_at"],
        "usage_reads": ["read_at", "percent"]}
    assert load("turns").SCHEMA_VERSION == 1
    assert rig.sql("SELECT version FROM turns_schema_version") == [{"version": 1}]


def test_claim_repo_matches_the_repository_each_started_turn_runs_in(rig):
    ergane, unknown = rig.event(target="ergane"), rig.event(target="unknown")
    foreign = rig.event(target="plate-solver")
    queued(rig, "ps-row", "plate-solver")
    rig.act(("deadline", "queue"))
    conn = sqlite3.connect(rig.db)
    try:
        found = [(turn["claim_id"], load("turns").claim_repo(conn, turn["claim_id"])) for turn in rig.turns()]
    finally:
        conn.close()
    assert found == [(ergane, "ergane"), (unknown, "ergane"), (foreign, "plate-solver"), ("ps-row", "plate-solver")]
    for turn, (_, repo) in zip(rig.turns(), found):
        argv = next(call[0] for call in rig.calls if call[0][0] == "systemd-run" and turn["unit"] in call[0])
        flagged = [value for value in argv if value.startswith("ERGANE_OPERATOR_REPO=")]
        assert flagged == ([] if repo == "ergane" else [f"ERGANE_OPERATOR_REPO={repo}"])


def test_claim_repo_without_events_or_queue_tables_is_ergane():
    turns = load("turns")
    conn = sqlite3.connect(":memory:")
    assert turns.claim_repo(conn, "anything") == "ergane"
    conn.execute("CREATE TABLE events (event_id TEXT, target TEXT)")
    conn.executemany("INSERT INTO events VALUES (?, ?)", [("a", "unknown"), ("b", "plate-solver")])
    assert [turns.claim_repo(conn, name) for name in ("a", "b", "c")] == ["ergane", "plate-solver", "ergane"]
    conn.close()


def test_the_readme_states_each_repositorys_limits_and_drops_the_shared_ones():
    text = README.read_text(encoding="utf-8")
    section = " ".join(text.split("## Turns\n", 1)[1].split("\n## ", 1)[0].split())
    for kept in (
        "Each repository's ordinary turns run one at a time, for at most 30 minutes, at most 6 an hour and 60 "
        "a day for that repository; every repository's ordinary turns wait when the account's weekly usage is "
        "50% or higher, or unreadable.",
        "Deadline turns have a 10-minute hard limit, never wait on the usage ceiling or an ordinary limit, and "
        "run at most 2 at a time for each repository; another waits until one of them ends."):
        assert kept in section
    for gone in (
        "Ordinary turns run one at a time, for at most 30 minutes, capped at 6 an hour and 60 a day; they wait "
        "when weekly usage is 50% or higher, or unreadable.",
        "Deadline turns have a 10-minute hard limit and bypass usage and concurrency caps."):
        assert gone not in section

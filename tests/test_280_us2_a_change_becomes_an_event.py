"""US2 of spec 280: a change between two floors becomes an event with a class.

`classify` is driven on snapshots built by hand, and `wake` runs over fake
sources whose floor changes between runs (plan trap 9). US1's rig, store
builder, recorder and read allowlist are imported, never copied or edited.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from tests.test_280_us1_a_wake_records_the_floor import (
    TAKEN,
    TAKEN_AT,
    TIP,
    Recorder,
    build_store,
    epic,
    execution,
    is_a_read,
    node,
    rig,  # noqa: F401  (a fixture)
    rows,
)

ERGANE, PLATE = "/repos/ergane", "/repos/plate-solver"
ERGANE_ORIGIN = "git@github.com:bryantharpeorg/ergane.git"
PLATE_ORIGIN = "https://github.com/bryantharpeorg/plate-solver/"
CHECKOUT_ORIGIN = "https://github.com/bryantharpeorg/ergane.git\n"
OTHER_TIP = "b" * 40
COMPLETED, TERMINATED, TIMED_OUT = ("WORKFLOW_EXECUTION_STATUS_" + name for name in
                                     ("COMPLETED", "TERMINATED", "TIMED_OUT"))
WOULD = {"deadline": "start a deadline turn", "needs_judgment": "start an ordinary turn",
         "milestone": "re-evaluate queued actions"}


@pytest.fixture
def stage(rig):
    """US1's rig, with its temp root: (the module, the checkout, tmp_path, the database)."""
    return rig[0], rig[1], Path(os.environ["ERGANE_OPS_DIR"]).parent, rig[3]


def answer(state="RUNNING", repo=ERGANE, nodes=None) -> dict:
    """One epic's `epic_status` answer: by default a running Ergane epic with one node."""
    return {"epic_state": state, "target_repo": repo, "worker_revision": "be2bdf68",
            "nodes": {"us1": node()} if nodes is None else nodes}


def waiting(epic_id="275-a-spec", expires_at="2026-12-08T09:00:00+00:00") -> dict:
    return {"epic": f"epic-{epic_id}", "node": "us1", "expires_at": expires_at}


def snapshot(epics=None, escalations=None, questions=None, tip=TIP) -> dict:
    """A snapshot as the wake stores it. `epics` is {workflow id: (run id, answer)}."""
    return {"landing_tip": tip,
            "epics": {wf: {"run_id": run, **{k: a[k] for k in ("epic_state", "target_repo", "worker_revision")},
                           "nodes": {n: {k: v.get(k) for k in ("state", "attempt", "landing_state", "pr_number")}
                                     for n, v in a["nodes"].items()}}
                      for wf, (run, a) in (epics or {}).items()},
            "escalations": escalations or {}, "questions": questions or {}}


def brief(found) -> list[tuple]:
    """Each event's class, kind, subject and target, in order."""
    return [(e["class"], e["kind"], e["subject"], e["target"]) for e in found.events]


def recorded(db) -> list[tuple]:
    return rows(db, "SELECT class, kind, subject, target, would FROM events ORDER BY rowid")


def counters(db) -> list[tuple]:
    return rows(db, "SELECT outcome, noise, skipped_other FROM wakes ORDER BY wake_id")


#: The origins that make /repos/ergane Ergane's own repository; anything else reads as unknown.
ERGANE_ONLY = ((f"git -C {ERGANE} ", ERGANE_ORIGIN),)


def floor(*, epics=None, escalations=(), questions=(), tip=TIP, origins=(), ended=()) -> Recorder:
    """A runner answering for one fake floor.

    `epics` is {workflow id: (run id, answer)}, the running epics. `escalations`
    and `questions` name the waiting workflows. `ended` is ((workflow id, run
    id), describe status, final answer), for the one run that left the running
    list; None, or an Exception, where a read gave nothing. `origins` answers
    each git read whose command holds the needle; a read matching none gets "".
    """
    epics = epics or {}
    table = [("workflow list", json.dumps(
        [execution(wf, run_id=run) for wf, (run, _) in epics.items()]
        + [execution(i, kind="EscalationWorkflow") for i in escalations]
        + [execution(i, kind="QuestionWorkflow") for i in questions]))]
    if ended:  # the one run that left the list, or none
        (wf, run), status, final = ended
        if status is not None:  # an Exception is the answer: the read fails
            answer = status if isinstance(status, Exception) else describe_json(status)
            table.append((f"describe -w {wf} --namespace factory --run-id {run} ", answer))
        if final is not None:
            table.append((answer_for(wf, run), final if isinstance(final, Exception) else epic(final)))
    for wf, (run, final) in epics.items():
        table.append((answer_for(wf, run), final if isinstance(final, Exception) else epic(final)))
    return Recorder(*table, ("branches/ergane-buildout", tip + "\n"), *origins)


def gone(workflow_id: str, run_id: str, status, final) -> tuple:
    """One `ended` entry for `floor`: how the run ended, and its final answer (None where a read failed)."""
    return ((workflow_id, run_id), status, final)


def describe_json(status: str) -> str:
    return json.dumps({"workflowExecutionInfo": {"status": status}})


def answer_for(workflow_id: str, run_id: str) -> str:
    """The needle that picks one run's `epic_status` read out of a command."""
    return f"-w {workflow_id} --type epic_status --namespace factory --run-id {run_id} "


def play(stage, db, floors, store, times=(TAKEN,)) -> list[int]:
    """Run one wake per floor, in order, against one store. Returns the wake ids."""
    wake, checkout, _, _ = stage
    ids = []
    for i, recorder in enumerate(floors):
        # The checkout's own origin, first: it is what every target is compared with.
        if not any(str(checkout) in needle for needle, _ in recorder.table):
            recorder.table = ((f"git -C {checkout} remote get-url origin", CHECKOUT_ORIGIN), *recorder.table)
        ids.append(wake.wake(wake.CliSources(checkout, runner=recorder, store_path=store), db,
                            times[i % len(times)]))
    return ids


def test_a_node_that_becomes_merged_is_a_milestone(rig):
    """US2-S3, the control written first: a node MERGED between two floors."""
    base = snapshot(epics={"epic-1-a": ("run-1", answer())})
    current = snapshot(epics={"epic-1-a": ("run-1", answer(nodes={"us1": node("MERGED", 1, "MERGED", 7)}))})

    found = rig[0].classify(base, current, {}, {"epic-1-a": "ergane"}, TAKEN)

    assert brief(found) == [("milestone", "node_merged", "epic-1-a/run-1/us1", "ergane")]
    assert found.noise == found.skipped_other == 0


@pytest.mark.parametrize("change, expected", [
    (node("MERGED", 1, "MERGED", 7), ("milestone", "node_merged")),
    (node("KILLED", 2), ("needs_judgment", "node_killed")),
    (node("FAILED", 2), ("needs_judgment", "node_failed")),
    (node("VERIFYING", 1), None),  # RUNNING to VERIFYING
    (node("RUNNING", 2), None),  # a new attempt number
])
def test_a_node_s_new_state_is_an_event_or_noise(rig, change, expected):
    """US2-S3: MERGED is a milestone, KILLED and FAILED need judgment, and every other change is noise."""
    found = rig[0].classify(snapshot(epics={"epic-1-a": ("run-1", answer())}),
                            snapshot(epics={"epic-1-a": ("run-1", answer(nodes={"us1": change}))}),
                            {}, {"epic-1-a": "ergane"}, TAKEN)
    if not expected:
        assert found.events == [] and (found.noise, found.skipped_other) == (1, 0)
        return
    assert brief(found) == [(*expected, "epic-1-a/run-1/us1", "ergane")]
    assert found.events[0]["would"] == WOULD[expected[0]]
    assert found.events[0]["detail"] == {"epic": "epic-1-a", "node": "us1", "from": "RUNNING", "to": change["state"]}


def test_a_new_or_a_vanished_node_is_noise(rig):
    classify = rig[0].classify
    one = snapshot(epics={"epic-1-a": ("run-1", answer())})
    two = snapshot(epics={"epic-1-a": ("run-1", answer(nodes={"us1": node(), "us2": node()}))})

    assert classify(one, two, {}, {"epic-1-a": "ergane"}, TAKEN).noise == 1
    assert classify(two, one, {}, {"epic-1-a": "ergane"}, TAKEN).noise == 1


def test_a_new_pending_escalation_is_one_deadline(rig):
    """US2-S1: a new escalation asks for a deadline turn, and a wake that sees it again adds nothing."""
    classify = rig[0].classify
    pending = {"d6e134bc0df6": waiting()}
    epics = {"epic-275-a-spec": ("run-1", answer())}
    targets = {"epic-275-a-spec": "ergane"}
    before = snapshot(epics=epics)
    after = snapshot(epics=epics, escalations=pending)

    found = classify(before, after, {}, targets, TAKEN)

    assert brief(found) == [("deadline", "escalation_pending", "d6e134bc0df6", "ergane")]
    assert found.events[0]["would"] == "start a deadline turn"
    assert found.events[0]["detail"] == {"epic": "epic-275-a-spec", "node": "us1",
                                         "expires_at": "2026-12-08T09:00:00+00:00"}
    assert classify(after, after, {}, targets, TAKEN).events == []


def test_a_new_question_needs_judgment_and_near_its_expiry_is_a_deadline(rig):
    """US2-S2: within 60 minutes of `expires_at` a question asks for a deadline turn, not after it."""
    classify = rig[0].classify
    expiry_at = TAKEN + timedelta(hours=2)
    expiry = expiry_at.isoformat()
    epics = {"epic-275-a-spec": ("run-1", answer())}
    targets = {"epic-275-a-spec": "ergane"}
    before = snapshot(epics=epics)
    after = snapshot(epics=epics, questions={"665100ce1f3e": waiting(expires_at=expiry)})

    assert brief(classify(before, after, {}, targets, TAKEN)) == [
        ("needs_judgment", "question_new", "665100ce1f3e", "ergane")]

    # Each later wake is `left` seconds from the expiry. The last hour closes at exactly 3600 and at 0.
    for left, near in ((3660, False), (3600, True), (1800, True), (60, True), (0, False), (-60, False)):
        found = classify(before, after, {}, targets, expiry_at - timedelta(seconds=left))
        kinds = [("needs_judgment", "question_new"), ("deadline", "question_near_expiry")] if near else [
            ("needs_judgment", "question_new")]
        assert [(e["class"], e["kind"]) for e in found.events] == kinds, left

    # An expiry in another zone is read as that moment; one with no zone is the store's UTC.
    for written, near in (("2026-12-08T03:02:03-06:00", False),  # 09:02:03Z, two hours after the wake
                          ("2026-12-08T01:32:03+00:00", True), ("2026-12-08T01:32:03", True),
                          (None, False), ("not a time", False)):
        asked = snapshot(epics=epics, questions={"665100ce1f3e": waiting(expires_at=written)})
        found = classify(before, asked, {}, targets, TAKEN)
        assert [e["kind"] for e in found.events] == ["question_new"] + ["question_near_expiry"] * near, written


def test_a_question_near_its_expiry_is_recorded_once(stage):
    """US2-S2, through the wake: the first wake inside the last hour records it, and no later one does."""
    _, _, tmp, db = stage
    store = tmp / "store" / "near.db"
    build_store(store, escalations={},
                questions={"665100ce1f3e": ("275-a-spec", "us4", (TAKEN + timedelta(minutes=45)).isoformat())})
    epics = {"epic-275-a-spec": ("run-1", answer())}
    asked = floor(epics=epics, questions=("665100ce1f3e",), origins=ERGANE_ONLY)
    # The first wake sees it 45 minutes before it expires; the next are 15, 44 and 46 minutes after that.
    play(stage, db, [asked, asked, asked, asked], store,
         times=(TAKEN, TAKEN + timedelta(minutes=15), TAKEN + timedelta(minutes=44), TAKEN + timedelta(minutes=46)))

    assert recorded(db) == [("needs_judgment", "question_new", "665100ce1f3e", "ergane", "start an ordinary turn"),
                             ("deadline", "question_near_expiry", "665100ce1f3e", "ergane", "start a deadline turn")]


def test_a_new_epic_in_the_running_list_is_a_milestone(rig):
    found = rig[0].classify(snapshot(), snapshot(epics={"epic-1-a": ("run-1", answer())}), {},
                            {"epic-1-a": "ergane"}, TAKEN)

    assert brief(found) == [("milestone", "epic_started", "epic-1-a/run-1", "ergane")]
    assert found.events[0]["would"] == "re-evaluate queued actions"


@pytest.mark.parametrize("status, final, expected", [
    (None, answer(state="KILLED"), ("needs_judgment", "epic_ended_unreadable")),
    (COMPLETED, None, ("needs_judgment", "epic_ended_unreadable")),
    (TERMINATED, answer(state="KILLED"), ("needs_judgment", "epic_killed")),
    (COMPLETED, answer(state="KILLED"), ("needs_judgment", "epic_killed")),  # whatever the execution status
    (COMPLETED, answer(state="COMPLETED"), ("milestone", "epic_completed")),
    (COMPLETED, answer(), ("needs_judgment", "epic_ended_completed")),
    (TERMINATED, answer(state="COMPLETED"), ("needs_judgment", "epic_ended_terminated")),
    (TIMED_OUT, answer(state="PAUSED"), ("needs_judgment", "epic_ended_timed_out")),
])
def test_the_first_rule_for_an_ended_epic_that_matches_decides(rig, status, final, expected):
    """US2-S4: one event for the epic, then its nodes' final states as any node's change."""
    final = None if final is None else {**final, "nodes": {"us1": node(), "us2": node("KILLED", 2)}}
    base = snapshot(epics={"epic-1-a": ("run-1", answer(nodes={"us1": node(), "us2": node("RUNNING", 2)}))})

    found = rig[0].classify(base, snapshot(), {("epic-1-a", "run-1"): {"execution_status": status, "final": final}},
                            {"epic-1-a": "ergane"}, TAKEN)

    assert brief(found) == [(*expected, "epic-1-a/run-1", "ergane")] + (
        [("needs_judgment", "node_killed", "epic-1-a/run-1/us2", "ergane")] if final else [])
    assert found.events[0]["would"] == WOULD[expected[0]]


def test_an_epic_that_left_the_running_list_is_read_by_its_run_id(stage):
    """US2-S4, US2-S8 through the wake: describe and the final query carry the run id, and are reads."""
    wake, _, _, db = stage
    ended = floor(ended=gone("epic-1-a", "run-1", TERMINATED, answer(state="KILLED", nodes={"us1": node("KILLED", 2)})))
    running = floor(epics={"epic-1-a": ("run-1", answer())})

    assert play(stage, db, [running, ended, ended], rig_store(stage)) == [1, 2, 3]

    assert recorded(db) == [("needs_judgment", "epic_killed", "epic-1-a/run-1", "unknown", "start an ordinary turn"),
                            ("needs_judgment", "node_killed", "epic-1-a/run-1/us1", "unknown", "start an ordinary turn")]
    final_reads = [argv for argv, _ in ended.calls if "epic-1-a" in argv]
    assert [(argv[2], argv[-4:-2]) for argv in final_reads] == [
        ("describe", ["--run-id", "run-1"]), ("query", ["--run-id", "run-1"])]
    assert all(is_a_read(argv) for argv, _ in ended.calls), [argv for argv, _ in ended.calls if not is_a_read(argv)]


def test_a_final_status_that_cannot_be_read_ends_the_epic_unreadably(stage):
    """US2-S4: a failed read is an unreadable end, never a failed wake."""
    _, _, _, db = stage
    play(stage, db, [
        floor(epics={"epic-1-a": ("run-1", answer())}),
        floor(ended=gone("epic-1-a", "run-1", RuntimeError("Error: workflow not found"), None)),
        floor(ended=gone("epic-1-a", "run-1", COMPLETED, RuntimeError("Error: query timed out"))),
    ], rig_store(stage))

    assert [(e[1], e[2], e[3]) for e in recorded(db)] == [("epic_ended_unreadable", "epic-1-a/run-1", "unknown")]
    assert counters(db) == [("ok", 0, 0)] * 3


def test_a_new_run_of_an_epic_is_a_start_and_the_old_run_an_end(stage):
    """US2-S8: a re-dispatch reuses the workflow id, so the subject carries the run id."""
    _, _, _, db = stage
    play(stage, db, [
        floor(epics={"epic-1-a": ("run-1", answer())}),
        floor(epics={"epic-1-a": ("run-2", answer())},
              ended=gone("epic-1-a", "run-1", COMPLETED, answer(state="COMPLETED"))),
    ], rig_store(stage))

    assert [(e[1], e[2]) for e in recorded(db)] == [("epic_completed", "epic-1-a/run-1"),  # the old run ends first
                                                   ("epic_started", "epic-1-a/run-2")]


def test_an_epic_that_becomes_paused_needs_judgment_unless_one_of_its_questions_is_pending(rig):
    """US2-S5: a pause behind no pending question is an event; behind one, it is noise."""
    classify = rig[0].classify
    targets = {"epic-1-a": "ergane"}
    running = snapshot(epics={"epic-1-a": ("run-1", answer())})
    paused = snapshot(epics={"epic-1-a": ("run-1", answer(state="PAUSED"))})

    found = classify(running, paused, {}, targets, TAKEN)

    assert brief(found) == [("needs_judgment", "epic_paused", f"epic-1-a/run-1/{TAKEN_AT}", "ergane")]
    assert found.noise == 0
    assert classify(paused, paused, {}, targets, TAKEN).events == []  # still paused is no change
    # A second pause of the same run, at a later wake, is a new event: the subject carries the wake.
    later = TAKEN + timedelta(minutes=2)
    assert classify(running, paused, {}, targets, later).events[0]["subject"] == "epic-1-a/run-1/2026-12-08T01:04:03Z"

    mine = snapshot(epics={"epic-1-a": ("run-1", answer(state="PAUSED"))}, questions={"665100ce1f3e": waiting("1-a")})
    found = classify(running, mine, {}, targets, TAKEN)
    assert brief(found) == [("needs_judgment", "question_new", "665100ce1f3e", "ergane")] and found.noise == 1
    # Another epic's question does not explain the pause.
    theirs = snapshot(epics={"epic-1-a": ("run-1", answer(state="PAUSED"))},
                     questions={"665100ce1f3e": waiting("9-another")})
    assert [e["kind"] for e in classify(running, theirs, {}, targets, TAKEN).events] == ["question_new", "epic_paused"]


#: What the temporal CLI prints when an epic's workflow task keeps failing.
WEDGED = RuntimeError("Error: querying workflow failed\n"
                      "Unable to query workflow due to Workflow Task in failed state.")


def test_a_wedged_epic_is_one_event_and_does_not_hide_the_rest_of_the_floor(stage):
    """One epic that could answer nothing made every wake unavailable, so no epic was watched."""
    db, store = stage[3], rig_store(stage)
    healthy = {"us1": node()}
    merged = {"us1": node("MERGED", 1, "MERGED", 7)}

    def at(first, second=healthy):
        return floor(epics={"epic-1-a": ("run-1", first), "epic-2-b": ("run-2", answer(nodes=second))},
                     origins=ERGANE_ONLY)

    later = TAKEN + timedelta(minutes=2)
    play(stage, db, [at(answer()), at(WEDGED, merged), at(WEDGED, merged), at(answer(), merged)], store,
         times=(TAKEN, later, later + timedelta(minutes=2), later + timedelta(minutes=4)))

    assert [outcome for outcome, _, _ in counters(db)] == ["ok"] * 4
    # It is still Ergane's epic, though it could not say so, and it neither ended nor started.
    assert recorded(db) == [
        ("needs_judgment", "epic_wedged", "epic-1-a/run-1/2026-12-08T01:04:03Z", "ergane",
         WOULD["needs_judgment"]),
        ("milestone", "node_merged", "epic-2-b/run-2/us1", "ergane", WOULD["milestone"]),
    ]


def test_an_epic_that_recovers_is_compared_with_what_was_known_before_it_wedged(stage):
    """Its pause and its killed node were recorded again, and each could start a turn."""
    db, wedged = stage[3], floor(epics={"epic-1-a": ("run-1", WEDGED)}, origins=ERGANE_ONLY)
    old = {"us1": node("MERGED", 1, "MERGED", 7), "us2": node("KILLED"), "us3": node()}

    def paused(nodes):
        return floor(epics={"epic-1-a": ("run-1", answer("PAUSED", nodes=nodes))}, origins=ERGANE_ONLY)

    play(stage, db, [paused(old), wedged, wedged, paused(old), paused({**old, "us3": node("KILLED")})],
         rig_store(stage))

    assert [row[1:4] for row in recorded(db)] == [
        ("epic_wedged", f"epic-1-a/run-1/{TAKEN_AT}", "ergane"),
        ("node_killed", "epic-1-a/run-1/us3", "ergane"),
    ]


@pytest.mark.parametrize(
    ("repo", "target"), [(ERGANE, "ergane"), (PLATE, None)], ids=["ergane", "another repository"])
def test_an_epic_that_ends_wedged_still_belongs_to_its_repository(stage, repo, target):
    """Terminating it is the usual remedy, and its end was then nobody's."""
    db = stage[3]
    origins = (*ERGANE_ONLY, (f"git -C {PLATE} ", PLATE_ORIGIN))
    wedged = floor(epics={"epic-1-a": ("run-1", WEDGED)}, origins=origins)

    play(stage, db, [
        floor(epics={"epic-1-a": ("run-1", answer(repo=repo))}, origins=origins), wedged, wedged,
        floor(origins=origins, ended=gone("epic-1-a", "run-1", TERMINATED, WEDGED)),
    ], rig_store(stage))

    assert [row[1:4] for row in recorded(db)] == ([
        ("epic_wedged", f"epic-1-a/run-1/{TAKEN_AT}", target),
        ("epic_ended_unreadable", "epic-1-a/run-1", target),
    ] if target else [])
    assert [skipped for _, _, skipped in counters(db)] == ([0] * 4 if target else [0, 1, 0, 1])


def test_a_new_run_that_wedges_at_once_keeps_its_epics_repository_and_nothing_else(stage):
    """A re-dispatch onto the wrong worker code never answers, and it is the same spec."""
    db = stage[3]
    wedged = floor(epics={"epic-1-a": ("run-2", WEDGED)}, origins=ERGANE_ONLY,
                   ended=gone("epic-1-a", "run-1", TERMINATED, None))

    play(stage, db, [
        floor(epics={"epic-1-a": ("run-1", answer(nodes={"us1": node("KILLED")}))}, origins=ERGANE_ONLY),
        wedged, wedged,
        floor(epics={"epic-1-a": ("run-2", answer(nodes={"us1": node("KILLED")}))}, origins=ERGANE_ONLY),
    ], rig_store(stage))

    assert sorted(row[1:4] for row in recorded(db)) == [
        ("epic_ended_unreadable", "epic-1-a/run-1", "ergane"),
        ("epic_started", "epic-1-a/run-2", "ergane"),
        ("epic_wedged", f"epic-1-a/run-2/{TAKEN_AT}", "ergane"),
        ("node_killed", "epic-1-a/run-2/us1", "ergane"),
    ]


def test_an_epic_already_wedged_at_the_first_wake_is_an_event(stage):
    """No later wake would see it change, and nothing else waits on it."""
    db = stage[3]

    play(stage, db, [floor(epics={"epic-1-a": ("run-1", WEDGED)})] * 2, rig_store(stage))

    assert [row[1:4] for row in recorded(db)] == [("epic_wedged", f"epic-1-a/run-1/{TAKEN_AT}", "unknown")]


def test_a_second_wedge_of_one_run_is_a_new_event(rig):
    classify = rig[0].classify
    running = snapshot(epics={"epic-1-a": ("run-1", answer())})
    wedged = snapshot()
    wedged["epics"]["epic-1-a"] = {"run_id": "run-1", "epic_state": None, "target_repo": None,
                                   "worker_revision": None, "nodes": {}, "wedged": True}

    subjects = [classify(running, wedged, {}, {}, at).events[0]["subject"]
                for at in (TAKEN, TAKEN + timedelta(hours=1))]

    assert subjects == ["epic-1-a/run-1/2026-12-08T01:02:03Z", "epic-1-a/run-1/2026-12-08T02:02:03Z"]


def test_a_moved_landing_tip_is_a_milestone(rig):
    found = rig[0].classify(snapshot(), snapshot(tip=OTHER_TIP), {}, {}, TAKEN)

    assert brief(found) == [("milestone", "landing_tip_moved", f"{TIP}..{OTHER_TIP}", "ergane")]
    assert found.events[0]["would"] == "re-evaluate queued actions"


def test_only_ergane_s_epics_are_recorded_and_another_repository_s_are_counted(stage):
    """US2-S7: the origin of `target_repo` decides; spec numbers do not (plan trap 6)."""
    _, _, tmp, db = stage
    store = tmp / "store" / "targets.db"
    build_store(store, questions={}, escalations={
        "aaaa0000aaaa": ("1-beta", "us1", "2026-12-08T02:00:00+00:00"),  # another repository's spec 1
        "bbbb1111bbbb": ("1-alpha", "us1", "2026-12-08T02:00:00+00:00"),
        "cccc2222cccc": ("7-not-running", "us1", "2026-12-08T02:00:00+00:00"),
    })
    waiting_workflows = ("aaaa0000aaaa", "bbbb1111bbbb", "cccc2222cccc")
    origins = (*ERGANE_ONLY, (f"git -C {PLATE} ", PLATE_ORIGIN),
              (f"git -C /repos/gone ", RuntimeError("fatal: not a git repository")))
    two = {"us1": node(), "us2": node()}
    before = floor(escalations=waiting_workflows, origins=origins, epics={
        "epic-1-alpha": ("run-1", answer(nodes=two)),  # Ergane's spec 1
        "epic-1-beta": ("run-1", answer(repo=PLATE, nodes=two)),  # the other repository's spec 1
        "epic-1-empty": ("run-1", answer(repo="")),  # the worker told nothing of its repository
        "epic-1-gone": ("run-1", answer(repo="/repos/gone")),  # its origin cannot be read
    })
    moved = {"us1": node("MERGED", 1, "MERGED", 7), "us2": node("RUNNING", 2)}  # an event and a noise
    after = floor(escalations=waiting_workflows, origins=origins, tip=OTHER_TIP, epics={
        "epic-1-alpha": ("run-1", answer(nodes=moved)),
        "epic-1-beta": ("run-1", answer(repo=PLATE, nodes=moved)),  # the same change, on the other repository
        "epic-1-empty": ("run-1", answer(repo="", nodes={"us1": node("KILLED", 2)})),
        "epic-1-gone": ("run-1", answer(repo="/repos/gone", nodes={"us1": node("MERGED", 1, "MERGED", 7)})),
    })

    play(stage, db, [before, after], store)

    assert recorded(db) == [
        ("deadline", "escalation_pending", "bbbb1111bbbb", "ergane", "start a deadline turn"),
        ("deadline", "escalation_pending", "cccc2222cccc", "unknown", "start a deadline turn"),
        ("milestone", "node_merged", "epic-1-alpha/run-1/us1", "ergane", "re-evaluate queued actions"),
        ("needs_judgment", "node_killed", "epic-1-empty/run-1/us1", "unknown", "start an ordinary turn"),
        ("milestone", "node_merged", "epic-1-gone/run-1/us1", "unknown", "re-evaluate queued actions"),
        ("milestone", "landing_tip_moved", f"{TIP}..{OTHER_TIP}", "ergane", "re-evaluate queued actions"),
    ]
    # beta's escalation; then its merged node and its new attempt, beside one noise of Ergane's own.
    assert counters(db) == [("ok", 0, 1), ("ok", 1, 2)]


def test_an_unreadable_checkout_origin_leaves_every_target_unknown(stage):
    """US2-S7: an origin that cannot be read is unknown, never a failed wake."""
    wake, checkout, _, db = stage
    killed = node("KILLED", 2)
    floors = [Recorder((f"git -C {checkout} remote get-url origin", RuntimeError("fatal: not a git repository")),
                       (f"git -C {ERGANE} remote get-url origin", ERGANE_ORIGIN),
                       *floor(epics={"epic-1-a": ("run-1", answer(nodes={"us1": n}))}).table)
              for n in (node(), killed)]

    play(stage, db, floors, rig_store(stage), times=(TAKEN,))

    assert recorded(db) == [("needs_judgment", "node_killed", "epic-1-a/run-1/us1", "unknown", "start an ordinary turn")]
    assert counters(db) == [("ok", 0, 0)] * 2


def rig_store(stage) -> Path:
    """The rig's store. It holds an escalation and a question, neither of them a running workflow."""
    return stage[2] / "store" / "verification.db"


@pytest.mark.parametrize("url", [
    " https://GitHub.com/bryantharpeorg/ergane.git/ ",
    "git@github.com:bryantharpeorg/ergane.git",
    "ssh://git@github.com/bryantharpeorg/ergane",
    "github.com/bryantharpeorg/ergane",
])
def test_every_way_of_naming_a_repository_normalizes_to_one(rig, url):
    assert rig[0].normalize_remote(url) == "github.com/bryantharpeorg/ergane"


def test_the_same_change_recorded_twice_leaves_one_row(stage):
    """US2-S8: `event_id` is the SHA-256 of kind and subject, so a repeated change changes nothing."""
    wake, _, tmp, db = stage
    store = tmp / "store" / "again.db"
    build_store(store, questions={}, escalations={"d6e134bc0df6": ("275-a-spec", "us1", "2026-12-08T02:00:00+00:00")})
    epics = {"epic-275-a-spec": ("run-1", answer())}
    changed = floor(epics={"epic-275-a-spec": ("run-1", answer(nodes={"us1": node("MERGED", 1, "MERGED", 7)}))},
                     escalations=("d6e134bc0df6",))

    play(stage, db, [floor(epics=epics), changed, changed], store)  # the third wake is the second run again

    kept = rows(db, "SELECT kind, subject, wake_id, event_id FROM events ORDER BY rowid")
    assert [(r[0], r[1], r[2]) for r in kept] == [
        ("escalation_pending", "d6e134bc0df6", 2), ("node_merged", "epic-275-a-spec/run-1/us1", 2)]  # wake 2 saw both
    for kind, subject, _, found_id in kept:  # the hash of the kind and the subject together
        assert found_id == hashlib.sha256(f"{kind}\n{subject}".encode()).hexdigest() == wake.event_id(kind, subject)


def test_the_first_ok_wake_records_only_what_waits_on_the_operator(stage):
    """US2-S9: with no earlier snapshot, epics, nodes and the landing tip give nothing."""
    _, _, tmp, db = stage
    store = tmp / "store" / "first.db"
    build_store(store, questions={"665100ce1f3e": ("275-a-spec", "us4", "2026-12-08T09:00:00+00:00")},
                escalations={"d6e134bc0df6": ("275-a-spec", "us1", "2026-12-08T02:00:00+00:00")})
    first = floor(escalations=("d6e134bc0df6",), questions=("665100ce1f3e",),
                  origins=(*ERGANE_ONLY, (f"git -C {PLATE} ", PLATE_ORIGIN)),
                  epics={"epic-275-a-spec": ("run-1", answer(nodes={
                      "us1": node("MERGED", 1, "MERGED", 7), "us2": node("KILLED", 3)})),
                         "epic-9-beta": ("run-1", answer(repo=PLATE, state="PAUSED"))})

    play(stage, db, [first], store)

    assert recorded(db) == [
        ("deadline", "escalation_pending", "d6e134bc0df6", "ergane", "start a deadline turn"),
        ("needs_judgment", "question_new", "665100ce1f3e", "ergane", "start an ordinary turn")]
    assert counters(db) == [("ok", 0, 0)]


def test_an_unavailable_wake_classifies_nothing(stage):
    """FR-003, kept from US1: a failed read is never compared, so it writes no event and counts nothing."""
    _, _, _, db = stage
    running = floor(epics={"epic-1-a": ("run-1", answer())})
    down = floor(epics={"epic-1-a": ("run-1", answer())})
    down.table = (("workflow list", RuntimeError("Error: connection refused")), *down.table[1:])

    play(stage, db, [running, floor(epics={"epic-1-a": ("run-1", answer(nodes={"us1": node("KILLED", 2)}))}), down],
         rig_store(stage))

    assert [e[1] for e in recorded(db)] == ["node_killed"]
    assert counters(db) == [("ok", 0, 0), ("ok", 0, 0), ("unavailable: workflow list: Error: connection refused", 0, 0)]


def test_another_repository_s_question_near_its_expiry_is_counted_not_recorded(rig):
    """US2-S7 with US2-S2: a deadline on another repository's epic is counted on the wake row, never recorded."""
    expiry = (TAKEN + timedelta(minutes=30)).isoformat()
    asked = {"665100ce1f3e": waiting("1-beta", expires_at=expiry)}
    targets = {"epic-1-beta": "other"}

    found = rig[0].classify(snapshot(), snapshot(questions=asked), {}, targets, TAKEN)

    assert found.events == [] and (found.noise, found.skipped_other) == (0, 2)


class Interrupted(Recorder):
    """A floor whose every command first does something, given the command's text."""

    def __init__(self, recorder: Recorder, during):
        super().__init__(*recorder.table)
        self.during = during

    def __call__(self, argv, *, env_script):
        self.during(" ".join(argv))
        return super().__call__(argv, env_script=env_script)


def test_the_database_can_be_written_while_the_wake_reads_its_sources(stage):
    """A wake's reads can take most of its 90 seconds, and rows.py waits 10 for the lock."""
    db, store = stage[3], rig_store(stage)
    play(stage, db, [floor(epics={"epic-1-a": ("run-1", answer())}, origins=ERGANE_ONLY)], store)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE prompts (command TEXT)")
    refused = []

    def another_writer(command: str) -> None:
        conn = sqlite3.connect(db, timeout=0, isolation_level=None)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO prompts VALUES (?)", (command,))
            conn.execute("COMMIT")
        except sqlite3.OperationalError as error:
            refused.append((command, error))
        finally:
            conn.close()

    ended = floor(ended=gone("epic-1-a", "run-1", COMPLETED, answer("COMPLETED")), origins=ERGANE_ONLY, tip=OTHER_TIP)
    play(stage, db, [Interrupted(ended, another_writer)], store)

    assert refused == []
    written = [command for (command,) in rows(db, "SELECT command FROM prompts")]
    for read in ("workflow list", "workflow describe", "epic_status", "branches/ergane-buildout", "remote get-url"):
        assert any(read in command for command in written), read
    assert [outcome for outcome, _, _ in counters(db)] == ["ok", "ok"]
    assert [kind for _, kind, *_ in recorded(db)] == ["epic_completed", "landing_tip_moved"]


def test_a_wake_committed_during_the_comparison_is_the_base(stage):
    """The base is read before the lock is taken, so it is checked again under it."""
    _, _, tmp_path, db = stage
    build_store(tmp_path / "empty.db", escalations={}, questions={})
    store = tmp_path / "empty.db"

    def now_in(state: str) -> Recorder:
        return floor(epics={"epic-1-a": ("run-1", answer(nodes={"us1": node(state)}))}, origins=ERGANE_ONLY)

    play(stage, db, [now_in("RUNNING")], store)
    overtaken = []

    def another_wake(command: str) -> None:
        if "remote get-url" in command and not overtaken:  # read after the base was
            overtaken.append(command)
            play(stage, db, [now_in("VERIFYING")], store)

    play(stage, db, [Interrupted(now_in("VERIFYING"), another_wake)], store)

    # The change is counted by the wake that recorded it first, and not again.
    assert rows(db, "SELECT wake_id, outcome, noise, snapshot IS NULL FROM wakes ORDER BY wake_id") == [
        (1, "ok", 0, 0), (2, "ok", 1, 0), (3, "ok", 0, 1)]


def test_an_event_that_cannot_be_written_leaves_no_wake(stage):
    """FR-002, the control: the wake's row and its events are one transaction."""
    db, store = stage[3], rig_store(stage)
    play(stage, db, [floor()], store)
    before = rows(db, "SELECT * FROM wakes")
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TRIGGER refuse BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT, 'refused'); END")

    with pytest.raises(sqlite3.Error):
        play(stage, db, [floor(tip=OTHER_TIP)], store)

    assert rows(db, "SELECT * FROM wakes") == before

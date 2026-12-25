"""US1: a turn gives a story one RETRY in each run of its epic, and then leaves the page to Bryan.

`act.py` runs in-process on 289 US3's rig: a real store, a recorder in place of every command, and no Temporal.
The recorder answers `workflow describe` under the kind "query". Every refused case also asserts that no `ergane`
command ran and checks `act.py`'s own words, so a refusal for another reason does not pass.
"""

import json
from datetime import datetime, timedelta

import pytest

from tests import test_282_us1_a_turn_acts_through_one_script as acts_base
from tests import test_287_us2_a_turn_is_told_the_commands_it_may_run as told
from tests import test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow as presses
from tests.test_287_us2_a_turn_is_told_the_commands_it_may_run import started_turn  # noqa: F401
from tests.test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow import (  # noqa: F401
    isolated_environment, rig)

EPIC, STORY, PAGE = acts_base.EPIC, "us1", acts_base.ESC
START = "2026-12-24T12:00:00.349201055Z"  # nine digits, as Temporal writes it
BEFORE = "2026-12-24T11:00:00Z"  # an earlier run of the epic
RETRIED = "2026-12-24T14:00:00Z"
SENT = "2026-12-24T15:00:00Z"
HAD_ITS_RETRY = "this story has had its one RETRY, so the page is Bryan's: record an ask and defer"
CANNOT_TELL = ("cannot tell whether this story has had its one RETRY, so the page is Bryan's: "
               "record an ask and defer")
FAILED, PASSED, WAITS = ("FAIL", 0), ("PASS", 0), ("FAIL", 1)  # an attempt that waits for its judge has a FAIL row


def later(stamp, **delta):
    return (datetime.fromisoformat(stamp) + timedelta(**delta)).isoformat()


def started(rig, start=START):
    rig.runner.responses["query"] = json.dumps({"workflowExecutionInfo": {"startTime": start}})


def page(rig, default=None, sent=SENT, offered=("RETRY", "KILL")):
    """The rig's one open page, given a real time, its silent answer and its choices."""
    acts_base.sql(rig.store, "UPDATE escalations SET sent_at = ?, default_choice = ?, choices = ? "
                  "WHERE escalation_id = ?", (sent, default, json.dumps(list(offered)), PAGE))


def answered(rig, at=RETRIED, resolution="RETRY", epic=EPIC, story=STORY):
    count, = acts_base.sql(rig.store, "SELECT count(*) FROM escalations")[0]
    acts_base.sql(rig.store, "INSERT INTO escalations (escalation_id, workflow_id, epic_id, node_id, choices, "
                  "history_summary, sent_at, expires_at, resolution, resolved_at, resolved_via) "
                  "VALUES (?, 'earlier', ?, ?, '[\"RETRY\", \"KILL\"]', '', ?, ?, ?, ?, 'BUTTON')",
                  (f"{count:012x}", epic, story, at, at, resolution, at))


def result(rig, kind, at, story=STORY, epic=EPIC):
    verdict, waits = kind
    count, = acts_base.sql(rig.store, "SELECT count(*) FROM verification_results")[0]
    acts_base.sql(rig.store, "INSERT INTO verification_results (epic_id, node_id, attempt, form, verdict, gate_results, "
                  "output_check, judge_unavailable, criteria_sha256, spec_ref, started_at, finished_at) "
                  "VALUES (?, ?, ?, 'PHASE', ?, '[]', '{}', ?, 'x', 'x', ?, ?)",
                  (epic, story, count + 1, verdict, waits, at, at))


def describe_of(rig):
    return ([str(rig.act.TEMPORAL), "workflow", "describe", "-w", "epic-" + EPIC, "--namespace", "factory",
             "-o", "json"], {"env_script": True})


def bounds_of(rig, repo="ergane"):
    return presses.read_of(rig, *presses.GITHUB[repo])


def goes_through(rig, capsys, choice="RETRY", *, repo="ergane"):
    """The press makes the bounds read and one `ergane build resolve`; the only other call may be the epic's start."""
    assert presses.act(rig, *presses.press(choice)) == 0, capsys.readouterr().err
    assert [call for call in rig.runner.calls if call != describe_of(rig)] == [
        bounds_of(rig, repo), presses.resolve_of(rig, choice)]


def start_was_not_read(rig):
    assert describe_of(rig) not in rig.runner.calls


def is_left(rig, capsys, words=HAD_ITS_RETRY):
    """The press is refused with exactly `words`; the epic's start is all it read, and no `ergane` command ran."""
    before = acts_base.state(rig)
    assert presses.act(rig, *presses.press("RETRY")) == 1
    assert capsys.readouterr().err == f"act: refused: {words}\n"
    assert rig.runner.calls == [describe_of(rig)]
    assert acts_base.state(rig) == before


def is_deferred(rig, capsys):
    """The deferral is recorded, and it read the epic's start and no bounds."""
    presses.defer(rig, capsys, PAGE, "deferred", calls=[describe_of(rig)], repo="ergane")


def spent(rig, monkeypatch, retries=1):
    """The page of scenario 2: a story whose newest result failed, after `retries` answered RETRY in this run."""
    started(rig)
    page(rig, "KILL")
    for back in range(retries):
        answered(rig, later(RETRIED, minutes=-20 * back))
    result(rig, FAILED, later(RETRIED, minutes=50))
    presses.enter(rig, monkeypatch, "ergane")


# --- US1-S1: the first RETRY ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("repo", ["ergane", "plate-solver"])
def test_us1_s1_the_first_retry_goes_through_and_the_epics_start_is_not_read(rig, monkeypatch, capsys, repo):
    page(rig)
    result(rig, FAILED, RETRIED)
    presses.own(rig, repo)
    presses.enter(rig, monkeypatch, repo)
    goes_through(rig, capsys, repo=repo)
    start_was_not_read(rig)


# --- US1-S2 and S3: the story has had its RETRY ------------------------------------------------------------------

@pytest.mark.parametrize("retries", [1, 3])
def test_us1_s2_a_later_retry_is_refused_and_kill_stays_refused(rig, monkeypatch, capsys, retries):
    spent(rig, monkeypatch, retries)
    is_left(rig, capsys)
    presses.run(rig, capsys, presses.press("KILL"), 1, "RETRY is offered so the bounds allow only RETRY", calls=[])


def test_us1_s2_another_repositorys_turn_is_refused_too(rig, monkeypatch, capsys):
    spent(rig, monkeypatch)
    presses.own(rig, "plate-solver")
    acts_base.sql(rig.db, "UPDATE turns SET claim_id = ?", (presses.CLAIMS["plate-solver"],))
    monkeypatch.setenv("ERGANE_OPERATOR_REPO", "plate-solver")
    is_left(rig, capsys)


@pytest.mark.parametrize("retries", [1, 3])
def test_us1_s3_the_page_of_scenario_2_is_deferred(rig, monkeypatch, capsys, retries):
    spent(rig, monkeypatch, retries)
    is_deferred(rig, capsys)


# --- US1-S4: epic 317's night ----------------------------------------------------------------------------------------

EPIC_317_START = "2026-12-24T21:16:44.349201055Z"
#: Each page's sending, its RETRY, and the end of the attempt that followed, which failed, except the last.
EPIC_317 = [("2026-12-24T22:40:59Z", "2026-12-24T22:41:24Z", "2026-12-24T23:00:01Z"),
            ("2026-12-24T23:00:01Z", "2026-12-24T23:00:55Z", "2026-12-24T23:20:24Z"),
            ("2026-12-24T23:20:24Z", "2026-12-24T23:22:34Z", "2026-12-24T23:42:11Z"),
            ("2026-12-24T23:42:11Z", "2026-12-24T23:44:14Z", "2026-12-25T00:06:08Z"),
            ("2026-12-25T00:06:08Z", "2026-12-25T00:07:32Z", None)]


@pytest.mark.parametrize("earlier", range(5))
def test_us1_s4_epic_317s_first_page_is_pressed_and_the_other_four_are_left(rig, monkeypatch, capsys, earlier):
    started(rig, EPIC_317_START)
    result(rig, FAILED, "2026-12-24T22:40:58Z")
    for _, retried, failed in EPIC_317[:earlier]:
        answered(rig, retried)
        result(rig, FAILED, failed)
    page(rig, None, EPIC_317[earlier][0])
    presses.enter(rig, monkeypatch, "ergane")
    if earlier:
        is_left(rig, capsys)
    else:
        goes_through(rig, capsys)
        start_was_not_read(rig)


# --- US1-S5 and S6: the plan's two tables ------------------------------------------------------------------------

HOUR = timedelta(hours=1)
#: The silent answer, how long after the last RETRY the page came, and the results in this run, oldest first.
STILL_PRESSED = {
    "judge-down": ("RETRY", HOUR, [WAITS]),
    "judge-down-two-minutes": ("RETRY", timedelta(minutes=2), [WAITS]),
    "judge-down-pause": ("PAUSE_EPIC", HOUR, [WAITS]),
    "failed-then-judge-down": ("RETRY", HOUR, [FAILED, WAITS]),
    "passed-empty": (None, HOUR, [PASSED]),
    "passed-kill": ("KILL", HOUR, [PASSED]),
    "passed-exactly-ten-minutes": (None, timedelta(minutes=10), [PASSED]),
    "failed-then-passed": (None, HOUR, [FAILED, PASSED]),
    "passed-and-another-storys-failed-later": (None, HOUR, [PASSED, "another-storys-failed"]),
}
LEFT_TO_BRYAN = {
    "none": (None, HOUR, []),
    "failed-retry": ("RETRY", HOUR, [FAILED]),
    "failed-pause": ("PAUSE_EPIC", HOUR, [FAILED]),
    "none-pause": ("PAUSE_EPIC", HOUR, []),
    "passed-pause": ("PAUSE_EPIC", HOUR, [PASSED]),
    "passed-under-ten-minutes": (None, timedelta(minutes=9, seconds=59), [PASSED]),
    "passed-then-failed": (None, HOUR, [PASSED, FAILED]),
    "judge-down-then-failed": ("PAUSE_EPIC", HOUR, [WAITS, FAILED]),
    "judge-down-empty": (None, HOUR, [WAITS]),
    "earlier-run-passed": (None, HOUR, ["earlier-run-passed"]),
    "earlier-run-judge-down": ("PAUSE_EPIC", HOUR, ["earlier-run-waits"]),
}


def tabled(rig, monkeypatch, row):
    """A story with three RETRYs in this run and the row's results, each finished after the last of them.

    The newest result is stored first, so that only its time makes it the newest.
    """
    default, wait, results = row
    started(rig)
    page(rig, default, (datetime.fromisoformat(RETRIED) + wait).isoformat())
    for back in (2, 1, 0):
        answered(rig, later(RETRIED, minutes=-20 * back))
    for place, kind in reversed(list(enumerate(results))):
        at = later(RETRIED, seconds=30 + place)
        if kind == "another-storys-failed":
            result(rig, FAILED, at, story="us2")
            result(rig, FAILED, at, epic="another-epic")
        elif isinstance(kind, str):
            result(rig, PASSED if kind.endswith("passed") else WAITS, BEFORE)
        else:
            result(rig, kind, at)
    presses.enter(rig, monkeypatch, "ergane")


@pytest.mark.parametrize("row", STILL_PRESSED.values(), ids=STILL_PRESSED)
def test_us1_s5_a_story_that_waits_for_something_outside_itself_is_pressed_again(rig, monkeypatch, capsys, row):
    tabled(rig, monkeypatch, row)
    goes_through(rig, capsys)
    before = acts_base.state(rig)
    assert presses.act(rig, "defer", PAGE, "--reason", "ask-320", "--by", presses.BY) == 1
    assert "act: refused: the bounds answer this escalation: press it" in capsys.readouterr().err
    assert acts_base.state(rig) == before and not (rig.root / f"turns/{presses.TURN}/handled.json").exists()


def test_us1_s5_a_pass_that_was_reached_without_its_judge_is_still_a_pass(rig, monkeypatch, capsys):
    # FR-002's two cases stand side by side: a loop that a judge's outage does not block records PASS with the flag.
    tabled(rig, monkeypatch, (None, HOUR, [("PASS", 1)]))
    goes_through(rig, capsys)


@pytest.mark.parametrize("row", LEFT_TO_BRYAN.values(), ids=LEFT_TO_BRYAN)
def test_us1_s6_every_other_page_is_left_to_bryan(rig, monkeypatch, capsys, row):
    tabled(rig, monkeypatch, row)
    is_left(rig, capsys)
    rig.runner.calls.clear()
    is_deferred(rig, capsys)


# --- US1-S7: answers that do not count -----------------------------------------------------------------------------

@pytest.mark.parametrize("earlier", [
    {"epic": "another-epic"}, {"story": "us2"}, {"resolution": "KILL"}, {"resolution": "EXPIRED"}, {"at": BEFORE},
], ids=["another-epic", "another-story", "killed", "expired", "an-earlier-run"])
def test_us1_s7_other_answers_do_not_count(rig, monkeypatch, capsys, earlier):
    started(rig)
    page(rig, "KILL")
    answered(rig, **earlier)
    result(rig, FAILED, later(RETRIED, minutes=50))
    presses.enter(rig, monkeypatch, "ergane")
    goes_through(rig, capsys)
    if "at" not in earlier:
        start_was_not_read(rig)  # there is no RETRY of this story to date


# --- US1-S8: a start that cannot be read ---------------------------------------------------------------------------

@pytest.mark.parametrize("answer", [
    OSError("no temporal"), "not JSON", "[]", "{}", '{"workflowExecutionInfo": null}',
    '{"workflowExecutionInfo": {"startTime": null}}', '{"workflowExecutionInfo": {"startTime": "yesterday"}}',
    '{"workflowExecutionInfo": {"startTime": "2026-12-24T12:00:00"}}',
], ids=["fails", "not-json", "a-list", "no-info", "null-info", "null", "no-timestamp", "no-zone"])
def test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred(rig, monkeypatch, capsys, answer):
    spent(rig, monkeypatch)
    rig.runner.responses["query"] = answer
    is_left(rig, capsys, CANNOT_TELL)
    rig.runner.calls.clear()
    is_deferred(rig, capsys)


@pytest.mark.parametrize("table,column", [("escalations", "resolved_at"), ("verification_results", "finished_at")])
def test_us1_s8_a_stored_time_that_is_no_timestamp_refuses_too(rig, monkeypatch, capsys, table, column):
    spent(rig, monkeypatch)
    acts_base.sql(rig.store, f"UPDATE {table} SET {column} = 'x' WHERE {column} IS NOT NULL")
    is_left(rig, capsys, CANNOT_TELL)
    rig.runner.calls.clear()
    is_deferred(rig, capsys)


# --- US1-S9: a page that offers only KILL --------------------------------------------------------------------------

def test_us1_s9_a_kill_only_page_is_pressed_and_the_epics_start_is_not_read(rig, monkeypatch, capsys):
    spent(rig, monkeypatch, retries=3)
    page(rig, "KILL", offered=("KILL",))
    goes_through(rig, capsys, "KILL")
    start_was_not_read(rig)


# --- US1-S10: the two documents ------------------------------------------------------------------------------------

TURN = ("then the `press` command with `RETRY` if it is offered, else with `KILL`. If act.py says the page is Bryan's, "
        "do not press `KILL`: record an ask, run the `defer` command with the ask id as its reason, and stop. "
        "- For a question near expiry,")
README = (
    "Whatever the bounds allow, a story gets one RETRY from `act.py press` in each run of its epic, and a RETRY that a "
    "person pressed counts. It gets another one only while it waits for something outside itself. Either its newest "
    "attempt waits for a judge that is down, or that attempt passed, the page would end the story if nobody answered, "
    "and the page came at least ten minutes after the last RETRY. On any other page the turn records an ask and "
    "defers, and the page stays open for Bryan until it expires.")


def test_us1_s10_turn_md_leaves_the_page_and_stays_within_6000_characters(started_turn):  # noqa: F811
    turn_rig, directory = started_turn
    template = (acts_base.REPO / "operator/turn.md").read_text(encoding="utf-8")
    assert TURN in " ".join(template.split())
    assert TURN in " ".join((directory / "turn.md").read_text(encoding="utf-8").split())
    assert len(told.render(template, turn_rig, tree="/" + "t" * 127)) <= 6000  # a 128-character tree path


def test_us1_s10_readme_states_the_rule_in_its_own_paragraph():
    text = (acts_base.REPO / "operator/README.md").read_text(encoding="utf-8")
    turns = text.split("## Turns\n", 1)[1].split("\n## ", 1)[0]
    paragraphs = [" ".join(paragraph.split()) for paragraph in turns.split("\n\n")]
    assert README in paragraphs
    assert paragraphs[paragraphs.index(README) - 1].endswith("not only that its denied ones are blocked.")

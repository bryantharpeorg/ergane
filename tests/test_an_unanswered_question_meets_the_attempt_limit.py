"""A question nobody answers is a failed attempt, limit included (008 FR-004).

An expired question was charged, but the loop went straight back to dispatch
without asking the ladder. A builder that asked again was therefore sent out past
its node's attempt limit for as long as nobody answered, and each question stops
the whole epic for up to eight hours. The next attempt was also handed the prompt
the last one had, so nothing told it that asking had already been tried.

Held here: the expiry is decided by the ladder exactly as a failed attempt is, the
next prompt says what was asked and that nobody answered, an answered question
still costs nothing, and a history recorded before the change still replays.
"""

from __future__ import annotations

import re
from typing import Any, Collection

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import AGENT_LAUNCH_FAILED
from factory.activities.notify_activities import QUESTION_TIMEOUT_S
from factory.notify.messages import UnansweredAttempt, render_history
from factory.verify.models import OverallVerdict
from factory.workgraph import workflow as wm
from factory.workgraph.models import AdapterResult, AttemptContext, EpicState, NodeState
from factory.workgraph.prompt import OperatorAnswer, build_attempt_prompt
from tests.test_interpreter import (
    ANSWER_HEADING, ANSWER_TEXT, EPIC_ID, PLAN_TEXT, SPEC_TEXT, TASKS_TEXT, Attempt,
    ScriptedWorld, env, failing, judge_pass, judge_retry, make_node, one_node,  # noqa: F401
    passing, run_epic, scored,
)
from tests.test_142_us4_escalation_elapsed import make_result

PATCH = "expired-question-asks-the-ladder-v1"
UNANSWERED_HEADING = "## A question nobody answered"
#: The default ladder: three ordinary attempts and one debugger cycle.
LADDER = ["implementer", "implementer", "implementer", "debugger"]
#: Where an asking builder gives up asking, so that a loop with no limit ends and
#: fails its assertion rather than running until the suite's own timeout.
GIVES_UP = 9


def question(attempt: int) -> str:
    return f"Question of attempt {attempt}: may `src/calc.py` change its return type?"


class Asking(ScriptedWorld):
    """`us1` ends each attempt in `asks` with a question; `no_launch` never starts."""

    def __init__(self, attempts: dict[str, list[Attempt]], *, asks: Collection[int],
                 no_launch: Collection[int] = (), **kwargs: Any) -> None:
        super().__init__(attempts, **kwargs)
        self.asks = asks
        self.no_launch = no_launch
        self.launches: list[AttemptContext] = []

    def activities(self) -> list[Any]:
        functions = {activity._Definition.must_from_callable(fn).name: fn
                     for fn in super().activities()}
        original = functions["run_agent_attempt"]

        @activity.defn(name="run_agent_attempt")
        async def run_agent_attempt(context: AttemptContext) -> AdapterResult:
            if context.node_id == "us1":
                self.launches.append(context)
                if context.attempt in self.no_launch:
                    raise ApplicationError("scripted: no agent started",
                                           type=AGENT_LAUNCH_FAILED, non_retryable=True)
                if context.attempt in self.asks:
                    self.question_bodies["us1"] = question(context.attempt)
            return await original(context)

        functions["run_agent_attempt"] = run_agent_attempt
        return list(functions.values())


def asking(env: Any, *, asks: Collection[int], us1: list[Attempt] | None = None,
           **kwargs: Any) -> Asking:
    return Asking({"us1": us1 or [passing()] * (GIVES_UP + 1), "us3": [passing()]},
                  asks=asks, client=env.client, **kwargs)


def personas(script: ScriptedWorld) -> list[str]:
    """Who each of `us1`'s keys was minted for, the judge's aside."""
    return [r.persona for r in script.key_requests
            if r.node_id == "us1" and r.persona != "judge"]


# --- the limit ----------------------------------------------------------------


async def test_a_builder_nobody_answers_stops_at_the_attempt_limit(env) -> None:
    """The ladder's own rungs, its own page, and an ending that closes the node out."""
    script = asking(env, asks=range(1, GIVES_UP))

    status = await run_epic(env, script)

    assert personas(script) == LADDER
    assert len(script.question_requests) == len(script.question_expirations) == len(LADDER)
    node = status.nodes["us1"]
    assert [r.verdict for r in node.history] == [OverallVerdict.FAIL] * len(LADDER)
    assert node.ladder_ordinal == len(LADDER)

    [page] = script.escalation_requests
    assert page.choices == ["RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC"]
    assert "debugger_cycles = 1" in page.exhausted_bound
    # Nobody pressed anything either, so the page's own hour ends the node, and it
    # ends like any other: worktree swept, nothing parked, the rest of the epic run.
    assert node.state == NodeState.KILLED
    assert not node.awaiting_operator
    assert [r.node_id for r in script.removals if r.node_id == "us1"] == ["us1"]
    assert status.epic_state != EpicState.PAUSED
    assert "us3" in script.dispatched


async def test_the_expiry_takes_the_rungs_a_failed_gate_takes(env) -> None:
    """One ladder: where on it a question expired changes neither rung nor page."""
    failed = ScriptedWorld({"us1": [failing(n) for n in range(1, 5)]}, client=env.client)
    await run_epic(env, failed, graph=one_node())
    [reference] = failed.escalation_requests

    for asks in ({1}, {3}, {4}, {2, 4}):
        script = asking(env, asks=asks, us1=[failing(n) for n in range(1, 5)])
        await run_epic(env, script, graph=one_node(),
                       workflow_id=f"asks-{'-'.join(map(str, sorted(asks)))}")
        assert personas(script) == personas(failed) == LADDER
        [page] = script.escalation_requests
        assert (page.choices, page.exhausted_bound) == (
            reference.choices, reference.exhausted_bound)


async def test_a_press_of_retry_buys_the_attempt_it_offers(env) -> None:
    script = asking(env, asks=range(1, 5), press="RETRY")

    status = await run_epic(env, script, graph=one_node())

    assert len(script.escalation_requests) == 1
    assert personas(script) == [*LADDER, "implementer"]
    assert status.nodes["us1"].state == NodeState.MERGED
    assert question(4) in script.launches[-1].prompt


async def test_the_page_quotes_the_questions_nobody_answered(env) -> None:
    """The operator who was away decides on what was asked, not on a blank history."""
    script = asking(env, asks={1, 3}, us1=[failing(n) for n in range(1, 5)], press="KILL")

    await run_epic(env, script, graph=one_node())

    [page] = script.escalation_requests
    summary = page.history_summary
    order = [summary.index(text) for text in (
        question(1), "Attempt 2 — FAIL", question(3), "Attempt 4 — FAIL")]
    assert order == sorted(order)
    # The workflow's clock, which passed both windows: the span holds every attempt
    # the page lists, not only the two that were graded.
    span = re.search(r"Span across (\d+) attempts: (\d+)h", summary.splitlines()[-1])
    assert span is not None
    assert int(span[1]) == 4
    assert int(span[2]) * 3600 >= 2 * QUESTION_TIMEOUT_S


def test_a_history_of_questions_alone_is_not_reported_as_no_history() -> None:
    assert render_history([], unanswered=[
        UnansweredAttempt(1, "May I?", "2026-08-04T10:00:00Z", "2026-08-04T18:10:00Z"),
        UnansweredAttempt(2, "And now?", "2026-08-04T18:10:05Z", "2026-08-05T02:15:05Z"),
    ]) == (
        "Attempt 1 — FAIL, elapsed 8h 10m 00s, asked this and nobody answered:\nMay I?\n\n"
        "Attempt 2 — FAIL, elapsed 8h 05m 00s, asked this and nobody answered:\nAnd now?\n\n"
        "Span across 2 attempts: 16h 15m 05s, from the first start to the last finish"
    )


@pytest.mark.parametrize(("expired_at", "asked", "span"), [
    ("2026-08-04T18:00:10Z", ", elapsed 8h 00m 05s",
     "\n\nSpan across 2 attempts: 8h 00m 10s, from the first start to the last finish"),
    # 142 FR-012: a stamp nobody can read omits what needs it, and never raises.
    ("not-a-timestamp", "", ""),
], ids=["readable", "unreadable"])
def test_one_question_is_spanned_with_the_graded_attempt_before_it(
        expired_at: str, asked: str, span: str) -> None:
    graded = make_result(1, "2026-08-04T10:00:00Z", "2026-08-04T10:00:02Z")
    question_after = UnansweredAttempt(2, "May I?", "2026-08-04T10:00:05Z", expired_at)
    assert render_history([graded], unanswered=[question_after]) == (
        "Attempt 1 — FAIL, elapsed 2s\n\n"
        f"Attempt 2 — FAIL{asked}, asked this and nobody answered:\nMay I?{span}"
    )


# --- what the next attempt is told --------------------------------------------


async def test_every_later_prompt_says_the_question_went_unanswered(env) -> None:
    script = asking(env, asks={1}, us1=[passing(), failing(2), passing()])

    await run_epic(env, script, graph=one_node())

    first, second, third = [c.prompt for c in script.launches]
    assert UNANSWERED_HEADING not in first
    section = second.split(UNANSWERED_HEADING)[1]
    assert question(1) in section
    assert ANSWER_HEADING not in second
    # Unlike an answer, which one launch carries: the evidence that told the builder
    # to ask is in every later prompt too.
    assert question(1) in third.split(UNANSWERED_HEADING)[1]
    # D-075: only a launch that carries an answer resumes a question for free.
    assert [c.resumes_question for c in script.launches] == [None, None, None]


async def test_the_note_quotes_every_question_until_one_is_answered(env) -> None:
    script = asking(env, asks={1, 2})
    await run_epic(env, script, graph=one_node())
    note = script.launches[2].prompt.split(UNANSWERED_HEADING)[1]
    assert question(1) in note and question(2) in note


async def test_a_launch_that_never_started_leaves_the_note_for_the_next(env) -> None:
    script = asking(env, asks={1}, no_launch={2})

    status = await run_epic(env, script, graph=one_node())

    assert status.nodes["us1"].state == NodeState.MERGED
    assert [UNANSWERED_HEADING in c.prompt for c in script.launches] == [False, True, True]


async def test_the_debugger_is_told_too(env) -> None:
    """The rung changes the persona, so the note cannot assume its reader asked."""
    script = asking(env, asks={3}, us1=[failing(1), failing(2), passing(), passing()])

    await run_epic(env, script, graph=one_node())

    assert personas(script) == LADDER
    assert question(3) in script.launches[-1].prompt


@pytest.mark.parametrize(("failed", "advice"), [
    (scored(judge_retry("Criterion US1-S2 cannot be satisfied by any diff as written.")),
     "do not build another attempt against it: ask under `## OPERATOR QUESTION`"),
    (failing(1), "be made to pass in both, ask under `## OPERATOR QUESTION`"),
], ids=["unsatisfiable-criterion", "failing-gate"])
async def test_the_note_outranks_the_advice_that_led_to_the_question(
        env, failed: Attempt, advice: str) -> None:
    """The factory told the builder to ask, and that evidence is still in the prompt."""
    script = asking(env, asks={2}, us1=[failed, passing(), scored(judge_pass())],
                    scenarios=True)

    await run_epic(env, script, graph=one_node())

    _, told_to_ask, after = [" ".join(c.prompt.split()) for c in script.launches]
    assert advice in told_to_ask
    before_note, note = after.split(UNANSWERED_HEADING)
    assert advice in before_note
    assert advice not in note
    assert "`## OPERATOR QUESTION` about the same thing" in note
    assert "follow this section instead" in note


def test_the_note_quotes_the_question_and_gives_no_permission() -> None:
    body = "May I add a dependency?\n\n```\nuv add left-pad\n```\n"
    prompt = build_attempt_prompt(
        node=make_node("us1", "US1"), epic_id=EPIC_ID, spec_text=SPEC_TEXT,
        plan_text=PLAN_TEXT, tasks_text=TASKS_TEXT,
        operator_answer=OperatorAnswer(question_text=body, answer_text="", unanswered=True),
    )
    section = " ".join(prompt.split(UNANSWERED_HEADING)[1].split())
    # Verbatim, inside a fence longer than any the question holds.
    assert f"````text\n{body}````" in prompt
    assert "counted each attempt that asked as a failed one" in section
    assert "Do not ask it again" in section
    assert "state the assumption" in section
    assert "is not permission" in section
    assert "no change of yours could satisfy" in section
    assert ANSWER_HEADING not in prompt


# --- what an answer still buys -------------------------------------------------


async def test_an_answered_question_still_costs_nothing(env) -> None:
    """Six answered questions, then the whole ladder a node that never asked has."""
    asked = range(1, 7)
    script = asking(env, asks=asked, press="KILL",
                    us1=[*[passing()] * 6, *[failing(n) for n in range(1, 5)]])
    script.question_answer = ANSWER_TEXT

    status = await run_epic(env, script, graph=one_node())

    assert script.question_expirations == []
    assert personas(script) == ["implementer"] * 6 + LADDER
    assert status.nodes["us1"].ladder_ordinal == len(LADDER)
    prompts = [c.prompt for c in script.launches]
    assert not any(UNANSWERED_HEADING in p for p in prompts)
    assert [ANSWER_HEADING in p for p in prompts] == [False] + [True] * 6 + [False] * 3
    [page] = script.escalation_requests
    assert ANSWER_TEXT not in page.history_summary and question(1) not in page.history_summary


# --- histories recorded before the change --------------------------------------


@pytest.mark.parametrize("patched", [True, False])
async def test_histories_replay_on_both_sides_of_the_patch(env, monkeypatch, patched) -> None:
    """The old half runs past the limit, which is what the new code would not do."""
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == PATCH else original(name))
    script = asking(env, asks=range(1, 7), press="KILL")
    status = await run_epic(env, script, graph=one_node())
    node = status.nodes["us1"]
    assert (node.state, node.attempt) == (
        (NodeState.KILLED, len(LADDER)) if patched else (NodeState.MERGED, 7))
    assert any(UNANSWERED_HEADING in c.prompt for c in script.launches) is patched

    history = await script.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)

"""D-132: the fallback a gateway judge declares scores when the primary cannot.

The registry accepted the field, the install interview asked for it, and the
judge's key was issued for it. Nothing ever sent it a diff.
"""

from __future__ import annotations

from dataclasses import replace
import logging

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer

from factory.activities.usage_activities import KEY_ISSUANCE_FAILED, IssueKeyInput
from factory.activities.verify_activities import JUDGE_UNAVAILABLE, RunJudgeInput
from factory.usage.models import KeyLease
from factory.verify.models import JudgeOutcome, OverallVerdict, VerificationConfig
from factory.workgraph import workflow as workflow_module
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import GATEWAY_JUDGE_FALLBACK, EpicWorkflow
from tests.test_interpreter import (  # noqa: F401 - `env` is a fixture
    JUDGE_ALIAS,
    JUDGE_FALLBACK_ALIAS,
    PERSONAS,
    UNREADABLE_FEEDBACK,
    ScriptedWorld,
    env,
    judge_keys,
    judge_pass,
    judge_retry,
    judge_unavailable,
    one_node,
    run_epic,
    scored,
)

CONFIG = VerificationConfig(max_attempts=1, debugger_cycles=0)
OUTAGE = "synthetic: every request to this model was refused"
NO_KEY = "synthetic: the gateway issues no key"


class GatewayWorld(ScriptedWorld):
    """Each model answers for itself; an unavailable one raises, as the activity does.

    `permanent` raises the kind the activity never retries: no key to call with, or
    a judge whose last reply still could not be read (D-130). `keyless` issues no
    key once a judge has been asked, which is a gateway that is down altogether.
    `back_after` is how many pages it takes for every model to pass the work.
    """

    def __init__(self, *, primary, fallback, stop=False, permanent=False, keyless=False,
                 back_after=None, **kwargs):
        super().__init__({"us1": [scored(judge_pass())]}, scenarios=True, **kwargs)
        self.answers = {JUDGE_ALIAS: primary, JUDGE_FALLBACK_ALIAS: fallback}
        self.stop = stop
        self.permanent = permanent
        self.keyless = keyless
        self.back_after = back_after

    def activities(self):
        functions = {activity._Definition.must_from_callable(fn).name: fn
                     for fn in super().activities()}

        @activity.defn(name="run_judge")
        async def score(request: RunJudgeInput):
            self._log("run_judge")
            self.judge_requests.append(request)
            if self.stop:
                await self.handle.signal(EpicWorkflow.kill_epic)
            back = self.back_after is not None and len(self.escalation_requests) >= self.back_after
            answers = [judge_pass()] if back else self.answers[request.model_alias]
            answer = answers[min(request.judge_attempt, len(answers)) - 1]
            if answer.outcome == JudgeOutcome.UNAVAILABLE:
                raise ApplicationError(OUTAGE, type=JUDGE_UNAVAILABLE,
                                       non_retryable=self.permanent)
            return replace(answer, model_alias=request.model_alias,
                           judge_attempt=request.judge_attempt)

        issue_scripted = functions["issue_attempt_key"]

        @activity.defn(name="issue_attempt_key")
        async def issue(request: IssueKeyInput) -> KeyLease:
            if self.keyless and self.judge_requests:
                raise ApplicationError(NO_KEY, type=KEY_ISSUANCE_FAILED)
            return await issue_scripted(request)

        return list(dict(functions, run_judge=score, issue_attempt_key=issue).values())


async def scored_by(env, primary, fallback, press="KILL", **kwargs):  # noqa: F811
    world = GatewayWorld(client=env.client, primary=primary, fallback=fallback,
                         delivered=True, press=press, **kwargs)
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True, config=CONFIG)
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())
    return world, status.nodes["us1"]


def models_asked(world):
    """Each scoring job's model once, however often its activity was retried."""
    jobs = dict.fromkeys((r.scoring_job_id, r.model_alias) for r in world.judge_requests)
    return [model for _, model in jobs]


async def test_the_declared_fallback_scores_when_the_primary_is_unavailable(env, caplog):  # noqa: F811
    with caplog.at_level(logging.WARNING, logger="temporalio.workflow"):
        world, node = await scored_by(env, [judge_unavailable()], [judge_pass()])

    assert node.state == NodeState.PASSED
    assert models_asked(world) == [JUDGE_ALIAS, JUDGE_FALLBACK_ALIAS]
    first, second = judge_keys(world)
    assert second.models == [JUDGE_FALLBACK_ALIAS]
    assert second.invocation_id == first.invocation_id + ":fallback"
    assert second.scoring_job_id == first.scoring_job_id + ":fallback"
    assert not world._live_aliases

    result, = world.records
    assert result.verdict == OverallVerdict.PASS and not result.judge_unavailable
    assert result.judge.model_alias == JUDGE_FALLBACK_ALIAS
    assert result.judge.fallback_reason == (
        f"litellm-chat-completions {JUDGE_ALIAS} unavailable: {OUTAGE}")
    note = f"judge fallback: attempt 1 scored on the gateway by {JUDGE_FALLBACK_ALIAS}; "
    assert node.attempt_note.startswith(note) and OUTAGE in node.attempt_note
    assert any(record.levelno == logging.WARNING and record.getMessage().startswith(note)
               for record in caplog.records)
    assert not world.escalation_requests


async def test_an_attempt_neither_model_can_score_is_held_for_the_operator(env):  # noqa: F811
    world, node = await scored_by(env, [judge_unavailable()], [judge_unavailable()])

    assert node.state == NodeState.KILLED
    assert models_asked(world) == [JUDGE_ALIAS, JUDGE_FALLBACK_ALIAS]
    page, = world.escalation_requests
    assert f"the judge ({JUDGE_FALLBACK_ALIAS}) could not score" in page.history_summary
    assert f"{JUDGE_ALIAS} unavailable: {OUTAGE}" in page.history_summary
    assert all(r.verdict == OverallVerdict.FAIL and r.judge_unavailable for r in world.records)
    assert f"was not scored on the gateway by {JUDGE_FALLBACK_ALIAS} either" in node.attempt_note


async def test_a_gateway_that_issues_no_second_key_holds_the_story_too(env):  # noqa: F811
    """The whole gateway being down is the likeliest outage. Raised, the refused key
    ended the story with nobody asked, where a judge with no fallback is held."""
    world, node = await scored_by(env, [judge_unavailable()], [judge_pass()], keyless=True)

    assert node.state == NodeState.KILLED
    assert models_asked(world) == [JUDGE_ALIAS]
    page, = world.escalation_requests
    assert f"the judge ({JUDGE_ALIAS}) could not score" in page.history_summary
    assert OUTAGE in page.history_summary and NO_KEY in page.history_summary
    assert JUDGE_FALLBACK_ALIAS in page.history_summary
    assert len(world.records) == 2
    assert all(r.verdict == OverallVerdict.FAIL and r.judge_unavailable for r in world.records)
    assert all(r.judge.fallback_reason is None for r in world.records)
    assert "salvage_worktree" in world.sequence("us1")
    assert not world._live_aliases


async def test_a_fallback_that_names_the_judge_itself_is_none(env, monkeypatch):  # noqa: F811
    """The install interview offers the judge's own model where it finds no other."""
    monkeypatch.setitem(PERSONAS, "judge", replace(PERSONAS["judge"], fallback=JUDGE_ALIAS))

    world, node = await scored_by(env, [judge_unavailable()], [judge_pass()])

    assert node.state == NodeState.KILLED
    assert len(judge_keys(world)) == 1
    assert len(world.escalation_requests) == 1
    assert GATEWAY_JUDGE_FALLBACK not in (await world.handle.fetch_history()).to_json()


async def test_a_held_storys_note_does_not_grow_with_each_re_score(env):  # noqa: F811
    world, node = await scored_by(env, [judge_unavailable()], [judge_unavailable()],
                                  press="RETRY", back_after=3)

    assert node.state == NodeState.PASSED
    assert len(world.escalation_requests) == 3
    # Both models were asked before each page, and the first alone after the last.
    assert len(judge_keys(world)) == 7
    assert node.attempt_note.count("judge fallback:") == 1


@pytest.mark.parametrize("primary", [
    pytest.param([judge_retry()], id="it-objected"),
    pytest.param([replace(judge_retry(), outcome=JudgeOutcome.FAIL)], id="it-failed-the-work"),
    pytest.param([judge_retry(UNREADABLE_FEEDBACK, findings=False), judge_unavailable()],
                 id="it-went-away-on-a-re-ask"),
])
async def test_a_primary_that_answered_is_never_second_guessed(env, primary):  # noqa: F811
    world, node = await scored_by(env, primary, [judge_pass()])

    assert node.state == NodeState.KILLED
    assert set(models_asked(world)) == {JUDGE_ALIAS}
    assert len(judge_keys(world)) == 1


async def test_a_reply_nobody_could_read_starts_no_fallback(env):  # noqa: F811
    """D-130 keeps this rule, and with no re-asks the first reply is the last."""
    world, node = await scored_by(env, [judge_unavailable()], [judge_pass()], permanent=True)

    assert node.state == NodeState.KILLED
    assert models_asked(world) == [JUDGE_ALIAS]
    assert "judge fallback" not in (node.attempt_note or "")


async def test_an_epic_stop_runs_no_fallback(env):  # noqa: F811
    world, node = await scored_by(env, [judge_unavailable()], [judge_pass()], stop=True)

    assert node.state == NodeState.KILLED
    assert models_asked(world) == [JUDGE_ALIAS]


async def test_a_judge_that_declares_none_is_held_as_before(env, monkeypatch):  # noqa: F811
    monkeypatch.setitem(PERSONAS, "judge", replace(PERSONAS["judge"], fallback=None))

    world, node = await scored_by(env, [judge_unavailable()], [judge_pass()])

    assert node.state == NodeState.KILLED
    assert models_asked(world) == [JUDGE_ALIAS]
    assert len(world.escalation_requests) == 1


async def test_a_history_recorded_before_the_fallback_still_replays(env, monkeypatch):  # noqa: F811
    """The world an older worker left: a primary outage that went straight to a hold."""
    with monkeypatch.context() as older:
        original = workflow_module.workflow.patched
        older.setattr(workflow_module.workflow, "patched",
                      lambda name: name != GATEWAY_JUDGE_FALLBACK and original(name))
        world = GatewayWorld(client=env.client, primary=[judge_unavailable()],
                             fallback=[judge_pass()], delivered=True, press="KILL")
        status = await run_epic(env, world, graph=one_node(), halt_after_pass=True, config=CONFIG)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert models_asked(world) == [JUDGE_ALIAS]
    history = await world.handle.fetch_history()

    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)


async def test_an_epic_whose_judge_always_answers_records_no_marker(env):  # noqa: F811
    """The marker is read only where the fallback is reachable, so every running
    epic whose judge has answered keeps the choice open."""
    world, node = await scored_by(env, [judge_pass()], [judge_pass()])

    assert node.state == NodeState.PASSED
    history = await world.handle.fetch_history()
    assert GATEWAY_JUDGE_FALLBACK not in history.to_json()

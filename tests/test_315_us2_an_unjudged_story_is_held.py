"""315 US2: an outage holds the existing work until a judge can score it."""

import asyncio
from dataclasses import asdict, replace
import json
import re

import pytest
from temporalio import activity
from temporalio.client import WorkflowExecutionStatus
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer

from factory.activities import verify_activities
from factory.activities.notify_activities import SendEscalationInput, SentEscalation
from factory.activities.usage_activities import IssueKeyInput
from factory.activities.verify_activities import JUDGE_UNAVAILABLE, RunJudgeInput
from factory.cli.nouns.build import nodes_awaiting_operator, render_status
from factory.notify.messages import resolution_notice
from factory.verify.store import EXPIRED
from factory.notify.service import SIGNAL_NAME, _ANSWER_EXPIRED
from factory.verify.models import (
    EscalationChoice, EscalationRecord, JudgeOutcome, OverallVerdict,
    VerificationConfig, VerificationForm, compose_result,
)
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.workflow import EpicWorkflow
from tests.test_288_us3_a_subscription_judge_falls_back_loudly import registry
from tests.test_attestation_judge_history import FakeJudgeProxy
from tests.test_interpreter import (
    PERSONAS, ScriptedWorld, env, gate_pass, judge_keys, judge_pass, judge_retry,
    judge_unavailable, make_graph, make_node, one_node, run_epic, scored,
    scored_world, start_epic, wait_for_status, wrote_something,
)
from tests.test_landing_poller_failure_is_visible import bounded
from tests.test_subscription_judge_workflow import SubscriptionWorld


REASON = "synthetic judge service cannot score this diff"
CONFIG = VerificationConfig(max_attempts=1, debugger_cycles=0, escalation_timeout_s=7)
CHOICES = {"RETRY", "KILL", "PAUSE_EPIC", "KILL_EPIC"}


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(tmp_path / "personas.yaml"))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(tmp_path / "scoring.db"))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    # The hold is what is left when no model can score, so this judge has no other.
    monkeypatch.setitem(PERSONAS, "judge", replace(PERSONAS["judge"], fallback=None))


class RecoveringWorld(ScriptedWorld):
    """Script outages by invocation; sample one press, not two, per page."""

    def __init__(self, *args, recovers_at=1, presses=None, stop_during_score=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.recovers_at = recovers_at
        self.presses = iter(presses) if presses is not None else None
        self.stop_during_score = stop_during_score
        self.key_times = []
        self.scoring_inputs = []

    def activities(self):
        original = {activity._Definition.must_from_callable(fn).name: fn
                    for fn in super().activities()}

        @activity.defn(name="issue_attempt_key")
        async def issue(request: IssueKeyInput):
            self.key_times.append((request, activity.info().scheduled_time))
            lease = await original["issue_attempt_key"](request)
            return replace(lease, scoring_job_id=request.scoring_job_id) if request.persona == "judge" else lease

        @activity.defn(name="run_judge")
        async def score(request: RunJudgeInput):
            node_id = request.invocation_id.split(":")[1]
            attempt = int(request.invocation_id.split(":")[4])
            self._log("run_judge", node_id)
            self.judge_requests.append(request)
            self.scoring_inputs.append(request)
            if self.stop_during_score:
                await self.handle.signal(EpicWorkflow.kill_epic)
            match = re.search(r":rescore(\d+)", request.invocation_id)
            rescore = int(match[1]) if match else 0
            if node_id == "us1" and (rescore < self.recovers_at or self.stop_during_score):
                raise ApplicationError(f"{REASON} (score {rescore})", type=JUDGE_UNAVAILABLE)
            # The script supplies a scored answer after recovery, even with an
            # independent node running concurrently (no shared current-node read).
            verdict = self._script[node_id][attempt - 1].judge[-1]
            return replace(verdict, model_alias=request.model_alias)

        @activity.defn(name="send_escalation")
        async def send(request: SendEscalationInput):
            self._log("send_escalation", request.node_id)
            self.escalation_requests.append(request)
            escalation_id = request.escalation_id or f"{len(self.escalation_requests):012x}"
            self.escalation_ids.append(escalation_id)
            press = next(self.presses, None) if self.presses is not None else self._press
            if self._delivered and press is not None:
                await self._client.get_workflow_handle(request.workflow_id).signal(
                    SIGNAL_NAME, args=[escalation_id, press],
                )
            return SentEscalation(escalation_id=escalation_id, delivered=self._delivered,
                                  expires_at="2026-08-05T10:30:00Z")

        return list(dict(original, issue_attempt_key=issue, run_judge=score,
                         send_escalation=send).values())


def world_for(env, **kwargs):
    return RecoveringWorld({"us1": [scored(judge_pass())]}, client=env.client,
                           scenarios=True, **kwargs)


def no_landing(world):
    assert "open_landing_pr" not in world.calls


def assert_closed(status, world):
    assert status.nodes["us1"].state == NodeState.KILLED
    no_landing(world)
    assert len([t for t in world.teardowns if t.lease.persona == "implementer"]) == 1
    note = status.nodes["us1"].attempt_note
    assert "did not land" in note and "re-scores" not in note


async def test_outage_records_before_one_page_and_renders_the_hold(env):
    world = world_for(env)
    async with start_epic(env, world, graph=one_node(), config=CONFIG) as handle:
        try:
            status = await wait_for_status(handle, lambda s: "us1" in s.nodes and s.nodes["us1"].awaiting_operator
                                           and len(world.escalation_requests) == 1,
                                           what="the judge hold page", timeout=10)
            page, = world.escalation_requests
            assert set(page.choices) == CHOICES
            assert len(page.choices) == 4 and page.default_choice == EscalationChoice.RETRY
            for text in ("us1", "attempt 1", judge_keys(world)[0].models[0], REASON):
                assert text in page.history_summary
            assert "spends no attempt" in page.history_summary
            result, = world.records
            assert result.verdict == OverallVerdict.FAIL and result.judge_unavailable
            assert world.calls.index("record_verification") < world.calls.index("send_escalation")
            no_landing(world)
            note = status.nodes["us1"].attempt_note
            assert "held" in note and REASON in note and "re-scored 0 times" in note
            document = json.loads(json.dumps(asdict(status)))
            rendered = render_status(one_node().epic_id, document, "RUNNING")
            assert REASON in rendered and "held" in rendered
            assert nodes_awaiting_operator(document) == ("us1",)
            assert all(h.verdict != OverallVerdict.PASS for h in status.nodes["us1"].history)
        finally:
            await handle.signal(EpicWorkflow.kill_epic)
            stopped = await bounded(handle.result())
        assert_closed(stopped, world)
    assert world.escalation_ids[0] not in world.expirations
    page = await env.client.get_workflow_handle(world.escalation_ids[0]).describe()
    assert page.status == WorkflowExecutionStatus.CANCELED


async def test_retry_scores_the_same_diff_with_a_new_job_without_rebuilding(env):
    world = world_for(env, press="RETRY")
    status = await bounded(run_epic(env, world, graph=one_node(), config=CONFIG))
    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED and node.attempt == node.ladder_ordinal == 1
    assert len(world.attempts) == len(world.gate_requests) == len(world.output_requests) == 1
    first, second = judge_keys(world)
    assert first.invocation_id.endswith(":score:1")
    assert second.invocation_id == first.invocation_id + ":rescore1"
    assert second.scoring_job_id == first.scoring_job_id + ":rescore1"
    assert second.transition_reason == "judge re-scoring job"
    assert len(world.records) == 2
    failed, passed = world.records
    assert failed.verdict == OverallVerdict.FAIL and failed.judge_unavailable
    assert passed.verdict == OverallVerdict.PASS and not passed.judge_unavailable
    assert passed.judge.outcome == JudgeOutcome.PASS
    assert failed.attempt == passed.attempt == 1 and failed.dispatch == passed.dispatch
    initial, final = world.scoring_inputs[0], world.scoring_inputs[-1]
    assert initial.diff_text == final.diff_text
    assert initial.scoring_job_id == first.scoring_job_id
    assert final.scoring_job_id == second.scoring_job_id
    assert initial.tested_revision == final.tested_revision
    assert initial.prior_feedback == final.prior_feedback
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())


async def test_retry_during_an_outage_pages_again_then_kill_ends_it(env):
    world = world_for(env, recovers_at=99, presses=["RETRY", "KILL"])
    status = await bounded(run_epic(env, world, graph=one_node(), config=CONFIG))
    assert_closed(status, world)
    assert len(world.escalation_requests) == 2
    assert all(p.node_id == "us1" for p in world.escalation_requests)
    assert judge_keys(world)[1].invocation_id.endswith(":rescore1")
    assert len(world.attempts) == 1
    assert all(r.verdict == OverallVerdict.FAIL and r.judge_unavailable for r in world.records)


@pytest.mark.parametrize("answer", ["KILL", "KILL_EPIC", "STALE_ANSWER"])
async def test_an_ending_answer_never_lands_or_pages_again(env, answer):
    # A stale store result exercises refusal independently of signal validation.
    world = world_for(env, press=answer if answer != "STALE_ANSWER" else None,
                      delivered=True, expiry_state=answer)
    status = await bounded(run_epic(env, world, graph=one_node(), config=CONFIG))
    assert_closed(status, world)
    assert len(world.escalation_requests) == 1
    assert len(world.records) == 2
    assert world.records[-1].verdict == OverallVerdict.FAIL and world.records[-1].judge_unavailable
    if answer == "STALE_ANSWER":
        assert answer in status.nodes["us1"].terminal_reason
        assert "never offered" in status.nodes["us1"].terminal_reason
    elif answer == "KILL_EPIC":
        assert status.epic_state == EpicState.KILLED


async def test_undelivered_retry_waits_while_an_independent_node_lands(env):
    world = RecoveringWorld({"us1": [scored(judge_pass())],
                             "us2": [scored(judge_pass(story_key="US2"))]},
                            client=env.client, scenarios=True, delivered=False)
    graph = make_graph([make_node("us1", "US1"), make_node("us2", "US2")])
    config = replace(CONFIG, escalation_timeout_s=120)
    status = await bounded(run_epic(env, world, graph=graph, config=config, max_concurrent_nodes=2))
    assert all(n.state == NodeState.MERGED for n in status.nodes.values())
    page, = world.escalation_requests
    assert page.node_id == "us1"
    keys = [(key, time) for key, time in world.key_times
            if key.persona == "judge" and key.node_id == "us1"]
    assert len(keys) == 2
    assert (keys[1][1] - keys[0][1]).total_seconds() >= config.escalation_timeout_s
    sequence = world.node_calls
    independent = sequence.index(("us2", "poll_landing"))
    rescoring = [i for i, call in enumerate(sequence) if call == ("us1", "issue_attempt_key:judge")][1]
    assert independent < rescoring


@pytest.mark.parametrize("agent", ["codex", "claude-code"])
async def test_subscription_outage_holds_without_another_builder(env, tmp_path, monkeypatch, agent):
    from tests.test_288_us3_a_subscription_judge_falls_back_loudly import unavailable_scorer
    unavailable_scorer(tmp_path, monkeypatch, agent)
    registry(tmp_path, monkeypatch, agent=agent, fallback=None)
    world = SubscriptionWorld({"us1": [scored(judge_pass())]}, client=env.client,
                              scenarios=True, delivered=True, press="KILL")
    status = await bounded(run_epic(env, world, graph=one_node(), config=CONFIG))
    assert_closed(status, world)
    assert len(world.escalation_requests) == len(world.attempts) == 1
    assert world.escalation_requests[0].default_choice == EscalationChoice.RETRY


@pytest.mark.parametrize("answer", ["PASS", "FAIL"])
async def test_an_answered_judge_keeps_the_existing_ladder(env, answer):
    verdict = judge_pass() if answer == "PASS" else replace(judge_retry(), outcome=JudgeOutcome.FAIL)
    world = scored_world(scored(verdict), scored(verdict), client=env.client, press="KILL")
    config = replace(CONFIG, max_attempts=2)
    status = await bounded(run_epic(env, world, graph=one_node(), config=config))
    assert status.nodes["us1"].state == (NodeState.MERGED if answer == "PASS" else NodeState.KILLED)
    assert len(world.judge_requests) == (1 if answer == "PASS" else 2)
    assert len(world.escalation_requests) == (0 if answer == "PASS" else 1)
    assert all("could not score" not in p.history_summary for p in world.escalation_requests)
    assert all(not r.judge_unavailable for r in world.records)


async def test_stop_during_unavailable_scoring_never_raises_a_hold(env):
    world = world_for(env, stop_during_score=True)
    status = await bounded(run_epic(env, world, graph=one_node(), config=CONFIG))
    assert status.nodes["us1"].state == NodeState.KILLED
    assert not world.escalation_requests
    no_landing(world)
    assert len([t for t in world.teardowns if t.lease.persona == "implementer"]) == 1
    note = status.nodes["us1"].attempt_note
    assert "did not land" in note and "re-scores" not in note


async def paused_status(env, handle, *, pages=None, world=None):
    async def advance():
        while True:
            status = await handle.query(EpicWorkflow.epic_status)
            if status.epic_state == EpicState.PAUSED and (
                    pages is None or len(world.escalation_requests) == pages):
                return status
            await env.sleep(1)
    return await bounded(advance())


async def finish_with_finite_time(env, result):
    async def advance():
        while not result.done():
            await env.sleep(1)
        return await result
    return await bounded(advance())


async def test_stop_closes_the_builder_bracket_while_a_hold_is_paused(env):
    world = world_for(env, recovers_at=99, presses=["PAUSE_EPIC"])
    # An untimed pause must stay observable instead of auto-skipping to the
    # test server's ten-year execution timeout. The result still runs in a task.
    with env.auto_time_skipping_disabled():
        async with start_epic(env, world, graph=one_node(), config=CONFIG) as handle:
            result = asyncio.create_task(handle.result())
            try:
                await paused_status(env, handle)
                await handle.signal(EpicWorkflow.kill_epic)
                status = await finish_with_finite_time(env, result)
                assert_closed(status, world)
            finally:
                result.cancel()

def test_expiry_notices_name_the_recorded_default_and_the_stale_reply_claims_no_kill():
    record = EscalationRecord(escalation_id="page", workflow_id="workflow", epic_id="epic",
                              node_id="us1", choices=list(EscalationChoice), history_summary="held",
                              sent_at="start", expires_at="end", default_choice=EscalationChoice.RETRY)
    assert "default: RETRY" in resolution_notice(record, EXPIRED)
    assert "default: KILL" in resolution_notice(replace(record, default_choice=None), EXPIRED)
    assert _ANSWER_EXPIRED.startswith("Stale press")
    assert "default was applied" in _ANSWER_EXPIRED and "killed" not in _ANSWER_EXPIRED


def test_compose_only_blocks_unavailable_when_the_caller_requests_it():
    kwargs = dict(epic_id="epic", node_id="us1", attempt=1, form=VerificationForm.PHASE,
                  gate_results=[gate_pass()], output_check=wrote_something(), judge=judge_unavailable(),
                  criteria_sha256="fingerprint", spec_ref="spec:US1", started_at="start", finished_at="end")
    blocked = compose_result(**kwargs, judge_unavailable_blocks=True)
    legacy = compose_result(**kwargs)
    assert blocked.verdict == OverallVerdict.FAIL and blocked.judge_unavailable
    assert legacy.verdict == OverallVerdict.PASS and legacy.judge_unavailable


async def test_silence_rescores_three_times_then_pauses_until_resume(env):
    world = world_for(env, recovers_at=4)
    # An untimed pause must stay observable instead of auto-skipping to the
    # test server's ten-year execution timeout. The result still runs in a task.
    with env.auto_time_skipping_disabled():
        async with start_epic(env, world, graph=one_node(), config=CONFIG) as handle:
            result = asyncio.create_task(handle.result())
            try:
                status = await paused_status(env, handle)
                assert [p.default_choice for p in world.escalation_requests] == [
                    EscalationChoice.RETRY, EscalationChoice.RETRY, EscalationChoice.RETRY,
                    EscalationChoice.PAUSE_EPIC,
                ]
                assert "limit of 3 re-scores" in world.escalation_requests[-1].history_summary
                keys = judge_keys(world)
                assert len(keys) == 4
                for n, key in enumerate(keys[1:], 1):
                    assert key.invocation_id.endswith(f":rescore{n}")
                note = status.nodes["us1"].attempt_note
                assert "epic is paused" in note and "re-scores this attempt" in note
                assert note.count("judge unavailable:") == 1
                assert "(score 3)" in note
                assert len(world.records) == 4
                assert all(r.verdict == OverallVerdict.FAIL and r.judge_unavailable
                           for r in world.records)
                no_landing(world)
                await handle.signal(EpicWorkflow.resume_epic)
                status = await finish_with_finite_time(env, result)
                assert status.nodes["us1"].state == NodeState.MERGED
                assert status.nodes["us1"].attempt == status.nodes["us1"].ladder_ordinal == 1
                assert len(world.attempts) == 1
                assert judge_keys(world)[-1].invocation_id.endswith(":rescore4")
            finally:
                result.cancel()


async def test_retry_pressed_at_the_cap_still_rescores_and_next_page_keeps_the_cap(env):
    world = world_for(env, recovers_at=99, presses=[None, None, None, "RETRY", "KILL"])
    status = await bounded(run_epic(env, world, graph=one_node(), config=CONFIG))
    assert_closed(status, world)
    assert [p.default_choice for p in world.escalation_requests] == [
        EscalationChoice.RETRY, EscalationChoice.RETRY, EscalationChoice.RETRY,
        EscalationChoice.PAUSE_EPIC, EscalationChoice.PAUSE_EPIC,
    ]
    assert judge_keys(world)[-1].invocation_id.endswith(":rescore4")


async def test_a_pressed_pause_keeps_the_attempt_for_resume(env):
    world = world_for(env, presses=["PAUSE_EPIC"])
    # An untimed pause must stay observable instead of auto-skipping to the
    # test server's ten-year execution timeout. The result still runs in a task.
    with env.auto_time_skipping_disabled():
        async with start_epic(env, world, graph=one_node(), config=CONFIG) as handle:
            result = asyncio.create_task(handle.result())
            try:
                await paused_status(env, handle)
                assert len(world.escalation_requests) == len(judge_keys(world)) == 1
                await handle.signal(EpicWorkflow.resume_epic)
                status = await finish_with_finite_time(env, result)
                assert status.nodes["us1"].state == NodeState.MERGED
                assert judge_keys(world)[-1].invocation_id.endswith(":rescore1")
                assert len(world.attempts) == 1
            finally:
                result.cancel()


async def test_resume_during_an_outage_pages_and_pauses_again_without_ending_the_node(env):
    world = world_for(env, recovers_at=5)
    # An untimed pause must stay observable instead of auto-skipping to the
    # test server's ten-year execution timeout. The result still runs in a task.
    with env.auto_time_skipping_disabled():
        async with start_epic(env, world, graph=one_node(), config=CONFIG) as handle:
            result = asyncio.create_task(handle.result())
            try:
                await paused_status(env, handle)
                await handle.signal(EpicWorkflow.resume_epic)
                status = await paused_status(env, handle, pages=5, world=world)
                assert world.escalation_requests[-1].default_choice == EscalationChoice.PAUSE_EPIC
                assert judge_keys(world)[-1].invocation_id.endswith(":rescore4")
                assert status.nodes["us1"].state == NodeState.VERIFYING
                no_landing(world)
                await handle.signal(EpicWorkflow.resume_epic)
                status = await finish_with_finite_time(env, result)
                assert status.nodes["us1"].state == NodeState.MERGED
                assert judge_keys(world)[-1].invocation_id.endswith(":rescore5")
                assert len(world.attempts) == 1
            finally:
                result.cancel()


async def test_pre_marker_history_keeps_the_legacy_outage_verdict_and_replays(env, monkeypatch):
    from factory.workgraph import workflow as module
    original = module.workflow.patched
    with monkeypatch.context() as patch:
        patch.setattr(module.workflow, "patched", lambda name: (
            False if name == "judge-outage-holds-the-attempt" else original(name)
        ))
        world = world_for(env, recovers_at=99)
        status = await bounded(run_epic(env, world, graph=one_node(), config=CONFIG))
    assert status.nodes["us1"].state == NodeState.MERGED
    row, = world.records
    assert row.verdict == OverallVerdict.PASS and row.judge_unavailable
    assert not world.escalation_requests
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())


@pytest.mark.parametrize("holds", [True, False])
async def test_an_unreadable_judge_never_lands_a_story_whether_or_not_the_run_can_hold(
    env, monkeypatch, holds,
):
    """The real scorer over a judge that never answers in JSON (D-130). A run
    begun before the hold passes an unavailable judge on its gates, so there the
    scorer has to keep the FAIL it gave before."""
    from factory.workgraph import workflow as module
    proxy = FakeJudgeProxy()
    for _ in range(12):
        proxy.reply("still not JSON")
    monkeypatch.setattr(verify_activities, "judge_transport", lambda: proxy.transport)
    monkeypatch.setattr(verify_activities, "JUDGE_RETRY_BACKOFF_S", 0.0)

    class UnreadableWorld(RecoveringWorld):
        def activities(self):
            found = {activity._Definition.must_from_callable(fn).name: fn
                     for fn in super().activities()}

            @activity.defn(name="run_judge")
            async def score(request: RunJudgeInput):
                self.judge_requests.append(request)
                return await verify_activities.run_judge(replace(
                    request, virtual_key=proxy.virtual_key, proxy_url=proxy.base_url))

            return list(dict(found, run_judge=score).values())

    original = module.workflow.patched
    with monkeypatch.context() as patch:
        if not holds:
            patch.setattr(module.workflow, "patched", lambda name: (
                False if name == "judge-outage-holds-the-attempt" else original(name)))
        world = UnreadableWorld({"us1": [scored(judge_pass())]}, client=env.client,
                                scenarios=True, presses=["KILL"])
        status = await bounded(run_epic(env, world, graph=one_node(), config=CONFIG))

    assert status.nodes["us1"].state == NodeState.KILLED
    no_landing(world)
    assert len(world.judge_requests) == 1 + CONFIG.max_judge_retries
    assert {(row.verdict, row.judge_unavailable, row.judge.outcome) for row in world.records} == {
        (OverallVerdict.FAIL, holds, JudgeOutcome.UNAVAILABLE if holds else JudgeOutcome.FAIL)
    }
    assert "could not be read" in world.records[-1].judge.feedback
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())

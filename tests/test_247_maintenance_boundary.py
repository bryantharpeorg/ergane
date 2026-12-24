"""Owned observations through the real forge/parser/classifier/landing boundary."""
from __future__ import annotations

import asyncio
import copy
import json
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from factory.activities.merge_activities import DisableResult
from factory.mergequeue.classify import classify
from factory.mergequeue.gh import GhClient, GhError, GH_REFUSED, GH_NOT_FOUND
from factory.mergequeue.models import Landing, LandingConfig, LandingState, PrSnapshot, QueueOutcome
from factory.workgraph import workflow as wm
from factory.workgraph.models import NodeRecord, NodeState
from tests.fake_gh import FakeGh
from tests.test_interpreter import (
    ScriptedWorld, env, one_node, passing, run_epic, merged_snapshot,
    checks_failed_snapshot, conflict_snapshot,
)

AT = "2026-10-14T10:00:01Z"
START = "2026-10-14T10:00:00Z"
REQUIRED = "test"  # .github/workflows/test.yml's required aggregation job
CONFIG = LandingConfig(poll_interval_s=1, stall_after_s=7200)


def check(conclusion, *, name=REQUIRED, required=True):
    return {"__typename": "CheckRun", "name": name, "conclusion": conclusion,
            "status": "COMPLETED" if conclusion else "IN_PROGRESS", "isRequired": required}


def observation(*checks, conflict=False, base="base"):
    return {"state": "OPEN", "isDraft": False, "autoMergeRequest": None,
            "mergedAt": None, "closedAt": None, "baseRefOid": base,
            "mergeStateStatus": "DIRTY" if conflict else "CLEAN",
            "statusCheckRollup": list(checks)}


def forge(payload, *, response=None):
    """The second read uses actual GraphQL isRequired observations, not a manifest guess."""
    from factory.mergequeue.gh import _REQUIRED_PR_QUERY

    gh = FakeGh()
    raw = copy.deepcopy(payload)
    for entry in raw["statusCheckRollup"]:
        entry.pop("isRequired", None)  # gh pr view omits this GraphQL field
    gh.expect_json("pr", "view", "7", payload=raw)
    pr = {k: v for k, v in payload.items() if k != "statusCheckRollup"}
    pr["commits"] = {"nodes": [{"commit": {"statusCheckRollup": {
        "contexts": {"nodes": payload["statusCheckRollup"],
                     "pageInfo": {"hasNextPage": False}}
    }}}]}
    gh.expect_json("api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
                   "-F", "number=7", "-f", f"query={_REQUIRED_PR_QUERY}",
                   payload=response or {"data": {"repository": {"pullRequest": pr}}})
    gh.expect_json("api", "graphql", payload={"data": {"repository": {"pullRequest": {
        "isInMergeQueue": True,
        "mergeQueueEntry": {"state": "AWAITING_CHECKS"},
        "timelineItems": {"nodes": []},
    }}}})
    return GhClient(repo="/owned/target", runner=gh), gh


@pytest.mark.parametrize("conclusion", ["CANCELLED", "TIMED_OUT", "SKIPPED", "NEUTRAL", "ACTION_REQUIRED", "STARTUP_FAILURE", "STALE"])
async def test_terminal_required_check_is_retained_before_stall(monkeypatch, conclusion):
    # Armed and not yet queued: this check is what keeps the PR out of the queue.
    # Once GitHub reports the PR as queued, the queue decides instead (D-128).
    payload = observation(check(conclusion)) | {"autoMergeRequest": {"enabledAt": START}}
    before = copy.deepcopy(payload)
    client, gh = forge(payload)
    snapshot = replace(client.poll_pr(7), observed_at=AT)
    assert payload == before
    # The third read is where the base branch is now, which the cause turns on.
    assert [c.cwd for c in gh.calls] == ["/owned/target", "/owned/target", "/owned/target"]
    query_args = gh.calls[1].args
    assert "owner={owner}" in query_args and "name={repo}" in query_args
    assert "number=7" in query_args
    assert "isRequired(pullRequestNumber: $number)" in next(a for a in query_args if a.startswith("query="))
    assert snapshot.failing_required_checks == (REQUIRED,)
    assert [(f.name, f.conclusion) for f in snapshot.required_check_failures] == [(REQUIRED, conclusion)]
    landing = Landing("us1", "factory/owned/us1", pr_number=7, enqueued_at=START,
                      enqueued_base="base", state=LandingState.ENQUEUED)
    assert classify(snapshot, landing, CONFIG, now=AT) == QueueOutcome.CHECKS_FAILED
    record, calls = await poll(monkeypatch, snapshot, landing)
    assert record.state == NodeState.KILLED
    assert record.landing.state == LandingState.KILLED
    assert record.landing.rejection_cause.value == "CHECK_EXECUTION"
    assert record.landing.outcomes[-1].required_check_failures == snapshot.required_check_failures
    assert conclusion in record.terminal_reason and REQUIRED in record.terminal_reason
    assert calls == ["poll_landing", "disable_auto_merge", "remove_worktree",
                     "archive_and_clear_remote_branch"]
    assert record.landing.recovery_cycles == record.landing.free_rebases == 0


async def poll(monkeypatch, snapshot, landing):
    instance = wm.EpicWorkflow()
    record = NodeRecord(node_id="us1", branch=landing.branch, state=NodeState.PASSED, landing=landing)
    instance._nodes = {"us1": record}
    calls = []

    async def wait(*args, **kwargs):
        raise asyncio.TimeoutError

    async def execute(fn, request, **kwargs):
        calls.append(fn.__name__)
        if fn.__name__ == "poll_landing":
            return snapshot
        if fn.__name__ == "disable_auto_merge":
            return DisableResult(failed=False, reason="")
        assert fn.__name__ in {"remove_worktree", "archive_and_clear_remote_branch"}
        return []

    monkeypatch.setattr(wm.workflow, "wait_condition", wait)
    monkeypatch.setattr(wm.workflow, "execute_activity", execute)
    monkeypatch.setattr(wm.workflow, "patched", lambda marker: True)
    monkeypatch.setattr(wm, "_now", lambda: AT)
    instance._collect_node_packet = AsyncMock()
    instance._finalize_node_packet = AsyncMock()
    instance._observe = lambda *args, **kwargs: None
    await instance._poll_landing(one_node(), record, CONFIG)
    return record, calls


@pytest.mark.parametrize("conclusion", [None, "SUCCESS", "FAILURE", "CANCELLED", "TIMED_OUT", "SKIPPED"])
def test_optional_checks_and_required_pending_success_remain_distinct(conclusion):
    payload = observation(check(conclusion, required=False))
    snapshot = PrSnapshot.from_gh_json(payload, observed_at=AT)
    landing = Landing("us1", "factory/owned/us1", enqueued_at=START)
    assert classify(snapshot, landing, CONFIG, now=AT) is None
    assert snapshot.failing_required_checks == ()
    for checks in [[], [check(None)], [check("SUCCESS")]]:
        snapshot = PrSnapshot.from_gh_json(observation(*checks), observed_at=AT)
        assert classify(snapshot, landing, CONFIG, now=AT) is None
    late = replace(snapshot, observed_at="2026-10-14T12:00:00Z")
    assert classify(late, landing, CONFIG, now=late.observed_at) == QueueOutcome.STALLED


@pytest.mark.parametrize("conflict,base", [(False, "base"), (False, "moved"), (True, "base"), (True, "moved")])
async def test_timeout_does_not_mask_assertion_or_base_conflict(monkeypatch, conflict, base):
    snapshot = PrSnapshot.from_gh_json(observation(check("TIMED_OUT"), check("FAILURE", name="assertions"),
                                                  conflict=conflict, base=base), observed_at=AT)
    landing = Landing("us1", "factory/owned/us1", pr_number=7, enqueued_at=START,
                      enqueued_base="base", state=LandingState.ENQUEUED)
    record, calls = await poll(monkeypatch, snapshot, landing)
    retained = record.landing.outcomes[-1]
    assert retained.outcome == (QueueOutcome.CONFLICT if conflict else QueueOutcome.CHECKS_FAILED)
    assert retained.failing_checks == (REQUIRED, "assertions")
    assert [(f.name, f.conclusion) for f in retained.required_check_failures] == [(REQUIRED, "TIMED_OUT"), ("assertions", "FAILURE")]
    assert retained.in_conflict == conflict and retained.base_sha == base
    assert record.landing.rejection_cause.value == "CHECK_EXECUTION"
    assert calls == ["poll_landing", "disable_auto_merge", "remove_worktree",
                     "archive_and_clear_remote_branch"]


@pytest.mark.parametrize("conflict,base,cause", [(False, "base", "NODE_CODE"), (False, None, "NODE_CODE"),
                                               (False, "moved", "BASE_MOVED"), (True, "base", "BASE_MOVED")])
async def test_real_failure_retains_ordinary_recovery(monkeypatch, conflict, base, cause):
    snapshot = PrSnapshot.from_gh_json(observation(check("FAILURE"), conflict=conflict, base=base), observed_at=AT)
    landing = Landing("us1", "factory/owned/us1", pr_number=7, enqueued_at=START,
                      enqueued_base="base", state=LandingState.ENQUEUED)
    record, calls = await poll(monkeypatch, snapshot, landing)
    assert record.landing.state == LandingState.REJECTED
    assert record.landing.rejection_cause.value == cause
    assert calls == ["poll_landing"]


@pytest.mark.parametrize("response,kind", [({"errors": [{"message": "required context unavailable"}]}, GH_REFUSED),
                                           ({"data": {"repository": {"pullRequest": None}}}, GH_NOT_FOUND)])
def test_requiredness_provider_error_and_missing_pr_are_not_success(response, kind):
    client, _ = forge(observation(check("TIMED_OUT")), response=response)
    with pytest.raises(GhError) as exc:
        client.poll_pr(7)
    assert exc.value.kind == kind


@pytest.mark.parametrize("conclusion,conflict,base", [
    ("CANCELLED", False, "9" * 40), ("TIMED_OUT", False, "5" * 40),
    ("TIMED_OUT", True, "5" * 40),
])
async def test_actual_epic_terminates_execution_failure_without_recovery_and_replays(env, conclusion, conflict, base):
    from temporalio.worker import Replayer, UnsandboxedWorkflowRunner
    snapshot = PrSnapshot.from_gh_json(
        observation(check(conclusion), check("FAILURE", name="assertions"), conflict=conflict, base=base),
        observed_at=AT,
    )
    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    script.script_landing("us1", snapshot)
    script.archive_reports["us1"] = ["owned branch archived; live ref cleared"]
    status = await asyncio.wait_for(run_epic(env, script, graph=one_node(), landing_config=CONFIG), 60)
    node = status.nodes["us1"]
    assert node.state == NodeState.KILLED and node.landing_state == LandingState.KILLED
    assert node.rejection_cause.value == "CHECK_EXECUTION"
    assert node.recovery_cycles == node.free_rebases == 0
    assert len(node.history) == len(script.attempts) == len(script.key_requests) == 1
    assert len(script.gate_requests) == 1  # the original mandatory gates still ran
    assert not script.sync_requests and not script.escalation_requests
    assert len(script.enqueue_requests) == len(script.landing_requests) == len(script.poll_requests) == 1
    assert "fetch_check_failure" not in script.calls and "compare_trees" not in script.calls
    assert script.calls.index("salvage_worktree") < script.calls.index("remove_worktree")
    assert script.calls.index("remove_worktree") < script.calls.index("archive_and_clear_remote_branch")
    assert node.housekeeping_report == script.archive_reports["us1"][0]
    assert f"{REQUIRED}={conclusion}" in node.terminal_reason and "assertions=FAILURE" in node.terminal_reason
    outcome = node.landing_history[-1]
    assert outcome.required_check_failures == snapshot.required_check_failures
    assert outcome.in_conflict == conflict and outcome.base_sha == base
    history = await script.handle.fetch_history()
    before = list(script.calls)
    await Replayer(workflows=[wm.EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    assert script.calls == before


@pytest.mark.parametrize("legacy", ["failure", "conflict", "cancelled-was-pending"])
async def test_old_activity_payloads_keep_actual_workflow_commands_and_replay(env, legacy):
    from temporalio.api.enums.v1 import EventType
    from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

    # Snapshots the old parser could really record, including the retained
    # counterexample: a cancelled rollup used to yield pending until STALLED.
    if legacy == "cancelled-was-pending":
        snap = replace(checks_failed_snapshot(), failing_required_checks=(),
                       observed_at="2099-10-14T12:00:00Z")
    else:
        snap = checks_failed_snapshot() if legacy == "failure" else conflict_snapshot()
    assert snap.required_check_failures == ()
    script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client, press="KILL")
    # A stall is read by the ride, then by the answer that ends it.
    script.script_landing(
        "us1", *[snap] * (2 if legacy == "cancelled-was-pending" else 1), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="9" * 40)
    status = await asyncio.wait_for(run_epic(env, script, graph=one_node(), landing_config=CONFIG), 60)
    node = status.nodes["us1"]
    if legacy == "cancelled-was-pending":
        assert node.state == NodeState.KILLED and not script.sync_requests
        assert node.landing_history[-1].outcome == QueueOutcome.STALLED
    else:
        assert node.state == NodeState.MERGED and len(script.sync_requests) == 1
        assert node.rejection_cause.value == ("NODE_CODE" if legacy == "failure" else "BASE_MOVED")
        assert node.recovery_cycles == (1 if legacy == "failure" else 0)
    history = await script.handle.fetch_history()
    names = {}
    stripped = 0
    for event in history.events:
        if event.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED:
            names[event.event_id] = event.activity_task_scheduled_event_attributes.activity_type.name
        elif event.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_COMPLETED:
            attrs = event.activity_task_completed_event_attributes
            if names[attrs.scheduled_event_id] == "poll_landing":
                for payload in attrs.result.payloads:
                    document = json.loads(payload.data)
                    assert document.pop("required_check_failures") == []
                    payload.data = json.dumps(document).encode()
                    stripped += 1
    assert stripped == len(script.poll_requests) > 0
    before = list(script.calls)
    await Replayer(workflows=[wm.EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    assert script.calls == before


def test_graphql_observation_refuses_incomplete_or_unavailable_requiredness():
    for change in ["pagination", "missing-requiredness"]:
        payload = observation(check("TIMED_OUT"))
        client, gh = forge(payload)
        response = json.loads(gh._expectations[1].result.stdout)
        connection = response["data"]["repository"]["pullRequest"]["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]
        if change == "pagination":
            connection["pageInfo"]["hasNextPage"] = True
        else:
            del connection["nodes"][0]["isRequired"]
        client, _ = forge(payload, response=response)
        with pytest.raises(GhError) as exc:
            client.poll_pr(7)
        assert exc.value.kind == GH_REFUSED


@pytest.mark.parametrize("conclusion", ["CANCELLED", "TIMED_OUT", "SKIPPED"])
def test_production_forge_does_not_promote_optional_execution_failure(conclusion):
    client, gh = forge(observation(check(conclusion, name="optional", required=False), check("SUCCESS")))
    snapshot = replace(client.poll_pr(7), observed_at=AT)
    assert len(gh.calls) == 3
    assert snapshot.failing_required_checks == snapshot.required_check_failures == ()
    assert classify(snapshot, Landing("us1", "factory/owned/us1", enqueued_at=START), CONFIG, now=AT) is None


async def test_cleanup_error_keeps_execution_cause_and_cleanup_failure(monkeypatch):
    snapshot = PrSnapshot.from_gh_json(observation(check("CANCELLED")), observed_at=AT)
    landing = Landing("us1", "factory/owned/us1", pr_number=7, enqueued_at=START,
                      state=LandingState.ENQUEUED)
    instance = wm.EpicWorkflow()
    record = NodeRecord("us1", landing.branch, state=NodeState.PASSED, landing=landing)
    instance._nodes = {"us1": record}
    calls = []

    async def wait(*args, **kwargs):
        raise asyncio.TimeoutError

    async def execute(fn, request, **kwargs):
        calls.append(fn.__name__)
        if fn.__name__ == "poll_landing":
            return snapshot
        if fn.__name__ == "disable_auto_merge":
            return DisableResult(failed=False, reason="")
        assert fn.__name__ == "remove_worktree"
        raise RuntimeError("owned cleanup unavailable")

    monkeypatch.setattr(wm.workflow, "wait_condition", wait)
    monkeypatch.setattr(wm.workflow, "execute_activity", execute)
    monkeypatch.setattr(wm.workflow, "patched", lambda marker: True)
    monkeypatch.setattr(wm, "_now", lambda: AT)
    instance._collect_node_packet = AsyncMock()
    instance._observe = lambda *args, **kwargs: None
    monkeypatch.setattr(wm.workflow.logger, "exception", lambda *args, **kwargs: None)
    await instance._ride_landing(one_node(), record, CONFIG)
    assert record.landing.rejection_cause.value == "CHECK_EXECUTION"
    assert record.state == NodeState.KILLED and record.landing.state == LandingState.KILLED
    assert "test=CANCELLED" in record.terminal_reason
    assert "owned cleanup unavailable" in record.terminal_reason
    assert calls == ["poll_landing", "disable_auto_merge", "remove_worktree"]


def test_required_observation_argv_is_accepted_by_installed_gh_offline():
    from tests.test_gh_argv_contract import _gh_binary, _gh_would_refuse
    if _gh_binary() is None:
        pytest.skip("installed gh unavailable")
    client, gh = forge(observation(check("TIMED_OUT")))
    client.poll_pr(7)
    assert _gh_would_refuse(list(gh.calls[1].args)) == ""


@pytest.mark.parametrize("state,merged,expected", [
    ("MERGED", "2026-10-14T10:00:00Z", QueueOutcome.MERGED),
    ("CLOSED", None, QueueOutcome.DEQUEUED_BY_HUMAN),
])
def test_forge_terminal_pr_precedes_requiredness_read(state, merged, expected):
    payload = observation(check("CANCELLED"))
    payload.update(state=state, mergedAt=merged, closedAt=START)
    client, gh = forge(payload, response={"errors": [{"message": "owned provider unavailable"}]})
    snapshot = replace(client.poll_pr(7), observed_at=AT)
    assert len(gh.calls) == 1  # terminal PR needs no additional provider reading
    assert classify(snapshot, Landing("us1", "factory/owned/us1", enqueued_at=START), CONFIG, now=AT) == expected

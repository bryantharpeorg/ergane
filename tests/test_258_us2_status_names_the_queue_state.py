"""258-US2: the last queue reading survives the query payload and renderer."""
from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from factory.activities.merge_activities import EnqueueResult
from factory.cli.nouns.build import render_status
from factory.mergequeue.models import Landing, LandingConfig, LandingState, PrSnapshot, QueueEvent
from factory.workgraph import workflow as wm
from factory.workgraph.models import NodeRecord, NodeState
from tests.test_temporal_payload_shape import decode_as, payload_missing, payload_of

START = "2026-10-15T00:00:00Z"
AT = "2026-10-15T00:00:02Z"
BRANCH = "factory/258/us2"
OLD_LINE = f"us2  ENQUEUED  attempt 1  {BRANCH}"
SNAPSHOT = PrSnapshot(
    state="OPEN", is_draft=False, auto_merge_requested=False,
    merge_state_status="CLEAN", merged_at=None, closed_at=None,
    failing_required_checks=(), observed_at=AT,
)


def status_line(epic):
    payload = payload_of(epic.epic_status())
    assert decode_as(payload, wm.EpicStatus) == epic.epic_status()
    document = json.loads(payload.data)
    return render_status("258", document, "RUNNING").splitlines()[-1]


def queued_epic(*, rearmed=False):
    epic = wm.EpicWorkflow()
    epic._nodes["us2"] = NodeRecord(
        "us2", BRANCH, state=NodeState.ENQUEUED, attempt=1,
        landing=Landing("us2", BRANCH, pr_number=7, enqueued_at=START,
                        state=LandingState.ENQUEUED, rearmed_once=rearmed),
    )
    return epic


async def poll_once(monkeypatch, epic, snapshot, *, resend_rejected=False, retry=False):
    """Run the real poll path; sample status at page/cleanup awaits too."""
    lines, calls = [], []
    epic._kill_requested = False

    async def wait(*args, **kwargs):
        if calls:
            epic._kill_requested = True
            return
        raise asyncio.TimeoutError

    async def execute(activity, request, **kwargs):
        calls.append(activity)
        if activity is wm.poll_landing:
            return snapshot
        assert activity is wm.enqueue_landing
        return EnqueueResult(resend_rejected, "forge unavailable" if resend_rejected else "")

    async def page(*args, **kwargs):
        lines.append(status_line(epic))
        return retry

    async def cleanup(*args, **kwargs):
        if epic._nodes["us2"].state == NodeState.ENQUEUED:
            lines.append(status_line(epic))

    monkeypatch.setattr(wm.workflow, "wait_condition", wait)
    monkeypatch.setattr(wm.workflow, "execute_activity", execute)
    monkeypatch.setattr(wm.workflow, "patched", lambda _: True)
    monkeypatch.setattr(wm, "_now", lambda: AT)
    monkeypatch.setattr(epic, "_page_forge_unavailable", page)
    monkeypatch.setattr(epic, "_handle_forge_unavailable", page)
    monkeypatch.setattr(epic, "_remove_worktree", cleanup)
    monkeypatch.setattr(epic, "_archive_and_clear_remote_branch", cleanup)
    monkeypatch.setattr(epic, "_finalize_node_packet", cleanup)
    await epic._poll_landing(SimpleNamespace(target_repo="/declared/target"),
                             epic._nodes["us2"], LandingConfig())
    return lines or [status_line(epic)], calls


@pytest.mark.parametrize("snapshot,rearmed,expected", [
    (replace(SNAPSHOT, in_merge_queue=True, queue_entry_state="AWAITING_CHECKS"),
     False, "AWAITING_CHECKS"),
    (replace(SNAPSHOT, in_merge_queue=True, queue_entry_state="MERGEABLE"),
     True, "MERGEABLE"),
    (replace(SNAPSHOT, auto_merge_requested=True), False, "armed"),
    (replace(SNAPSHOT, auto_merge_requested=True), True, "re-armed once"),
    (replace(SNAPSHOT, in_merge_queue=False), False, "re-armed once"),
])
async def test_poll_to_query_to_json_to_render(monkeypatch, snapshot, rearmed, expected):
    epic = queued_epic(rearmed=rearmed)
    lines, _ = await poll_once(monkeypatch, epic, snapshot)
    assert lines == [f"{OLD_LINE}  queue: {expected}"]
    print(lines[0])


@pytest.mark.parametrize("kind,reason,code,rearmed", [
    ("RemovedFromMergeQueueEvent", "manual", None, False),
    ("RemovedFromMergeQueueEvent", "failed_checks", None, False),
    ("RemovedFromMergeQueueEvent", "GitHub's Unknown Reason: EXACT", None, True),
    ("AutoMergeDisabledEvent", "Check policy changed: EXACT", "checks_changed", False),
])
async def test_removal_is_visible_before_the_route_replaces_it(
    monkeypatch, kind, reason, code, rearmed,
):
    epic = queued_epic(rearmed=rearmed)
    event = QueueEvent(kind, AT, reason, code)
    snapshot = replace(SNAPSHOT, in_merge_queue=False, queue_removals=(event,))
    lines, _ = await poll_once(monkeypatch, epic, snapshot)
    assert all(line == f"{OLD_LINE}  queue: removed ({reason})" for line in lines)
    print(lines[0])


async def test_successful_retry_replaces_the_removal_reading(monkeypatch):
    epic = queued_epic()
    event = QueueEvent("RemovedFromMergeQueueEvent", AT, "unknown")
    snapshot = replace(SNAPSHOT, in_merge_queue=False, queue_removals=(event,))

    lines, calls = await poll_once(monkeypatch, epic, snapshot, retry=True)
    assert calls == [wm.poll_landing, wm.enqueue_landing]
    assert lines == [f"{OLD_LINE}  queue: removed (unknown)"]
    assert status_line(epic) == f"{OLD_LINE}  queue: re-armed once"


async def test_second_lost_arm_reads_removed_while_paged(monkeypatch):
    epic = queued_epic(rearmed=True)
    lines, calls = await poll_once(monkeypatch, epic, replace(SNAPSHOT, in_merge_queue=False))
    assert calls == [wm.poll_landing]
    assert lines == [f"{OLD_LINE}  queue: removed (no removal event since enqueue; arm lost again)"]


async def test_fresh_queue_reading_replaces_a_removal(monkeypatch):
    epic = queued_epic()
    event = QueueEvent("RemovedFromMergeQueueEvent", AT, "unknown")
    await poll_once(monkeypatch, epic,
                    replace(SNAPSHOT, in_merge_queue=False, queue_removals=(event,)))
    assert status_line(epic) == f"{OLD_LINE}  queue: removed (unknown)"
    lines, _ = await poll_once(monkeypatch, epic,
                              replace(SNAPSHOT, in_merge_queue=True, queue_entry_state="AWAITING_CHECKS"))
    assert lines == [f"{OLD_LINE}  queue: AWAITING_CHECKS"]


async def test_failed_resend_keeps_the_observed_removal(monkeypatch):
    epic = queued_epic()
    snapshot = replace(SNAPSHOT, in_merge_queue=False)
    lines, _ = await poll_once(monkeypatch, epic, snapshot, resend_rejected=True)
    assert lines == [f"{OLD_LINE}  queue: removed (no removal event since enqueue; arm lost again)"]


@pytest.mark.parametrize("state", [state for state in NodeState if state != NodeState.ENQUEUED])
def test_non_enqueued_lines_ignore_a_queue_reading(state):
    node = {"state": state.value, "attempt": 1, "branch": BRANCH}
    document = {"epic_state": "RUNNING", "nodes": {"us2": node}}
    before = render_status("258", document, "RUNNING")
    node["queue_state"] = "removed (manual)"
    assert render_status("258", document, "RUNNING") == before


def test_older_payload_defaults_and_missing_field_renders_the_original_line():
    node = wm.NodeStatus(NodeState.ENQUEUED, 1, BRANCH)
    old_payload = payload_missing(node, "queue_state")
    assert decode_as(old_payload, wm.NodeStatus).queue_state is None
    document = {"epic_state": "RUNNING", "nodes": {"us2": json.loads(old_payload.data)}}
    assert render_status("258", document, "RUNNING").splitlines()[-1] == OLD_LINE
    print(f"older worker: {OLD_LINE}")


def test_never_enqueued_node_and_no_poll_keep_the_original_line():
    epic = queued_epic()
    assert status_line(epic) == OLD_LINE
    epic._nodes["us2"].landing = None
    epic._nodes["us2"].state = NodeState.PENDING
    assert epic.epic_status().nodes["us2"].queue_state is None
    assert status_line(epic) == f"us2  PENDING  attempt 1  {BRANCH}"

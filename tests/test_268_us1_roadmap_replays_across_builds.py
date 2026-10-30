"""Replay real roadmap histories through the production worker interceptor."""

from pathlib import Path

import pytest
from temporalio import activity, workflow
from temporalio.api.enums.v1 import EventType
from temporalio.client import WorkflowHistory
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.roadmap_activities import worker_revision_activity
from factory.roadmap.models import SpecState
from factory.roadmap.workflow import RoadmapWorkflow
from factory.worker import ACTIVITIES, _WorkerRevisionInterceptor
from tests.test_roadmap_scheduler import (
    HARNESS_REVISION,
    RoadmapWorld,
    build_corpus,
    env,
    run_roadmap,
)


PATCH_ID = "roadmap-worker-revision-recorded"


def child_ids(history: WorkflowHistory) -> list[str]:
    return [
        event.start_child_workflow_execution_initiated_event_attributes.workflow_id
        for event in history.events
        if event.event_type == EventType.EVENT_TYPE_START_CHILD_WORKFLOW_EXECUTION_INITIATED
    ]


def has_recorded_patch(history: WorkflowHistory) -> bool:
    return any(
        PATCH_ID.encode() in payload.data
        for event in history.events
        if event.event_type == EventType.EVENT_TYPE_MARKER_RECORDED
        for details in event.marker_recorded_event_attributes.details.values()
        for payload in details.payloads
    )


async def replay(history: WorkflowHistory, stamp: str | None):
    return await Replayer(
        workflows=[RoadmapWorkflow],
        interceptors=[_WorkerRevisionInterceptor(stamp)],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(history, raise_on_replay_failure=False)


async def test_a_dispatch_replays_on_another_build(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    specs_root = build_corpus(
        tmp_path, {"001-alpha": dict(state=SpecState.READY)}
    )
    async with run_roadmap(env, RoadmapWorld(), str(specs_root)) as handle:
        status = await handle.result()
        assert status.parked == []
        history = await env.client.get_workflow_handle(
            handle.id, run_id=handle.first_execution_run_id
        ).fetch_history()

    assert child_ids(history) == ["epic-001-alpha"]
    assert has_recorded_patch(history)
    for stamp in ("b0b0b0b", None):
        result = await replay(history, stamp)
        assert result.replay_failure is None, result.replay_failure


async def test_a_skew_park_replays_when_the_new_worker_matches_the_old_tree(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    specs_root = build_corpus(
        tmp_path, {"001-alpha": dict(state=SpecState.READY)}
    )
    async with run_roadmap(
        env, RoadmapWorld(tree_revision="deadf00"), str(specs_root)
    ) as handle:
        status = await handle.result()
        history = await env.client.get_workflow_handle(
            handle.id, run_id=handle.first_execution_run_id
        ).fetch_history()

    assert [(park.spec_dir, park.check) for park in status.parked] == [
        ("001-alpha", "dispatch")
    ]
    assert HARNESS_REVISION in status.parked[0].detail
    assert "deadf00" in status.parked[0].detail
    assert child_ids(history) == []
    assert has_recorded_patch(history)
    result = await replay(history, "deadf00")
    assert result.replay_failure is None, result.replay_failure


async def test_a_history_without_the_patch_keeps_the_original_replay_behavior(
    env: WorkflowEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    specs_root = build_corpus(
        tmp_path, {"001-alpha": dict(state=SpecState.READY)}
    )
    original_patched = workflow.patched

    def without_new_patch(patch_id: str) -> bool:
        return False if patch_id == PATCH_ID else original_patched(patch_id)

    with monkeypatch.context() as patch:
        patch.setattr(workflow, "patched", without_new_patch)
        async with run_roadmap(env, RoadmapWorld(), str(specs_root)) as handle:
            status = await handle.result()
            history = await env.client.get_workflow_handle(
                handle.id, run_id=handle.first_execution_run_id
            ).fetch_history()

    assert status.parked == []
    assert child_ids(history) == ["epic-001-alpha"]
    assert not has_recorded_patch(history)
    aligned = await replay(history, HARNESS_REVISION)
    assert aligned.replay_failure is None, aligned.replay_failure
    changed = await replay(history, "b0b0b0b")
    assert changed.replay_failure is not None
    assert "TMPRL1100" in str(changed.replay_failure)
    assert "StartChildWorkflowExecutionInitiated" in str(changed.replay_failure)


@pytest.mark.parametrize("fail_every_check", [True, False])
async def test_a_recording_failure_parks_verbatim_and_the_line_proceeds(
    env: WorkflowEnvironment, tmp_path: Path, fail_every_check: bool
) -> None:
    specs_root = build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-bravo": dict(state=SpecState.READY),
        },
    )
    failure = "stamp recording failed: recorder unavailable\noriginal detail"
    recorded = []

    @activity.defn(name="worker_revision_activity")
    async def failing_recording(stamp: str | None) -> str | None:
        recorded.append(stamp)
        if fail_every_check or len(recorded) == 1:
            raise ApplicationError(failure, non_retryable=True)
        return stamp

    starts = []
    async with run_roadmap(
        env,
        RoadmapWorld(),
        str(specs_root),
        child_starts=starts,
        activity_overrides={"worker_revision_activity": failing_recording},
    ) as handle:
        status = await handle.result()

    expected_parked = ["001-alpha", "002-bravo"] if fail_every_check else ["001-alpha"]
    assert [park.spec_dir for park in status.parked] == expected_parked
    assert all(park.check == "dispatch" for park in status.parked)
    assert all(park.detail == failure for park in status.parked)
    assert recorded == [HARNESS_REVISION, HARNESS_REVISION]
    assert [start.id for start in starts] == ([] if fail_every_check else ["epic-002-bravo"])
    assert status.running == []


@pytest.mark.parametrize("stamp", [None, "", HARNESS_REVISION])
async def test_the_boot_registered_activity_echoes_the_supplied_stamp(stamp) -> None:
    assert worker_revision_activity in ACTIVITIES
    assert await worker_revision_activity(stamp) == stamp

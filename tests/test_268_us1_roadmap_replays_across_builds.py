"""Replay real roadmap histories through the production worker interceptor."""

from pathlib import Path

from temporalio.api.enums.v1 import EventType
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.roadmap.models import SpecState
from factory.roadmap.workflow import RoadmapWorkflow
from factory.worker import _WorkerRevisionInterceptor
from tests.test_roadmap_scheduler import (
    RoadmapWorld,
    build_corpus,
    env,
    run_roadmap,
)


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

    starts = [
        event.start_child_workflow_execution_initiated_event_attributes
        for event in history.events
        if event.event_type == EventType.EVENT_TYPE_START_CHILD_WORKFLOW_EXECUTION_INITIATED
    ]
    assert [start.workflow_id for start in starts] == ["epic-001-alpha"]
    result = await Replayer(
        workflows=[RoadmapWorkflow],
        interceptors=[_WorkerRevisionInterceptor("b0b0b0b")],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(history, raise_on_replay_failure=False)
    assert result.replay_failure is None, result.replay_failure

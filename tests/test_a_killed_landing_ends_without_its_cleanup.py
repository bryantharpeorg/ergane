"""A landing that is killed ends, whatever becomes of its worktree and its branch.

Removing the worktree commits what it holds first, and a commit can fail: a stale
`index.lock`, an unreadable file, a full disk. That failure used to leave the
landing REJECTED behind a page that was already answered, so the scheduler started
the recovery again at once, and the epic never ended. 255 covers the merged half.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from temporalio import activity
from temporalio.client import WorkflowHistory
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import ArchiveAndClearRemoteBranchInput
from factory.activities.merge_activities import LANDING_REF_CONFLICT, OpenLandingPrInput
from factory.mergequeue.models import LandingState, PrSnapshot, RejectionCause
from factory.verify.models import EscalationChoice
from factory.workgraph import workflow as workflow_module
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.workflow import EpicWorkflow

from tests.held_world import patch_markers
from tests.test_247_maintenance_boundary import AT, check, observation
from tests.test_255_us1_merge_survives_cleanup import REFUSAL, CleanupWorld
from tests.test_interpreter import (
    checks_failed_snapshot,
    dequeued_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    failing,
    one_node,
    passing,
    run_epic,
)
from tests.test_landing_poller_failure_is_visible import _activity_name, node_line

PATCH_ID = "killed-landing-survives-cleanup"
ARCHIVED = "archived branch"
ARCHIVE_REFUSAL = "fatal: the archive could not be written"
ONCE_EXHAUSTED = [True] * workflow_module._RETRIES.maximum_attempts


class KilledWorld(CleanupWorld):
    """`CleanupWorld`, whose archive can refuse and whose re-push can conflict."""

    archive_refuses = False
    second_push_conflicts = False

    def activities(self) -> list[Any]:
        world = self
        inherited = {_activity_name(fn): fn for fn in super().activities()}
        archive = inherited.pop("archive_and_clear_remote_branch")
        push = inherited.pop("open_landing_pr")

        @activity.defn(name="archive_and_clear_remote_branch")
        async def archive_(request: ArchiveAndClearRemoteBranchInput) -> list[str]:
            report = await archive(request)
            if world.archive_refuses:
                raise ApplicationError(ARCHIVE_REFUSAL, type="WorktreeError")
            return report

        @activity.defn(name="open_landing_pr")
        async def push_(request: OpenLandingPrInput) -> Any:
            opened = await push(request)
            if world.second_push_conflicts and len(world.landing_requests) > 1:
                raise ApplicationError(
                    "rejected (non-fast-forward)",
                    type=LANDING_REF_CONFLICT,
                    non_retryable=True,
                )
            return opened

        return [*inherited.values(), archive_, push_]


def failed_recovery(
    env: WorkflowEnvironment, cleanup: list[bool], *, recovery: Any = None
) -> KilledWorld:
    """Checks fail, the one recovery attempt fails, and the operator answers KILL."""
    world = KilledWorld(
        {"us1": [passing(), recovery or failing(2)]},
        client=env.client,
        press=EscalationChoice.KILL.value,
        cleanup_answers={"us1": cleanup},
    )
    world.script_landing("us1", checks_failed_snapshot())
    world.script_sync("us1", clean=True, base_ref="c0ffee")
    world.script_archive_report("us1", ARCHIVED)
    return world


async def finish(env: WorkflowEnvironment, world: KilledWorld) -> Any:
    status = await asyncio.wait_for(run_epic(env, world, graph=one_node()), timeout=60)
    print(node_line(status, "us1"))
    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].landing_state == LandingState.KILLED
    return status.nodes["us1"]


@pytest.mark.parametrize("archive_refuses", [False, True], ids=["archived", "not-archived"])
async def test_a_failed_recovery_ends_when_its_worktree_cannot_be_removed(
    env: WorkflowEnvironment, archive_refuses: bool,
) -> None:
    """The operator is asked once, and what is still on disk is in the status."""
    world = failed_recovery(env, [True])
    world.archive_refuses = archive_refuses

    node = await finish(env, world)

    assert world.attempts_for("us1") == workflow_module._RETRIES.maximum_attempts
    assert len(world.escalation_requests) == 1
    assert world.archive_requests, "the branch was not archived after the failed removal"
    assert REFUSAL in node.housekeeping_report
    assert (ARCHIVE_REFUSAL if archive_refuses else ARCHIVED) in node.housekeeping_report
    assert REFUSAL not in (node.terminal_reason or "")


async def test_a_ref_conflict_on_the_second_push_ends_without_its_cleanup(
    env: WorkflowEnvironment,
) -> None:
    """The landing is REJECTED here too, so a raise would start it over."""
    world = failed_recovery(env, [True], recovery=passing())
    world.second_push_conflicts = True

    node = await finish(env, world)

    assert world.attempts_for("us1") == workflow_module._RETRIES.maximum_attempts
    assert len(world.escalation_requests) == 1
    assert REFUSAL in node.housekeeping_report and ARCHIVED in node.housekeeping_report


def check_execution_snapshot() -> PrSnapshot:
    return PrSnapshot.from_gh_json(observation(check("CANCELLED")), observed_at=AT)


@pytest.mark.parametrize(
    "ending", [dequeued_snapshot, check_execution_snapshot], ids=["dequeued", "check-execution"],
)
async def test_a_landing_killed_by_its_poll_still_archives_its_branch(
    env: WorkflowEnvironment, ending: Any,
) -> None:
    """The poll ended these already, but gave up on the branch and on the reason."""
    world = failed_recovery(env, [True])
    world.script_landing("us1", ending())

    node = await finish(env, world)

    assert world.archive_requests
    assert not world.escalation_requests
    assert REFUSAL in node.housekeeping_report and ARCHIVED in node.housekeeping_report
    assert "landing poll stopped" not in (node.terminal_reason or "")
    if ending is check_execution_snapshot:
        assert node.rejection_cause == RejectionCause.CHECK_EXECUTION
        assert node.terminal_reason.startswith("required check execution failed")


async def test_a_cleanup_that_works_reports_only_the_archive(
    env: WorkflowEnvironment,
) -> None:
    world = failed_recovery(env, [True, False])

    node = await finish(env, world)

    assert world.attempts_for("us1") == 2
    assert node.housekeeping_report == ARCHIVED


@pytest.mark.parametrize("forced_off", [False, True], ids=["new-history", "pre-fix-history"])
@pytest.mark.parametrize("ending", ["recovery", "poll"])
async def test_histories_with_a_failed_cleanup_replay(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch, ending: str, forced_off: bool,
) -> None:
    """Without the marker the recovery comes round again, and this removal works.

    A history that old has no other marker for a landing whose coroutine stopped.
    """
    unknown = {PATCH_ID, workflow_module._STOPPED_LANDING_IS_SETTLED}
    world = failed_recovery(env, [*ONCE_EXHAUSTED, False])
    if ending == "poll":
        world.script_landing("us1", dequeued_snapshot())
    real_patched = workflow_module.workflow.patched

    with monkeypatch.context() as patch:
        patch.setattr(
            workflow_module.workflow,
            "patched",
            lambda marker: not (forced_off and marker in unknown) and real_patched(marker),
        )
        await finish(env, world)
    came_round_again = forced_off and ending == "recovery"
    assert world.attempts_for("us1") == len(ONCE_EXHAUSTED) + came_round_again
    assert len(world.archive_requests) == (came_round_again or not forced_off)
    history = await world.handle.fetch_history()
    before = list(world.calls)

    await asyncio.wait_for(
        Replayer(
            workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner(),
        ).replay_workflow(history),
        timeout=60,
    )

    assert world.calls == before


async def test_a_history_with_the_marker_of_a_killed_landing_still_replays() -> None:
    """Recorded by the code that first contained this cleanup (#1075).

    The marker is in such a history by name, so the name can never change. The tests
    above cannot see a rename, because they record what they replay.
    """
    recorded = Path(__file__).parent / "fixtures/epic_histories/killed_landing_cleanup_failed.json"
    history = WorkflowHistory.from_json("epic-demo-loans", recorded.read_text("utf-8"))
    assert "killed-landing-survives-cleanup" in patch_markers(history)

    await asyncio.wait_for(
        Replayer(
            workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner(),
        ).replay_workflow(history),
        timeout=60,
    )

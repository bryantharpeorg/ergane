"""Killing an epic frees every branch name it used, on origin included.

126-US2 archives the branch of a node that is killed in its attempt. A node the
kill found anywhere else kept its live branch on origin: queued to merge, waiting
for an answer, parked by a pause. The next dispatch then built the story in full
before git refused its first push, until an operator ran `ergane build reset`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.mergequeue.models import LandingConfig, LandingState
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.worktree import archive_and_clear_remote_branch

from tests.held_world import HeldWorld, patch_markers, replay, without_patches
from tests.target_repo import git
from tests.test_126_us2_kill_archives_remote import (  # noqa: F401 — `repo` is a fixture
    EPIC,
    NODE,
    RealArchiveWorld,
    Repo,
    exhausted_pause,
    graph,
    repo,
)
from tests.test_interpreter import (
    KILL_SIGNAL,
    QUESTION_BODY,
    dequeued_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    make_graph,
    make_node,
    one_node,
    passing,
    pending_snapshot,
    start_epic,
    states,
    wait_for,
    wait_for_status,
)
from tests.test_pause_is_not_a_kill import (
    PARKED,
    completed_workflow_tasks,
    paused_with,
)

PATCH_ID = "kill-clears-every-prepared-node"


def queued(client: Any) -> RealArchiveWorld:
    """`us2` passes, and its pull request sits in the queue until the kill."""
    script = RealArchiveWorld({NODE: [passing()]}, client=client)
    script.script_landing(NODE, *[pending_snapshot()] * 50)
    return script


async def killed_once(
    env: WorkflowEnvironment, script: Any, reached: Any, *, what: str, **inputs: Any
) -> Any:
    async with start_epic(env, script, **inputs) as handle:
        await wait_for_status(handle, reached, what=what)
        await handle.signal(KILL_SIGNAL)
        return await asyncio.wait_for(handle.result(), timeout=60)


def enqueued(status: Any) -> bool:
    return (
        NODE in status.nodes
        and status.nodes[NODE].landing_state == LandingState.ENQUEUED
    )


def assert_put_away(repo: Repo, worktree: Path, tip: str) -> None:
    """The live name is free, and the work is on origin under the archive name."""
    assert repo.remote_tip() == ""
    [archive] = repo.archive_refs()
    git(repo.origin, "merge-base", "--is-ancestor", tip, archive)
    assert not worktree.exists()


async def test_a_queued_story_leaves_no_live_branch(
    env: WorkflowEnvironment, repo: Repo,
) -> None:
    worktree = repo.dispatch("1")
    pushed = repo.push()
    script = queued(env.client)

    status = await killed_once(
        env, script, enqueued, what="us2 to be queued", graph=graph(repo.repo),
    )

    assert status.epic_state == EpicState.KILLED
    assert states(status)[NODE] == NodeState.KILLED
    assert_put_away(repo, worktree, pushed)
    # Withdrawn first: a request still standing could merge what is being put away.
    assert len(script.disable_requests) == 1
    assert "deleted origin branch" in status.nodes[NODE].housekeeping_report
    await replay(script)


async def test_a_story_waiting_for_an_answer_keeps_its_unsaved_work(
    env: WorkflowEnvironment, repo: Repo,
) -> None:
    """What the tree still holds is committed before the tree goes (constitution VI)."""
    worktree = repo.dispatch("1")
    pushed = repo.push()
    (worktree / "unsaved.py").write_text("VALUE = 'only here'\n", "utf-8")
    script = RealArchiveWorld({NODE: [passing()]}, client=env.client)
    script.question_bodies[NODE] = QUESTION_BODY

    status = await killed_once(
        env, script,
        lambda status: status.epic_state == EpicState.PAUSED
        and states(status).get(NODE) == NodeState.WAITING_OPERATOR,
        what="us2 to ask", graph=graph(repo.repo),
    )

    assert states(status)[NODE] == NodeState.KILLED
    assert_put_away(repo, worktree, pushed)
    [archive] = repo.archive_refs()
    assert "only here" in git(repo.origin, "show", f"{archive}:unsaved.py")


def test_work_that_is_on_no_branch_gets_an_archive_of_its_own(repo: Repo) -> None:
    """An agent stopped in the middle of a rebase leaves the tree off its branch."""
    worktree = repo.dispatch("1")
    pushed = repo.push()
    git(worktree, "checkout", "--quiet", "--detach", "HEAD~1")
    (worktree / "unsaved.py").write_text("VALUE = 'only here'\n", "utf-8")

    archive_and_clear_remote_branch(repo.repo, EPIC, NODE, factory_root=repo.factory_root)

    assert repo.remote_tip() == "" and not worktree.exists()
    tips = {git(repo.origin, "rev-parse", archive).strip() for archive in repo.archive_refs()}
    [aside] = tips - {pushed}
    assert "only here" in git(repo.origin, "show", f"{aside}:unsaved.py")


async def test_a_paused_story_is_put_away_when_its_epic_is_killed(
    env: WorkflowEnvironment, repo: Repo,
) -> None:
    worktree = repo.dispatch("1")
    pushed = repo.push()

    status = await killed_once(
        env, exhausted_pause(env.client), paused_with(NODE, PARKED),
        what="us2 to park", graph=graph(repo.repo),
    )

    assert states(status)[NODE] == NodeState.KILLED
    assert_put_away(repo, worktree, pushed)


async def test_each_story_is_put_away_once_and_only_if_it_ever_started(
    env: WorkflowEnvironment,
) -> None:
    """us1 closed itself out, us2 is queued and cannot be archived, us3 never ran."""
    script = HeldWorld(
        {"us1": [passing()], "us2": [passing()], "us3": [passing()], "us4": [passing()]},
        client=env.client,
        failing={("archive_and_clear_remote_branch", "us2"): "the branch is locked"},
        held={("poll_landing", "us2")},
        await_cancel=True, signal_during={"us4": "resume_epic"},
    )
    graph = make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2"),
        make_node("us4", "US3", depends_on_merged=["us1"]),
        make_node("us3", "US3", depends_on_merged=["us2"]),
    ])

    async with start_epic(
        env, script, graph=graph, max_concurrent_nodes=3,
        landing_config=LandingConfig(poll_interval_s=0),
    ) as handle:
        await wait_for(lambda: "us4" in script.dispatched, what="us4's attempt to start")
        await wait_for(lambda: bool(script.holding), what="us2 to be queued")
        await handle.signal(KILL_SIGNAL)
        status = await asyncio.wait_for(handle.result(), timeout=60)
        script.release()

    assert states(status) == {
        "us1": NodeState.MERGED, "us2": NodeState.KILLED,
        "us4": NodeState.KILLED, "us3": NodeState.KILLED,
    }
    archived = [
        node for node, name in script.node_calls if name == "archive_and_clear_remote_branch"
    ]
    # us2's three are the activity's own retries of the one sweep.
    assert archived == ["us4", "us2", "us2", "us2"]
    assert "branch archive failed: WORKTREE_FAILED: the branch is locked" in (
        status.nodes["us2"].housekeeping_report
    )


async def test_a_kill_that_interrupts_an_archive_does_it_again(
    env: WorkflowEnvironment,
) -> None:
    """us1's own ending was archiving it when the kill cancelled that ending."""
    archive = ("archive_and_clear_remote_branch", "us1")
    script = HeldWorld(
        {"us1": [passing()]}, client=env.client, held={archive},
        failing={archive: "the branch is locked"},
    )
    script.script_landing("us1", dequeued_snapshot())
    async with start_epic(
        env, script, graph=one_node(), landing_config=LandingConfig(poll_interval_s=0),
    ) as handle:
        await wait_for(lambda: archive in script.holding, what="us1's landing to archive")
        tasks = await completed_workflow_tasks(handle)
        await handle.signal(KILL_SIGNAL)
        async with asyncio.timeout(30):
            while await completed_workflow_tasks(handle) <= tasks:
                await asyncio.sleep(0.05)
        script.release()
        status = await asyncio.wait_for(handle.result(), timeout=60)

    assert states(status)["us1"] == NodeState.KILLED
    assert "branch archive failed: WORKTREE_FAILED: the branch is locked" in (
        status.nodes["us1"].housekeeping_report or ""
    )


async def test_a_halted_story_keeps_the_branch_it_was_run_for(
    env: WorkflowEnvironment,
) -> None:
    script = HeldWorld(
        {"us1": [passing()], "us2": [passing()]}, client=env.client,
        held={("run_agent_attempt", "us2")},
    )
    async with start_epic(
        env, script, halt_after_pass=True,
        graph=make_graph([make_node("us1", "US1"), make_node("us2", "US2")]),
    ) as handle:
        await wait_for(lambda: bool(script.holding), what="us2's attempt to start")
        await handle.signal(KILL_SIGNAL)
        script.release()
        await asyncio.wait_for(handle.result(), timeout=60)

    assert "archive_and_clear_remote_branch" not in script.sequence("us1")
    assert "archive_and_clear_remote_branch" in script.sequence("us2")


async def test_a_history_whose_kill_left_the_branch_still_replays(
    env: WorkflowEnvironment, repo: Repo, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo.dispatch("1")
    pushed = repo.push()
    script = queued(env.client)
    with monkeypatch.context() as older:
        without_patches(older, PATCH_ID)
        await killed_once(
            env, script, enqueued, what="us2 to be queued", graph=graph(repo.repo),
        )

    assert repo.remote_tip() == pushed
    assert PATCH_ID not in patch_markers(await script.handle.fetch_history())
    await replay(script)

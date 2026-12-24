"""How a node ended is decided before its leftovers are tidied up.

Removing a worktree and archiving a branch can fail for reasons that have nothing
to do with the node: a locked file, a remote that is down. That failure used to
escape the ending it followed, so a story that passed was reported FAILED, a
paused one was killed with its dependents, and a killed one lost the reason it
was killed for.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.activities.agent_activities import remove_worktree
from factory.mergequeue.models import LandingConfig, LandingState, RequiredCheckFailure
from factory.usage.models import Termination
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.worktree import (
    WorktreeError,
    archive_and_clear_remote_branch,
    reset,
    salvage,
)

from tests.held_world import HeldWorld, patch_markers, replay, without_patches
from tests.target_repo import git, ref_exists
from tests.test_100_ref_conflict_escalates import RefConflictWorld
from tests.test_126_us2_kill_archives_remote import (  # noqa: F401 — `repo` is a fixture
    BRANCH as LIVE_BRANCH,
    EPIC,
    NODE,
    RealArchiveWorld,
    Repo,
    graph,
    repo,
)
from tests.test_interpreter import (
    checks_failed_snapshot,
    dequeued_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    failing,
    make_graph,
    make_node,
    passing,
    pending_snapshot,
    run_epic,
    start_epic,
    states,
    wait_for_status,
)
from tests.test_pause_is_not_a_kill import paused_with

PATCH_ID = "cleanup-keeps-the-terminal"
TREE = "worktree removal failed: WORKTREE_FAILED: the tree is busy"
BRANCH = "branch archive failed: WORKTREE_FAILED: the branch is locked"

#: Every cleanup step fails here.
CLEANUP = {
    ("remove_worktree", "us1"): "the tree is busy",
    ("archive_and_clear_remote_branch", "us1"): "the branch is locked",
}


def world(env: WorkflowEnvironment, *us1: Any, **kwargs: Any) -> HeldWorld:
    return HeldWorld(
        {"us1": list(us1), "us2": [passing()]}, client=env.client, failing=CLEANUP, **kwargs
    )


def pair(**edges: Any) -> Any:
    return make_graph([make_node("us1", "US1"), make_node("us2", "US2", **edges)])


async def finished(env: WorkflowEnvironment, script: Any, **inputs: Any) -> Any:
    inputs.setdefault("graph", pair())
    return await asyncio.wait_for(run_epic(env, script, **inputs), timeout=60)


async def test_a_story_that_passed_and_halts_there_stays_passed(
    env: WorkflowEnvironment,
) -> None:
    script = world(env, passing())

    status = await finished(env, script, halt_after_pass=True)

    node = status.nodes["us1"]
    assert node.state == NodeState.PASSED
    assert node.terminal_reason is None
    assert node.housekeeping_report == TREE
    # Its branch is what a halted run produces, so nothing archives it.
    assert "archive_and_clear_remote_branch" not in script.sequence("us1")
    await replay(script)


async def test_a_dequeued_landing_ends_as_a_dequeue(env: WorkflowEnvironment) -> None:
    script = world(env, passing())
    script.script_landing("us1", dequeued_snapshot())

    status = await finished(env, script)

    node = status.nodes["us1"]
    assert (node.state, node.landing_state) == (NodeState.KILLED, LandingState.KILLED)
    assert node.terminal_reason is None
    assert node.housekeeping_report == f"{TREE}; {BRANCH}"
    assert states(status)["us2"] == NodeState.MERGED


async def test_a_failed_required_check_keeps_its_reason(env: WorkflowEnvironment) -> None:
    script = world(env, passing())
    script.script_landing("us1", replace(
        pending_snapshot(),
        required_check_failures=(RequiredCheckFailure("test", "TIMED_OUT"),),
    ))

    status = await finished(env, script)

    node = status.nodes["us1"]
    assert node.state == NodeState.KILLED
    assert node.terminal_reason == "required check execution failed: test=TIMED_OUT"
    assert node.housekeeping_report == f"{TREE}; {BRANCH}"


async def test_a_landing_page_answered_with_kill_ends_as_a_kill(
    env: WorkflowEnvironment,
) -> None:
    script = world(env, passing(), passing(), press="KILL")
    script.script_landing("us1", checks_failed_snapshot(), checks_failed_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await finished(env, script, landing_config=LandingConfig(
        poll_interval_s=0, max_recovery_cycles=1,
    ))

    node = status.nodes["us1"]
    assert script.escalation_requests
    assert (node.state, node.landing_state) == (NodeState.KILLED, LandingState.KILLED)
    assert "the branch is locked" not in (node.terminal_reason or "")
    assert (node.housekeeping_report or "").endswith(f"{TREE}; {BRANCH}")


async def test_an_answered_ladder_ends_as_it_was_answered(env: WorkflowEnvironment) -> None:
    script = world(env, *(failing(n) for n in (1, 2, 3, 4)), press="KILL")
    clean = HeldWorld(
        {"us1": [failing(n) for n in (1, 2, 3, 4)], "us2": [passing()]},
        client=env.client, press="KILL",
    )

    status = await finished(env, script)
    ordinary = await finished(env, clean)

    node = status.nodes["us1"]
    assert node.state == ordinary.nodes["us1"].state == NodeState.KILLED
    assert node.terminal_reason == ordinary.nodes["us1"].terminal_reason
    assert node.housekeeping_report == f"{TREE}; {BRANCH}"


async def test_a_refused_push_that_is_killed_keeps_the_refusal(
    env: WorkflowEnvironment,
) -> None:
    class World(HeldWorld, RefConflictWorld):
        pass

    script = World(
        {"us1": [passing()], "us2": [passing()]}, client=env.client, press="KILL",
        failing=CLEANUP, error=WorktreeError("rejected: non-fast-forward"),
    )

    status = await finished(env, script)

    node = status.nodes["us1"]
    assert node.state == NodeState.KILLED
    assert "non-fast-forward" in (node.terminal_reason or "")
    assert "the branch is locked" not in (node.terminal_reason or "")
    assert node.housekeeping_report == f"{TREE}; {BRANCH}"


async def test_a_paused_story_parks_and_kills_nothing(env: WorkflowEnvironment) -> None:
    script = world(env, *(failing(n) for n in (1, 2, 3, 4)), press="PAUSE_EPIC")
    async with start_epic(
        env, script, graph=pair(depends_on=["us1"])
    ) as handle:
        status = await wait_for_status(
            handle, paused_with("us1", NodeState.WAITING_OPERATOR), what="us1 to park",
        )
        assert status.epic_state == EpicState.PAUSED
        assert status.nodes["us1"].housekeeping_report == TREE
        assert status.nodes["us2"].state == NodeState.PENDING


async def test_a_history_that_lost_its_ending_to_cleanup_still_replays(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    script = world(env, passing())
    with monkeypatch.context() as older:
        without_patches(older, PATCH_ID)
        status = await finished(env, script, halt_after_pass=True)

    assert status.nodes["us1"].state != NodeState.PASSED
    assert PATCH_ID not in patch_markers(await script.handle.fetch_history())
    await replay(script)


async def test_cleanup_that_works_records_no_marker(env: WorkflowEnvironment) -> None:
    script = HeldWorld({"us1": [passing()], "us2": [passing()]}, client=env.client)
    script.script_landing("us1", dequeued_snapshot())

    status = await finished(
        env, script, landing_config=LandingConfig(poll_interval_s=0)
    )

    assert status.nodes["us1"].housekeeping_report is None
    assert PATCH_ID not in patch_markers(await script.handle.fetch_history())


# --- a removal that stopped half-way ---------------------------------------------
#
# `git worktree remove` deletes what it can. When it meets one thing it may not
# delete, the directory stays and its `.git` may already be gone, and git run in
# such a directory answers for whatever repository encloses it.


@pytest.fixture
def host(tmp_path: Path, repo: Repo, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The checkout the worker runs from, being edited, with the runtime root in it."""
    checkout = tmp_path / "host"
    checkout.mkdir()
    git(checkout, "init", "--quiet", "--initial-branch=main")
    (checkout / ".gitignore").write_text(".ergane/\n", "utf-8")
    (checkout / "edited.py").write_text("ONE = 1\n", "utf-8")
    git(checkout, "add", "-A")
    git(checkout, "commit", "--quiet", "-m", "the operator's checkout")
    (checkout / "edited.py").write_text("ONE = 'mid-edit'\n", "utf-8")
    (checkout / "untracked.env").write_text("ONLY=here\n", "utf-8")
    repo.factory_root = checkout / ".ergane"
    monkeypatch.setenv("ERGANE_ROOT", str(repo.factory_root))
    monkeypatch.setenv("FACTORY_ROOT", str(repo.factory_root))
    return checkout


def half_removed(repo: Repo) -> Path:
    tree = repo.dispatch("1")
    (tree / ".git").unlink()
    git(repo.repo, "worktree", "prune")
    return tree


def standing(checkout: Path) -> tuple[str, str]:
    return git(checkout, "rev-parse", "HEAD"), git(checkout, "status", "--porcelain")


@pytest.mark.parametrize("step", ["archive", "reset", "salvage"])
def test_a_directory_that_lost_its_repository_is_never_committed_from(
    repo: Repo, host: Path, step: str,
) -> None:
    tree = half_removed(repo)
    before, files = standing(host), sorted(tree.iterdir())
    root = repo.factory_root

    if step == "salvage":
        with pytest.raises(WorktreeError, match=str(tree)):
            salvage(EPIC, NODE, termination=Termination.KILLED, attempt=1, factory_root=root)
        assert ref_exists(repo.repo, f"refs/heads/{LIVE_BRANCH}")
    else:
        clear = reset if step == "reset" else archive_and_clear_remote_branch
        report = clear(repo.repo, EPIC, NODE, factory_root=root)
        assert any(line.startswith(f"left {tree} as it is") for line in report)
        assert not ref_exists(repo.repo, f"refs/heads/{LIVE_BRANCH}")

    assert standing(host) == before
    assert sorted(tree.iterdir()) == files


async def test_a_half_removed_tree_is_reported_and_the_ending_stands(
    env: WorkflowEnvironment, repo: Repo, host: Path,
) -> None:
    class World(RealArchiveWorld):
        def activities(self) -> list[Any]:
            scripted = super().activities()
            return [*(a for a in scripted if a.__name__ != "remove_worktree"), remove_worktree]

    tree = half_removed(repo)
    before = standing(host)
    script = World({NODE: [failing(n) for n in (1, 2, 3, 4)]}, client=env.client, press="KILL")

    status = await finished(env, script, graph=graph(repo.repo))

    node = status.nodes[NODE]
    assert node.state == NodeState.KILLED
    removal, archive = node.housekeeping_report.split("; archived branch; ")
    assert removal.startswith("worktree removal failed: ")
    assert archive.startswith(f"left {tree} as it is")
    assert standing(host) == before

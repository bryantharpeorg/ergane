"""A landing's recovery works in a tree that nothing has committed yet.

A story's tree is salvaged when the story passes, and again when a recovery of its
landing passes. A recovery that failed, or that a kill or a cancel interrupted, is
between the two, so the ending that follows it has to commit what the agent wrote
before it deletes the tree (constitution VI).
"""

from __future__ import annotations

import asyncio
import functools
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from factory.activities.agent_activities import remove_worktree, salvage_worktree
from factory.mergequeue.models import LandingConfig, LandingState
from factory.workgraph.models import NodeState

from tests.held_world import replay
from tests.target_repo import git, ref_exists
from tests.test_126_us2_kill_archives_remote import (  # noqa: F401 — `repo` is a fixture
    BRANCH,
    NODE,
    RealArchiveWorld,
    Repo,
    graph,
    repo,
)
from tests.test_interpreter import (
    KILL_SIGNAL,
    checks_failed_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    failing,
    passing,
    start_epic,
    states,
    wait_for,
)

WROTE = "recovery.py"
LANDING = LandingConfig(poll_interval_s=0, max_recovery_cycles=1)


class RecoveryWorld(RealArchiveWorld):
    """Real git around a scripted agent that writes in the real tree when it recovers.

    `then` runs once the second attempt, the recovery's, has written its file.
    """

    def __init__(
        self, tree: Path, *outcomes: Any, then: Callable[[], Awaitable[None]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__({NODE: list(outcomes)}, **kwargs)
        self.tree, self.then = tree, then
        self.recovering = False
        self.script_landing(NODE, checks_failed_snapshot())
        self.script_sync(NODE, clean=True, base_ref="c0ffee")

    def activities(self) -> list[Any]:
        scripted = {fn.__name__: fn for fn in super().activities()}
        agent = scripted["run_agent_attempt"]

        @functools.wraps(agent)
        async def run_agent_attempt(context: Any) -> Any:
            if context.attempt == 2:
                (self.tree / WROTE).write_text("VALUE = 'only here'\n", "utf-8")
                self.recovering = True
                if self.then is not None:
                    await self.then()
            return await agent(context)

        delattr(run_agent_attempt, "__temporal_activity_definition")
        return [*(scripted | {
            "run_agent_attempt": activity.defn(name="run_agent_attempt")(run_agent_attempt),
            "salvage_worktree": salvage_worktree,
            "remove_worktree": remove_worktree,
        }).values()]


async def until_stopped() -> None:
    while True:
        activity.heartbeat()
        await asyncio.sleep(0.05)


async def ended(env: WorkflowEnvironment, script: Any, repo: Repo, stop: str = "") -> Any:
    async with start_epic(
        env, script, graph=graph(repo.repo), landing_config=LANDING
    ) as handle:
        if stop:
            await wait_for(lambda: script.recovering, what="the recovery's agent to write")
            await (handle.cancel() if stop == "cancel" else handle.signal(KILL_SIGNAL))
        return await asyncio.wait_for(handle.result(), timeout=60)


@pytest.mark.parametrize("stop", ["kill", "cancel"])
async def test_a_recovery_that_was_stopped_keeps_what_its_agent_wrote(
    env: WorkflowEnvironment, repo: Repo, stop: str,
) -> None:
    tree = repo.dispatch("1")
    repo.push()
    script = RecoveryWorld(
        tree, passing(), passing(), then=until_stopped, client=env.client
    )

    status = await ended(env, script, repo, stop)

    assert states(status)[NODE] == NodeState.KILLED
    [archive] = repo.archive_refs()
    assert "only here" in git(repo.origin, "show", f"{archive}:{WROTE}")
    assert repo.remote_tip() == ""
    assert not tree.exists()
    await replay(script)


async def test_a_failed_recovery_answered_with_kill_keeps_what_its_agent_wrote(
    env: WorkflowEnvironment, repo: Repo,
) -> None:
    tree = repo.dispatch("1")
    repo.push()
    script = RecoveryWorld(tree, passing(), failing(2), client=env.client, press="KILL")

    status = await ended(env, script, repo)

    assert len(script.escalation_requests) == 1
    assert states(status)[NODE] == NodeState.KILLED
    [archive] = repo.archive_refs()
    assert "only here" in git(repo.origin, "show", f"{archive}:{WROTE}")
    assert not tree.exists()


async def test_a_recovery_that_cannot_be_committed_keeps_its_tree(
    env: WorkflowEnvironment, repo: Repo,
) -> None:
    """A lock git left behind stops the commit, so the tree is the only copy."""
    tree = repo.dispatch("1")
    pushed = repo.push()

    async def leave_a_lock() -> None:
        Path(git(tree, "rev-parse", "--absolute-git-dir").strip(), "index.lock").touch()

    script = RecoveryWorld(
        tree, passing(), failing(2), then=leave_a_lock, client=env.client, press="KILL"
    )

    status = await ended(env, script, repo)

    node = status.nodes[NODE]
    assert (node.state, node.landing_state) == (NodeState.KILLED, LandingState.KILLED)
    assert "branch archive failed: " in node.housekeeping_report
    assert "only here" in (tree / WROTE).read_text("utf-8")
    assert ref_exists(repo.repo, f"refs/heads/{BRANCH}")
    git(repo.origin, "merge-base", "--is-ancestor", pushed, BRANCH)

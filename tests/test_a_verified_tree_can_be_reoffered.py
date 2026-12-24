"""A landing whose recovery is spent can still offer the tree that passed (D-129).

A required check can fail for a reason that is not in the tree: an advisory
published overnight, the network, a flaky test. On 2026-11-02 a security
advisory failed one of plate-solver's required checks twice on an unmoved base.
The node had passed its gates and its judge both times. The page offered only
endings, the hour ran out, and six stories ended KILLED while the repository
was one small fix away from green.

So that page offers `RETRY`, and there it means "offer the verified tree again":
no key, no agent, no attempt. Held here as well: it is offered from no page
whose worktree holds anything but the verified tree, and only so many times; and
no older route offers a tree that failed its recovery either.
"""

from __future__ import annotations

import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import SalvageWorktreeInput
from factory.activities.merge_activities import SyncLandingBranchInput, SyncLandingBranchResult
from factory.activities import merge_activities
from factory.mergequeue.models import LandingConfig, LandingState
from factory.usage.models import Termination
from factory.verify.models import EscalationChoice
from factory.workgraph import workflow as wm
from factory.workgraph.models import NodeState
from factory.workgraph.worktree import ensure, salvage
from tests.test_142_us2_append_sites import _never_started
from tests.test_interpreter import (
    Attempt, ScriptedWorld, checks_failed_snapshot, conflict_snapshot, env,  # noqa: F401
    failing, merged_snapshot, one_node, passing, run_epic,
)
from tests.test_landing_poller_failure_is_visible import bounded
from tests.test_temporal_payload_shape import decode_as, payload_missing, payload_of

PATCH = "spent-landing-offers-its-verified-tree-v1"
REBASE_PATCH = "a-free-rebase-needs-the-verified-tree-v1"
CONFIG = LandingConfig(poll_interval_s=1, max_recovery_cycles=1)
ENDINGS = ["KILL", "PAUSE_EPIC", "KILL_EPIC"]
WITH_RETRY = ["RETRY", *ENDINGS]
RED = checks_failed_snapshot()
UNMOVED = "9" * 40


class Syncs(ScriptedWorld):
    """Each recovery sync takes the next scripted answer; the last repeats."""

    syncs: list[SyncLandingBranchResult] = []

    def _log(self, name: str, node_id: str | None = None) -> None:
        super()._log(name, node_id)
        if name == "sync_landing_branch" and self.syncs:
            self.landing_syncs["us1"] = (
                self.syncs.pop(0) if len(self.syncs) > 1 else self.syncs[0])


def world(env: Any, *polls: Any, press: str | None = "RETRY", us1: Any = None,
          syncs: Any = (), **kwargs: Any) -> Syncs:
    script = Syncs({"us1": us1 or [passing(), passing(), passing()]},
                   client=env.client, press=press, **kwargs)
    script.script_landing("us1", *polls)
    script.script_sync("us1", clean=True, base_ref=UNMOVED)
    script.syncs = list(syncs)
    return script


def answer(**fields: Any) -> SyncLandingBranchResult:
    return SyncLandingBranchResult(**{
        "clean": True, "base_ref": UNMOVED, "conflicted_files": (), "refused": False,
        "reason": "", **fields})


def offers(script: ScriptedWorld) -> list[list[str]]:
    return [[str(choice) for choice in r.choices] for r in script.escalation_requests]


async def end(env: Any, script: ScriptedWorld, **dials: Any) -> Any:
    status = await bounded(run_epic(
        env, script, graph=one_node(), landing_config=replace(CONFIG, **dials)))
    return status.nodes["us1"]


# --- the offer -------------------------------------------------------------------


async def test_a_spent_landing_can_offer_its_verified_tree_again(env):
    script = world(env, RED, RED, merged_snapshot())
    node = await end(env, script)

    assert offers(script) == [WITH_RETRY]
    [page] = script.escalation_requests
    assert "RETRY offers the verified tree again" in page.history_summary
    assert "spends no attempt" in page.history_summary
    # The dial is still named; what it no longer says is that a grant is futile.
    assert "max_recovery_cycles = 1" in page.exhausted_bound
    assert "only to see it fail again" not in page.exhausted_bound

    assert node.state == NodeState.MERGED
    assert len(script.enqueue_requests) == 3
    # One attempt for the ladder and one for the charged recovery, none for this.
    assert node.attempt == 2 and len(script.key_requests) == 2
    assert node.recovery_cycles == 1
    calls = script.sequence("us1")
    after = calls[calls.index("send_escalation") + 1:]
    assert after == ["poll_landing", "sync_landing_branch", "salvage_worktree",
                     "prepare_landing_pr", "open_landing_pr", "enqueue_landing",
                     "poll_landing", "remove_worktree"]
    # Offered again on a head of its own, so the forge runs the checks again.
    assert [r.reoffer for r in script.salvages if r.node_id == "us1"] == [0, 0, 1]


async def test_silence_on_that_page_still_ends_the_node(env):
    script = world(env, RED, RED, press=None)
    node = await end(env, script)
    assert offers(script) == [WITH_RETRY]
    assert node.state == NodeState.KILLED and node.landing_state == LandingState.KILLED
    assert script.escalation_requests[0].default_choice is None


async def test_the_offer_runs_out(env):
    """Asked twice and red twice, the page stops selling the same answer."""
    script = world(env, *[RED] * 5)
    node = await end(env, script)
    assert offers(script) == [WITH_RETRY, WITH_RETRY, ENDINGS]
    assert "only to see it fail again" in script.escalation_requests[-1].exhausted_bound
    assert len(script.enqueue_requests) == 4 and len(script.key_requests) == 2
    assert [r.reoffer for r in script.salvages if r.node_id == "us1"] == [0, 0, 1, 2]
    assert node.state == NodeState.KILLED


async def test_a_tree_that_no_longer_merges_gets_the_recovery_the_page_named(env):
    script = world(env, RED, RED, merged_snapshot(), syncs=[
        answer(), answer(clean=False, conflicted_files=("src/a.py",))])
    node = await end(env, script)
    assert "one recovery attempt" in script.escalation_requests[0].history_summary
    assert node.state == NodeState.MERGED
    assert [k.persona for k in script.key_requests] == ["implementer", "implementer", "debugger"]
    assert all(r.reoffer == 0 for r in script.salvages)


async def test_a_press_that_could_not_reach_the_target_is_given_back(env):
    """Nothing touched the worktree, so the tree is as verified as it was."""
    unreachable = answer(refused=True, reason="could not resolve host (scripted)",
                         tree_untouched=True)
    script = world(env, RED, RED, merged_snapshot(),
                   syncs=[answer(), unreachable, unreachable, unreachable, answer()])
    node = await end(env, script)

    # More failed fetches than the node has re-offers, and none of them spent one.
    assert offers(script) == [WITH_RETRY] * 4
    first, *again = [page.history_summary for page in script.escalation_requests]
    assert "scripted" not in first
    for summary in again:
        assert "could not resolve host (scripted)" in summary and "was not counted" in summary
        assert "RETRY offers the verified tree again" in summary
    assert node.state == NodeState.MERGED and node.attempt == 2
    assert [r.reoffer for r in script.salvages if r.node_id == "us1"] == [0, 0, 1]


# --- where it is not offered --------------------------------------------------------


async def test_a_recovery_that_failed_leaves_nothing_verified_to_offer(env):
    script = world(env, RED, us1=[passing(), failing(2)], press="KILL")
    await end(env, script)
    assert offers(script) == [ENDINGS]


async def test_a_refused_answer_does_not_reopen_the_offer(env):
    """The scheduler raises that page again, from the site that can offer a tree."""
    script = world(env, RED, us1=[passing(), failing(2)], press=None, expiry_state="LATER")
    node = await end(env, script)
    assert offers(script) == [ENDINGS] * 3
    assert node.state == NodeState.KILLED and len(script.enqueue_requests) == 1


async def test_a_conflict_is_not_a_check_somebody_can_fix_elsewhere(env):
    script = world(env, RED, conflict_snapshot(), press="KILL")
    await end(env, script, max_free_rebases=0)
    assert offers(script) == [ENDINGS]


async def test_a_reoffer_that_could_not_sync_offers_only_endings(env):
    script = world(env, RED, RED, syncs=[answer(), answer(refused=True, reason="no fetch")],
                   expiry_state="KILL")
    node = await end(env, script)
    assert offers(script) == [WITH_RETRY, ENDINGS]
    assert node.state == NodeState.KILLED and len(script.enqueue_requests) == 2


MOVED = replace(RED, base_sha="5" * 40)


async def refused_answer_after(env: Any, monkeypatch: Any, recovery: Attempt) -> tuple[Any, Any]:
    """A moved base collides, its recovery comes to nothing, and the page's answer is
    one nobody offered, so the landing goes back to where a moved base rebases free.

    The node's one collision rerun is taken as already used.
    """
    patched = wm.workflow.patched
    monkeypatch.setattr(wm.workflow, "patched",
                        lambda name: name != "collision-rerun-v1" and patched(name))
    script = world(env, MOVED, merged_snapshot(), press=None, expiry_state="LATER",
                   us1=[passing(), recovery, failing(2), failing(2)],
                   syncs=[answer(clean=False, conflicted_files=("a.py",)),
                          answer(base_ref="5" * 40)])
    return script, await end(env, script)


@pytest.mark.parametrize("recovery", [failing(2), Attempt(gates=[_never_started()])])
async def test_a_free_rebase_never_offers_a_tree_its_recovery_left_behind(
    env, monkeypatch, recovery,
):
    script, node = await refused_answer_after(env, monkeypatch, recovery)
    assert len(script.enqueue_requests) == 1, "only the tree that passed was ever offered"
    assert node.state == NodeState.KILLED


# --- the head it is offered on ---------------------------------------------------------


@pytest.fixture
def worktree(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run([*git, "init", "--quiet", "-b", "main", str(repo)], check=True)
    (repo / "a.txt").write_text("a\n")
    subprocess.run([*git, "add", "-A"], cwd=repo, check=True)
    subprocess.run([*git, "commit", "--quiet", "-m", "base"], cwd=repo, check=True)
    return Path(ensure(repo, "epic", "us1", factory_root=tmp_path / "f").path)


async def test_a_failed_fetch_is_told_apart_from_a_worktree_that_is_gone(
    worktree, tmp_path, monkeypatch,
):
    """The repository has no `origin` to fetch from, which is a refusal either way."""
    monkeypatch.setenv("ERGANE_ROOT", str(tmp_path / "f"))

    async def sync(node: str) -> SyncLandingBranchResult:
        return await merge_activities.sync_landing_branch(
            SyncLandingBranchInput("epic", node, str(tmp_path / "repo")))

    (worktree / "a.txt").write_text("uncommitted\n")
    unreachable, gone = await sync("us1"), await sync("us2")
    assert unreachable.refused and unreachable.tree_untouched and unreachable.reason
    assert (worktree / "a.txt").read_text() == "uncommitted\n"
    assert gone.refused and not gone.tree_untouched


def test_each_reoffer_is_a_new_commit_of_the_same_tree(worktree, tmp_path):
    def commit(reoffer: int) -> str:
        return salvage("epic", "us1", termination=Termination.COMPLETED, attempt=2,
                       factory_root=tmp_path / "f", reoffer=reoffer)

    def tree(sha: str) -> str:
        return subprocess.run(["git", "rev-parse", f"{sha}^{{tree}}"], cwd=worktree,
                              check=True, capture_output=True, text=True).stdout

    first = commit(0)
    assert commit(0) == first
    again = commit(1)
    assert again != first and tree(again) == tree(first)
    # The activity may run twice for one re-offer; the branch gains one commit.
    assert commit(1) == again
    assert commit(2) not in (first, again)


def test_an_older_salvage_request_reads_as_no_reoffer():
    request = SalvageWorktreeInput("epic", "us1", Termination.COMPLETED, 2, reoffer=1)
    assert decode_as(payload_of(request), SalvageWorktreeInput) == request
    assert decode_as(payload_missing(request, "reoffer"), SalvageWorktreeInput).reoffer == 0


# --- replay -------------------------------------------------------------------------------


@pytest.mark.parametrize("patched", [True, False])
@pytest.mark.parametrize("press", ["RETRY", "KILL"])
async def test_spent_landing_histories_replay_on_both_sides_of_the_patch(
    env, monkeypatch, patched, press,
):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == PATCH else original(name))
    script = world(env, RED, RED, merged_snapshot(), press=press)
    await end(env, script)
    assert offers(script)[0] == (WITH_RETRY if patched else ENDINGS)
    history = await script.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)


@pytest.mark.parametrize("patched", [True, False])
async def test_free_rebase_histories_replay_on_both_sides_of_the_patch(env, monkeypatch, patched):
    original = wm.workflow.patched
    if not patched:
        monkeypatch.setattr(wm.workflow, "patched",
                            lambda name: False if name == REBASE_PATCH else original(name))
    script, _ = await refused_answer_after(env, monkeypatch, failing(2))
    assert len(script.enqueue_requests) == (1 if patched else 2)
    history = await script.handle.fetch_history()
    monkeypatch.setattr(wm.workflow, "patched", original)
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)

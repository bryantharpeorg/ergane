"""A slow forge call holds one thread, never the worker's event loop.

The landing activities are `async def` and used to call the forge directly, and
the forge spawns `gh` and waits. The worker runs one event loop, so one slow
`gh` stopped every heartbeat on that worker, and a hung one, with no time limit
on the subprocess, stopped them for good: agents that were working got killed
for going quiet.

Two properties hold it shut. Each activity's forge work runs off the loop, and
no `gh` subprocess runs without a time limit.

The first is asserted without a clock. The forge here answers only after the
event loop has run something for it, which is exactly what a loop stuck inside
the forge call cannot do. Put a direct call back in any of the activities and
its forge gives up waiting for the loop.
"""

from __future__ import annotations

import asyncio
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import attestation_activities, merge_activities
from factory.attestation.intake import IntakeResult
from factory.mergequeue import gh as gh_module
from factory.mergequeue.forge import LandingPolicy, Proposal, RepositoryDescription
from factory.mergequeue.gh import GH_UNAVAILABLE, GhClient, GhError
from factory.mergequeue.models import PrSnapshot
from factory.workgraph import workflow
from factory.workgraph import worktree as worktrees

TARGET = "/srv/target"
PR = 7

#: How long a forge waits for a loop that is stuck in the forge call. Only a
#: failing run ever spends it.
GIVE_UP_S = 5

SNAPSHOT = PrSnapshot(
    state="OPEN", is_draft=False, auto_merge_requested=True,
    merge_state_status="CLEAN", merged_at=None, closed_at=None,
    failing_required_checks=(), observed_at="2026-12-23T00:00:00Z",
)


def _wait_for_the_loop(loop: asyncio.AbstractEventLoop) -> None:
    asyncio.run_coroutine_threadsafe(asyncio.sleep(0), loop).result(GIVE_UP_S)


class LoopDependentForge:
    """Answers `answers[operation]`, once the event loop has run in the meantime."""

    def __init__(self, loop: asyncio.AbstractEventLoop, answers: dict[str, Any]) -> None:
        self._loop = loop
        self._answers = answers
        self.asked: list[str] = []

    def __getattr__(self, operation: str) -> Any:
        if operation not in self._answers:
            raise AttributeError(operation)

        def answer(*_args: Any, **_kwargs: Any) -> Any:
            self.asked.append(operation)
            _wait_for_the_loop(self._loop)
            return self._answers[operation]

        return answer


LANDING_ACTIVITIES = {
    "open_landing_pr": (
        merge_activities.open_landing_pr,
        merge_activities.OpenLandingPrInput(
            epic_id="069-x", node_id="us1", target_repo=TARGET,
            branch="factory/069-x/us1", title="t", body_file="/scratch/body.md",
        ),
        {"find_proposal": None, "open_proposal": Proposal(PR, "https://example.invalid/pull/7")},
    ),
    "enqueue_landing": (
        merge_activities.enqueue_landing,
        merge_activities.EnqueueLandingInput(PR, "squash", TARGET),
        {"request_landing": None},
    ),
    "poll_landing": (
        merge_activities.poll_landing,
        merge_activities.PollLandingInput(PR, TARGET),
        {"observe_proposal": SNAPSHOT},
    ),
    "disable_auto_merge": (
        merge_activities.disable_auto_merge,
        merge_activities.DisableAutoMergeInput(PR, TARGET),
        {"withdraw_landing": None},
    ),
    "validate_target_repo": (
        merge_activities.validate_target_repo,
        merge_activities.ValidateTargetRepoInput(TARGET),
        {
            "describe_repository": RepositoryDescription(
                address="acme/app", default_branch="main", visibility="PUBLIC"
            ),
            "landing_policy": LandingPolicy(
                branch="main", gates_on_named_checks=True, required_checks=("test",),
                lands_without_a_human=True, landing_title_from_proposal=True,
            ),
        },
    ),
}


@pytest.mark.parametrize("name", LANDING_ACTIVITIES)
async def test_a_landing_activity_leaves_the_loop_free_while_the_forge_answers(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    activity, request, answers = LANDING_ACTIVITIES[name]
    forge = LoopDependentForge(asyncio.get_running_loop(), answers)
    monkeypatch.setattr(merge_activities, "_client_factory", lambda *, repo_path: forge)
    monkeypatch.setattr(
        worktrees, "resolve_landing_base",
        lambda _target: worktrees.LandingBase("main", worktrees.LANDING_BASE_MANIFEST, ""),
    )
    monkeypatch.setattr(worktrees, "push_branch", lambda *_a, **_k: "a" * 40)

    await ActivityEnvironment().run(activity, request)

    assert forge.asked == list(answers)


async def test_collecting_landed_evidence_leaves_the_loop_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It downloads whole run artifacts, the slowest forge call there is."""
    (tmp_path / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\ngates:\n  test: pytest\n"
    )
    loop = asyncio.get_running_loop()
    forge = object()
    given: list[Any] = []

    def slow_intake(_root: Path, _policy: Any, handed: Any, **_facts: Any) -> IntakeResult:
        given.append(handed)
        _wait_for_the_loop(loop)
        return IntakeResult(status="attached")

    monkeypatch.setattr(attestation_activities, "intake_landed_evidence", slow_intake)
    monkeypatch.setattr(
        attestation_activities, "resolve_forge_for_repo", lambda *, repo_path: forge
    )

    result = await ActivityEnvironment().run(
        attestation_activities.collect_landed_evidence,
        attestation_activities.CollectLandedEvidenceInput(
            target=str(tmp_path), epic_id="069-x", node_id="us1", landed_revision="b" * 40
        ),
    )

    assert result.status == "attached"
    assert given == [forge]


@pytest.mark.parametrize(
    "ask",
    [
        lambda client: client.poll_pr(PR),
        lambda client: client.enqueue_pr(PR, merge_method="squash"),
        lambda client: client.run_failed_log("503"),
        lambda client: client.download_run_artifact(503, "logs", "/scratch/evidence"),
    ],
    ids=["poll", "enqueue", "failed-log", "download"],
)
def test_a_gh_that_never_answers_is_a_forge_that_is_unavailable(
    ask: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    limits: list[float | None] = []

    def hung(command: list[str], *, timeout: float | None = None, **_kwargs: Any) -> Any:
        limits.append(timeout)
        raise subprocess.TimeoutExpired(command, timeout or 0)

    monkeypatch.setattr(gh_module.subprocess, "run", hung)

    with pytest.raises(GhError) as refused:
        ask(GhClient(repo=TARGET))

    assert refused.value.kind == GH_UNAVAILABLE
    assert len(limits) == 1
    assert limits[0] is not None and limits[0] > 0


def test_a_hung_gh_is_ended_before_its_activity_is_given_up_on() -> None:
    """A thread cannot be cancelled, so the subprocess limit is what ends it.

    It must fall inside the time the workflow allows the activity, or the
    refusal arrives after nobody is waiting for it.
    """
    landing_allowance = workflow._FAST["start_to_close_timeout"].total_seconds()

    assert gh_module.GH_TIMEOUT_S < landing_allowance


class ArmableForge:
    """One proposal's auto-merge arm, whose arming holds until it is let go."""

    def __init__(self) -> None:
        self.armed = False
        self.arming = threading.Event()
        self.let_go = threading.Event()

    def request_landing(
        self, _proposal: int, *, declared_method: str, head_revision: str | None
    ) -> None:
        self.arming.set()
        assert self.let_go.wait(GIVE_UP_S)
        self.armed = True

    def withdraw_landing(self, _proposal: int, *, unless_queued: bool = False) -> bool:
        self.armed = False
        return False


async def test_a_withdrawal_waits_for_the_request_it_withdraws(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A kill during a re-sent enqueue must leave the proposal unarmed.

    On threads of their own the withdrawal could answer first and the request
    then armed a landing its epic had already given up on.
    """
    forge = ArmableForge()
    monkeypatch.setattr(merge_activities, "_client_factory", lambda *, repo_path: forge)

    enqueue = asyncio.create_task(
        ActivityEnvironment().run(
            merge_activities.enqueue_landing,
            merge_activities.EnqueueLandingInput(PR, "squash", TARGET),
        )
    )
    assert await asyncio.to_thread(forge.arming.wait, GIVE_UP_S)
    withdraw = asyncio.create_task(
        ActivityEnvironment().run(
            merge_activities.disable_auto_merge,
            merge_activities.DisableAutoMergeInput(PR, TARGET),
        )
    )
    done, _ = await asyncio.wait({withdraw}, timeout=0.2)
    assert not done, "the withdrawal answered while the request was still being made"

    forge.let_go.set()
    assert (await enqueue).rejected is False
    assert (await withdraw).failed is False
    assert forge.armed is False

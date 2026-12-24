"""Whole scheduling passes recorded before a change still replay after it.

The roadmap is AUTO_UPGRADE: a run that is open when a worker is deployed moves
to the new code at its next workflow task, and that code must issue exactly the
commands the run's history already holds. On 2026-09-10 a live run stopped
answering because one activity had been inserted ahead of another with no
`workflow.patched` marker, and nothing in the suite noticed: the only committed
roadmap histories covered signals, and every other replay test replayed a
history the current code had just written.

These histories were recorded with `run_roadmap` from commit 5d6ccb5a. A failure
here means the change needs its own `workflow.patched` marker, with the old
commands kept on the other branch. **Never regenerate one of these files to make
the test pass**: a regenerated history proves only that the code agrees with
itself. Add a new file beside them for a new shape instead.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from temporalio.client import WorkflowHistory
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.roadmap.workflow import RoadmapWorkflow
from factory.worker import _WorkerRevisionInterceptor

FIXTURES = Path(__file__).parent / "fixtures" / "roadmap_full_pass"

#: What each recorded run did.
RECORDED = {
    # An attested spec, a ready spec whose stories have all landed, and a ready
    # spec that dispatches, lands, and ends the run in continue-as-new.
    "landed_built_and_dispatched",
    # A drift read that fails and is reported, one spec parked at preflight, and
    # a second pass that dispatches the next one.
    "park_then_next_dispatches",
    # Limit 2: one child held open, the second spec parked, every operator
    # signal arriving while that child runs, and a third spec left waiting.
    "signals_beside_a_running_child",
    # A child epic terminated by the operator, which failed the whole run.
    "terminated_child_failed_the_run",
    # Nothing to dispatch and an idle interval set: the run waits, a `rescan`
    # wakes it, and it continues as new.
    "idle_woken_by_rescan",
}


async def _replay(name: str) -> Exception | None:
    """Replay one recorded run and return what went wrong, if anything."""
    history = WorkflowHistory.from_json(
        "roadmap-specs",
        json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8")),
    )
    # A different build than the one that recorded the run, as in a deploy.
    result = await Replayer(
        workflows=[RoadmapWorkflow],
        interceptors=[_WorkerRevisionInterceptor("b0b0b0b")],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(history, raise_on_replay_failure=False)
    return result.replay_failure


def test_every_recorded_history_is_replayed() -> None:
    """A history dropped from the directory, or added to it unnamed, is noticed."""
    assert {path.stem for path in FIXTURES.glob("*.json")} == RECORDED


@pytest.mark.parametrize("name", sorted(RECORDED))
async def test_a_recorded_pass_replays_on_the_current_code(name: str) -> None:
    failure = await _replay(name)
    assert failure is None, failure


async def test_the_histories_notice_an_unmarked_reorder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The control: the reported change, made again, fails the replay."""
    landed, drift = RoadmapWorkflow._compute_landed, RoadmapWorkflow._compute_drift
    monkeypatch.setattr(RoadmapWorkflow, "_compute_landed", drift)
    monkeypatch.setattr(RoadmapWorkflow, "_compute_drift", landed)

    failure = await _replay("landed_built_and_dispatched")

    assert failure is not None
    assert "TMPRL1100" in str(failure)

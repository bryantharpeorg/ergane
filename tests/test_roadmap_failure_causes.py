"""One cause that stops many specs is one thing to tell the operator.

On 2026-08-19 a git fault that could not clear by itself failed the drift read of
every landed spec in the corpus, on every tick. Each failure was reported by
itself, and because each text named a different spec, each looked new: 63 messages
in five minutes. The run then finished, which counted as a recovery, so the
throttle started over at the next tick.

`tests/test_roadmap_failure_notifications.py` holds what was already true: a run
that fails reports its failure verbatim, and repeats of it page at runs 1, 3, 9.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ApplicationError, CancelledError
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment

from factory.activities.notify_activities import (
    RecordRoadmapFailureInput,
    ResetRoadmapFailuresInput,
    record_roadmap_failure,
    reset_roadmap_failures,
)
from factory.notify.messages import roadmap_failure_cause, roadmap_spec_failure
from factory.roadmap.models import SpecState
from factory.roadmap.workflow import RoadmapWorkflow, _should_notify_failure
from tests.test_roadmap_failure_notifications import (
    NotificationRecorder,
    _failure_count_from,
    env,
    run_roadmap_with_notifications,
)
from tests.roadmap_script import _SCRIPT, _SCRIPT_RETURN_NONE
from tests.test_roadmap_scheduler import RoadmapWorld, build_corpus

ROADMAP = "roadmap-specs"
SPECS = [f"{number:03d}-a-landed-spec" for number in range(1, 64)]
FETCH_FAULT = "git fetch --quiet origin failed: refusing to update refs/tags/v0.1.0"


class Store:
    """The two activities against one scratch store, as named runs call them.

    `chain` is the chain of runs the caller belongs to, when it is not its own.
    """

    def __init__(self, tmp_path: Path) -> None:
        self._db = str(tmp_path / "verification.db")
        self._calls = 0

    async def _run(self, activity: Any, request: Any, run: str, call: str) -> Any:
        environment = ActivityEnvironment()
        environment.info = replace(
            environment.info, workflow_run_id=run, activity_id=call
        )
        return await environment.run(activity, request)

    async def record(
        self, run: str, text: str, *, call: str | None = None, chain: str = ""
    ) -> int:
        self._calls += 1
        result = await self._run(
            record_roadmap_failure,
            RecordRoadmapFailureInput(
                db_path=self._db, roadmap_id=ROADMAP, failure_text=text, chain_id=chain
            ),
            run,
            call or str(self._calls),
        )
        return result.count

    async def finish(self, run: str, *, chain: str = "") -> int:
        """The run ended without raising: what recovery it has to report."""
        self._calls += 1
        return await self._run(
            reset_roadmap_failures,
            ResetRoadmapFailuresInput(
                db_path=self._db, roadmap_id=ROADMAP, chain_id=chain
            ),
            run,
            str(self._calls),
        )


@pytest.fixture
def failures(tmp_path: Path) -> Store:
    return Store(tmp_path)


async def _degraded_run(failures: Store, run: str, detail: str = FETCH_FAULT) -> list[int]:
    """One run whose every drift read fails for one reason; the counts it pages at."""
    counts = [
        await failures.record(run, roadmap_spec_failure("drift_for_spec", spec, detail))
        for spec in SPECS
    ]
    return [count for count in counts if _should_notify_failure(count)]


async def test_one_cause_across_every_spec_pages_once(failures: Store) -> None:
    assert await _degraded_run(failures, "run-1") == [1]


async def test_a_cause_that_persists_keeps_its_throttle_from_run_to_run(
    failures: Store,
) -> None:
    """A run that finishes with its reads failing has not recovered from anything."""
    pages: list[int] = []
    for number in range(1, 10):
        pages += await _degraded_run(failures, f"run-{number}")
        assert await failures.finish(f"run-{number}") == 0
    assert pages == [1, 3, 9]


async def test_the_first_clean_run_reports_the_recovery_once(failures: Store) -> None:
    for number in (1, 2):
        await _degraded_run(failures, f"run-{number}")
        await failures.finish(f"run-{number}")

    assert await failures.finish("run-3") == 2
    assert await failures.finish("run-4") == 0
    # And the same fault, when it comes back, is news again.
    assert await _degraded_run(failures, "run-5") == [1]


async def test_a_cause_that_stops_is_forgotten_while_another_goes_on(
    failures: Store,
) -> None:
    for number in (1, 2):
        await failures.record(f"run-{number}", "the proxy is down")
        await _degraded_run(failures, f"run-{number}")
        await failures.finish(f"run-{number}")
    await _degraded_run(failures, "run-3")
    assert await failures.finish("run-3") == 0

    assert await failures.record("run-4", "the proxy is down") == 1


async def test_two_causes_in_one_run_are_two_things_to_say(failures: Store) -> None:
    first = await failures.record(
        "run-1", roadmap_spec_failure("drift_for_spec", SPECS[0], FETCH_FAULT)
    )
    second = await failures.record(
        "run-1", roadmap_spec_failure("drift_for_spec", SPECS[1], "no such revision")
    )
    assert (first, second) == (1, 1)


async def test_a_retried_record_still_reports_its_count(failures: Store) -> None:
    """The first attempt committed and lost its worker before it could answer.

    Reading its own row as "already said" would mean nobody is ever told.
    """
    assert await failures.record("run-1", FETCH_FAULT, call="7") == 1
    assert await failures.record("run-1", FETCH_FAULT, call="7") == 1
    assert await failures.record("run-1", FETCH_FAULT, call="8") == 0


async def test_the_run_that_continues_a_failed_one_is_no_recovery(
    failures: Store,
) -> None:
    ended = "child epic for 001-alpha ended without a result"
    assert await failures.record("run-1", ended, chain="run-1") == 1
    assert await failures.finish("run-2", chain="run-1") == 0

    assert await failures.record("run-3", ended, chain="run-3") == 2
    assert await failures.finish("run-4", chain="run-4") == 2


async def test_each_run_of_a_chain_counts_the_cause_it_meets(failures: Store) -> None:
    """Activity ids start over in each run, so the continuing run's call can carry
    the very id that counted the cause. That is a second meeting, not a retry.
    """
    assert await failures.record("run-1", FETCH_FAULT, call="7", chain="run-1") == 1
    assert await failures.record("run-2", FETCH_FAULT, call="7", chain="run-1") == 2
    assert await failures.record("run-2", FETCH_FAULT, call="8", chain="run-1") == 0


def test_the_cause_leaves_out_the_spec_wherever_the_text_names_it() -> None:
    texts = [
        roadmap_spec_failure(
            "drift_for_spec", spec, f"cannot read /srv/specs/{spec}/spec.md: denied"
        )
        for spec in SPECS
    ]
    assert len({roadmap_failure_cause(text) for text in texts}) == 1
    # The operator still reads which spec it was.
    assert SPECS[0] in texts[0]


@pytest.mark.parametrize(
    "text",
    [
        "the corpus reader is broken",
        "child epic for 001-alpha ended without a result: TerminatedError: Terminated",
        "",
    ],
)
def test_a_failure_that_is_not_one_specs_read_is_its_own_cause(text: str) -> None:
    assert roadmap_failure_cause(text) == text


async def test_the_operator_hears_of_a_persistent_fault_three_times_in_nine_ticks(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """The whole path: every tick finishes, and every drift read in it fails."""
    specs_root = build_corpus(
        tmp_path, {spec: dict(state=SpecState.LANDED) for spec in SPECS[:4]}
    )
    recorder = NotificationRecorder()

    def broken(request: Any) -> bool:
        raise ApplicationError(FETCH_FAULT, non_retryable=True)

    async def tick(number: int, world: RoadmapWorld) -> None:
        async with run_roadmap_with_notifications(
            env, world, str(specs_root), recorder, workflow_id=f"{ROADMAP}-tick-{number}"
        ) as handle:
            await handle.result()

    for number in range(1, 10):
        await tick(number, RoadmapWorld(drift_runner=broken))

    assert [_failure_count_from(call.message) for call in recorder.calls] == [1, 3, 9]
    assert SPECS[0] in recorder.calls[0].message
    assert FETCH_FAULT in recorder.calls[0].message

    recorder.calls.clear()
    await tick(10, RoadmapWorld())
    assert len(recorder.calls) == 1
    assert "recover" in recorder.calls[0].message.lower()


@pytest.mark.parametrize(
    "ending",
    [ApplicationError("the epic broke", non_retryable=True), _SCRIPT_RETURN_NONE],
    ids=["failed", "returned-nothing"],
)
async def test_an_epic_that_ends_badly_every_tick_keeps_its_throttle(
    env: WorkflowEnvironment, tmp_path: Path, ending: Any
) -> None:
    """The tick reaps the epic and continues as new, and that run finds nothing to do.

    Taken for a recovery, that finish sent a second message and started the count
    over, so every tick was two messages for as long as the epic kept failing.
    """
    specs_root = build_corpus(tmp_path, {"001-alpha": dict(state=SpecState.READY)})
    recorder = NotificationRecorder()

    async def tick(number: int, statuses: dict[str, Any]) -> None:
        async with run_roadmap_with_notifications(
            env,
            RoadmapWorld(),
            str(specs_root),
            recorder,
            statuses=statuses,
            workflow_id=f"{ROADMAP}-tick-{number}",
        ) as handle:
            await handle.result()

    for number in range(1, 10):
        await tick(number, {"001-alpha": ending})
    assert [_failure_count_from(call.message) for call in recorder.calls] == [1, 3, 9]

    recorder.calls.clear()
    await tick(10, {})
    [notice] = recorder.calls
    assert "recovered after 9" in notice.message


async def test_a_fault_that_returns_while_a_roadmap_works_is_heard_again(
    env: WorkflowEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Six epics one after another are one chain of runs, and can take days.

    The fault is there at the start, is fixed for two epics and then comes back.
    Counted once for the whole chain, its return was never told to anybody.
    """
    specs = {f"00{number}-ready": dict(state=SpecState.READY) for number in range(1, 7)}
    specs_root = build_corpus(
        tmp_path, {**specs, "900-landed": dict(state=SpecState.LANDED)}
    )
    recorder = NotificationRecorder()
    finished: list[str] = []
    monkeypatch.setattr(_SCRIPT, "on_complete", finished.append)

    def drift(request: Any) -> bool:
        if len(finished) in (0, 3, 4, 5):
            raise ApplicationError(FETCH_FAULT, non_retryable=True)
        return False

    async with run_roadmap_with_notifications(
        env, RoadmapWorld(drift_runner=drift), str(specs_root), recorder,
        workflow_id=ROADMAP,
    ) as handle:
        await handle.result()

    assert len(finished) == 6
    assert [_failure_count_from(call.message) for call in recorder.calls] == [1, 3]


async def _wake_until(env: WorkflowEnvironment, workflow_id: str, done: Any) -> None:
    """Send `rescan` until `done()`; one sent as a run ends is lost with that run."""

    async def nudge() -> None:
        while not done():
            await env.client.get_workflow_handle(workflow_id).signal("rescan")
            await asyncio.sleep(0.05)

    await asyncio.wait_for(nudge(), timeout=60)


async def test_an_idle_roadmap_reports_a_recovery_and_hears_the_fault_return(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """It never finishes, so nothing used to clear its causes.

    A fault that was fixed and came back weeks later went on from its old count:
    no message at first, and then one that called the runs consecutive.
    """
    specs_root = build_corpus(tmp_path, {SPECS[0]: dict(state=SpecState.LANDED)})
    recorder = NotificationRecorder()
    broken = True

    def drift(request: Any) -> bool:
        if broken:
            raise ApplicationError(FETCH_FAULT, non_retryable=True)
        return False

    async with run_roadmap_with_notifications(
        env,
        RoadmapWorld(drift_runner=drift),
        str(specs_root),
        recorder,
        workflow_id=ROADMAP,
        idle_rescan_s=3600,
    ):
        await _wake_until(env, ROADMAP, lambda: len(recorder.calls) == 1)
        broken = False
        await _wake_until(env, ROADMAP, lambda: len(recorder.calls) == 2)
        broken = True
        await _wake_until(env, ROADMAP, lambda: len(recorder.calls) == 3)
        await env.client.get_workflow_handle(ROADMAP).terminate()

    first, recovery, again = [call.message for call in recorder.calls]
    assert _failure_count_from(first) == 1
    assert "recovered after" in recovery
    assert _failure_count_from(again) == 1


async def test_an_idle_roadmap_outlives_a_store_it_cannot_write(
    env: WorkflowEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No schedule starts this one again, so its housekeeping may not end it."""
    passes = 0

    async def unwritable(self: RoadmapWorkflow, request: Any) -> None:
        nonlocal passes
        passes += 1
        raise ApplicationError("the store is unwritable")

    monkeypatch.setattr(RoadmapWorkflow, "_report_run_success", unwritable)
    specs_root = build_corpus(tmp_path, {SPECS[0]: dict(state=SpecState.LANDED)})
    async with run_roadmap_with_notifications(
        env,
        RoadmapWorld(),
        str(specs_root),
        NotificationRecorder(),
        workflow_id=ROADMAP,
        idle_rescan_s=3600,
    ):
        await _wake_until(env, ROADMAP, lambda: passes >= 3)
        await env.client.get_workflow_handle(ROADMAP).terminate()


async def test_a_cancel_that_lands_in_the_idle_report_still_ends_the_roadmap(
    env: WorkflowEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def cancelled(self: RoadmapWorkflow, request: Any) -> None:
        raise CancelledError("cancelled")

    monkeypatch.setattr(RoadmapWorkflow, "_report_run_success", cancelled)
    specs_root = build_corpus(tmp_path, {SPECS[0]: dict(state=SpecState.LANDED)})
    async with run_roadmap_with_notifications(
        env,
        RoadmapWorld(),
        str(specs_root),
        NotificationRecorder(),
        workflow_id=ROADMAP,
        idle_rescan_s=3600,
    ) as handle:
        with pytest.raises(WorkflowFailureError):
            await asyncio.wait_for(handle.result(), timeout=60)

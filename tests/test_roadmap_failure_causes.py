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

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment

from factory.activities.notify_activities import (
    RecordRoadmapFailureInput,
    ResetRoadmapFailuresInput,
    record_roadmap_failure,
    reset_roadmap_failures,
)
from factory.notify.messages import roadmap_failure_cause, roadmap_spec_failure
from factory.roadmap.models import SpecState
from factory.roadmap.workflow import _should_notify_failure
from tests.test_roadmap_failure_notifications import (
    NotificationRecorder,
    _failure_count_from,
    env,
    run_roadmap_with_notifications,
)
from tests.test_roadmap_scheduler import RoadmapWorld, build_corpus

ROADMAP = "roadmap-specs"
SPECS = [f"{number:03d}-a-landed-spec" for number in range(1, 64)]
FETCH_FAULT = "git fetch --quiet origin failed: refusing to update refs/tags/v0.1.0"


class Store:
    """The two activities against one scratch store, as named runs call them."""

    def __init__(self, tmp_path: Path) -> None:
        self._db = str(tmp_path / "verification.db")
        self._calls = 0

    async def _run(self, activity: Any, request: Any, run: str, call: str) -> Any:
        environment = ActivityEnvironment()
        environment.info = replace(
            environment.info, workflow_run_id=run, activity_id=call
        )
        return await environment.run(activity, request)

    async def record(self, run: str, text: str, *, call: str | None = None) -> int:
        self._calls += 1
        result = await self._run(
            record_roadmap_failure,
            RecordRoadmapFailureInput(
                db_path=self._db, roadmap_id=ROADMAP, failure_text=text
            ),
            run,
            call or str(self._calls),
        )
        return result.count

    async def finish(self, run: str) -> int:
        """The run ended without raising: what recovery it has to report."""
        self._calls += 1
        return await self._run(
            reset_roadmap_failures,
            ResetRoadmapFailuresInput(db_path=self._db, roadmap_id=ROADMAP),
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

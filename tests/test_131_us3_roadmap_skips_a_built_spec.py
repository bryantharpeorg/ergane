"""US3 of 131: a ready spec whose stories have already landed is not paid for."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.roadmap.models import LandedKind, LandedStatus, SpecState
from factory.roadmap.workflow import RoadmapStatus
from factory.workgraph.models import WorkGraph
from tests.roadmap_script import _SCRIPT
from tests.test_roadmap_scheduler import (
    RoadmapWorld,
    _ActivityRecordingInterceptor,
    build_corpus,
    run_roadmap,
)


@pytest.fixture
async def env() -> AsyncIterator[WorkflowEnvironment]:
    environment = await WorkflowEnvironment.start_time_skipping()
    _SCRIPT.statuses = {}
    _SCRIPT.on_dispatch = None
    _SCRIPT.on_complete = None
    _SCRIPT.hold = set()
    try:
        yield environment
    finally:
        await environment.shutdown()
        _SCRIPT.statuses = {}
        _SCRIPT.on_dispatch = None
        _SCRIPT.on_complete = None
        _SCRIPT.hold = set()


def _built_landed(spec_dir: str):
    def resolve(request: Any) -> LandedStatus | None:
        if request.spec_dir == spec_dir:
            return LandedStatus(landed=True, kind=LandedKind.OBSERVED)
        return None

    return resolve


async def test_query_agrees_with_the_pass_about_a_built_spec(
    env: WorkflowEnvironment,
    tmp_path: Path,
) -> None:
    """US3-S2: the read-only query uses the pass's cached landed answer."""
    specs_root = build_corpus(
        tmp_path,
        {"001-built": dict(state=SpecState.READY)},
    )
    world = RoadmapWorld(
        landed_runner=_built_landed("001-built"),
        drift_runner=lambda request: False,
    )

    async with run_roadmap(
        env,
        world,
        str(specs_root),
        hold_specs={"epic-001-built"},
    ) as handle:
        # The query is specified against a completed scheduling pass. A corpus
        # row can be visible while the landed activity is still outstanding.
        await asyncio.wait_for(handle.result(), timeout=5)
        queried: RoadmapStatus | None = None
        for _ in range(100):
            candidate = await handle.query(
                "roadmap_status", result_type=RoadmapStatus
            )
            if candidate.specs:
                queried = candidate
                break
            await asyncio.sleep(0.01)
        assert queried is not None
        built = next(spec for spec in queried.specs if spec.spec_dir == "001-built")

    assert built.dispatchable is False
    assert built.rendered_state == "built"
    assert built.landed is True
    assert built.landed_kind is LandedKind.OBSERVED


async def test_a_spec_with_outstanding_work_still_clones_onboards_and_dispatches(
    env: WorkflowEnvironment,
    tmp_path: Path,
) -> None:
    """US3-S3: the new guard does not swallow genuine work."""
    specs_root = build_corpus(
        tmp_path,
        {"001-real": dict(state=SpecState.READY)},
    )
    world = RoadmapWorld()
    activity_calls: list[tuple[str, str | None]] = []
    child_starts: list[str] = []

    async with run_roadmap(
        env,
        world,
        str(specs_root),
        on_dispatch=child_starts.append,
        interceptors=[_ActivityRecordingInterceptor(activity_calls)],
    ) as handle:
        status = await handle.result()

    assert child_starts == ["001-real"]
    assert any(
        name == "clone_target" and account == "001-real"
        for name, account in activity_calls
    )
    assert any(
        name == "onboard_target" and account == "001-real"
        for name, account in activity_calls
    )
    real = next(spec for spec in status.specs if spec.spec_dir == "001-real")
    assert real.dispatchable is False
    assert real.landed is True


async def test_empty_delta_for_another_reason_still_parks(
    env: WorkflowEnvironment,
    tmp_path: Path,
) -> None:
    """US3-S4: the zero-node refusal remains the other empty-delta backstop."""
    specs_root = build_corpus(
        tmp_path,
        {"001-empty": dict(state=SpecState.READY)},
    )
    graph = WorkGraph(
        epic_id="001-empty",
        feature="001-empty",
        specs_root=str(specs_root),
        target_repo="fixture-target",
        nodes=[],
    )
    world = RoadmapWorld(derive_runner=lambda request: graph)
    child_starts: list[str] = []

    async with run_roadmap(
        env,
        world,
        str(specs_root),
        on_dispatch=child_starts.append,
    ) as handle:
        status = await handle.result()

    parked = {finding.spec_dir: finding for finding in status.parked}
    assert parked["001-empty"].check == "derive"
    assert parked["001-empty"].detail == "delta is empty: all stories are satisfied"
    assert child_starts == []


async def test_a_dependency_built_but_not_attested_satisfies_an_edge(
    env: WorkflowEnvironment,
    tmp_path: Path,
) -> None:
    """US3-S5: the roadmap uses its own landed read to satisfy dependencies."""
    specs_root = build_corpus(
        tmp_path,
        {
            "001-dependency": dict(state=SpecState.READY),
            "002-dependent": dict(
                state=SpecState.READY,
                depends_on_landed=["001-dependency"],
            ),
        },
    )
    world = RoadmapWorld(
        landed_runner=_built_landed("001-dependency"),
        drift_runner=lambda request: False,
    )
    child_starts: list[str] = []

    async with run_roadmap(
        env,
        world,
        str(specs_root),
        max_concurrent_epics=2,
        on_dispatch=child_starts.append,
    ) as handle:
        status = await handle.result()

    assert child_starts == ["002-dependent"]
    dependent = next(spec for spec in status.specs if spec.spec_dir == "002-dependent")
    assert dependent.dispatchable is False
    assert dependent.blockers == []


async def test_built_ready_spec_never_reaches_clone_or_onboard(
    env: WorkflowEnvironment,
    tmp_path: Path,
) -> None:
    """US3-S1: the guard happens at selection, before dispatch activities."""
    specs_root = build_corpus(
        tmp_path,
        {
            "001-built": dict(state=SpecState.READY),
            "002-real": dict(state=SpecState.READY),
        },
    )
    world = RoadmapWorld(
        landed_runner=_built_landed("001-built"),
        drift_runner=lambda request: False,
    )
    activity_calls: list[tuple[str, str | None]] = []
    child_starts: list[str] = []

    async with run_roadmap(
        env,
        world,
        str(specs_root),
        max_concurrent_epics=2,
        on_dispatch=child_starts.append,
        interceptors=[_ActivityRecordingInterceptor(activity_calls)],
    ) as handle:
        status: RoadmapStatus = await handle.result()

    built = next(spec for spec in status.specs if spec.spec_dir == "001-built")
    assert built.dispatchable is False
    assert built.rendered_state == "built"
    assert all("001-built" not in child_id for child_id in child_starts)
    assert not any(
        name == "clone_target" and account == "001-built"
        for name, account in activity_calls
    )
    assert not any(
        name == "onboard_target" and account == "001-built"
        for name, account in activity_calls
    )

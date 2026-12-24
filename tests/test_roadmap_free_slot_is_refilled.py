"""A free slot goes to a spec that can use it, not to whichever epic ends next.

The limit on concurrent epics is a rolling one: a slot is free from the moment
nothing holds it. Two things used to leave one idle beside a running epic. A
spec that parked still used up the slot it had been picked for, and a signal
saying that something had become dispatchable was not read until an epic ended.
Both cost hours of an empty slot whenever the epic still running was a long one.

Every test here holds one child open and asserts what happens *before* it ends.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Callable

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.roadmap.models import SpecState
from factory.roadmap.workflow import RoadmapStatus
from factory.workgraph.preflight import PreflightFinding

from tests.test_268_us1_roadmap_replays_across_builds import replay
from tests.test_roadmap_scheduler import (
    RoadmapWorld,
    _ActivityRecordingInterceptor,
    _status_of,
    _write_spec,
    build_corpus,
    env,
    run_roadmap,
)

READY = dict(state=SpecState.READY)
DRAFT = dict(state=SpecState.DRAFT)
REFUSAL = PreflightFinding(
    check="model-aliases-served", passed=False, detail="alias not served"
)


async def _until(
    handle: Any, reached: Callable[[RoadmapStatus], bool], timeout: float = 30
) -> RoadmapStatus:
    """Poll the run's status until it says `reached`; the timeout only bounds a failure."""

    async def poll() -> RoadmapStatus:
        while True:
            status = await handle.query("roadmap_status", result_type=RoadmapStatus)
            if reached(status):
                return status
            await asyncio.sleep(0.02)

    return await asyncio.wait_for(poll(), timeout)


def _beside_alpha(landed: str) -> Callable[[RoadmapStatus], bool]:
    """`landed` has landed and alpha's epic is still running."""

    def reached(status: RoadmapStatus) -> bool:
        return "001-alpha" in status.running and _status_of(status, landed).landed

    return reached


async def _release_alpha(environment: WorkflowEnvironment) -> None:
    await environment.client.get_workflow_handle("epic-001-alpha").signal("release")


class _OpenEpics:
    """The capacity read, kept true by the scripted children's own hooks."""

    def __init__(self) -> None:
        self.ids: set[str] = set()

    def world(self, **kwargs: Any) -> RoadmapWorld:
        return RoadmapWorld(open_epics=lambda: set(self.ids), **kwargs)

    def hooks(self) -> dict[str, Callable[[str], None]]:
        return {
            "on_dispatch": lambda epic: self.ids.add(f"epic-{epic}"),
            "on_complete": lambda epic: self.ids.discard(f"epic-{epic}"),
        }


async def test_a_parked_spec_does_not_use_up_the_slot_it_was_picked_for(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """Limit 2: alpha runs, bravo is refused, and charlie takes the second slot."""
    specs_root = build_corpus(
        tmp_path, {"001-alpha": READY, "002-bravo": READY, "003-charlie": READY}
    )
    epics = _OpenEpics()
    world = epics.world(
        preflight=lambda epic: [REFUSAL] if epic == "002-bravo" else []
    )
    async with run_roadmap(
        env,
        world,
        str(specs_root),
        max_concurrent_epics=2,
        hold_specs={"001-alpha"},
        **epics.hooks(),
    ) as handle:
        status = await _until(handle, _beside_alpha("003-charlie"))
        assert [park.spec_dir for park in status.parked] == ["002-bravo"]
        await _release_alpha(env)
        await handle.result()
        history = await env.client.get_workflow_handle(
            handle.id, run_id=handle.first_execution_run_id
        ).fetch_history()

    result = await replay(history, "b0b0b0b")
    assert result.replay_failure is None, result.replay_failure


async def test_the_limit_still_holds_when_every_spec_can_dispatch(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """The control: a dispatch uses a slot, so a third spec waits for one."""
    specs_root = build_corpus(
        tmp_path, {"001-alpha": READY, "002-bravo": READY, "003-charlie": READY}
    )
    epics = _OpenEpics()
    async with run_roadmap(
        env,
        epics.world(),
        str(specs_root),
        max_concurrent_epics=2,
        hold_specs={"001-alpha", "002-bravo"},
        **epics.hooks(),
    ) as handle:
        status = await _until(handle, lambda status: len(status.running) == 2)
        assert status.running == ["001-alpha", "002-bravo"]
        assert _status_of(status, "003-charlie").dispatchable is True
        # A finishing epic hands its slot on while the other keeps running.
        await env.client.get_workflow_handle("epic-002-bravo").signal("release")
        await _until(handle, _beside_alpha("003-charlie"))
        await _release_alpha(env)
        await handle.result()


async def _make_ready_and_rescan(handle: Any, specs_root: Path) -> None:
    _write_spec(specs_root / "002-bravo", state=SpecState.READY)
    await handle.signal("rescan")


async def _promote(handle: Any, specs_root: Path) -> None:
    await handle.signal("promote_spec", "002-bravo")


async def _pause_make_ready_and_resume(handle: Any, specs_root: Path) -> None:
    await handle.signal("pause_roadmap")
    _write_spec(specs_root / "002-bravo", state=SpecState.READY)
    await handle.signal("resume_roadmap")


@pytest.mark.parametrize(
    "tell_the_roadmap",
    [_make_ready_and_rescan, _promote, _pause_make_ready_and_resume],
)
async def test_a_signal_fills_a_free_slot_while_another_epic_runs(
    env: WorkflowEnvironment, tmp_path: Path, tell_the_roadmap: Callable[..., Any]
) -> None:
    """The three ways an operator says a second spec can go now."""
    specs_root = build_corpus(tmp_path, {"001-alpha": READY, "002-bravo": DRAFT})
    epics = _OpenEpics()
    async with run_roadmap(
        env,
        epics.world(),
        str(specs_root),
        max_concurrent_epics=2,
        hold_specs={"001-alpha"},
        **epics.hooks(),
    ) as handle:
        await _until(handle, lambda status: status.running == ["001-alpha"])
        await tell_the_roadmap(handle, specs_root)
        await _until(handle, _beside_alpha("002-bravo"))
        await _release_alpha(env)
        await handle.result()
        history = await env.client.get_workflow_handle(
            handle.id, run_id=handle.first_execution_run_id
        ).fetch_history()

    result = await replay(history, "b0b0b0b")
    assert result.replay_failure is None, result.replay_failure


async def test_unparking_a_spec_retries_it_while_another_epic_runs(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    specs_root = build_corpus(tmp_path, {"001-alpha": READY, "002-bravo": READY})
    epics = _OpenEpics()
    refused = {"002-bravo"}
    world = epics.world(preflight=lambda epic: [REFUSAL] if epic in refused else [])
    async with run_roadmap(
        env,
        world,
        str(specs_root),
        max_concurrent_epics=2,
        hold_specs={"001-alpha"},
        **epics.hooks(),
    ) as handle:
        await _until(handle, lambda status: len(status.parked) == 1)
        refused.clear()
        await handle.signal("unpark_spec", "002-bravo")
        await _until(handle, _beside_alpha("002-bravo"))
        await _release_alpha(env)
        await handle.result()


async def test_a_signal_costs_no_pass_while_every_slot_is_taken(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """There is nothing to fill, so the corpus is not read again for it."""
    specs_root = build_corpus(tmp_path, {"001-alpha": READY, "002-bravo": READY})
    epics = _OpenEpics()
    calls: list[tuple[str, str | None]] = []
    async with run_roadmap(
        env,
        epics.world(),
        str(specs_root),
        hold_specs={"001-alpha"},
        interceptors=[_ActivityRecordingInterceptor(calls)],
        **epics.hooks(),
    ) as handle:
        await _until(handle, lambda status: status.running == ["001-alpha"])
        before = len(calls)
        await handle.signal("rescan")
        await handle.signal("resume_roadmap")
        # Answering a query takes the signals first, so by now they are read.
        await handle.query("roadmap_status")
        await asyncio.sleep(0.2)
        assert len(calls) == before
        await _release_alpha(env)
        await handle.result()


async def test_a_paused_roadmap_leaves_the_slot_empty_whatever_it_is_told(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    specs_root = build_corpus(tmp_path, {"001-alpha": READY, "002-bravo": DRAFT})
    epics = _OpenEpics()
    async with run_roadmap(
        env,
        epics.world(),
        str(specs_root),
        max_concurrent_epics=2,
        hold_specs={"001-alpha"},
        **epics.hooks(),
    ) as handle:
        await _until(handle, lambda status: status.running == ["001-alpha"])
        await handle.signal("pause_roadmap")
        _write_spec(specs_root / "002-bravo", state=SpecState.READY)
        await handle.signal("rescan")
        status = await _until(handle, lambda status: status.paused)
        await asyncio.sleep(0.2)
        status = await handle.query("roadmap_status", result_type=RoadmapStatus)
        assert status.running == ["001-alpha"]
        assert _status_of(status, "002-bravo").landed is False
        # The request is kept, not dropped: resuming is all that is left to do.
        await handle.signal("resume_roadmap")
        await _until(handle, _beside_alpha("002-bravo"))
        await _release_alpha(env)
        await handle.result()

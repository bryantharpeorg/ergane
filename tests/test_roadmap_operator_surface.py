"""US3 operator surface: pause/resume/promote signals and roadmap_status (FR-008).

The roadmap earns the same operational trust the epic interpreter earned by
giving the operator the same grip on the roadmap the epic surface gives on a
node: `pause_roadmap` parks dispatch between epics (the in-flight child
finishes — the epic pause contract, one level up), `resume_roadmap` releases
it, `promote_spec` covers the gap between a draft's frontmatter and its next
edit by treating a named draft as ready on the next pass, and `roadmap_status`
reports every spec's state, the running child, parked findings,
attested-vs-observed landings, the pause flag, and the bound in force.

Kill semantics stay at the epic level: killing the roadmap itself must never
kill a mid-flight epic (SC-004). The child's `parent_close_policy=ABANDON`
(T011) already makes that safe; this story asserts the operator can pause,
resume, promote, and read the roadmap while a child runs.

Written before the signals/query land (T015 precedes T017): until they land,
every test here fails. The harness lives in `tests/test_roadmap_scheduler.py`
(US2's file); these tests import it, the way the durability file does.
"""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from temporalio.api.enums.v1 import EventType
from temporalio.client import WorkflowHistory
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.roadmap.models import LandedKind, LandedStatus, SpecState
from factory.roadmap.workflow import (
    ParkedFinding,
    RoadmapCarryOver,
    RoadmapInput,
    RoadmapStatus,
    RoadmapSpecStatus,
    RoadmapWorkflow,
    roadmap_workflow_id,
)
from factory.workgraph.workflow import TASK_QUEUE
from factory.workgraph.workflow import EpicStatus

from tests.roadmap_script import ScriptedEpicWorkflow, _SCRIPT, landed_status
from tests.test_roadmap_scheduler import (
    HARNESS_REVISION,
    RoadmapWorld,
    build_corpus,
    run_roadmap,
    run_to_completion,
)
from tests.test_ergane_roadmap import _worker

TARGET_REPO = "/srv/factory/targets/library"
PROXY_URL = "http://litellm.test"


@pytest.fixture
async def env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[WorkflowEnvironment]:
    """The SDK-owned real Temporal dev server used by this module's tests.

    The SDK downloads and owns CLI v1.8.2, binds to loopback on an
    OS-selected port, and does not start the UI. Startup failure is a test
    failure. The scripted-epic state is reset before and after every test.
    """
    _reset_script()
    monkeypatch.setenv("USER", "ergane")
    environment = await WorkflowEnvironment.start_local(
        ip="127.0.0.1",
        port=None,
        ui=False,
        dev_server_download_version="v1.8.2",
    )
    try:
        yield environment
    finally:
        await environment.shutdown()
        _reset_script()


def _reset_script() -> None:
    _SCRIPT.statuses = {}
    _SCRIPT.on_dispatch = None
    _SCRIPT.on_complete = None
    _SCRIPT.hold = set()


def _status_of(status: RoadmapStatus, spec_dir: str) -> RoadmapSpecStatus:
    for spec in status.specs:
        if spec.spec_dir == spec_dir:
            return spec
    raise AssertionError(f"{spec_dir} not in roadmap status: {status}")


def _status_if_present(status: RoadmapStatus, spec_dir: str) -> RoadmapSpecStatus | None:
    for spec in status.specs:
        if spec.spec_dir == spec_dir:
            return spec
    return None


async def _wait_for_promotion(
    handle: Any,
    spec_dir: str,
    *,
    empty_seen: asyncio.Event | None = None,
    first_empty_snapshot: list[RoadmapStatus] | None = None,
) -> RoadmapStatus:
    while True:
        status = await handle.query("roadmap_status", result_type=RoadmapStatus)
        if not status.specs:
            if first_empty_snapshot is not None and not first_empty_snapshot:
                first_empty_snapshot.append(status)
            if empty_seen is not None:
                empty_seen.set()
        matching = _status_if_present(status, spec_dir)
        if matching is not None and matching.promoted:
            return status
        await asyncio.sleep(0.01)


def _worker_with_first_corpus_read_held(
    env: WorkflowEnvironment,
    world: RoadmapWorld,
    held: asyncio.Event,
    release: threading.Event,
) -> Any:
    from temporalio.worker import Worker

    from factory.activities.notify_activities import (
        record_roadmap_failure,
        reset_roadmap_failures,
        send_escalation,
        send_roadmap_notice,
    )
    from factory.activities.roadmap_activities import (
        clone_target,
        count_open_epics,
        derive_spec,
        drift_for_spec,
        landed_for_spec,
        onboard_target,
        preflight_spec,
        read_loop_config,
        tree_revision_activity,
        worker_revision_activity,
    )
    from factory.roadmap.workflow import read_corpus_activity, read_spec_text_activity
    from tests.test_roadmap_scheduler import (
        _BootRevisionInterceptor,
        _HeldCorpusReadInterceptor,
    )

    return Worker(
        env.client,
        task_queue=TASK_QUEUE,
        workflows=[RoadmapWorkflow, ScriptedEpicWorkflow],
        activities=[
            clone_target,
            derive_spec,
            drift_for_spec,
            landed_for_spec,
            preflight_spec,
            onboard_target,
            count_open_epics,
            read_corpus_activity,
            read_loop_config,
            read_spec_text_activity,
            tree_revision_activity,
            worker_revision_activity,
            record_roadmap_failure,
            reset_roadmap_failures,
            send_roadmap_notice,
            send_escalation,
        ],
        interceptors=[
            _BootRevisionInterceptor(HARNESS_REVISION),
            _HeldCorpusReadInterceptor(
                read_calls=[],
                hold_on_call=1,
                held=held,
                release=release,
                test_loop=asyncio.get_running_loop(),
            ),
        ],
        workflow_runner=UnsandboxedWorkflowRunner(),
    )


def _roadmap_input(specs_root: str, **carry_over_kwargs: Any) -> RoadmapInput:
    return RoadmapInput(
        specs_root=specs_root,
        target_repo=TARGET_REPO,
        proxy_url=PROXY_URL,
        max_concurrent_epics=1,
        max_concurrent_nodes=1,
        worker_revision=HARNESS_REVISION,
        carry_over=RoadmapCarryOver(**carry_over_kwargs) if carry_over_kwargs else None,
    )


def _signal_names_before_first_task(history: Any) -> list[str]:
    task_started = next(
        index
        for index, event in enumerate(history.events)
        if event.event_type is EventType.EVENT_TYPE_WORKFLOW_TASK_STARTED
    )
    return [
        event.workflow_execution_signaled_event_attributes.signal_name
        for event in history.events[:task_started]
        if event.event_type is EventType.EVENT_TYPE_WORKFLOW_EXECUTION_SIGNALED
    ]


async def _wait_for_first_task_started(handle: Any) -> Any:
    while True:
        history = await handle.fetch_history()
        if any(
            event.event_type is EventType.EVENT_TYPE_WORKFLOW_TASK_STARTED
            for event in history.events
        ):
            return history
        await asyncio.sleep(0.05)


# ============================================================================
# T015 — operator-surface cases (must fail before the signals/query land)
# ============================================================================


async def test_queued_resume_before_the_first_task_wins_over_paused_carry_over(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """A resume recorded before the worker starts is not overwritten by CAN state."""
    specs_root = build_corpus(tmp_path, {"001-alpha": dict(state=SpecState.READY)})
    world = RoadmapWorld()
    world.apply()
    try:
        handle = await env.client.start_workflow(
            RoadmapWorkflow.run,
            _roadmap_input(str(specs_root), paused=True),
            id=roadmap_workflow_id(str(specs_root)),
            task_queue=TASK_QUEUE,
        )
        await handle.signal("resume_roadmap")
        async with _worker(env, world):
            history = await asyncio.wait_for(
                _wait_for_first_task_started(handle), timeout=30
            )
            assert _signal_names_before_first_task(history) == ["resume_roadmap"]
            final = await asyncio.wait_for(handle.result(), timeout=30)
    finally:
        world.restore()
        _reset_script()

    assert final.paused is False
    assert _status_of(final, "001-alpha").landed is True


async def test_queued_operator_signals_replay_after_carry_over_in_order(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """All five early signals retain their ordered meaning across restoration."""
    specs_root = build_corpus(
        tmp_path,
        {
            "001-carried": dict(state=SpecState.READY),
            "002-draft": dict(state=SpecState.DRAFT),
            "003-parked": dict(state=SpecState.READY),
        },
    )
    parked = ParkedFinding(
        spec_dir="003-parked", check="operator-park", detail="carried refusal"
    )
    world = RoadmapWorld()
    world.apply()
    try:
        handle = await env.client.start_workflow(
            RoadmapWorkflow.run,
            _roadmap_input(
                str(specs_root),
                landed=(("001-carried", LandedStatus(True, LandedKind.OBSERVED)),),
                parked=(parked,),
                paused=True,
                max_concurrent_epics=2,
                max_concurrent_nodes=3,
            ),
            id=roadmap_workflow_id(str(specs_root)),
            task_queue=TASK_QUEUE,
        )
        await handle.signal("pause_roadmap")
        await handle.signal("resume_roadmap")
        await handle.signal("promote_spec", "002-draft")
        await handle.signal("unpark_spec", "003-parked")
        await handle.signal("rescan")
        async with _worker(env, world):
            history = await asyncio.wait_for(
                _wait_for_first_task_started(handle), timeout=30
            )
            assert _signal_names_before_first_task(history) == [
                "pause_roadmap",
                "resume_roadmap",
                "promote_spec",
                "unpark_spec",
                "rescan",
            ]
            final = await asyncio.wait_for(handle.result(), timeout=30)
    finally:
        world.restore()
        _reset_script()

    assert final.paused is False
    assert final.max_concurrent_epics == 2
    assert final.max_concurrent_nodes == 3
    assert _status_of(final, "001-carried").landed is True
    assert _status_of(final, "002-draft").landed is True
    assert _status_of(final, "002-draft").promoted is True
    assert _status_of(final, "003-parked").landed is True


async def test_queued_rescan_before_the_first_task_wakes_the_idle_roadmap(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """An early rescan is retained and consumed by the first idle roadmap."""
    specs_root = build_corpus(tmp_path, {"001-draft": dict(state=SpecState.DRAFT)})
    world = RoadmapWorld()
    world.apply()
    try:
        handle = await env.client.start_workflow(
            RoadmapWorkflow.run,
            RoadmapInput(
                specs_root=str(specs_root),
                target_repo=TARGET_REPO,
                proxy_url=PROXY_URL,
                idle_rescan_s=3600,
                worker_revision=HARNESS_REVISION,
            ),
            id=roadmap_workflow_id(str(specs_root)),
            task_queue=TASK_QUEUE,
        )
        await handle.signal("rescan")
        async with _worker(env, world):
            initial_run_id = (await handle.describe()).run_id

            async def _continued_run() -> Any:
                while True:
                    if (await handle.describe()).run_id != initial_run_id:
                        return initial_run_id
                    await asyncio.sleep(0.05)

            await asyncio.wait_for(_continued_run(), timeout=30)
            history = await env.client.get_workflow_handle(
                roadmap_workflow_id(str(specs_root)), run_id=initial_run_id
            ).fetch_history()
            assert _signal_names_before_first_task(history) == ["rescan"]
            await handle.cancel()
    finally:
        world.restore()
        _reset_script()


async def test_no_carry_early_pause_takes_effect_and_survives_restoration(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """A first-run early pause parks the roadmap without carry-over to overwrite it."""
    specs_root = build_corpus(tmp_path, {"001-alpha": dict(state=SpecState.READY)})
    world = RoadmapWorld()
    world.apply()
    try:
        handle = await env.client.start_workflow(
            RoadmapWorkflow.run,
            _roadmap_input(str(specs_root)),
            id=roadmap_workflow_id(str(specs_root)),
            task_queue=TASK_QUEUE,
        )
        await handle.signal("pause_roadmap")
        async with _worker(env, world):
            history = await asyncio.wait_for(
                _wait_for_first_task_started(handle), timeout=30
            )
            assert _signal_names_before_first_task(history) == ["pause_roadmap"]

            async def _parked() -> RoadmapStatus:
                while True:
                    status = await handle.query(
                        "roadmap_status", result_type=RoadmapStatus
                    )
                    if status.paused and status.specs:
                        return status
                    await asyncio.sleep(0.01)

            parked = await asyncio.wait_for(_parked(), timeout=30)
            assert parked.running == []
            assert _status_of(parked, "001-alpha").landed is False
            await handle.signal("resume_roadmap")
            final = await asyncio.wait_for(handle.result(), timeout=30)
    finally:
        world.restore()
        _reset_script()

    assert final.paused is False
    assert _status_of(final, "001-alpha").landed is True


async def test_no_carry_early_promotion_dispatches_the_draft(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """A first-run early promotion is visible and dispatches without carry-over."""
    specs_root = build_corpus(tmp_path, {"001-draft": dict(state=SpecState.DRAFT)})
    world = RoadmapWorld()
    world.apply()
    try:
        handle = await env.client.start_workflow(
            RoadmapWorkflow.run,
            _roadmap_input(str(specs_root)),
            id=roadmap_workflow_id(str(specs_root)),
            task_queue=TASK_QUEUE,
        )
        await handle.signal("promote_spec", "001-draft")
        async with _worker(env, world):
            history = await asyncio.wait_for(
                _wait_for_first_task_started(handle), timeout=30
            )
            assert _signal_names_before_first_task(history) == ["promote_spec"]

            promoted = await asyncio.wait_for(
                _wait_for_promotion(handle, "001-draft"), timeout=30
            )
            assert _status_of(promoted, "001-draft").dispatchable is True
            final = await asyncio.wait_for(handle.result(), timeout=30)
    finally:
        world.restore()
        _reset_script()

    assert _status_of(final, "001-draft").landed is True
    assert _status_of(final, "001-draft").promoted is True


async def test_no_carry_early_promotion_waits_for_the_first_corpus_read(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """An empty intermediate promotion query waits rather than dereferencing it."""
    specs_root = build_corpus(tmp_path, {"001-draft": dict(state=SpecState.DRAFT)})
    world = RoadmapWorld()
    world.apply()
    held = asyncio.Event()
    release = threading.Event()
    empty_seen = asyncio.Event()
    first_empty_snapshot: list[RoadmapStatus] = []
    promoted_task: asyncio.Task[RoadmapStatus] | None = None
    try:
        handle = await env.client.start_workflow(
            RoadmapWorkflow.run,
            _roadmap_input(str(specs_root)),
            id=roadmap_workflow_id(str(specs_root)),
            task_queue=TASK_QUEUE,
        )
        await handle.signal("promote_spec", "001-draft")
        async with _worker_with_first_corpus_read_held(env, world, held, release):
            history = await asyncio.wait_for(
                _wait_for_first_task_started(handle), timeout=30
            )
            assert _signal_names_before_first_task(history) == ["promote_spec"]
            promoted_task = asyncio.create_task(
                _wait_for_promotion(
                    handle,
                    "001-draft",
                    empty_seen=empty_seen,
                    first_empty_snapshot=first_empty_snapshot,
                )
            )
            await asyncio.wait_for(held.wait(), timeout=30)
            await asyncio.wait_for(empty_seen.wait(), timeout=30)
            assert first_empty_snapshot[-1].specs == []
            assert not promoted_task.done()
            release.set()
            promoted = await asyncio.wait_for(promoted_task, timeout=30)
            assert _status_of(promoted, "001-draft").dispatchable is True
            final = await asyncio.wait_for(handle.result(), timeout=30)
    finally:
        release.set()
        if promoted_task is not None:
            promoted_task.cancel()
            try:
                await promoted_task
            except asyncio.CancelledError:
                pass
        world.restore()
        _reset_script()

    assert _status_of(final, "001-draft").landed is True
    assert _status_of(final, "001-draft").promoted is True


async def test_no_carry_early_rescan_wakes_the_idle_roadmap(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """A first-run early rescan is consumed at the first idle boundary."""
    specs_root = build_corpus(tmp_path, {"001-draft": dict(state=SpecState.DRAFT)})
    world = RoadmapWorld()
    world.apply()
    try:
        handle = await env.client.start_workflow(
            RoadmapWorkflow.run,
            RoadmapInput(
                specs_root=str(specs_root),
                target_repo=TARGET_REPO,
                proxy_url=PROXY_URL,
                idle_rescan_s=3600,
                worker_revision=HARNESS_REVISION,
            ),
            id=roadmap_workflow_id(str(specs_root)),
            task_queue=TASK_QUEUE,
        )
        await handle.signal("rescan")
        async with _worker(env, world):
            initial_run_id = (await handle.describe()).run_id

            async def _continued_run() -> Any:
                while True:
                    if (await handle.describe()).run_id != initial_run_id:
                        return initial_run_id
                    await asyncio.sleep(0.01)

            await asyncio.wait_for(_continued_run(), timeout=30)
            history = await env.client.get_workflow_handle(
                roadmap_workflow_id(str(specs_root)), run_id=initial_run_id
            ).fetch_history()
            assert _signal_names_before_first_task(history) == ["rescan"]
            await handle.cancel()
    finally:
        world.restore()
        _reset_script()


async def test_no_early_signal_leaves_the_paused_carry_over_in_force(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """Without a queued resume, ordinary carry-over still parks the roadmap."""
    specs_root = build_corpus(tmp_path, {"001-alpha": dict(state=SpecState.READY)})
    world = RoadmapWorld()
    world.apply()
    handle = None
    try:
        async with _worker(env, world):
            handle = await env.client.start_workflow(
                RoadmapWorkflow.run,
                _roadmap_input(str(specs_root), paused=True),
                id=roadmap_workflow_id(str(specs_root)),
                task_queue=TASK_QUEUE,
            )

            async def _parked() -> RoadmapStatus:
                while True:
                    status = await handle.query(
                        "roadmap_status", result_type=RoadmapStatus
                    )
                    if status.paused and status.specs:
                        return status
                    await asyncio.sleep(0.01)

            parked = await asyncio.wait_for(_parked(), timeout=30)
            assert parked.paused is True
            assert parked.running == []
            await handle.signal("resume_roadmap")
            final = await asyncio.wait_for(handle.result(), timeout=30)
    finally:
        world.restore()
        _reset_script()

    assert final.paused is False
    assert _status_of(final, "001-alpha").landed is True


@pytest.mark.parametrize(
    "fixture_name",
    [
        "legacy_resume_before_first_task.json",
        "legacy_resume_after_first_task.json",
        "legacy_pause_before_first_task_no_carry.json",
    ],
)
async def test_supplied_authentic_histories_replay_deterministically(
    fixture_name: str,
) -> None:
    """Both authentic pre-change histories remain replay-compatible."""
    history_json = json.loads(
        (
            Path(__file__).parent
            / "fixtures"
            / "roadmap_signal_init"
            / fixture_name
        ).read_text(encoding="utf-8")
    )
    history = WorkflowHistory.from_json("roadmap-specs", history_json)
    await Replayer(
        workflows=[RoadmapWorkflow],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ).replay_workflow(history)


async def test_pause_roadmap_parks_dispatch_between_epics(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """FR-008 / acceptance 2: `pause_roadmap` parks dispatch between epics while
    the in-flight child finishes — the epic pause contract, one level up.

    Two independent `ready` specs with the bound at one. `001-alpha` dispatches
    and is in flight; the operator signals `pause_roadmap`. When alpha's child
    completes, the roadmap parks — `002-bravo` does *not* dispatch — and the
    status reports the roadmap paused with no child running. A signal that
    arrived while a child was in flight never interrupted the child: it finished
    under its own contract, and dispatch parked only after it landed.
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-bravo": dict(state=SpecState.READY),
        },
    )

    # Hold alpha's child open until the test releases it, so the pause lands
    # while alpha is in flight and bravo is still waiting.
    _SCRIPT.hold = {"001-alpha"}

    world = RoadmapWorld()
    async with run_roadmap(env, world, str(specs_root)) as handle:
        # Wait for alpha to start (it is in flight), then pause.
        import asyncio

        async def _alpha_started() -> str:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                if "001-alpha" in status.running:
                    return "alpha running"
                await asyncio.sleep(0.01)

        await asyncio.wait_for(_alpha_started(), timeout=30)
        await handle.signal("pause_roadmap")
        # Release alpha — the in-flight child finishes under its own contract.
        await env.client.get_workflow_handle("epic-001-alpha").signal("release")
        # Wait for alpha to land and assert the roadmap parks — bravo does not
        # dispatch.
        async def _alpha_landed_and_parked() -> RoadmapStatus:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                a = _status_of(status, "001-alpha")
                if a.landed and not status.running:
                    return status
                await asyncio.sleep(0.01)

        status = await asyncio.wait_for(_alpha_landed_and_parked(), timeout=30)
        # The roadmap is paused; bravo did not dispatch (not landed, not running).
        assert status.paused is True, "roadmap should report paused after pause_roadmap"
        assert _status_of(status, "002-bravo").landed is False
        assert _status_of(status, "002-bravo").dispatchable is True
        assert status.running == []

        # Resume: bravo dispatches and lands.
        await handle.signal("resume_roadmap")
        final = await handle.result()
    assert _status_of(final, "002-bravo").landed is True
    assert final.paused is False


async def test_resume_roadmap_releases_a_parked_roadmap(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """FR-008: `resume_roadmap` releases a paused roadmap so dispatch continues.

    A paused roadmap with a dispatchable spec waiting does not dispatch until
    `resume_roadmap` lands; after it, the waiting spec dispatches and lands.
    A resume that arrives before any pause simply never parks (idempotent, the
    epic contract's rule).
    """
    specs_root = build_corpus(tmp_path, {"001-alpha": dict(state=SpecState.READY)})
    # Hold alpha's child so the roadmap is alive and parked (not already
    # returned) when the resume lands — without the hold the scripted epic
    # lands instantly and the pause/resume race a finished workflow.
    _SCRIPT.hold = {"001-alpha"}
    world = RoadmapWorld()
    async with run_roadmap(env, world, str(specs_root)) as handle:
        import asyncio

        # Wait for alpha to be in flight.
        async def _alpha_running() -> None:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                if "001-alpha" in status.running:
                    return
                await asyncio.sleep(0.01)

        await asyncio.wait_for(_alpha_running(), timeout=30)
        # Pause, then release the child — the in-flight child finishes, and the
        # roadmap parks (paused, no child) rather than dispatching anything else.
        await handle.signal("pause_roadmap")
        await env.client.get_workflow_handle("epic-001-alpha").signal("release")

        async def _paused_and_empty() -> RoadmapStatus:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                if status.paused and not status.running:
                    return status
                await asyncio.sleep(0.01)

        parked = await asyncio.wait_for(_paused_and_empty(), timeout=30)
        assert parked.paused is True
        assert _status_of(parked, "001-alpha").landed is True
        # Resume releases the parked roadmap; with no further work it returns.
        await handle.signal("resume_roadmap")
        final = await handle.result()
    assert final.paused is False


async def test_promote_spec_makes_a_draft_dispatchable_next_pass(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """FR-008 / acceptance 3: `promote_spec` names a draft spec and makes it
    dispatchable on the next scheduling pass; the promotion is visible in
    `roadmap_status`.

    `002-draft` is `draft` (not dispatchable) and depends on `001-alpha`
    (also `ready`). Without promotion, 002 never dispatches. The operator
    signals `promote_spec("002-draft")`: on the next pass the roadmap treats
    002 as ready, dispatches it once 001 has landed, and 002 lands. The final
    status reports 002 as promoted.

    The file remains the authority of record — the signal covers the gap until
    its next edit. A spec whose frontmatter says `draft` but was promoted by
    signal dispatches anyway, and the status says it was promoted (not that it
    was `ready` in the file).
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-draft": dict(
                state=SpecState.DRAFT, depends_on_landed=["001-alpha"]
            ),
        },
    )
    # Hold alpha's child open so the roadmap is alive and waiting on it: the
    # operator can promote the draft *while* alpha is in flight, then release
    # alpha. The promotion rides the continue-as-new to the next run, where 002
    # is treated as ready and dispatches once alpha has landed. Without the hold
    # the scripted epic lands instantly and the roadmap reaches terminal return
    # before the operator can promote.
    _SCRIPT.hold = {"001-alpha"}
    world = RoadmapWorld()
    async with run_roadmap(env, world, str(specs_root)) as handle:
        import asyncio

        # Wait for alpha to be in flight.
        async def _alpha_running() -> None:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                if "001-alpha" in status.running:
                    return
                await asyncio.sleep(0.01)

        await asyncio.wait_for(_alpha_running(), timeout=30)
        # Before promotion, the draft is not dispatchable (and not promoted).
        before = await handle.query("roadmap_status", result_type=RoadmapStatus)
        assert _status_of(before, "002-draft").dispatchable is False
        assert _status_of(before, "002-draft").promoted is False

        # Promote the draft while alpha is in flight (the roadmap is alive and
        # will carry the promotion across continue-as-new), then release alpha.
        await handle.signal("promote_spec", "002-draft")
        await env.client.get_workflow_handle("epic-001-alpha").signal("release")
        final = await handle.result()

    # The promoted draft dispatched and landed.
    draft = _status_of(final, "002-draft")
    assert draft.landed is True, f"promoted draft did not land: {final}"
    # The promotion is visible in roadmap_status (acceptance 3).
    assert draft.promoted is True, f"promotion not reported in status: {final}"


async def test_roadmap_status_reports_every_spec_state_running_parked_and_bound(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """FR-008 / acceptance 5: `roadmap_status` reports every spec's state, the
    running child, parked findings, and the bound in force.

    A corpus with a `ready` spec, a `draft` spec, a `deferred` spec, and an
    attested-`landed` spec. While the `ready` spec's child is in flight, the
    status reports: the ready spec as `ready` and running, the draft as
    `draft` and not dispatchable, the deferred as `deferred`, the landed spec
    as `landed` (attested), and the bound (`max_concurrent_epics`) in force.
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-ready": dict(state=SpecState.READY),
            "002-draft": dict(state=SpecState.DRAFT),
            "003-deferred": dict(state=SpecState.DEFERRED),
            "004-attested": dict(state=SpecState.LANDED),
        },
    )

    # Hold the ready spec's child in flight so its `running` status is
    # observable (the default scripted epic returns landed instantly).
    _SCRIPT.hold = {"001-ready"}
    world = RoadmapWorld()
    async with run_roadmap(
        env, world, str(specs_root), max_concurrent_epics=2
    ) as handle:
        import asyncio

        async def _ready_running() -> RoadmapStatus:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                if "001-ready" in status.running:
                    return status
                await asyncio.sleep(0.01)

        status = await asyncio.wait_for(_ready_running(), timeout=30)
        # Release the child so the roadmap can finish and the context exits.
        await env.client.get_workflow_handle("epic-001-ready").signal("release")

    # Every spec's state is reported.
    assert _status_of(status, "001-ready").state is SpecState.READY
    assert _status_of(status, "002-draft").state is SpecState.DRAFT
    assert _status_of(status, "003-deferred").state is SpecState.DEFERRED
    assert _status_of(status, "004-attested").state is SpecState.LANDED
    # The running child is reported.
    assert "001-ready" in status.running
    # The bound in force is reported.
    assert status.max_concurrent_epics == 2
    # The ready spec is dispatchable; the draft and deferred are not.
    assert _status_of(status, "001-ready").dispatchable is True
    assert _status_of(status, "002-draft").dispatchable is False
    assert _status_of(status, "003-deferred").dispatchable is False


async def test_roadmap_status_distinguishes_attested_and_observed_landings(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """FR-003 / acceptance 5: `roadmap_status` reports attested-vs-observed
    landings — the two kinds of dependency satisfaction, distinguishable.

    `002-ready` depends on two specs: `001-attested` (frontmatter `state:
    landed` — the operator's word) and `003-observed` (a `ready` spec whose
    child returns landed). After both are satisfied, `002`'s status names each
    satisfied dependency and its kind: `001` attested, `003` observed. The two
    kinds travel in `satisfied_as`, the readiness seam US1 built and US2 filled;
    US3 surfaces them in `roadmap_status` so an operator knows *why* an edge is
    satisfied, not just that it is.
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-attested": dict(state=SpecState.LANDED),
            "002-ready": dict(
                state=SpecState.READY,
                depends_on_landed=["001-attested", "003-observed"],
            ),
            "003-observed": dict(state=SpecState.READY),
        },
    )
    world = RoadmapWorld()
    status = await run_to_completion(env, world, str(specs_root))

    ready = _status_of(status, "002-ready")
    assert ready.landed is True, f"002-ready did not land: {ready}"
    # Each satisfied dependency names its kind: attested vs observed.
    assert ready.satisfied_as.get("001-attested") is LandedKind.ATTESTED, (
        f"attested dependency not reported as attested: {ready.satisfied_as}"
    )
    assert ready.satisfied_as.get("003-observed") is LandedKind.OBSERVED, (
        f"observed dependency not reported as observed: {ready.satisfied_as}"
    )
    # A spec that landed by observation reports its own landing as observed.
    observed = _status_of(status, "003-observed")
    assert observed.landed is True
    assert observed.landed_kind is LandedKind.OBSERVED, (
        f"observed-landed spec not reported as observed: {observed}"
    )
    # A spec that landed by attestation reports its own landing as attested.
    attested = _status_of(status, "001-attested")
    assert attested.landed is True
    assert attested.landed_kind is LandedKind.ATTESTED, (
        f"attested-landed spec not reported as attested: {attested}"
    )


async def test_terminating_the_roadmap_does_not_kill_a_child_in_flight(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """FR-008 / acceptance 4 / SC-004: terminating the roadmap must not
    terminate a child epic in flight — the child survives and finishes under
    its own contract.

    `parent_close_policy=ABANDON` (T011) is what makes this safe; this test
    asserts the operator-facing consequence: while a child is in flight,
    cancelling the roadmap's run leaves the child running to its own
    conclusion. The roadmap never adopted a kill that reaches its children.

    Cancel the roadmap while `001-alpha`'s child is in flight and assert the
    child is still running afterward (not cancelled with the parent).
    """
    specs_root = build_corpus(tmp_path, {"001-alpha": dict(state=SpecState.READY)})
    # Hold the child open so it is genuinely in flight when the roadmap is
    # cancelled; without the hold the scripted epic lands instantly and the
    # test would observe nothing.
    _SCRIPT.hold = {"001-alpha"}
    world = RoadmapWorld()
    async with run_roadmap(env, world, str(specs_root)) as handle:
        import asyncio

        async def _alpha_running() -> None:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                if "001-alpha" in status.running:
                    return
                await asyncio.sleep(0.01)

        await asyncio.wait_for(_alpha_running(), timeout=30)
        # The child is in flight. Cancel the roadmap's run (operator terminate).
        await handle.cancel()

    # The child epic survives the roadmap's termination: its workflow is still
    # running (ABANDON), not cancelled with the parent. The child runs to its
    # own conclusion under its own contract.
    child_handle = env.client.get_workflow_handle("epic-001-alpha")
    desc = await child_handle.describe()
    from temporalio.client import WorkflowExecutionStatus

    # The child is still running or has completed on its own — either way it
    # was not cancelled with the parent (which would be status CANCELED).
    assert desc.status is not WorkflowExecutionStatus.CANCELED, (
        f"the child epic was cancelled with the roadmap (status {desc.status}) "
        "— parent_close_policy is not ABANDON"
    )

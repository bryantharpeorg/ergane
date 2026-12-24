"""US1: the roadmap scheduler survives a child result it cannot read (FR-001/002/003/005/006).

A child epic that returns something the roadmap did not expect must cost that
epic its landed status, not the whole scheduler. These tests script the child
through `tests/roadmap_script.py` so the roadmap reaps `None` or a malformed
object instead of an `EpicStatus`.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, AsyncIterator

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Interceptor
from temporalio.worker._interceptor import (
    WorkflowInboundInterceptor,
    WorkflowOutboundInterceptor,
)

from factory.roadmap.models import LandedKind, LandedStatus, SpecState
from factory.roadmap.workflow import RoadmapStatus, RoadmapWorkflow, _is_epic_status
from tests.roadmap_script import (
    ScriptedEpicWorkflow,
    _SCRIPT,
    _SCRIPT_RETURN_NONE,
    failed_status,
    landed_status,
)
from tests.test_268_us1_roadmap_replays_across_builds import replay
from tests.test_roadmap_scheduler import (
    TARGET_REPO,
    RoadmapWorld,
    _status_of,
    build_corpus,
    run_roadmap,
    run_to_completion,
)

PROXY_URL = "http://litellm.test"


@dataclass
class _MalformedResultSpec:
    """Which child spec dirs should return a raw malformed result."""

    spec_dirs: set[str] = field(default_factory=set)


class _MalformedResultInterceptor(Interceptor):
    """Let selected child specs return a raw value without type conversion.

    The SDK normally coerces a child workflow result into the return type the
    parent expects (`EpicStatus`). This interceptor widens `ret_type` to
    `None` for the selected children only, so a dict or object returned by
    `tests/roadmap_script.py` reaches the roadmap's reap path unchanged. Healthy
    children still convert normally.
    """

    def __init__(self, spec: _MalformedResultSpec) -> None:
        self._spec = spec

    def workflow_interceptor_class(self, input):
        spec = self._spec

        class _Inbound(WorkflowInboundInterceptor):
            def init(self, outbound):
                self.next.init(_Outbound(outbound, spec))

        return _Inbound


class _Outbound(WorkflowOutboundInterceptor):
    def __init__(self, next_outbound, spec: _MalformedResultSpec) -> None:
        super().__init__(next_outbound)
        self._spec = spec

    async def start_child_workflow(self, input):
        spec_dir = input.id.removeprefix("epic-")
        if spec_dir in self._spec.spec_dirs:
            input.ret_type = None
        return await self.next.start_child_workflow(input)


@pytest.fixture
async def env() -> AsyncIterator[WorkflowEnvironment]:
    """Temporal with a clock the test owns."""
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


@pytest.fixture
async def dev_server(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[WorkflowEnvironment]:
    """A real dev server, for the one ending the time-skipping server never reports.

    That server closes a terminated child without telling its parent, so a
    roadmap waiting on one waits forever there. `env` is requested only for the
    script reset it carries.
    """
    # This server exits at once with no USER, and a story's gate has none.
    monkeypatch.setenv("USER", "ergane")
    environment = await WorkflowEnvironment.start_local(
        ip="127.0.0.1", port=None, ui=False, dev_server_download_version="v1.8.2"
    )
    try:
        yield environment
    finally:
        await environment.shutdown()


def _three_specs(tmp_path: Path) -> Path:
    """alpha, a dependent on it, and one that has nothing to do with either."""
    return build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-bravo": dict(
                state=SpecState.READY, depends_on_landed=["001-alpha"]
            ),
            "003-charlie": dict(state=SpecState.READY),
        },
    )


def _assert_only_alpha_was_lost(status: RoadmapStatus) -> None:
    alpha = _status_of(status, "001-alpha")
    assert alpha.landed is False
    assert alpha.landed_kind is LandedKind.OBSERVED
    bravo = _status_of(status, "002-bravo")
    assert bravo.dispatchable is False
    assert bravo.unlanded == ["001-alpha"]
    assert _status_of(status, "003-charlie").landed is True
    assert status.running == []


async def test_terminating_a_child_epic_costs_that_epic_and_not_the_roadmap(
    dev_server: WorkflowEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ending a wedged epic by hand is the operator's only remedy for one.

    It used to fail the roadmap that dispatched it, which stopped scheduling for
    every other spec in the corpus.
    """
    reported: list[str] = []
    original = RoadmapWorkflow._report_roadmap_failure

    async def recording(self, request, failure_text):
        reported.append(failure_text)
        return await original(self, request, failure_text)

    monkeypatch.setattr(RoadmapWorkflow, "_report_roadmap_failure", recording)
    async with run_roadmap(
        dev_server, RoadmapWorld(), str(_three_specs(tmp_path)), hold_specs={"001-alpha"}
    ) as handle:

        async def alpha_is_running() -> None:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                if status.running == ["001-alpha"]:
                    return
                await asyncio.sleep(0.02)

        await asyncio.wait_for(alpha_is_running(), timeout=30)
        await dev_server.client.get_workflow_handle("epic-001-alpha").terminate()
        status = await asyncio.wait_for(handle.result(), timeout=60)
        history = await dev_server.client.get_workflow_handle(
            handle.id, run_id=handle.first_execution_run_id
        ).fetch_history()

    _assert_only_alpha_was_lost(status)
    # The operator is told which epic ended, and how.
    assert len(reported) == 1
    assert "001-alpha" in reported[0]
    assert "TerminatedError" in reported[0]
    # And the run replays on the next build, taking the same branch again.
    replayed = await replay(history, "b0b0b0b")
    assert replayed.replay_failure is None, replayed.replay_failure
    assert len(reported) == 2


async def test_a_child_epic_that_fails_costs_that_epic_and_not_the_roadmap(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    status = await run_to_completion(
        env,
        RoadmapWorld(),
        str(_three_specs(tmp_path)),
        statuses={"001-alpha": ApplicationError("the epic broke", non_retryable=True)},
    )

    _assert_only_alpha_was_lost(status)


async def test_an_ended_epic_whose_stories_landed_does_not_block_its_dependents(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """An epic can wedge after its last merge, and then ending it loses nothing.

    The landing branch still says so. Recording the spec as not landed hid that
    answer for as long as any other epic of the same roadmap kept running.
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-bravo": dict(
                state=SpecState.READY, depends_on_landed=["001-alpha"]
            ),
            "003-long": dict(state=SpecState.READY),
        },
    )
    dispatched: list[str] = []
    open_ids: set[str] = set()

    def landed(request: Any) -> LandedStatus | None:
        if request.spec_dir == "001-alpha" and "001-alpha" in dispatched:
            return LandedStatus(landed=True, kind=LandedKind.OBSERVED)
        return None

    def start(spec_dir: str) -> None:
        dispatched.append(spec_dir)
        if spec_dir != "001-alpha":
            open_ids.add(f"epic-{spec_dir}")

    async with run_roadmap(
        env,
        RoadmapWorld(landed_runner=landed, open_epics=lambda: set(open_ids)),
        str(specs_root),
        statuses={"001-alpha": ApplicationError("wedged", non_retryable=True)},
        on_dispatch=start,
        on_complete=lambda spec_dir: open_ids.discard(f"epic-{spec_dir}"),
        max_concurrent_epics=2,
        hold_specs={"003-long"},
    ) as handle:

        async def bravo_landed_beside_long() -> None:
            while True:
                status = await handle.query("roadmap_status", result_type=RoadmapStatus)
                if (
                    status.running == ["003-long"]
                    and _status_of(status, "002-bravo").landed
                ):
                    return
                await asyncio.sleep(0.02)

        await asyncio.wait_for(bravo_landed_beside_long(), timeout=30)
        await env.client.get_workflow_handle("epic-003-long").signal("release")
        status = await handle.result()

    assert _status_of(status, "001-alpha").landed is True
    # Ended once, and not started again in the runs that continued this one.
    assert sorted(dispatched) == ["001-alpha", "002-bravo", "003-long"]


async def test_a_reporter_that_is_down_does_not_bring_the_roadmap_down_with_it(
    env: WorkflowEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(self, request, failure_text):
        raise ApplicationError("the store is unwritable")

    monkeypatch.setattr(RoadmapWorkflow, "_report_roadmap_failure", broken)
    status = await run_to_completion(
        env,
        RoadmapWorld(),
        str(_three_specs(tmp_path)),
        statuses={"001-alpha": ApplicationError("the epic broke", non_retryable=True)},
    )

    _assert_only_alpha_was_lost(status)


async def test_a_none_child_result_records_unlanded_and_dispatches_next_spec(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """US1-S1/S2: a child returning `None` does not raise, does not stall the line,
    and the next dispatchable spec is dispatched in the same run chain.

    `001-alpha` returns `None`; `002-bravo` depends on it and is `ready`, but a
    not-landed dependency blocks bravo. `003-charlie` is independent and ready,
    so it must still dispatch and land — the scheduler survived.
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-bravo": dict(
                state=SpecState.READY, depends_on_landed=["001-alpha"]
            ),
            "003-charlie": dict(state=SpecState.READY),
        },
    )
    statuses = {"001-alpha": _SCRIPT_RETURN_NONE}

    status = await run_to_completion(env, RoadmapWorld(), str(specs_root), statuses=statuses)

    # alpha is recorded finished-but-not-landed, kind OBSERVED.
    alpha = _status_of(status, "001-alpha")
    assert alpha.landed is False
    assert alpha.landed_kind is LandedKind.OBSERVED

    # bravo is blocked by the unlanded dependency.
    bravo = _status_of(status, "002-bravo")
    assert bravo.dispatchable is False
    assert "001-alpha" in bravo.blockers
    assert "001-alpha" in bravo.unlanded

    # charlie dispatches and lands — the scheduler did not stop.
    assert _status_of(status, "003-charlie").landed is True
    assert status.running == []


@dataclass
class _MalformedEpicStatus:
    """An object with no `epic_state` attribute — wrong shape, non-null."""

    nodes: dict[str, Any]


def test_is_epic_status_rejects_none_malformed_object_and_dict():
    """US1-S4/S5: the runtime guard rejects `None`, dicts, and objects without
    the expected attributes, while accepting a real `EpicStatus`.
    """
    assert _is_epic_status(None) is False
    assert _is_epic_status({"epic_state": "COMPLETED"}) is False
    assert _is_epic_status(_MalformedEpicStatus(nodes={})) is False
    assert _is_epic_status(landed_status()) is True


async def test_a_malformed_child_result_records_unlanded_and_dispatches_next_spec(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """US1-S4: a non-null malformed value (no `epic_state`) takes the same path as
    `None`: not landed, kind OBSERVED, scheduler continues.
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-bravo": dict(state=SpecState.READY),
        },
    )
    statuses = {"001-alpha": _MalformedEpicStatus(nodes={})}

    spec = _MalformedResultSpec(spec_dirs={"001-alpha"})
    status = await run_to_completion(
        env,
        RoadmapWorld(),
        str(specs_root),
        statuses=statuses,
        interceptors=[_MalformedResultInterceptor(spec)],
    )

    alpha = _status_of(status, "001-alpha")
    assert alpha.landed is False
    assert alpha.landed_kind is LandedKind.OBSERVED
    assert _status_of(status, "002-bravo").landed is True
    assert status.running == []


async def test_a_dict_child_result_records_unlanded_and_dispatches_next_spec(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """US1-S4 (alternate malformed shape): a dict returned instead of an
    `EpicStatus` is treated the same way.
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-bravo": dict(state=SpecState.READY),
        },
    )
    statuses = {"001-alpha": {"epic_state": "COMPLETED"}}

    spec = _MalformedResultSpec(spec_dirs={"001-alpha"})
    status = await run_to_completion(
        env,
        RoadmapWorld(),
        str(specs_root),
        statuses=statuses,
        interceptors=[_MalformedResultInterceptor(spec)],
    )

    alpha = _status_of(status, "001-alpha")
    assert alpha.landed is False
    assert alpha.landed_kind is LandedKind.OBSERVED
    assert _status_of(status, "002-bravo").landed is True
    assert status.running == []


async def test_guard_is_a_runtime_check_not_an_annotation(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """US1-S5: the check is a runtime guard, not a type annotation.

    A child returning a dict (no `EpicStatus` shell) is recorded
    finished-but-not-landed and the scheduler continues. If the guard is removed,
    the dict reaches `_landed_status_for` and an `AttributeError` fails the
    workflow — this test fails.

    Verification transcript (guard removed):

    $ uv run pytest -q tests/test_roadmap_child_result.py::test_guard_is_a_runtime_check_not_an_annotation --tb=short
    F
    =================================== FAILURES ===================================
    _______________ test_guard_is_a_runtime_check_not_an_annotation ________________
    temporalio.exceptions.ApplicationError: AttributeError: 'dict' object has no attribute 'epic_state'
    The above exception was the direct cause of the following exception:
    ...
    E       ApplicationError: AttributeError: 'dict' object has no attribute 'epic_state'
    tests/test_roadmap_child_result.py:242: in test_guard_is_a_runtime_check_not_an_annotation
    ...
    1 failed in 0.33s
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-alpha": dict(state=SpecState.READY),
            "002-bravo": dict(state=SpecState.READY),
        },
    )
    statuses = {"001-alpha": {"epic_state": "COMPLETED"}}

    spec = _MalformedResultSpec(spec_dirs={"001-alpha"})
    status = await run_to_completion(
        env,
        RoadmapWorld(),
        str(specs_root),
        statuses=statuses,
        interceptors=[_MalformedResultInterceptor(spec)],
    )

    alpha = _status_of(status, "001-alpha")
    assert alpha.landed is False
    assert alpha.landed_kind is LandedKind.OBSERVED
    assert _status_of(status, "002-bravo").landed is True
    assert status.running == []


async def test_well_formed_epic_status_derives_landed_unchanged(
    env: WorkflowEnvironment, tmp_path: Path
) -> None:
    """US1-S6: the healthy path is untouched. A well-formed `EpicStatus` lands when
    completed with all MERGED nodes and stays not-landed when it has a FAILED node.
    """
    specs_root = build_corpus(
        tmp_path,
        {
            "001-landed": dict(state=SpecState.READY),
            "002-failed": dict(state=SpecState.READY),
        },
    )
    statuses = {
        "001-landed": landed_status(),
        "002-failed": failed_status(),
    }

    status = await run_to_completion(env, RoadmapWorld(), str(specs_root), statuses=statuses)

    landed = _status_of(status, "001-landed")
    assert landed.landed is True
    assert landed.landed_kind is LandedKind.OBSERVED

    not_landed = _status_of(status, "002-failed")
    assert not_landed.landed is False
    assert not_landed.landed_kind is LandedKind.OBSERVED
    assert status.running == []

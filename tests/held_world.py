"""A scripted world whose activities a test can hold open or make fail, by node.

`ScriptedWorld` answers every activity at once. The scheduler's own rules only
show while something else is still running, so these tests need to say "us1's
attempt is open" and have it stay open until they let go of it.
"""

from __future__ import annotations

import asyncio
import functools
from collections import Counter
from collections.abc import Container, Iterable
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.workgraph import workflow as workflow_module
from factory.workgraph.workflow import EpicWorkflow

from tests.test_interpreter import ScriptedWorld, _node_of_pr
from tests.test_landing_poller_failure_is_visible import _activity_name

_DEFINITION = "__temporal_activity_definition"
#: What the one call in `raises_on` says.
RAISED = "the activity stopped for good (scripted)"


def node_of(request: Any) -> str:
    """The node an activity request is about, however that request names it."""
    lease = getattr(request, "lease", None)
    number = getattr(request, "pr_number", None)
    return (
        getattr(request, "node_id", "")
        or getattr(lease, "node_id", "")
        or (_node_of_pr(number) if number is not None else "")
    )


class HeldWorld(ScriptedWorld):
    """`held` and `failing` are keyed by `(activity name, node id)`.

    A held activity is entered, records itself in `holding`, and stays open until
    `release()`. A failing one raises `failing[key]` every time it is tried, after
    the scripted activity has recorded the request. `raises_on[key]` is the call that
    raises, or the calls that do, past every retry and before anything is recorded.
    """

    def __init__(
        self,
        script: dict[str, list[Any]],
        *,
        held: Iterable[tuple[str, str]] = (),
        failing: dict[tuple[str, str], str] | None = None,
        raises_on: dict[tuple[str, str], int | Container[int]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(script, **kwargs)
        self.held = set(held)
        self.failing = dict(failing or {})
        self.raises_on = {
            key: (calls,) if isinstance(calls, int) else calls
            for key, calls in (raises_on or {}).items()
        }
        self._asked: Counter[tuple[str, str]] = Counter()
        self.holding: set[tuple[str, str]] = set()
        self._let_go = asyncio.Event()

    def release(self) -> None:
        self._let_go.set()

    def activities(self) -> list[Any]:
        return [self._intercepted(fn) for fn in super().activities()]

    def _intercepted(self, fn: Any) -> Any:
        name = _activity_name(fn)
        touched = {key[0] for key in (*self.held, *self.failing, *self.raises_on)}
        if name not in touched:
            return fn

        @functools.wraps(fn)
        async def intercepted(request: Any) -> Any:
            key = (name, node_of(request))
            self._asked[key] += 1
            if self._asked[key] in self.raises_on.get(key, ()):
                raise ApplicationError(RAISED, type="WORKTREE_FAILED", non_retryable=True)
            if key in self.held and not self._let_go.is_set():
                self.holding.add(key)
                await self._let_go.wait()
            answer = await fn(request)
            if key in self.failing:
                raise ApplicationError(self.failing[key], type="WORKTREE_FAILED")
            return answer

        delattr(intercepted, _DEFINITION)
        return activity.defn(name=name)(intercepted)


def without_patches(monkeypatch: pytest.MonkeyPatch, *names: str) -> Any:
    """Record a history as a worker older than these patch markers would have."""
    real = workflow_module.workflow.patched
    monkeypatch.setattr(
        workflow_module.workflow,
        "patched",
        lambda name: False if name in names else real(name),
    )


async def replay(world: ScriptedWorld) -> None:
    """Replay the world's run against the code as it is now, with every marker real."""
    history = await world.handle.fetch_history()
    before = list(world.calls)
    await asyncio.wait_for(
        Replayer(
            workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()
        ).replay_workflow(history),
        timeout=60,
    )
    assert world.calls == before


def patch_markers(history: Any) -> set[str]:
    """Which patch markers a history recorded."""
    import json

    found: set[str] = set()
    for event in history.events:
        attributes = event.marker_recorded_event_attributes
        if attributes.marker_name != "core_patch":
            continue
        for payloads in attributes.details.values():
            for payload in payloads.payloads:
                found.add(json.loads(payload.data)["id"])
    return found

"""The one process that has to know about all of it — and the seam that proves it.

`factory/worker.py` is four lines of Temporal boilerplate around a list, and the
list is the entire risk. Every other test in this repository fakes the world:
`tests/test_interpreter.py` registers a scripted activity under each *real* name,
so a rename in an activity surface breaks it — but nothing there, and nothing in
`tests/test_epic_cli.py`, notices an activity that is defined, invoked, and never
*registered*. That failure has no test-time symptom at all. It has a runtime one:
the epic starts, the workflow schedules the activity, nobody polls for it, and the
node hangs until its schedule-to-close timeout expires with a key issued against
work no process is doing. The gap is exactly the thing a worker exists to close,
so this file closes it mechanically rather than by inspection.

"Mechanically" is the whole point, and it means one thing here: the list of
activities the interpreter invokes is never written down in this file. It is read
out of `factory/workgraph/workflow.py`'s own syntax tree — every
`workflow.execute_activity` / `start_activity` call, its first argument resolved
through the workflow module's namespace to the `@activity.defn` name Temporal will
actually dispatch on. Wiring the judge (T035) is what this bought: it added two
activity invocations — the persona resolution and the worktree diff read — and
nobody had to remember to update this test, because the scan found the new calls
and the assertion failed until the worker registered them.

Three claims, in the order a missing registration would bite:

- **Everything the workflow invokes is registered**, by dispatch name, not by
  Python identity — the name is what crosses the wire.
- **All four activity surfaces are registered whole** (agent, usage, verify,
  notify), not merely the subset today's workflow happens to call. `run_judge`
  was the standing example — 002 shipped it long before the interpreter's judge
  branch called it — and the worker needed no edit on the day that branch landed,
  which is the whole point of registering a surface rather than a subset.
- **Temporal itself accepts the set** — the registration is handed to a real
  `Worker` against a real (time-skipping) server, so duplicate names, a callable
  that is not an activity, or a workflow class Temporal rejects fail here rather
  than on a worker host at 3am.
"""

from __future__ import annotations

import ast
import asyncio
import importlib
import inspect
import os
import resource
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import AsyncIterator

import pytest
from temporalio import activity, workflow as workflow_api
from temporalio.testing import WorkflowEnvironment

import factory.worker as worker_module
from factory.escalation import workflow as escalation_workflow_module
from factory.escalation.workflow import EscalationWorkflow
from factory.roadmap import workflow as roadmap_workflow_module
from factory.verify import gates as gates_module
from factory.verify.gates import GateConcurrencyLimiter, GateInvocation, SubprocessGateExecutor
from factory.workgraph import workflow as workflow_module
from factory.workgraph.workflow import TASK_QUEUE, EpicWorkflow

#: The workflow modules whose `workflow.execute_activity` / `start_activity`
#: calls the scan reads. T008 read only `workgraph/workflow.py` because that
#: was the factory's one workflow; 009 adds the roadmap scheduler, whose
#: pre-dispatch dispatches activities the workgraph scan would leave
#: unchecked. Every module that invokes `workflow.execute_activity` is in this
#: list, so a workflow registered in `WORKFLOWS` whose activity a worker
#: forgot to serve fails here rather than hanging in production.
#: 041-US2 adds the escalation workflow, whose three activities the worker has
#: to serve for the same reason as the other two modules': an escalation that
#: reached an unregistered activity would hang with a human waiting on it.
_WORKFLOW_MODULES = (
    workflow_module,
    roadmap_workflow_module,
    escalation_workflow_module,
)

#: The call sites that put an activity on a task queue. `start_activity` is in
#: here because the agent attempt uses it — it is the cancellable form (the kill
#: path awaits its handle), and a scan that only knew `execute_activity` would
#: have missed the single longest-running activity in the component.
_INVOCATIONS = frozenset(
    {
        "execute_activity",
        "execute_activity_method",
        "execute_local_activity",
        "start_activity",
        "start_local_activity",
    }
)

#: One name per component surface, asserted to be among what the scan found. The
#: scan is the mechanism; these are the smoke alarm on the mechanism. A refactor
#: that moved dispatch behind a helper the scan cannot see would otherwise turn
#: every assertion below into a vacuous truth about an empty set.
_SURFACE_ANCHORS = {
    "run_agent_attempt": "agent",
    "issue_attempt_key": "usage",
    "record_verification": "verify",
    "send_escalation": "notify",
}

#: Where the factory's activities live. Globbed rather than listed so a fifth
#: surface is covered the day it exists.
_ACTIVITY_PACKAGE = "factory.activities"


# --- reading the workflow's own syntax ----------------------------------------


def _activity_name(fn: object) -> str:
    """The name Temporal dispatches `fn` on, from its `@activity.defn`."""
    return activity._Definition.must_from_callable(fn).name


def _resolve(node: ast.expr) -> object:
    """Resolve an `execute_activity` first argument to the thing it names.

    Two shapes reach here: a bare name (`resolve_graph`), which a workflow
    imported and this looks up across the workflow modules' namespaces, and a
    dotted one (`usage_activities.poll_usage`). A string literal never does —
    those are handled by the caller, since a literal *is* already the dispatch
    name. The lookup walks every module in `_WORKFLOW_MODULES` so a bare name
    imported in *either* workflow resolves, not just the workgraph's.
    """
    if isinstance(node, ast.Name):
        for module in _WORKFLOW_MODULES:
            if hasattr(module, node.id):
                return getattr(module, node.id)
        raise AssertionError(
            f"the workflow invokes an activity through the bare name {node.id!r} "
            "that no workflow module imports; registration can no longer be "
            "checked mechanically — teach this test the new shape before landing it"
        )
    if isinstance(node, ast.Attribute):
        return getattr(_resolve(node.value), node.attr)
    raise AssertionError(
        "the workflow invokes an activity through an expression this scan cannot "
        f"resolve ({ast.dump(node)}); registration can no longer be checked "
        "mechanically — teach this test the new shape before landing it"
    )


def _invoked_activity_names() -> set[str]:
    """Every activity a workflow module schedules, by name.

    Scans every module in `_WORKFLOW_MODULES` (the workgraph workflow and the
    roadmap scheduler) for `workflow.execute_activity` / `start_activity`
    calls, so an activity the roadmap dispatches that the worker forgot to
    serve fails here rather than hanging in production.
    """
    names: set[str] = set()
    for module in _WORKFLOW_MODULES:
        tree = ast.parse(inspect.getsource(module))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr not in _INVOCATIONS:
                continue
            if not (
                isinstance(node.func.value, ast.Name)
                and node.func.value.id == "workflow"
            ):
                continue
            assert node.args, (
                f"an activity invocation with no arguments in "
                f"{module.__name__}: line {node.lineno}"
            )
            first = node.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                names.add(first.value)
            else:
                names.add(_activity_name(_resolve(first)))
    return names


def _defined_activity_names() -> dict[str, str]:
    """Every `@activity.defn` in `factory/activities/`, mapped to its module."""
    package = importlib.import_module(_ACTIVITY_PACKAGE)
    root = Path(package.__file__).parent
    defined: dict[str, str] = {}
    for path in sorted(root.glob("*.py")):
        if path.name == "__init__.py":
            continue
        module = importlib.import_module(f"{_ACTIVITY_PACKAGE}.{path.stem}")
        for _, member in vars(module).items():
            definition = (
                activity._Definition.from_callable(member)
                if callable(member)
                else None
            )
            # `from_callable` answers for re-exports too, so keep only the
            # activities this module actually defines.
            if definition is not None and getattr(member, "__module__", None) == module.__name__:
                defined[definition.name] = module.__name__
    return defined


def _registered_activities() -> list[object]:
    """The worker's activity registration, as the module publishes it."""
    registration = list(worker_module.ACTIVITIES)
    assert registration, "factory.worker registers no activities at all"
    return registration


def _registered_names() -> set[str]:
    return {_activity_name(fn) for fn in _registered_activities()}


# --- the registration set ------------------------------------------------------


def test_the_scan_finds_all_four_surfaces() -> None:
    """The mechanism itself, before anything is asserted through it.

    Every claim below is `<something> <= registered names`, and a scan that
    silently found nothing would make all of them pass. So the scan is checked
    first, against one name from each component the interpreter composes.
    """
    invoked = _invoked_activity_names()
    missing = {
        f"{name} ({surface})"
        for name, surface in _SURFACE_ANCHORS.items()
        if name not in invoked
    }
    assert not missing, (
        f"the workflow-source scan found {sorted(invoked)}, which is missing "
        f"{sorted(missing)} — either dispatch moved behind an indirection this "
        "test cannot follow, or the interpreter stopped calling a surface"
    )


def test_the_interpreter_workflow_is_registered() -> None:
    """`EpicWorkflow` and `RoadmapWorkflow` are the factory's two workflow types.

    D-002 named `EpicWorkflow` the factory's one workflow; 009 supersedes that
    with the roadmap scheduler (D-031), so the worker now registers two. The
    epic remains the unit of work — the roadmap dispatches specs *as* child
    epics — but the worker serves both names because dispatch is by name over
    the one queue.
    """
    workflows = list(worker_module.WORKFLOWS)
    assert EpicWorkflow in workflows, (
        f"factory.worker registers {workflows}, which does not include "
        "EpicWorkflow — nothing would poll for the epic `ergane build start` "
        "creates"
    )
    names = {workflow_api._Definition.must_from_class(cls).name for cls in workflows}
    assert "EpicWorkflow" in names

    # 041-US2: an escalation is a workflow type of its own, and the name is what
    # crosses the wire — `ergane escalations list` filters visibility on it, and
    # a worker that did not serve it would leave every escalation unstarted.
    assert EscalationWorkflow in workflows
    assert "EscalationWorkflow" in names


def test_the_worker_polls_the_queue_the_cli_starts_on() -> None:
    """One queue constant, stated once (contracts/cli.md).

    `ergane build start` names `TASK_QUEUE` when it creates the workflow; a
    worker polling anything else produces an epic that is started, visible in the
    Web UI, and never picked up — the failure mode that looks most like a bug in
    the interpreter and is least like one.
    """
    assert worker_module.TASK_QUEUE == TASK_QUEUE == "workgraph"


def test_every_activity_the_workflow_invokes_is_registered() -> None:
    """The claim this file exists for (T027), derived rather than transcribed."""
    invoked = _invoked_activity_names()
    registered = _registered_names()
    missing = invoked - registered
    assert not missing, (
        f"the workflow schedules {sorted(missing)} but the worker registers "
        f"{sorted(registered)} — a node reaching one of those activities would "
        "hang with its key issued until the schedule-to-close timeout expired"
    )


def test_all_four_activity_surfaces_are_registered_whole() -> None:
    """The worker serves the components, not the subset today's workflow calls.

    `run_judge` is why this is stated separately from the claim above: 002
    shipped it while the interpreter's judge branch was still unwired, and
    because the worker was already serving it, the day that branch landed
    (T035) took no worker edit at all.
    """
    defined = _defined_activity_names()
    registered = _registered_names()
    missing = {name: defined[name] for name in defined.keys() - registered}
    assert not missing, (
        f"these activities are defined but unregistered: {sorted(missing.items())}"
    )


def test_registered_activities_are_real_and_unambiguous() -> None:
    """Every entry is an `@activity.defn`, and no name is claimed twice.

    Temporal raises on both, but only when a worker is constructed — which on a
    worker host is process start, not import. Named here, the error says which
    callable.
    """
    seen: dict[str, object] = {}
    for fn in _registered_activities():
        definition = activity._Definition.from_callable(fn)
        assert definition is not None, (
            f"{fn!r} is registered as an activity but carries no @activity.defn"
        )
        assert definition.name not in seen, (
            f"two callables are registered as '{definition.name}': "
            f"{seen.get(definition.name)!r} and {fn!r}"
        )
        seen[definition.name] = fn


def test_importing_the_worker_connects_to_nothing() -> None:
    """Import is inert: the registration is data, and `main` is what runs.

    Every test above imports this module. If import-time work dialed Temporal,
    they would all depend on a server being up, and the worker would be
    untestable exactly where it is most worth testing.
    """
    assert callable(worker_module.main)
    imported = {
        (statement.module, alias.name)
        for statement in ast.walk(ast.parse(inspect.getsource(worker_module)))
        if isinstance(statement, ast.ImportFrom)
        for alias in statement.names
    }
    # One deployment story rather than one per process (R12), now stated as the
    # resolver rather than two variable names. 048-US4 moved every connect site
    # behind `resolve_temporal_target`, which still reads those variables first,
    # so this host's worker polls what it polled before. Asserting the old
    # imports would pin the *narrower* property: that the worker reads the
    # environment and nothing else.
    assert ("factory.controlplane.resolve", "resolve_temporal_target") in imported
    assert not any(
        module == "factory.notify.service"
        and name in ("TEMPORAL_ADDRESS_ENV", "TEMPORAL_NAMESPACE_ENV")
        for module, name in imported
    )


@pytest.mark.parametrize("inherited", ["systemd-default", "already-high"])
async def test_a_gate_the_worker_starts_never_has_a_low_open_files_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inherited: str
) -> None:
    """A gate inherits its worker's limits, and a user service starts at 1,024."""
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    given = min(hard, 1024) if inherited == "systemd-default" else hard

    async def connect(*_: object, **__: object) -> None:
        command = "ulimit -Sn; ulimit -Hn"
        gate = GateInvocation("limits", command, tmp_path, 30, {"PATH": os.environ["PATH"]})
        raise ConnectionError(SubprocessGateExecutor().run(gate).output)

    monkeypatch.setattr(worker_module, "Client", SimpleNamespace(connect=connect))
    # Starting a worker shares this module's one limiter with the host's others.
    monkeypatch.setattr(gates_module, "_default_limiter", GateConcurrencyLimiter())
    resource.setrlimit(resource.RLIMIT_NOFILE, (given, hard))
    try:
        with pytest.raises(ConnectionError) as seen:
            await worker_module.main()
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
    assert str(seen.value).split() == [str(max(given, min(hard, 65536))), str(hard)]


# --- and Temporal's own opinion of it -----------------------------------------


@pytest.fixture
async def env() -> AsyncIterator[WorkflowEnvironment]:
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        yield environment
    finally:
        await environment.shutdown()


async def test_the_worker_caps_heartbeat_throttle_to_hold_kill_latency(
    env: WorkflowEnvironment,
) -> None:
    """US4: the kill-latency half of FR-008.

    A heartbeat timeout derived from a multi-hour attempt timeout would let a
    killed agent keep spending for minutes unless the worker's heartbeat
    throttle cap is set independently. The factory chooses a 5-second cap so a
    kill still reaches the agent within about that window, and the default cap
    is not larger.
    """
    built = worker_module.build_worker(env.client)
    cfg = built.config()
    assert cfg["max_heartbeat_throttle_interval"] == timedelta(seconds=5)
    assert cfg["default_heartbeat_throttle_interval"] <= timedelta(seconds=5)


async def test_temporal_accepts_the_registration(env: WorkflowEnvironment) -> None:
    """The set is handed to a real worker against a real server, and it polls.

    Construction is where Temporal validates a registration — activity
    definitions, duplicate names, the workflow class — and running is where it
    proves the queue is pollable. Both happen here with the *production* set, no
    scripted activity anywhere near it.
    """
    built = worker_module.build_worker(env.client)
    assert built.task_queue == TASK_QUEUE
    async with built:
        # Starting is not synchronous with entering: `__aenter__` schedules the
        # run task, and the task validates the namespace against the server
        # before it flips `is_running`. So the claim is "it reaches polling",
        # waited for — reading the flag on the next line would only ever have
        # observed a worker that had not been given the loop yet.
        async with asyncio.timeout(30):
            while not built.is_running:
                await asyncio.sleep(0.01)
        assert built.is_running

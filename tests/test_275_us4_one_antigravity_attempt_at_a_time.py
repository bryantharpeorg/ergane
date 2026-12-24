"""US4 (275, D-089): one Antigravity attempt at a time, none on a used-up limit.

The lease runs against a temporary state home, and the epic workflow is driven
with its two lease activities stubbed by name. Each stub answers from the test's
plan and otherwise hands the call to the real activity, so what the workflow
sees is what the real lease file store answers. No real `agy`, bus or keyring
is involved: the limits reader is a recorded answer (plan trap 14).
"""

from __future__ import annotations

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from temporalio import activity, workflow
from temporalio.worker import UnsandboxedWorkflowRunner, Worker
from temporalio.converter import default as default_data_converter

from factory.config import Persona, WriteScope
from factory.escalation.question import QuestionWorkflow
from factory.escalation.workflow import EscalationWorkflow
from factory.mergequeue.models import LandingConfig
from factory.locking import exclusive_lock
from factory.usage.models import Termination
from factory.workgraph.codex_credential import (
    CredentialBusy, CredentialOwnerAdmissionInput, CredentialOwnerAdmissionResult,
)
from factory.supervision.antigravity import AntigravityLimits, LimitBucket
from factory.workgraph import antigravity_lease as lease_module, workflow as workflow_module
from factory.workgraph.antigravity_lease import (
    ANTIGRAVITY_LEASE_EXPIRY_S,
    ANTIGRAVITY_LIMIT_WAIT_MAX_S,
    AntigravityAdmission,
    AntigravityLease,
    AntigravityLeaseInput,
    admit,
    admit_antigravity_lease,
    lease_root,
    release,
    release_antigravity_lease,
)
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import EpicInput, EpicWorkflow
from tests.test_180_us1_stop_before_attempt import declaration_for_epic
from tests.test_interpreter import (
    PERSONAS,
    ScriptedWorld,
    checks_failed_snapshot,
    env,
    failing,
    make_graph,
    make_node,
    merged_snapshot,
    passing,
    wait_for_status,
)

MARKER = "antigravity-lease-v1"
ADMIT = "admit_antigravity_lease"
RELEASE = "release_antigravity_lease"
LEAF = dict(requirement_keys=["US1"], timeout_override_s=3600)
UNPARSED_WAIT_S = 3600.0


def antigravity(name: str = "antigravity") -> Persona:
    return Persona(
        name=name,
        agent="antigravity",
        model="gemini-4-neon",
        fallback=None,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
        timeout_s=3600,
        route="subscription",
    )


def codex() -> Persona:
    return Persona(
        name="codex-builder",
        agent="codex",
        model="codex-alias",
        fallback=None,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
        timeout_s=3600,
    )


def limits(*buckets: LimitBucket, refusal: str = "") -> AntigravityLimits:
    return AntigravityLimits(buckets=buckets, refusal=refusal)


def left(fraction: float) -> LimitBucket:
    return LimitBucket(id="gemini-3-pro", remaining_fraction=fraction, reset_time="r")


@pytest.fixture
def state_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A temporary state home, so no test reads or writes the host's own lease."""
    monkeypatch.setenv("ERGANE_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.delenv("FACTORY_STATE_HOME", raising=False)
    return lease_root()


@pytest.fixture(autouse=True)
def recorded_limits(monkeypatch: pytest.MonkeyPatch) -> list[AntigravityLimits]:
    """What the activity's limits reader answers, in the order it is asked.

    Autouse, so no test in this module can start a real `agy`: without a
    recorded answer the reader says every bucket is full (plan trap 14).
    """
    answers: list[AntigravityLimits] = []
    monkeypatch.setattr(
        lease_module, "read_antigravity_limits",
        lambda: answers.pop(0) if answers else limits(left(1.0)),
    )
    return answers


NOW = datetime(2026, 10, 9, 12, 0, tzinfo=timezone.utc)


def active(root: Path) -> bytes | None:
    path = root / "active-lease.json"
    return path.read_bytes() if path.exists() else None


def journal(root: Path) -> list[dict[str, Any]]:
    path = root / "lease-journal.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def admit_now(
    root: Path, answer: AntigravityLimits | None = None, *, node_id: str = "us4", when: datetime = NOW,
) -> AntigravityAdmission:
    return admit(
        AntigravityLeaseInput(epic_id="epic-275", node_id=node_id),
        now=when,
        read_limits=(lambda: answer if answer is not None else limits(left(1.0))),
    )


# --- the lease, against a temporary state home --------------------------------


def test_an_unheld_lease_is_written_with_a_new_id_the_node_and_an_expiry(
    state_home: Path,
) -> None:
    first = admit_now(state_home)

    assert first.lease is not None and first.refusal == "" and first.limit_bucket == ""
    written = json.loads(active(state_home) or b"{}")
    assert written == {
        "lease_id": first.lease.lease_id,
        "epic_id": "epic-275",
        "node_id": "us4",
        "expires_at": (NOW + timedelta(seconds=ANTIGRAVITY_LEASE_EXPIRY_S)).isoformat(),
    }
    assert first.lease == AntigravityLease(**written)
    release(first.lease)
    second = admit_now(state_home)
    assert second.lease is not None and first.lease.lease_id != second.lease.lease_id
    assert json.loads(active(state_home) or b"{}")["lease_id"] == second.lease.lease_id


def test_a_held_lease_answers_busy_and_writes_nothing(state_home: Path) -> None:
    admit_now(state_home)
    before = {path.name: path.read_bytes() for path in state_home.iterdir()}

    held = admit_now(state_home, node_id="other")

    assert held.lease is None and held.busy_retry_after_s == 1.0 and held.refusal == ""
    with exclusive_lock(state_home / "transaction"):
        locked = admit_now(state_home)
        assert locked.busy_retry_after_s == 1.0 and locked.lease is None
    assert {path.name: path.read_bytes() for path in state_home.iterdir()} == before


def test_a_locked_transaction_takes_no_lease_or_limits_read(state_home: Path) -> None:
    with exclusive_lock(state_home / "transaction"):
        result = admit(
            AntigravityLeaseInput(), now=NOW,
            read_limits=lambda: pytest.fail("limits read without the transaction lock"),
        )
    assert result.busy_retry_after_s == 1.0 and result.lease is None
    assert active(state_home) is None and journal(state_home) == []


def test_simultaneous_admissions_grant_exactly_one_lease(state_home: Path) -> None:
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda n: admit_now(state_home, node_id=str(n)), range(8)))
    granted = [result.lease for result in results if result.lease is not None]
    assert len(granted) == 1
    assert all(result.lease is not None or result.busy_retry_after_s == 1.0 for result in results)
    assert json.loads(active(state_home) or b"{}")["lease_id"] == granted[0].lease_id


def test_an_expired_lease_is_replaced_and_its_holder_journaled(state_home: Path) -> None:
    stale = admit_now(state_home, node_id="old")
    assert stale.lease is not None

    fresh = admit_now(state_home, when=NOW + timedelta(seconds=ANTIGRAVITY_LEASE_EXPIRY_S))

    assert fresh.lease is not None
    assert fresh.lease.lease_id != stale.lease.lease_id
    assert json.loads(active(state_home) or b"{}")["lease_id"] == fresh.lease.lease_id
    [entry] = journal(state_home)
    assert entry["lease_id"] == stale.lease.lease_id
    assert entry["node_id"] == "old"
    assert entry["replaced_at"] == (NOW + timedelta(seconds=ANTIGRAVITY_LEASE_EXPIRY_S)).isoformat()


@pytest.mark.parametrize("refused", [False, True])
def test_expired_holder_is_journaled_before_limits_are_read(
    state_home: Path, refused: bool,
) -> None:
    stale = admit_now(state_home).lease
    assert stale is not None
    later = NOW + timedelta(seconds=ANTIGRAVITY_LEASE_EXPIRY_S)

    def read_limits() -> AntigravityLimits:
        assert journal(state_home) == [{**vars(stale), "replaced_at": later.isoformat()}]
        return limits(refusal="login required") if refused else limits(left(0.0))

    result = admit(AntigravityLeaseInput(), now=later, read_limits=read_limits)
    assert result.lease is None
    assert result.refusal == "login required" if refused else result.limit_bucket == "gemini-3-pro"


@pytest.mark.parametrize(
    "damaged",
    ["not json", '{"lease_id": "a", "expires_at": "not a time"}', "{}", '{"expires_at": "2999-01-01T00:00:00+00:00"}'],
    ids=["not-json", "unreadable-expiry", "empty", "no-id"],
)
def test_a_damaged_lease_file_is_no_lease_and_never_wedges_admission(
    state_home: Path, damaged: str,
) -> None:
    """A file nobody can release must not fail every admission until it is deleted."""
    state_home.mkdir(parents=True)
    (state_home / "active-lease.json").write_text(damaged)

    seen = admit_now(state_home)

    assert seen.lease is not None and seen.lease.lease_id
    assert json.loads(active(state_home) or b"{}")["lease_id"] == seen.lease.lease_id
    assert journal(state_home) == []


def test_a_release_removes_only_the_lease_it_names(state_home: Path) -> None:
    held = admit_now(state_home)
    assert held.lease is not None

    release(AntigravityLease(lease_id="another-id", epic_id="epic-275", node_id="us4"))
    assert active(state_home) is not None
    release(held.lease)
    assert active(state_home) is None
    assert journal(state_home) == []
    release(held.lease)


@pytest.mark.parametrize("fraction", [0.0, -0.5])
def test_a_used_up_gemini_bucket_takes_no_lease_and_reports_the_reset(
    state_home: Path, fraction: float,
) -> None:
    used_up = LimitBucket(id="gemini-3-pro", remaining_fraction=fraction, reset_time="2026-10-09T18:00:00Z")
    answer = limits(left(1.0), used_up)

    seen = admit_now(state_home, answer)

    assert seen.lease is None and seen.refusal == "" and seen.busy_retry_after_s == 0.0
    assert (seen.limit_bucket, seen.limit_reset_time) == ("gemini-3-pro", "2026-10-09T18:00:00Z")
    assert active(state_home) is None


def test_a_refused_limits_read_is_a_refusal_and_takes_no_lease(state_home: Path) -> None:
    seen = admit_now(state_home, limits(refusal="agy usage could not start agy"))
    assert seen.refusal == "agy usage could not start agy"
    assert active(state_home) is None
    assert seen.busy_retry_after_s == 0.0


async def test_the_activities_run_the_lease_and_every_payload_field_defaults(
    state_home: Path, recorded_limits: list[AntigravityLimits],
) -> None:
    recorded_limits.append(limits())
    converter = default_data_converter().payload_converter
    request = converter.from_payload(converter.to_payload({}), AntigravityLeaseInput)

    admission = await admit_antigravity_lease(request)
    lease = admission.lease

    assert lease is not None and (lease.epic_id, lease.node_id) == ("", "")
    assert datetime.fromisoformat(lease.expires_at) > datetime.now(timezone.utc)
    assert await release_antigravity_lease(lease) is None
    assert active(state_home) is None


# --- the epic workflow, with the lease activities stubbed by name -------------


class LeaseWorld(ScriptedWorld):
    """The interpreter harness with the two lease activities answering by name.

    `answer(node_id, nth)` says what the `nth` admission of a node returns:
    `"busy"`, `"limit"`, a refusal string, or `None` to hand the call to the
    real activity, which reads and writes the real lease under the test's
    temporary state home.
    """

    def __init__(
        self, script: dict[str, list[Any]], *, client: Any, answer: Any = None, **options: Any,
    ) -> None:
        super().__init__(script, client=client, **options)
        self.answer = answer or (lambda node_id, nth: None)
        #: `(when, kind, node id, what the activity returned)` for the two lease
        #: activities, in the order they returned.
        self.trace: list[tuple[float, str, str, Any]] = []
        self.limit_reset_time = ""
        #: Every patch marker the workflow consulted.
        self.consulted: list[str] = []
        #: Every Codex owner admission the workflow asked for.
        self.codex_owner_requests: list[Any] = []

    def activities(self) -> list[Any]:
        world = self

        def noted(kind: str, node_id: str, result: Any) -> None:
            world.trace.append((time.monotonic() - world._start_time, kind, node_id, result))

        @activity.defn(name=ADMIT)
        async def admit_lease(request: AntigravityLeaseInput) -> AntigravityAdmission:
            nth = sum(1 for _, kind, node, _ in world.trace if kind == ADMIT and node == request.node_id)
            reply = world.answer(request.node_id, nth)
            if reply == "busy":
                result = AntigravityAdmission(busy_retry_after_s=1.0)
            elif reply == "limit":
                result = AntigravityAdmission(
                    limit_bucket="gemini-3-pro", limit_reset_time=world.limit_reset_time,
                )
            elif reply is not None:
                result = AntigravityAdmission(refusal=str(reply))
            else:
                result = await lease_module.admit_antigravity_lease(request)
            noted(ADMIT, request.node_id, result)
            return result

        @activity.defn(name=RELEASE)
        async def release_lease(lease: AntigravityLease) -> None:
            noted(RELEASE, lease.node_id, lease)
            await release_antigravity_lease(lease)

        @activity.defn(name="admit_codex_owner")
        async def admit_codex_owner(request: CredentialOwnerAdmissionInput) -> CredentialOwnerAdmissionResult:
            world.codex_owner_requests.append(request)
            return CredentialOwnerAdmissionResult(busy=CredentialBusy(1.0))

        return [*super().activities(), admit_lease, release_lease, admit_codex_owner]


def agy_node(node_id: str = "us1") -> Any:
    return make_node(node_id, "US1", persona="antigravity", **LEAF)


def graph_of(*nodes: Any) -> Any:
    return make_graph(list(nodes), epic_id="275-us4-lease", target_repo="fixture-repo")


def kinds(history: Any) -> list[str]:
    """Activity names in the order the workflow scheduled them."""
    return [event.activity_task_scheduled_event_attributes.activity_type.name
            for event in history.events if event.HasField("activity_task_scheduled_event_attributes")]


def event_id_of(history: Any, name: str, nth: int = 0) -> int:
    return [event.event_id for event in history.events
            if event.HasField("activity_task_scheduled_event_attributes")
            and event.activity_task_scheduled_event_attributes.activity_type.name == name][nth]


async def wait_for_the_wait(handle: Any, timeout: float = 30.0) -> None:
    """Wait until the run starts a timer after its first admission has returned.

    The stub notes an admission before its activity returns, so `world.trace`
    can fill before the workflow has started the timer it then waits on, and a
    kill sent in that gap lands before any wait (#961, 2026-12-07).
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        history = await handle.fetch_history()
        returned = [event.event_id for event in history.events
                    if event.HasField("activity_task_completed_event_attributes")
                    and event.activity_task_completed_event_attributes.scheduled_event_id
                    == event_id_of(history, ADMIT)] if ADMIT in kinds(history) else []
        if returned and any(event.HasField("timer_started_event_attributes")
                            and event.event_id > returned[0] for event in history.events):
            return
        if loop.time() >= deadline:
            raise AssertionError(f"timed out after {timeout}s waiting for the wait after the first admission")
        await asyncio.sleep(0.05)


def timers(history: Any, after: int, until: int) -> list[float]:
    return [event.timer_started_event_attributes.start_to_fire_timeout.ToTimedelta().total_seconds()
            for event in history.events
            if after < event.event_id < until and event.HasField("timer_started_event_attributes")]


def patched_names(history: Any) -> list[str]:
    """Every marker the run recorded, as the history holds it."""
    found = []
    for event in history.events:
        for detail in (event.marker_recorded_event_attributes.details.values()
                       if event.HasField("marker_recorded_event_attributes") else ()):
            for payload in detail.payloads:
                try:
                    found.append(json.loads(payload.data).get("id", ""))
                except ValueError:
                    pass
    return found


def lease_steps(world: LeaseWorld) -> list[str]:
    """Each lease admitted and released, in the order the activities returned."""
    steps = []
    for _, kind, _, result in world.trace:
        if kind == ADMIT and result.lease is not None:
            steps.append(f"admit {result.lease.lease_id}")
        elif kind == RELEASE:
            steps.append(f"release {result.lease_id}")
    return steps


def lease_registry(monkeypatch: pytest.MonkeyPatch) -> dict[str, Persona]:
    """The harness registry with one Antigravity persona and one Codex persona."""
    registry = {**PERSONAS, "antigravity": antigravity(), "codex-builder": codex()}
    monkeypatch.setattr("factory.config.load_personas", lambda path=None: registry)
    monkeypatch.setattr("tests.test_interpreter.PERSONAS", registry)
    return registry


def watch_patch_markers(monkeypatch: pytest.MonkeyPatch, world: LeaseWorld) -> None:
    """Record every marker the workflow consults, answering each as it would."""
    original = workflow.patched
    monkeypatch.setattr(
        workflow, "patched", lambda name: (world.consulted.append(name), original(name))[1],
    )


@asynccontextmanager
async def start_lease_epic(
    env: Any, world: LeaseWorld, graph: Any, workflow_id: str, **overrides: Any,
) -> Any:
    """Start one epic against the lease stubs and hand back its handle."""
    async with Worker(
        env.client, task_queue="us4-lease",
        workflows=[EpicWorkflow, EscalationWorkflow, QuestionWorkflow],
        activities=world.activities(), workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        handle = await env.client.start_workflow(
            EpicWorkflow.run,
            EpicInput(
                graph=graph, proxy_url="https://gateway.invalid",
                **{"halt_after_pass": True, **overrides},
            ),
            id=workflow_id, task_queue="us4-lease",
        )
        yield handle


async def run_epic_to_the_end(
    env: Any, monkeypatch: pytest.MonkeyPatch, world: LeaseWorld, graph: Any, **overrides: Any,
) -> tuple[Any, Any]:
    """Run one epic to its end and hand back its status and history."""
    lease_registry(monkeypatch)
    watch_patch_markers(monkeypatch, world)
    async with start_lease_epic(env, world, graph, f"us4-{uuid4().hex}", **overrides) as handle:
        status = await asyncio.wait_for(handle.result(), timeout=90)
        return status, await handle.fetch_history()


async def test_the_lease_is_admitted_before_each_attempt_and_released_after_it_however_it_ends(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = LeaseWorld({"us1": [failing(1), passing()]}, client=env.client)

    status, history = await run_epic_to_the_end(env, monkeypatch, world, graph_of(agy_node()))

    assert status.nodes["us1"].state == NodeState.PASSED
    assert [attempt.attempt for attempt in world.attempts] == [1, 2]
    assert [step for step in kinds(history) if step in (ADMIT, "issue_attempt_key", RELEASE)] == [
        ADMIT, "issue_attempt_key", RELEASE, ADMIT, "issue_attempt_key", RELEASE,
    ]
    steps = lease_steps(world)
    assert [step.split()[0] for step in steps] == ["admit", "release", "admit", "release"]
    assert {step.split()[1] for step in steps[::2]} == {
        step.split()[1] for step in steps[1::2]} and len(steps) == 4
    assert MARKER in patched_names(history)
    assert active(state_home) is None and journal(state_home) == []


@pytest.mark.parametrize("termination", [Termination.TIMEOUT, Termination.AGENT_ERROR])
async def test_an_unsuccessful_agent_releases_its_lease(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch, termination: Termination,
) -> None:
    world = LeaseWorld({"us1": [replace(passing(), termination=termination)]}, client=env.client)
    _, history = await run_epic_to_the_end(env, monkeypatch, world, graph_of(agy_node()))
    assert world.teardowns[0].termination == termination
    assert kinds(history).count(ADMIT) == kinds(history).count(RELEASE) == 1
    assert lease_steps(world)[0].split()[1] == lease_steps(world)[1].split()[1]
    assert active(state_home) is None


async def test_a_kill_during_an_admitted_attempt_releases_the_lease(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = LeaseWorld({"us1": [passing()]}, client=env.client,
                       signal_during={"us1": "kill_epic"}, await_cancel=True)
    status, history = await run_epic_to_the_end(env, monkeypatch, world, graph_of(agy_node()))
    assert status.nodes["us1"].state == NodeState.KILLED
    assert world.cancellations == ["us1"]
    assert world.teardowns[0].termination == Termination.KILLED
    assert kinds(history).count(ADMIT) == kinds(history).count(RELEASE) == 1
    assert active(state_home) is None


@pytest.mark.parametrize("recovery", [False, True], ids=["ordinary", "recovery"])
@pytest.mark.parametrize("failure_point", ["standards", "prompt", "key"])
async def test_post_admission_failures_release_the_exact_lease(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch,
    recovery: bool, failure_point: str,
) -> None:
    # A recovery that stops on its last cycle asks, and nobody here would answer.
    world = LeaseWorld({"us1": [passing(), passing()]}, client=env.client, press="KILL")
    world.failure_points = frozenset({failure_point})
    world.failure_attempt = 2 if recovery else 1
    if recovery:
        world.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
        world.script_sync("us1")
    original = workflow_module.build_attempt_prompt

    def prompt(**kwargs: Any) -> str:
        if failure_point == "prompt" and (not recovery or kwargs.get("landing_evidence") is not None):
            raise RuntimeError("forced prompt construction failure")
        return original(**kwargs)

    monkeypatch.setattr("factory.workgraph.workflow.build_attempt_prompt", prompt)
    status, history = await run_epic_to_the_end(
        env, monkeypatch, world, graph_of(agy_node()), halt_after_pass=not recovery,
        landing_config=LandingConfig(max_recovery_cycles=1),
    )
    assert status.nodes["us1"].state == NodeState.KILLED
    assert kinds(history).count(ADMIT) == kinds(history).count(RELEASE) == world.failure_attempt
    steps = lease_steps(world)
    assert [step.split()[0] for step in steps] == ["admit", "release"] * world.failure_attempt
    assert [step.split()[1] for step in steps[::2]] == [step.split()[1] for step in steps[1::2]]
    assert len(world.attempts) == int(recovery)
    assert active(state_home) is None


async def test_a_recovery_attempt_admits_before_charging_and_releases_afterward(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = LeaseWorld({"us1": [passing(), passing()]}, client=env.client)
    world.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    world.script_sync("us1")
    status, history = await run_epic_to_the_end(
        env, monkeypatch, world, graph_of(agy_node()), halt_after_pass=False,
        landing_config=LandingConfig(max_recovery_cycles=1),
    )
    assert status.nodes["us1"].state == NodeState.MERGED
    assert [attempt.attempt for attempt in world.attempts] == [1, 2]
    assert [step for step in kinds(history) if step in (ADMIT, "issue_attempt_key", RELEASE)] == [
        ADMIT, "issue_attempt_key", RELEASE, ADMIT, "issue_attempt_key", RELEASE,
    ]
    assert active(state_home) is None


async def test_an_old_antigravity_history_without_the_patch_skips_the_lease(
    env: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = LeaseWorld({"us1": [passing()]}, client=env.client)
    original = workflow.patched
    monkeypatch.setattr(workflow, "patched", lambda name: False if name == MARKER else original(name))
    status, history = await run_epic_to_the_end(env, monkeypatch, world, graph_of(agy_node()))
    assert status.nodes["us1"].state == NodeState.PASSED
    assert world.trace == [] and ADMIT not in kinds(history) and RELEASE not in kinds(history)
    assert MARKER not in patched_names(history)


async def test_a_busy_lease_is_waited_for_with_backoff_and_no_attempt_is_charged(
    env: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = LeaseWorld({"us1": [passing()]}, client=env.client,
                       answer=lambda node_id, nth: "busy" if nth < 8 else None)

    status, history = await run_epic_to_the_end(env, monkeypatch, world, graph_of(agy_node()))

    first, granted = event_id_of(history, ADMIT), event_id_of(history, ADMIT, 8)
    assert kinds(history).count(ADMIT) == 9
    assert timers(history, first, granted) == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0]
    assert event_id_of(history, "issue_attempt_key") > granted
    assert status.nodes["us1"].state == NodeState.PASSED
    assert [attempt.attempt for attempt in world.attempts] == [1]
    assert len(world.key_requests) == 1
    assert [item[1] for item in world.trace] == [ADMIT] * 9 + [RELEASE]
    assert [item[3].busy_retry_after_s for item in world.trace[:8]] == [1.0] * 8


async def test_two_antigravity_nodes_hold_the_hosts_lease_one_at_a_time(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = LeaseWorld({"us1": [passing()], "us2": [passing()], "codex": [passing()]}, client=env.client)
    us1_holds = lambda: any(kind == ADMIT and node == "us1" for _, kind, node, _ in world.trace)
    #: us2 asks only once us1 holds the lease, so its first answer is the real
    #: file store's and not a race against us1's attempt.
    world.answer = lambda node_id, nth: "busy" if (node_id == "us2" and not us1_holds()) else None

    status, history = await run_epic_to_the_end(
        env, monkeypatch, world,
        graph_of(agy_node(), agy_node("us2"), make_node("codex", "US1", persona="codex-builder", **LEAF)),
        max_concurrent_nodes=3,
    )

    assert [status.nodes[node].state for node in ("us1", "us2", "codex")] == [NodeState.PASSED] * 3
    assert {node for _, _, node, _ in world.trace} == {"us1", "us2"}
    held = False
    overlapped = False
    for _, kind, _, result in world.trace:
        if kind == RELEASE:
            held = False
        elif kind == ADMIT and result.lease is not None:
            overlapped, held = overlapped or held, True
    assert not overlapped and not held
    assert any(result.busy_retry_after_s for _, kind, _, result in world.trace if kind == ADMIT)
    assert active(state_home) is None and journal(state_home) == []


@pytest.mark.parametrize(
    ("reset_in", "expected"),
    [(timedelta(hours=2), 7200.0), (timedelta(days=30), float(ANTIGRAVITY_LIMIT_WAIT_MAX_S)),
     ("not a time", UNPARSED_WAIT_S)],
    ids=["two-hours", "sooner-than-six-hours", "unparseable"],
)
async def test_a_used_up_limit_is_waited_for_until_its_reset_and_no_attempt_is_charged(
    env: Any, monkeypatch: pytest.MonkeyPatch, reset_in: Any, expected: float,
) -> None:
    reset = reset_in if isinstance(reset_in, timedelta) else None
    world = LeaseWorld({"us1": [passing()]}, client=env.client,
                       answer=lambda node_id, nth: "limit" if nth == 0 else None)
    world.limit_reset_time = (
        (datetime.now(timezone.utc) + reset).isoformat() if reset is not None else "not a time"
    )

    status, history = await run_epic_to_the_end(env, monkeypatch, world, graph_of(agy_node()))

    [wait] = timers(history, event_id_of(history, ADMIT), event_id_of(history, ADMIT, 1))
    assert expected - 60 < wait <= expected
    assert event_id_of(history, "issue_attempt_key") > event_id_of(history, ADMIT, 1)
    assert status.nodes["us1"].state == NodeState.PASSED
    assert [attempt.attempt for attempt in world.attempts] == [1]
    assert len(world.key_requests) == 1


@pytest.mark.parametrize("waiting_on", ["busy", "limit"])
async def test_a_kill_ends_either_wait_and_no_attempt_is_charged(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch, waiting_on: str,
) -> None:
    world = LeaseWorld({"us1": [passing()]}, client=env.client, answer=lambda node_id, nth: waiting_on)
    world.limit_reset_time = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    lease_registry(monkeypatch)
    async with start_lease_epic(env, world, graph_of(agy_node()), f"us4-killed-{waiting_on}") as handle:
        # No clock skipping while the epic runs at its own pace, so the wait the
        # kill lands in is one that is really in flight.
        await wait_for_the_wait(handle)
        await handle.signal("kill_epic")
        status = await asyncio.wait_for(handle.result(), timeout=30)
        history = await handle.fetch_history()

    assert all(kind == ADMIT and result.lease is None and not result.refusal
               for _, kind, _, result in world.trace)
    signal = next(event.event_id for event in history.events
                  if event.HasField("workflow_execution_signaled_event_attributes")
                  and event.workflow_execution_signaled_event_attributes.signal_name == "kill_epic")
    waiting_on_timer = [event for event in history.events
                        if event.HasField("timer_started_event_attributes") and event.event_id < signal]
    assert waiting_on_timer and waiting_on_timer[-1].event_id > event_id_of(history, ADMIT)
    last = waiting_on_timer[-1].event_id
    assert [event.timer_canceled_event_attributes.started_event_id
            for event in history.events if event.HasField("timer_canceled_event_attributes")] == [last]
    assert not any(event.timer_fired_event_attributes.started_event_id == last
                   for event in history.events if event.HasField("timer_fired_event_attributes"))
    assert "issue_attempt_key" not in kinds(history) and "run_agent_attempt" not in kinds(history)
    assert RELEASE not in kinds(history) and not world.key_requests and not world.attempts
    assert status.epic_state.value == "KILLED"
    assert status.nodes["us1"].state == NodeState.KILLED and status.nodes["us1"].attempt == 0
    assert active(state_home) is None


async def test_an_epic_with_no_antigravity_persona_never_touches_the_lease(
    env: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = LeaseWorld({"us1": [passing()], "us3": [passing()]}, client=env.client)

    status, history = await run_epic_to_the_end(
        env, monkeypatch, world,
        graph_of(make_node("us1", "US1", **LEAF), make_node("us3", "US3", persona="codex-builder", **LEAF)),
        max_concurrent_nodes=2,
    )

    assert [status.nodes[node].state for node in ("us1", "us3")] == [NodeState.PASSED] * 2
    assert world.trace == [] and ADMIT not in kinds(history) and RELEASE not in kinds(history)
    # Two witnesses: the consultations the workflow made, and what the history
    # recorded. Each is checked against markers known to be there, so neither an
    # empty run nor a blind reader can pass.
    assert world.consulted and MARKER not in world.consulted
    recorded = patched_names(history)
    assert recorded and MARKER not in recorded and set(world.consulted) == set(recorded)


async def test_a_codex_node_runs_while_an_antigravity_node_waits_for_the_lease(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def answer(node_id: str, nth: int) -> Any:
        codex_ran = ("codex", "run_agent_attempt") in world.node_calls
        return None if codex_ran else "busy"

    world = LeaseWorld({"agy": [passing()], "codex": [passing()]}, client=env.client, answer=answer)

    status, history = await run_epic_to_the_end(
        env, monkeypatch, world,
        graph_of(agy_node("agy"), make_node("codex", "US1", persona="codex-builder", **LEAF)),
        max_concurrent_nodes=2,
    )

    assert [status.nodes[node].state for node in ("agy", "codex")] == [NodeState.PASSED] * 2
    codex_attempt = world.call_times[world.calls.index("run_agent_attempt")]
    admissions = [(when, result) for when, kind, node, result in world.trace if kind == ADMIT]
    busy = [when for when, result in admissions if result.busy_retry_after_s]
    granted = [when for when, result in admissions if result.lease is not None]
    assert busy and max(busy) < codex_attempt < min(granted)
    assert [node for _, kind, node, _ in world.trace if kind == RELEASE] == ["agy"]
    assert kinds(history).count("issue_attempt_key") == 2


async def test_an_antigravity_node_never_takes_the_epics_codex_owner(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """The lease replaces the Codex owner, so none may be taken and left behind.

    An Antigravity persona is subscription-routed, so an epic that carries an
    explicit Codex owner would otherwise admit it for this node too.
    """
    world = LeaseWorld({"us1": [passing()]}, client=env.client)

    status, history = await run_epic_to_the_end(
        env, monkeypatch, world, graph_of(agy_node()), codex_owner=declaration_for_epic(tmp_path),
    )

    assert status.nodes["us1"].state == NodeState.PASSED
    assert world.codex_owner_requests == []
    assert "admit_codex_owner" not in kinds(history) and "release_codex_owner" not in kinds(history)
    assert kinds(history).count(ADMIT) == kinds(history).count(RELEASE) == 1


async def test_an_antigravity_node_runs_while_the_codex_owner_is_busy(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    registry = lease_registry(monkeypatch)
    registry["codex-builder"] = replace(registry["codex-builder"], route="subscription")
    world = LeaseWorld({"us1": [passing()], "codex": [passing()]}, client=env.client)
    graph = graph_of(make_node("codex", "US1", persona="codex-builder", **LEAF), agy_node())
    async with start_lease_epic(
        env, world, graph, f"us4-independent-{uuid4().hex}", max_concurrent_nodes=2,
        codex_owner=declaration_for_epic(tmp_path),
    ) as handle:
        finished = await wait_for_status(
            handle, lambda status: "us1" in status.nodes and status.nodes["us1"].state == NodeState.PASSED,
            what="Antigravity to finish beside the busy Codex owner",
        )
        await handle.signal("kill_epic")
        status = await asyncio.wait_for(handle.result(), timeout=30)
    assert world.codex_owner_requests and {request.node_id for request in world.codex_owner_requests} == {"codex"}
    assert [attempt.node_id for attempt in world.attempts] == ["us1"]
    assert finished.nodes["us1"].attempt == 1 and finished.nodes["codex"].attempt == 0
    assert status.nodes["codex"].attempt == 0 and status.epic_state.value == "KILLED"
    assert [kind for _, kind, _, _ in world.trace] == [ADMIT, RELEASE]
    assert active(state_home) is None


@pytest.mark.parametrize("with_a_codex_node", [False, True])
async def test_a_refused_limits_read_takes_no_lease_and_charges_no_attempt(
    env: Any, state_home: Path, monkeypatch: pytest.MonkeyPatch, with_a_codex_node: bool,
) -> None:
    """A refusal ends the Antigravity node and takes nothing; another node still runs."""
    nodes = [agy_node()]
    script: dict[str, list[Any]] = {"us1": [passing()]}
    if with_a_codex_node:
        nodes.append(make_node("codex", "US1", persona="codex-builder", **LEAF))
        script["codex"] = [passing()]
    world = LeaseWorld(script, client=env.client,
                       answer=lambda node_id, nth: "agy usage could not start agy" if node_id == "us1" else None)

    status, history = await run_epic_to_the_end(
        env, monkeypatch, world, graph_of(*nodes), max_concurrent_nodes=2 if with_a_codex_node else 1,
    )

    node = status.nodes["us1"]
    assert node.state == NodeState.KILLED and node.attempt == 0
    assert "agy usage could not start agy" in node.terminal_reason
    assert kinds(history).count(ADMIT) == 1 and RELEASE not in kinds(history)
    assert [key.node_id for key in world.key_requests] == [attempt.node_id for attempt in world.attempts] == (
        ["codex"] if with_a_codex_node else []
    )
    assert (status.nodes["codex"].state if with_a_codex_node else None) == (
        NodeState.PASSED if with_a_codex_node else None
    )
    assert active(state_home) is None

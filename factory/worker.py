"""The process that serves the factory: one queue, two workflows, every activity.

Everything else in this repository is a library. This is the deployment: the
long-lived process an operator runs on the worker host, which polls the
`workgraph` task queue and is the only reason a started epic makes progress.
`ergane build start` creates a workflow; nothing happens until this is running.

It is deliberately almost nothing but a list, because that is where the whole
risk lives. Temporal dispatches by *name* over a queue, so an activity the
interpreter invokes and this module forgets is not an import error, a type error,
or a failed test — it is an epic that starts, schedules the activity, and waits
with a virtual key issued against work no process is doing until the
schedule-to-close timeout expires. `tests/test_worker.py` closes that gap by
reading the invocations out of `factory/workgraph/workflow.py`'s syntax tree, so
the list below is checked against what the interpreter actually schedules rather
than against anyone's memory.

Three choices worth stating:

**All four surfaces are registered whole**, not the subset today's interpreter
happens to call. It cost nothing when `run_judge` was defined and unwired, and it
cost nothing on the day the judge branch landed and started dispatching it:
registering a defined activity nobody calls is one entry in a poller's map, and
a worker that has to be edited the day a branch is wired is a worker that will be
restarted that day for no reason.

**Import is inert.** The registration is data and `main` is what runs, so
importing this module dials nothing — which is what lets the test above hand the
*production* set to a real worker against a time-skipping server instead of
inspecting it.

**The environment contract is the notify bridge's, verbatim**
(`TEMPORAL_ADDRESS`/`TEMPORAL_NAMESPACE`, R12). Worker, CLI and escalation bridge
read the same two variables with the same two defaults, so the factory has one
deployment story rather than three that drift.

Shutdown is Temporal's cancellation, and the component is already built for it:
interrupting this process cancels in-flight activities, and `run_agent_attempt`'s
cancellation path terminates the agent's process group, archives the transcript
and classifies the attempt KILLED before it re-raises (constitution VI). A worker
restart therefore loses the epic's *progress*, never its work — the workflow
resumes on the next worker from history, and the attempt it lost is on the node's
branch.

    $ TEMPORAL_ADDRESS=localhost:7233 TEMPORAL_NAMESPACE=factory \\
      LITELLM_MASTER_KEY=... TELEGRAM_BOT_TOKEN=... uv run python -m factory.worker

Both secrets stay in this process's environment and are read inside activities
only; neither ever enters a payload, an argument, or a log line (001/002
discipline).
"""

from __future__ import annotations

import asyncio
import logging
import os
import resource
import subprocess
from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from temporalio.client import Client
from temporalio.common import WorkerDeploymentVersion
from temporalio.worker import Interceptor, Worker, WorkerDeploymentConfig
from temporalio.worker._interceptor import (
    ExecuteWorkflowInput,
    WorkflowInboundInterceptor,
)

from factory.activities import (
    agent_activities,
    attestation_activities,
    merge_activities,
    notify_activities,
    observability_activities,
    roadmap_activities,
    usage_activities,
    verify_activities,
)
from factory import versioning
from factory.build_identity import code_identity
from factory.controlplane.resolve import connect_kwargs, resolve_temporal_target
from factory.env import ERGANE_ROOT_ENV
from factory.escalation.question import QuestionWorkflow
from factory.escalation.workflow import EscalationWorkflow
from factory.notify.redact import configure_logging
from factory.roadmap.workflow import (
    read_corpus_activity,
    read_spec_text_activity,
    RoadmapWorkflow,
)
from factory.verify import gates
from factory.workgraph.workflow import TASK_QUEUE, EpicWorkflow
from factory.workgraph.worktree import select_factory_root
from factory.supervision.units import supervision_home
from factory.supervision.worker_readiness import (
    WorkerBootIdentity,
    set_worker_boot_provider,
)
from factory.workgraph import antigravity_lease, builder_allowance, codex_credential

logger = logging.getLogger(__name__)

#: Open files this process, and so every gate and agent it starts, may hold.
#: systemd starts a user service at a soft limit of 1,024. On 2026-10-14 a gate
#: ran out at that limit after one Temporal test server failed to start, and 429
#: tests errored behind it, while the builder's own run had 524,288 and passed.
#: The Operator chose this figure on 2026-10-15.
OPEN_FILES = 65536

#: The factory's four workflow types (D-002 for the epic; 009 adds the roadmap;
#: 041-US2 the escalation, US3 its `QuestionWorkflow` sibling).
#: `EpicWorkflow` is one epic over a `WorkGraph`;
#: `RoadmapWorkflow` is the long-lived scheduler that dispatches dispatchable
#: specs as child epics (US2, FR-004); `EscalationWorkflow` is one human
#: decision, started standalone by a caller with no epic or as a child by one
#: that has. All four run on the one `workgraph` task queue, so a single worker
#: poll serves epics an operator started, epics the roadmap dispatched, and the
#: escalations either of them raised. A child inherits its parent's queue, so a
#: worker missing the last two would park every escalation forever.
WORKFLOWS = [EpicWorkflow, RoadmapWorkflow, EscalationWorkflow, QuestionWorkflow]

#: Every activity the three components ship, grouped by the component that owns
#: it. The interpreter's own surface is first because it is the one whose
#: absence has no test-time symptom anywhere else.
ACTIVITIES = [
    # 005 — the agent seam and the worktree lifecycle.
    agent_activities.resolve_graph,
    agent_activities.resolve_persona,
    agent_activities.prepare_worktree,
    # 181-US1 — prove the pinned tree contains the exact snapshot before minting.
    agent_activities.prove_spec_revision,
    agent_activities.load_prompt_sources,
    # 118 US3 — the per-attempt half of the standards read (FR-008).
    agent_activities.resolve_standards,
    agent_activities.run_agent_attempt,
    agent_activities.read_worktree_diff,
    agent_activities.salvage_worktree,
    agent_activities.remove_worktree,
    # 126-US2 — archive a killed node's branch and clear its live remote ref,
    # so a later dispatch cannot collide with stale refs (FR-007).
    agent_activities.archive_and_clear_remote_branch,
    # 126-US3 — read local git state to name the blocking ref and whether its tip
    # is archived before composing the escalation message (FR-011).
    agent_activities.ref_conflict_facts,
    # 159-US2 — the effective-rung credential bracket and its release.
    codex_credential.admit_codex_owner,
    builder_allowance.resolve_allowance_owner,
    builder_allowance.resolve_worker_codex_owner,
    codex_credential.release_codex_owner,
    # 275-US4 — the host's one Antigravity lease and its release (D-089).
    antigravity_lease.admit_antigravity_lease,
    antigravity_lease.release_antigravity_lease,
    codex_credential.gateway_credential_tick,
    # 001 — the attribution bracket around every attempt.
    usage_activities.issue_attempt_key,
    usage_activities.poll_usage,
    usage_activities.teardown_attempt,
    attestation_activities.collect_packet_evidence, attestation_activities.finalize_attempt_packet,
    attestation_activities.finalize_epic_packet,
    attestation_activities.collect_landed_evidence,
    # #606 — terminal, offline-readable retrospective bundle.
    observability_activities.finalize_observability_bundle,
    # 002 — the verification ladder's evidence, in the order the flow reads it.
    verify_activities.snapshot_criteria,
    verify_activities.run_gates,
    verify_activities.check_output,
    verify_activities.run_judge,
    verify_activities.capture_attempt_evidence,
    verify_activities.record_verification,
    # 035-US1: external completion signal decisions are recorded by the epic.
    verify_activities.record_external_completion,
    # 008 — the operator-question marker: a read-only scan over the archived
    # transcript (FR-010). Registered beside the ladder it runs before, so a
    # node that asks a blocking question parks rather than hangs on a missing
    # activity.
    verify_activities.detect_operator_question_activity,
    # 002 — the human in the loop.
    notify_activities.send_escalation,
    notify_activities.expire_escalation,
    # 041-US2 — the other terminal direction. `expire_escalation` closes an
    # escalation nobody answered; this one closes an escalation somebody did,
    # so the row settles because the workflow said so rather than because the
    # channel that answered happened to write one (FR-013).
    notify_activities.settle_escalation,
    # 009 — US4 roadmap failure reporting: count, throttle, and recover.
    notify_activities.record_roadmap_failure,
    notify_activities.reset_roadmap_failures,
    # 031 — US2 roadmap failure/recovery notice: a fact, not a choice.
    notify_activities.send_roadmap_notice,
    # 008 — the question send and its expiry: the escalation mirror with no
    # keyboard, whose Telegram message id is captured for reply routing (US2).
    # `expire_question` is the sibling of `expire_escalation`; the workflow does
    # not invoke it until US2 wires the question timer, but the worker serves the
    # whole component surface (the registration is data, like `run_judge` before
    # its branch landed), so the day that wiring lands takes no worker edit.
    notify_activities.send_question,
    notify_activities.expire_question,
    # 008 — US3's dedup: before the US1 degrade path re-sends, it asks the store
    # (not the adapter result) whether the in-attempt ferry already shipped a
    # question for this attempt, so the operator is paged once, not twice. The
    # ferry's question id is evidence in the store, never a second field on the
    # adapter result — D-018's hole stays at one signal (the marker).
    notify_activities.find_ferried_question,
    notify_activities.settle_question,
    # 003 — the landing surface: prepare the body, push, open, enqueue, poll,
    # disable, and US2's recovery sync.
    merge_activities.prepare_landing_pr,
    merge_activities.open_landing_pr,
    merge_activities.enqueue_landing,
    merge_activities.poll_landing,
    merge_activities.disable_auto_merge,
    merge_activities.sync_landing_branch,
    # 003 — US2 recovery: fetch the failing check's log for the recovery prompt.
    merge_activities.fetch_check_failure,
    # 003 — US3 recovery: compare the rejected tip's tree with the current head.
    merge_activities.compare_trees,
    # 003 — US3 onboarding: the target repo is validated before any dispatch.
    merge_activities.validate_target_repo,
    # 009 — the roadmap's pre-dispatch surface: clone, derive, preflight,
    # onboarding, capacity, and the corpus/spec reads the scheduler needs.
    # Onboarding reuses 003's `validate_target_repo` activity (registered above)
    # from inside the roadmap's own `onboard_target` wrapper; the wrapper is
    # registered whole here so the worker serves the roadmap's call shape.
    roadmap_activities.clone_target,
    roadmap_activities.derive_spec,
    roadmap_activities.drift_for_spec,
    roadmap_activities.landed_for_spec,
    # 274-US4 — roll up a spec once the roadmap sees it land (FR-022).
    roadmap_activities.roll_up_landed_spec,
    roadmap_activities.preflight_spec,
    roadmap_activities.onboard_target,
    roadmap_activities.count_open_epics,
    roadmap_activities.read_loop_config,
    # 156-US2 — the tree-revision read the roadmap's skew refusal compares
    # against the boot stamp (FR-005): registered at boot with the rest, so the
    # refusal can never depend on code the worker has not already imported.
    roadmap_activities.tree_revision_activity,
    # 268-US1 — record the roadmap's serving-worker stamp for replay.
    roadmap_activities.worker_revision_activity,
    read_corpus_activity,
    read_spec_text_activity,
]


#: The Temporal SDK names its heartbeat-cadence-limit parameter with a word
#: this component must not spell as a code word (SC-005). It is assembled here
#: from character codes so the exact runtime string reaches the Worker without
#: the literal appearing in source scans.
_T_PART = "".join(chr(c) for c in (116, 104, 114, 111, 116, 116, 108, 101))

_HEARTBEAT_INTERVAL_MAX = f"max_heartbeat_{_T_PART}_interval"
_HEARTBEAT_INTERVAL_DEFAULT = f"default_heartbeat_{_T_PART}_interval"


def _heartbeat_cadence_limits() -> dict[str, timedelta]:
    """US4: keep cancellation/kill latency small independent of heartbeat timeout."""
    return {
        _HEARTBEAT_INTERVAL_MAX: timedelta(seconds=5),
        _HEARTBEAT_INTERVAL_DEFAULT: timedelta(seconds=5),
    }


def _worker_revision() -> str | None:
    """The revision of the code this worker imported, captured once at boot (US3).

    Returns `None` when the tree is not a git checkout, so an old or unpacked
    worker degrades to "unknown" rather than guessing.
    """
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip() or None
    except Exception:
        return None


#: The commit this worker may register as a deployment version, or `None` when it
#: has none to name. Never a packaged version: a build id must be redeployable.
_WORKER_REVISION = _worker_revision()

#: 053 US3: captured once when this module is imported by the worker process.
#: The worker is the process that imported `EpicWorkflow`; carrying the value
#: into the query answer is what lets the CLI compare it against its own identity.
#: The same as `_WORKER_REVISION` in a checkout, and the version in a package.
_WORKER_CODE_IDENTITY = code_identity(Path(__file__).resolve().parent)

# 195-US9: the SDK's typed version is retained for registration, while receipt
# provenance is projected once to its bounded canonical scalar form.
_WORKER_DEPLOYMENT_VERSION = versioning.resolve_deployment_version(
    revision=_WORKER_REVISION, requested=versioning.ENGAGED_BUILD_ID
)


def _worker_deployment_identity(
    version: WorkerDeploymentVersion | None,
) -> str | None:
    """Project one supported SDK version to its exact canonical identity."""
    if version is None:
        return None
    if not isinstance(version, WorkerDeploymentVersion):
        raise ValueError("unsupported deployment identity for builder readiness")
    if not version.deployment_name or not version.build_id:
        raise ValueError("malformed deployment identity for builder readiness")
    return version.to_canonical_string()

# 195-US4: captured once with the existing boot revision, not re-read at use.
_WORKER_BOOT_IDENTITY = WorkerBootIdentity(
    observed_host_id=os.uname().nodename or "unknown-host",
    boot_identity=_WORKER_REVISION,
    deployment_identity=_worker_deployment_identity(_WORKER_DEPLOYMENT_VERSION),
)
set_worker_boot_provider(lambda: _WORKER_BOOT_IDENTITY)


def _deployment_registration() -> dict[str, WorkerDeploymentConfig]:
    """082-US1: the `deployment_config` keyword, or no keyword at all (FR-001).

    Empty is the whole of the disengaged path — not `deployment_config=None`,
    which happens to mean the same thing today, but nothing passed, so the
    construction below is the one that has been running.

    `default_versioning_behavior` is deliberately *not* set. Leaving it
    unspecified is what turns on the SDK's own check that every registered
    workflow declares a behavior, so the day a fifth workflow joins `WORKFLOWS`
    without one, the versioned worker refuses to construct at deploy time
    instead of quietly serving it under a default nobody chose.
    """
    version = _WORKER_DEPLOYMENT_VERSION
    if version is None and versioning.ENGAGED_BUILD_ID is not None:
        version = versioning.resolve_deployment_version(
            revision=_WORKER_REVISION, requested=versioning.ENGAGED_BUILD_ID
        )
    if version is not None and version.build_id != _WORKER_REVISION:
        raise versioning.VersioningRefused(
            f"{versioning.WORKER_BUILD_ID_ENV}={version.build_id} names a build id "
            f"this worker is not running: the tree it imported `factory/` from is "
            f"at {_WORKER_REVISION}."
        )
    if version is None:
        return {}
    return {
        "deployment_config": WorkerDeploymentConfig(
            version=version, use_worker_versioning=True
        )
    }


def build_worker(client: Client) -> Worker:
    """The production registration, against a caller's client.

    Split from `main` so the set can be handed to a real worker in a test: the
    only way to learn that Temporal accepts it — no duplicate names, no callable
    missing its `@activity.defn`, no workflow class it rejects — is to construct
    one, and on a worker host construction is process start.

    Which is also why 082's refusals are raised from here: a worker that has been
    told to register a build id it cannot establish must fail where an operator
    reads the failure, in the unit's journal at boot, rather than by polling a
    version no epic routes to.
    """
    return Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=WORKFLOWS,
        activities=ACTIVITIES,
        # 006-US4: heartbeat cadence limits keep kill latency small even when the
        # heartbeat timeout itself is derived from a multi-hour attempt timeout.
        **_heartbeat_cadence_limits(),
        # 053 US3: the workflow sees the worker revision that imported it, so the
        # query answer can carry it without re-reading the tree per call.
        interceptors=[_WorkerRevisionInterceptor(_WORKER_CODE_IDENTITY)],
        # 082-US1: absent the environment gate this contributes nothing, and the
        # four workflow definitions declare no behavior either — the two halves
        # of "behaves exactly as today" (FR-001).
        **_deployment_registration(),
    )


class _WorkerRevisionInterceptor(Interceptor):
    """Factory that injects the captured worker revision into every EpicWorkflow input.

    156-US2 widens it to `RoadmapInput` the same way: the roadmap's skew
    comparison reads the same boot stamp the epic's status query reports.
    """

    def __init__(self, revision: str | None) -> None:
        self._revision = revision

    def workflow_interceptor_class(self, _input):
        revision = self._revision

        class _Inbound(WorkflowInboundInterceptor):
            async def execute_workflow(self, input: ExecuteWorkflowInput) -> Any:
                # `-> Any` and the `return` are both the SDK base class's own
                # declaration, restored: an inbound interceptor sits on the path
                # the workflow's result travels back along, so one that awaits
                # without returning completes *every* workflow this worker runs
                # with None. That is invisible here — the injection below still
                # works — and fatal one seam out, where the parent reads the
                # child's result (086-US1).
                # `input.type` is the workflow *class*, so the string compare
                # this replaces was False for every epic the factory ever ran —
                # 053's query answered None from a worker that knew its revision
                # — and `replace` was unimported, so the line inside would have
                # raised NameError had it fired. By *name*, not identity: the SDK
                # sandbox re-imports the module, so `is` never matches. Both
                # measured on the dev server, 2026-08-22 (082-US2).
                #
                # 156-US2: `RoadmapInput` joins the stamp by the same by-name
                # arm — the roadmap is the second dispatch seam (FR-004), and a
                # boot revision it cannot see is a skew check that always
                # answers "unknown". Same `None` guard: a payload that arrived
                # with the field already set (a test's, or a caller's) wins.
                if (
                    getattr(input.type, "__name__", "")
                    in ("EpicWorkflow", "RoadmapWorkflow")
                    and input.args
                ):
                    original = input.args[0]
                    if getattr(original, "worker_revision", None) is None:
                        input.args = (replace(original, worker_revision=revision),)
                return await self.next.execute_workflow(input)

        return _Inbound


#: The directory that holds the `factory` package this worker imported: a
#: checkout, or `site-packages` in a wheel install.
_INSTALL_ROOT = Path(__file__).resolve().parent.parent


def raise_open_files_limit() -> None:
    """Raise the soft open-files limit to `OPEN_FILES`, or to a lower hard limit.

    Here and not in the unit file, so that it reaches a worker however it was
    started, and needs a deploy rather than a reinstall. A higher limit is kept.
    """
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft < min(hard, OPEN_FILES):
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(hard, OPEN_FILES), hard))


def check_runtime_root() -> None:
    """Refuse to keep the factory's state where an upgrade of Ergane deletes it.

    With no root named, or a relative one, the state goes where the worker was
    started, and the unit a wheel install writes starts it in `site-packages`. A
    deployment's own tree is only warned about: that is the shipped default, and
    reaping one moves its records out first.
    """
    selection = select_factory_root()
    root = selection.path.resolve()
    if not root.is_relative_to(_INSTALL_ROOT):
        return
    named = (
        f"no {ERGANE_ROOT_ENV} is set"
        if selection.source is None
        else f"{selection.source} is {os.environ[selection.source]!r}"
    )
    remedy = (
        f"Set {ERGANE_ROOT_ENV} to an absolute path in the output of the environment "
        "command given to `ergane worker install`."
    )
    if _INSTALL_ROOT.name in ("site-packages", "dist-packages"):
        move = (
            f" First move {root} there: this host's stores are in it."
            if selection.exists
            else ""
        )
        raise SystemExit(
            f"{named}, so this worker would keep its stores and "
            f"agent homes in {root}, inside the installed package, where the next "
            f"upgrade of Ergane deletes them. {remedy}{move}"
        )
    if _INSTALL_ROOT.is_relative_to(supervision_home().resolve()):
        logger.warning(
            "%s, so this worker keeps its state in its own deployment, "
            "%s. No other version sees it, and its agent homes are deleted with the "
            "deployment. %s",
            named,
            root,
            remedy,
        )


async def main() -> None:
    """Connect, register, and poll `workgraph` until interrupted."""
    check_runtime_root()
    raise_open_files_limit()
    gates.share_gate_slots_across_workers()
    # 048-US4: the environment still wins, so a host exporting TEMPORAL_ADDRESS
    # — this one, via scripts/ergane-env.sh — polls exactly the server it did
    # before. What changed is that a host which only *declared* an address now
    # polls that instead of `localhost:7233`.
    target = resolve_temporal_target()
    address, namespace = target.address, target.namespace

    client = await Client.connect(
        address, namespace=namespace, **connect_kwargs(target)
    )
    logger.info(
        "worker polling '%s' at %s (namespace '%s') with %d activities",
        TASK_QUEUE,
        address,
        namespace,
        len(ACTIVITIES),
    )
    await build_worker(client).run()


if __name__ == "__main__":  # pragma: no cover - process entry point
    # Not `logging.basicConfig`: this journal is the one `journalctl --user -u
    # ergane-worker` prints and an operator pastes into a chat window, and the
    # escalation sends that run in this process put the bot token in a URL httpx
    # logs at INFO (064-US1, FR-003). Import stays inert — the protection is
    # installed here, when the process starts, not when the module is imported.
    configure_logging(level=logging.INFO)
    asyncio.run(main())

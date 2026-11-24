"""142 US2 — every site that appends a verification-derived record agrees.

The reason an attempt spent no rung is derived once, from its gate results, and
the workflow sets it at all three places that append a verification-derived
`AttemptRecord`: the ladder loop, the operator's hand-back and the recovery. A
fix wired to one site leaves the other two charging a refusal that never
measured anything, so each site has its own scenario here. The ladder-loop
scenario also proves the `ladder_ordinal` guard: a refusal does not advance the
count the status line reports as `ladder N`.

The escalation's fail-safe default is asserted over the call that raised it, not
over the sentence the operator reads: it is an argument, not part of the text.

The scripted worlds are the ones the suite already runs — `tests.test_interpreter`
for the scripted activities and `tests.test_external_completion` for a hand-back
— with only the gate results swapped, so nothing here rebuilds a world.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio.testing import WorkflowEnvironment

from factory.verify.ladder import _attempts_spent
from factory.verify.models import (
    UNCHARGED_BOUNDARY_REFUSED,
    EscalationChoice,
    GateResult,
    GateStatus,
    VerificationConfig,
)
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import TASK_QUEUE, EpicStatus, EpicWorkflow

from tests.test_external_completion import (  # noqa: F401 — fixtures re-exported for this module
    LANDING_POLL_INTERVAL_S,
    WORKFLOW_ID,
    ConfigurableScript,
    _output_check,
    _signal,
    _start_epic_input,
    epic_dir,
    load_workgraph,
    verification_db,
    workgraph_json,
    worker_for,
)
from tests.test_ergane_build import temporal_env  # noqa: F401 — fixture re-exported for this module
from tests.test_interpreter import (  # noqa: F401 — pytest fixture, re-exported for this module
    Attempt,
    ScriptedWorld,
    attempt_counts,
    checks_failed_snapshot,
    env,
    merged_snapshot,
    one_node,
    passing,
    run_epic,
    states,
)

DIAL = "max_boundary_refusals"


async def _settle(env: WorkflowEnvironment) -> EpicStatus:
    """The settled epic, with its history read as records rather than dictionaries.

    `test_external_completion._settle_epic` reads its handle untyped, so the nested
    `history` arrives as plain dictionaries, and the reason field would be invisible
    to these assertions. The handle here names its result type.
    """
    handle = env.client.get_workflow_handle(WORKFLOW_ID, result_type=EpicStatus)
    await env.sleep(timedelta(seconds=LANDING_POLL_INTERVAL_S + 1))
    return await handle.result()


def _never_started() -> GateResult:
    """A gate the boundary refused before the command forked (US1's status)."""
    return GateResult(
        name="test",
        command="uv run pytest -q",
        status=GateStatus.NEVER_STARTED,
        exit_code=127,
        duration_s=0.0,
        output_tail="sandbox backend 'bwrap' not available on this host",
    )


# --- T018 [US2] (spec US2-S7, FR-013, trap 14) --------------------------------


async def test_a_clean_resync_recovery_whose_gates_never_started_is_recorded_uncharged(
    env: Any,
) -> None:
    """The recovery site: its record names the refusal and the allowance does not move.

    The first attempt passes, the landing finds its checks failed, and a clean
    re-sync runs the node's own persona again — the path `_recovery_attempt`
    appends from. Its gates never started, so the record must carry the reason
    the ladder loop's record carries, and only the first attempt is charged. A
    fix wired only to the ladder loop and the hand-back fails the first line.
    """
    script = ScriptedWorld(
        {"us1": [passing(), Attempt(gates=[_never_started()])]},
        client=env.client,
        press="KILL",
    )
    script.script_landing("us1", checks_failed_snapshot(), merged_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(env, script, graph=one_node())

    history = status.nodes["us1"].history
    assert len(history) == 2, "the first attempt and the recovery, and nothing else"
    assert history[0].uncharged_reason == ""
    assert history[1].uncharged_reason == UNCHARGED_BOUNDARY_REFUSED
    assert history[1].pre_agent is False
    assert _attempts_spent(history, VerificationConfig()) == 1
    assert states(status) == {"us1": NodeState.KILLED}


# --- T018b [US2] (spec US2-S8, FR-013, trap 14) -------------------------------


async def test_a_hand_back_whose_gates_never_started_is_recorded_uncharged(
    env: Any,
    temporal_env: Any,
    epic_dir: Any,
    workgraph_json: Any,
    verification_db: Any,
) -> None:
    """The hand-back site: an exhausted node's branch, whose boundary never ran.

    The ordinary allowance of one is spent by a genuine FAIL, so the ladder
    escalates and the buffered hand-back is verified. The hand-back's gates never
    started, so its record carries the refusal reason, and the allowance counts
    only the genuine attempt before it. A diff wired to the ladder loop and the
    recovery alone fails the second line.
    """
    script = ConfigurableScript(
        spec_text=(epic_dir / "spec.md").read_text(encoding="utf-8"),
        gate_results=[[ConfigurableScript._fail_gate()]],
        output_check=_output_check(),
        hold_verification_at=("us1", 1),
    )
    async with worker_for(env, script):
        await env.client.start_workflow(
            EpicWorkflow.run,
            _start_epic_input(load_workgraph(workgraph_json)),
            id=WORKFLOW_ID,
            task_queue=TASK_QUEUE,
        )
        await script.wait_for_verification_hold()
        script._gate_results = [
            [ConfigurableScript._fail_gate()],
            [_never_started()],
        ]
        await _signal(env, "us1", "factory/external_completion/us1", "operator:boundary-less")
        script.release_verification()
        result = await _settle(env)

    history = result.nodes["us1"].history
    assert [record.attempt for record in history] == [1, 2]
    assert history[0].uncharged_reason == ""
    assert history[1].uncharged_reason == UNCHARGED_BOUNDARY_REFUSED
    assert _attempts_spent(history, VerificationConfig(max_attempts=1)) == 1


# --- T018c [US2] (spec US2-S9, FR-013, trap 15) -------------------------------


async def test_a_refused_ladder_attempt_spends_no_rung_and_the_node_still_gets_its_genuine_one(
    env: Any,
    temporal_env: Any,
    epic_dir: Any,
    workgraph_json: Any,
    verification_db: Any,
) -> None:
    """The ladder loop site, end to end, with the ordinal the status line prints.

    The allowance is one. The first attempt's boundary never ran, so it is
    uncharged and the node gets a second attempt, whose gates genuinely fail and
    which is charged. The history holds both records, only the second charged,
    and the counts read `launch_ordinal` 2 and `ladder_ordinal` 1 — the refusal
    is a launch but not a rung. A diff that set the reason and left the
    `ladder_ordinal` guard reading only the termination would read 2 here.
    """
    script = ConfigurableScript(
        spec_text=(epic_dir / "spec.md").read_text(encoding="utf-8"),
        gate_results=[[_never_started()], [ConfigurableScript._fail_gate()]],
        output_check=_output_check(),
    )
    async with worker_for(env, script):
        await env.client.start_workflow(
            EpicWorkflow.run,
            _start_epic_input(load_workgraph(workgraph_json)),
            id=WORKFLOW_ID,
            task_queue=TASK_QUEUE,
        )
        result = await _settle(env)

    node = result.nodes["us1"]
    history = node.history
    assert [record.uncharged_reason for record in history] == [UNCHARGED_BOUNDARY_REFUSED, ""]
    assert [context.attempt for context in script.attempts] == [1, 2], (
        "the refusal did not spend the allowance, so the node got its genuine attempt"
    )
    assert node.launch_ordinal == 2
    assert node.ladder_ordinal == 1


# --- T016 [US2] (spec US2-S5, FR-008) — the call, not the sentence -------------


async def test_a_boundary_that_never_starts_escalates_with_the_pause_default_and_spends_no_rung(
    env: Any,
) -> None:
    """The fail-safe default is passed at the call that raises the escalation.

    Every attempt is refused, so the boundary bound is the only one that can
    fire. Its escalation must default to `PAUSE_EPIC`, the non-destructive choice
    the pre-agent limit uses, and the composed bound must name the new dial. The
    ordinal stays at zero because no attempt was a rung, while the launch count
    still reads the four dispatches.
    """
    limit = VerificationConfig().max_boundary_refusals
    script = ScriptedWorld(
        {"us1": [Attempt(gates=[_never_started()]) for _ in range(limit)]},
        client=env.client,
        press="KILL",
    )

    status = await run_epic(env, script, graph=one_node())

    assert attempt_counts(status) == {"us1": limit}
    node = status.nodes["us1"]
    assert node.ladder_ordinal == 0
    assert states(status) == {"us1": NodeState.KILLED}

    [escalation] = script.escalation_requests
    assert escalation.default_choice == EscalationChoice.PAUSE_EPIC
    assert escalation.exhausted_bound is not None
    assert DIAL in escalation.exhausted_bound

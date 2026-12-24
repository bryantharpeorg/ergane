"""An attempt whose worker died is retried like any other failed attempt.

A dead attempt has no transcript: the worker went before it could archive one, so
the workflow records a TIMEOUT with an empty `transcript_path`. The next step looks
for an operator question in that transcript. It read the empty path as the worker's
own directory, found no `stdout.log` there and failed, and that failure ended the
node KILLED at attempt 1 with every retry unspent. An operator who cleared a stuck
attempt with `temporal activity fail` got the same.

One route is still not retried, and on purpose. A Codex attempt on the subscription
holds the host's login. If it dies once that login was handed over and no later
delivery of it settles the login, nothing proves the login safe to reuse: the owner
is kept and the node ends KILLED (`docs/builder-reasoning-effort.md`, spec 252).
The last test here pins that.

The epics here run the real detector, because the interpreter's scripted one answers
without looking at the path.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment, WorkflowEnvironment

from factory.activities.verify_activities import (
    DETECT_FAILED,
    DetectQuestionInput,
    detect_operator_question_activity,
)
from factory.usage.models import Termination
from factory.verify.question import QuestionMarker
from factory.workgraph.builder_credentials import BoundedCredentialLifecycle
from factory.workgraph.models import AdapterResult, AttemptContext, EpicState, NodeState
from tests.test_252_us2_ordinary_dispatch_takes_worker_owner import (
    declared as declared,
    routing as routing,
    scripted_world,
)
from tests.test_interpreter import (
    ScriptedWorld,
    attempt_counts,
    env as env,
    failing,
    make_graph,
    make_node,
    one_node,
    passing,
    run_epic,
    states,
)


async def test_a_dead_attempt_asked_no_question() -> None:
    marker = await ActivityEnvironment().run(
        detect_operator_question_activity, DetectQuestionInput(transcript_path="")
    )

    assert marker == QuestionMarker(is_question=False)


@pytest.mark.parametrize("archived", ["nothing", "a directory with no log"])
async def test_a_transcript_that_should_be_there_and_is_not_still_fails(
    archived: str, tmp_path: Path
) -> None:
    """The adapter named this one, so its absence is a fault and not an answer."""
    transcript = tmp_path / "attempt-1"
    if archived != "nothing":
        transcript.mkdir()

    with pytest.raises(ApplicationError) as failed:
        await ActivityEnvironment().run(
            detect_operator_question_activity,
            DetectQuestionInput(transcript_path=str(transcript)),
        )

    assert failed.value.type == DETECT_FAILED


async def _the_worker_dies() -> None:
    """One beat, then nothing, until Temporal gives the attempt up."""
    activity.heartbeat()
    await asyncio.Event().wait()


async def _the_operator_fails_it() -> None:
    """What `temporal activity fail` records: a failure with no type of ours."""
    raise ApplicationError("cleared by the operator", non_retryable=True)


class _FirstAttemptDies(ScriptedWorld):
    """The interpreter's world, with attempt 1 ended by `ending` and a real detector."""

    ending: Any
    archive: Path

    def activities(self) -> list[Any]:
        scripted = {
            activity._Definition.must_from_callable(fn).name: fn
            for fn in super().activities()
        }
        run_scripted = scripted["run_agent_attempt"]

        @activity.defn(name="run_agent_attempt")
        async def run_agent_attempt(context: AttemptContext) -> AdapterResult:
            result = await run_scripted(context)
            if context.attempt == 1:
                await self.ending()
            return AdapterResult(
                termination=result.termination, transcript_path=str(self.archive)
            )

        return [
            *(
                fn for name, fn in scripted.items()
                if name not in ("run_agent_attempt", "detect_operator_question_activity")
            ),
            run_agent_attempt,
            detect_operator_question_activity,
        ]


@pytest.mark.parametrize("ending", [_the_worker_dies, _the_operator_fails_it])
async def test_a_dead_attempt_is_retried(
    ending: Any, env: WorkflowEnvironment, tmp_path: Path
) -> None:
    (tmp_path / "stdout.log").write_text("done\n", encoding="utf-8")
    script = _FirstAttemptDies({"us1": [failing(1), passing()]}, client=env.client)
    script.ending, script.archive = ending, tmp_path

    status = await run_epic(
        env, script,
        graph=make_graph(nodes=[make_node("us1", "US1", timeout_override_s=12)]),
    )

    assert states(status) == {"us1": NodeState.MERGED}
    assert attempt_counts(status) == {"us1": 2}
    assert status.epic_state == EpicState.COMPLETED
    assert script.teardown_for("us1", 1).termination == Termination.TIMEOUT


@pytest.mark.parametrize("handed_over", [False, True])
async def test_a_dead_codex_attempt_is_retried_only_before_its_login_is_handed_over(
    handed_over: bool, env: WorkflowEnvironment, tmp_path: Path, routing: Any, declared: Any
) -> None:
    """The limit of the retry: an unsettled login ends the node and keeps the owner."""
    owner, _ = declared
    (tmp_path / "stdout.log").write_text("done\n", encoding="utf-8")
    world = scripted_world(env, {"us1": [failing(1), passing()]})

    @activity.defn(name="run_agent_attempt")
    async def run_agent_attempt(context: AttemptContext) -> AdapterResult:
        world.attempts.append(context)
        world._attempt = context.attempt
        if context.attempt == 1:
            if handed_over:
                # What the adapter does just before it starts the runner.
                BoundedCredentialLifecycle(tmp_path, context, tmp_path / "auth.json").arm()
            await _the_operator_fails_it()
        return AdapterResult(
            termination=Termination.COMPLETED, transcript_path=str(tmp_path)
        )

    world.overrides |= {
        "run_agent_attempt": run_agent_attempt,
        "detect_operator_question_activity": detect_operator_question_activity,
    }

    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True)

    ended = NodeState.KILLED if handed_over else NodeState.PASSED
    assert states(status) == {"us1": ended}
    assert [context.attempt for context in world.attempts] == ([1] if handed_over else [1, 2])
    assert (owner / "active-lease.json").exists() is handed_over
    reason = status.nodes["us1"].terminal_reason or ""
    assert reason.startswith("BOUNDED_OWNER_UNSETTLED") is handed_over

"""An attempt that never worked on the story takes no rung of the ladder.

A CLI that starts and has its credential refused ends in seconds. That ending was
charged like a real attempt, so one expired login used up a story's whole ladder
and then its escalation offered to kill it. The debugger and promotion rungs were
worse: they were used up even by an ending the ladder already knew not to charge.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from temporalio.testing import WorkflowEnvironment

from factory.activities.agent_activities import (
    _attach_pre_agent_detail,
    _classify_auth_failure,
)
from factory.usage.models import Termination
from factory.verify.ladder import exhausted_bound, grant_produces_work, next_action
from factory.verify.models import (
    UNCHARGED_BOUNDARY_REFUSED,
    AttemptRecord,
    EscalationChoice,
    NextAction,
    OverallVerdict,
    VerificationConfig,
)
from factory.workgraph.adapter import AntigravityAdapter, ClaudeCodeAdapter
from factory.workgraph.models import AdapterResult, EpicState, NodeState, pre_agent_note

from tests.held_world import patch_markers, replay, without_patches
from tests.test_interpreter import (
    QUESTION_BODY,
    Attempt,
    ScriptedWorld,
    checks_failed_snapshot,
    env,  # noqa: F401 — shared Temporal fixture
    failing,
    gate_fail,
    one_node,
    passing,
    run_epic,
    start_epic,
    wait_for_status,
)
from tests.test_pause_is_not_a_kill import paused_with

PATCH_ID = "a-rung-that-never-ran-is-not-spent-v1"

#: What the subscription CLI printed on 2026-08-28, on both epics of the report.
EXPIRED = "Failed to authenticate: OAuth session expired and could not be refreshed"


def refused(attempt: int) -> Attempt:
    """The CLI's credential was refused, and the gates failed on a bare tree."""
    return Attempt(gates=[gate_fail(attempt)], termination=Termination.AUTH_FAILURE)


def never_started(attempt: int) -> Attempt:
    return Attempt(gates=[gate_fail(attempt)], termination=Termination.PRE_AGENT_FAILURE)


async def finished(env: WorkflowEnvironment, script: ScriptedWorld, **inputs: Any) -> Any:
    return await asyncio.wait_for(
        run_epic(env, script, graph=one_node(), **inputs), timeout=60
    )


# --- the ladder loop -----------------------------------------------------------


async def test_a_story_still_has_its_whole_ladder_after_a_dead_login(
    env: WorkflowEnvironment,
) -> None:
    """Three refusals are as many as `max_attempts`, and the story then passes."""
    script = ScriptedWorld(
        {"us1": [*(refused(n) for n in (1, 2, 3)), passing()]}, client=env.client,
    )

    status = await finished(env, script)

    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert not script.escalation_requests
    assert (node.attempt, node.ladder_ordinal) == (4, 1)
    assert [record.pre_agent for record in node.history] == [True, True, True, False]
    assert {record.persona for record in node.history} == {"implementer"}
    # The classification an operator filters on is still the true one.
    assert script.teardown_for("us1", 1).termination == Termination.AUTH_FAILURE
    await replay(script)


async def test_a_login_that_stays_dead_pauses_the_epic_and_names_the_remedy(
    env: WorkflowEnvironment,
) -> None:
    script = ScriptedWorld(
        {"us1": [refused(n) for n in (1, 2, 3, 4)]}, client=env.client, press="PAUSE_EPIC",
    )
    async with start_epic(env, script, graph=one_node()) as handle:
        status = await wait_for_status(
            handle, paused_with("us1", NodeState.WAITING_OPERATOR), what="us1 to park",
        )

    node = status.nodes["us1"]
    assert (node.attempt, node.ladder_ordinal) == (4, 0)
    assert "re-authenticate" in node.attempt_note
    [page] = script.escalation_requests
    assert page.default_choice == EscalationChoice.PAUSE_EPIC
    assert "max_pre_agent_failures = 4" in page.exhausted_bound


async def test_a_refused_attempt_keeps_the_answer_it_was_handed(
    env: WorkflowEnvironment,
) -> None:
    """The refused CLI never read it, so the next attempt is told again."""
    script = ScriptedWorld(
        {"us1": [passing(), refused(2), passing()]}, client=env.client,
    )
    script.question_bodies["us1"] = QUESTION_BODY
    script.question_answer = "Use the second reading."

    status = await finished(env, script)

    assert status.nodes["us1"].state == NodeState.MERGED
    assert [
        "Use the second reading." in context.prompt for context in script.attempts
    ] == [False, True, True]


async def test_a_refused_recovery_is_not_the_storys_attempt(
    env: WorkflowEnvironment,
) -> None:
    script = ScriptedWorld({"us1": [passing(), refused(2)]}, client=env.client, press="KILL")
    script.script_landing("us1", checks_failed_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await finished(env, script)

    node = status.nodes["us1"]
    assert node.history[-1].pre_agent is True
    assert "re-authenticate" in (node.terminal_reason or "")


async def test_an_agent_that_ran_and_failed_is_still_charged(
    env: WorkflowEnvironment,
) -> None:
    crashed = [
        Attempt(gates=[gate_fail(n)], termination=Termination.AGENT_ERROR) for n in (1, 2, 3, 4)
    ]
    script = ScriptedWorld({"us1": crashed}, client=env.client, press="KILL")

    status = await finished(env, script)

    node = status.nodes["us1"]
    assert node.ladder_ordinal == 4
    assert [record.persona for record in node.history] == ["implementer"] * 3 + ["debugger"]
    assert PATCH_ID not in patch_markers(await script.handle.fetch_history())


async def test_a_debugger_that_never_started_gets_its_turn(env: WorkflowEnvironment) -> None:
    script = ScriptedWorld(
        {"us1": [*(failing(n) for n in (1, 2, 3)), never_started(4), passing()]},
        client=env.client,
    )

    status = await finished(env, script)

    node = status.nodes["us1"]
    assert node.state == NodeState.MERGED
    assert [record.persona for record in node.history][-2:] == ["debugger", "debugger"]
    assert not script.escalation_requests
    await replay(script)


@pytest.mark.parametrize(
    ("script_of", "history"),
    [
        (lambda: [refused(n) for n in (1, 2, 3, 4)], ["implementer"] * 3 + ["debugger"]),
        (
            lambda: [*(failing(n) for n in (1, 2, 3)), never_started(4)],
            ["implementer"] * 3 + ["debugger"],
        ),
    ],
    ids=["refused", "debugger-never-started"],
)
async def test_a_history_that_charged_them_still_replays(
    env: WorkflowEnvironment, monkeypatch: pytest.MonkeyPatch, script_of: Any, history: Any,
) -> None:
    script = ScriptedWorld({"us1": script_of()}, client=env.client, press="KILL")
    with monkeypatch.context() as older:
        without_patches(older, PATCH_ID)
        status = await finished(env, script)

    assert status.epic_state == EpicState.COMPLETED
    assert [record.persona for record in status.nodes["us1"].history] == history
    assert PATCH_ID not in patch_markers(await script.handle.fetch_history())
    await replay(script)


# --- the ladder itself ---------------------------------------------------------


def record(persona: str = "implementer", **fields: Any) -> AttemptRecord:
    return AttemptRecord(1, persona, OverallVerdict.FAIL, **fields)


SPENT = [record(), record(), record()]
NEVER_RAN = [{"pre_agent": True}, {"uncharged_reason": UNCHARGED_BOUNDARY_REFUSED}]


@pytest.mark.parametrize("fields", NEVER_RAN, ids=["pre-agent", "boundary"])
def test_a_debugger_rung_that_never_ran_is_still_there(fields: dict[str, Any]) -> None:
    history = [*SPENT, record("debugger", **fields)]
    config = VerificationConfig()

    assert next_action(history, config, charged_rungs_only=True) == NextAction.DEBUGGER
    assert exhausted_bound(history, config, charged_rungs_only=True) is None
    # What every history recorded before this decided, and still replays to.
    assert next_action(history, config) == NextAction.ESCALATE

    ran = [*history, record("debugger")]
    assert next_action(ran, config, charged_rungs_only=True) == NextAction.ESCALATE
    spent = exhausted_bound(ran, config, charged_rungs_only=True)
    assert spent is not None and spent.dial == "debugger_cycles"


@pytest.mark.parametrize("fields", NEVER_RAN, ids=["pre-agent", "boundary"])
def test_a_promotion_that_never_ran_is_still_there(fields: dict[str, Any]) -> None:
    config = VerificationConfig(promotion_persona="stronger", debugger_cycles=0)
    history = [*SPENT, record("stronger", **fields)]

    assert next_action(history, config, charged_rungs_only=True) == NextAction.PROMOTE
    assert next_action(history, config) == NextAction.ESCALATE
    ran = [*history, record("stronger")]
    assert next_action(ran, config, charged_rungs_only=True) == NextAction.ESCALATE


def test_a_rung_that_never_runs_still_stops_on_its_own_bound() -> None:
    config = VerificationConfig()
    history = [*SPENT, *[record("debugger", pre_agent=True)] * config.max_pre_agent_failures]

    assert next_action(history, config, charged_rungs_only=True) == NextAction.ESCALATE
    assert grant_produces_work(history, config, charged_rungs_only=True)
    spent = exhausted_bound(history, config, charged_rungs_only=True)
    assert spent is not None and spent.dial == "max_pre_agent_failures"


# --- the classification and the note -------------------------------------------


def test_the_measured_expiry_is_a_refusal_even_after_a_session_file(tmp_path: Path) -> None:
    """The CLI opened a session before it was refused, so the shape says nothing."""
    (tmp_path / "stdout.log").write_text(f"{EXPIRED}\n", "utf-8")
    ended = AdapterResult(
        termination=Termination.AGENT_ERROR, transcript_path=str(tmp_path)
    )

    result = _attach_pre_agent_detail(_classify_auth_failure(ClaudeCodeAdapter(), ended))

    assert result.termination == Termination.AUTH_FAILURE
    assert result.detail == EXPIRED


def test_an_agent_that_writes_about_authentication_is_not_refused(tmp_path: Path) -> None:
    (tmp_path / "stdout.log").write_text(
        "The login form now says 'Failed to authenticate' on a bad password.\n", "utf-8"
    )
    ended = AdapterResult(
        termination=Termination.AGENT_ERROR, transcript_path=str(tmp_path)
    )

    assert _classify_auth_failure(ClaudeCodeAdapter(), ended) == ended


def test_an_antigravity_agent_that_quotes_the_refusal_is_not_refused(tmp_path: Path) -> None:
    """This CLI refuses on stderr; its `stdout.log` is the agent's own last message."""
    said = "The test still fails: it expects the body 'Authentication required'.\n"
    (tmp_path / "stdout.log").write_text(said, "utf-8")
    stderr = tmp_path / AntigravityAdapter.raw_stderr_name
    stderr.write_text("", "utf-8")
    ended = AdapterResult(
        termination=Termination.AGENT_ERROR, transcript_path=str(tmp_path)
    )

    assert _classify_auth_failure(AntigravityAdapter(), ended) == ended

    stderr.write_text("Authentication required. Please visit the URL to log in:\n", "utf-8")
    refusal = _classify_auth_failure(AntigravityAdapter(), ended)
    assert refusal.termination == Termination.AUTH_FAILURE


def test_the_note_for_a_refusal_does_not_say_the_cli_never_started() -> None:
    note = pre_agent_note(EXPIRED, refused=True)

    assert EXPIRED in note and "re-authenticate" in note
    assert "before producing a single token" not in note
    # The remedy does not depend on recognising the CLI's words.
    assert "re-authenticate" in pre_agent_note("", refused=True)

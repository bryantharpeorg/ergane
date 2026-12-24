"""A persona's `max_output_tokens` reaches the model call it is declared for.

The registry could size what a builder reads (`context_window`) and nothing could
size what it writes. Claude Code then applies a default of its own to a model it
does not know, and an attempt that needs more ends as `agent_error` with no word
of why. These tests follow the field from the registry to the child process, and
the CLI's own record of a cut-off from the session file to the status line.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from temporalio import activity
from temporalio.worker import Replayer

from factory.cli.nouns.build import _attempt_note_lines
from factory.usage.models import Termination
from factory.workgraph.adapter import (
    AgentInvocation,
    AntigravityAdapter,
    BwrapBackend,
    ClaudeCodeAdapter,
    CodexAdapter,
    attempt_env,
)
from factory.workgraph.models import AdapterResult, AttemptContext, NodeState
from factory.workgraph.workflow import EpicWorkflow
from tests.test_a_provider_limit_is_not_the_storys_failure import (
    claude_answer,
    claude_refusal,
    launch,  # noqa: F401 - a fixture
)
from tests.test_interpreter import (  # noqa: F401 - `env` is a fixture
    ScriptedWorld,
    checks_failed_snapshot,
    env,
    failing,
    one_node,
    passing,
    run_epic,
)

VARIABLE = "CLAUDE_CODE_MAX_OUTPUT_TOKENS"

#: What Claude Code 2.1.358 wrote on 2026-12-24 when a local stand-in for a
#: provider ended every reply with `stop_reason: max_tokens`. The CLI had already
#: asked for the rest three times by itself.
CUT_OFF_LINE = (
    "API Error: Claude's response exceeded the 32000 output token maximum. To configure "
    "this behavior, set the CLAUDE_CODE_MAX_OUTPUT_TOKENS environment variable."
)


def cut_off(**overrides: Any) -> dict[str, Any]:
    record = claude_refusal(error="max_output_tokens", **overrides)
    del record["apiErrorStatus"]
    record["message"] = record["message"] | {"content": [{"type": "text", "text": CUT_OFF_LINE}]}
    return record


def context(tmp_path: Path, **overrides: Any) -> AttemptContext:
    fields: dict[str, Any] = dict(
        epic_id="synthetic-epic", node_id="us1", attempt=1, prompt="Implement US1.",
        worktree_path=str(tmp_path / "worktree"), home_path=str(tmp_path / "home"),
        proxy_url="http://litellm.test", virtual_key="sk-fake", model_alias="some-model",
        session_id="0f3c9a71-2b4d-4e18-9a06-5c7d8e2f1b03", timeout_s=60,
        agent="claude-code", route="gateway",
    )
    return AttemptContext(**(fields | overrides))


def child_env(adapter: Any, attempt: AttemptContext) -> dict[str, str]:
    return adapter._provider_env(
        attempt_env(attempt, {}, routes_through_gateway=attempt.route == "gateway"), attempt
    )


# --- the builder's child --------------------------------------------------------


@pytest.mark.parametrize("route", ["gateway", "subscription"])
def test_a_claude_builder_is_told_its_output_size(tmp_path: Path, route: str) -> None:
    declared = context(tmp_path, route=route, max_output_tokens=64000)

    assert child_env(ClaudeCodeAdapter(), declared)[VARIABLE] == "64000"
    assert VARIABLE not in child_env(
        ClaudeCodeAdapter(), replace(declared, max_output_tokens=None)
    )


@pytest.mark.parametrize(
    "adapter, agent", [(CodexAdapter(), "codex"), (AntigravityAdapter(), "antigravity")]
)
def test_no_other_runner_receives_claude_codes_variable(
    tmp_path: Path, adapter: Any, agent: str
) -> None:
    declared = context(tmp_path, agent=agent, route="subscription", max_output_tokens=64000)

    assert VARIABLE not in child_env(adapter, declared)


@pytest.mark.parametrize("declared", [64000, None])
def test_the_sandbox_carries_it_across_the_cleared_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, declared: int | None
) -> None:
    backend = BwrapBackend()
    # The argv is built and never run, so nothing here depends on this host.
    monkeypatch.setattr(backend, "_toolchain", lambda: [])
    monkeypatch.setattr(backend, "_toolchain_binds", lambda _tools=None: [])
    monkeypatch.setattr("factory.verify.toolchain.system_tree_argv", lambda _root: [])
    for method in ("_interpreter_binds", "_resolver_binds", "_cache_binds"):
        monkeypatch.setattr(
            f"factory.verify.gates.BwrapGateExecutor.{method}", lambda _self, *_args: []
        )
    attempt = context(tmp_path, max_output_tokens=declared)
    for path in (attempt.worktree_path, attempt.home_path):
        Path(path).mkdir()

    argv = backend._build_argv(AgentInvocation(
        argv=["claude", "-p"], prompt="", worktree=Path(attempt.worktree_path),
        env=child_env(ClaudeCodeAdapter(), attempt), log=None, standards_path=None,
        model_alias="some-model",
    ))

    if declared is None:
        assert VARIABLE not in argv
    else:
        at = argv.index(VARIABLE)
        assert argv[at - 1:at + 2] == ["--setenv", VARIABLE, "64000"]
        assert argv.index("--clearenv") < at


# --- an attempt that ended on the limit says so ---------------------------------


async def test_an_attempt_cut_off_by_its_output_size_names_the_setting(
    launch: Callable[..., Any],  # noqa: F811
) -> None:
    result = await launch([claude_answer(), cut_off()])

    # What it is does not change: the agent ran, and the ladder judges its work.
    assert result.termination == Termination.AGENT_ERROR
    assert not result.usage_window_spent
    assert CUT_OFF_LINE in result.detail
    assert "max_output_tokens" in result.detail.replace(CUT_OFF_LINE, "")


@pytest.mark.parametrize("records", [
    pytest.param([claude_answer()], id="another-ending"),
    pytest.param([cut_off(), claude_answer()], id="the-agent-went-on"),
    pytest.param([claude_answer(), cut_off(isSidechain=True)], id="a-subagents-reply"),
    pytest.param([claude_answer(), cut_off(isApiErrorMessage="yes")], id="not-the-clis-own-entry"),
])
async def test_a_log_that_only_quotes_the_limit_names_nothing(
    launch: Callable[..., Any], records: list[dict[str, Any]]  # noqa: F811
) -> None:
    """A builder working on this very file prints the sentence."""
    result = await launch(records, stdout=CUT_OFF_LINE)

    assert result.termination == Termination.AGENT_ERROR
    assert result.detail == ""


class EndingWorld(ScriptedWorld):
    """The scripted world, with one attempt's ending, or every one's, rewritten."""

    def __init__(
        self, *args: Any, attempt: int | None = 1, ending: dict[str, Any], **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        self.rewritten = attempt
        self.ending = ending

    def activities(self) -> list[Any]:
        functions = {
            activity._Definition.must_from_callable(fn).name: fn
            for fn in super().activities()
        }
        scripted = functions["run_agent_attempt"]

        @activity.defn(name="run_agent_attempt")
        async def run_agent_attempt(attempt: AttemptContext) -> AdapterResult:
            result = await scripted(attempt)
            rewrite = self.rewritten in (None, attempt.attempt)
            return replace(result, **self.ending) if rewrite else result

        return list(dict(functions, run_agent_attempt=run_agent_attempt).values())


CUT_OFF = {"termination": Termination.AGENT_ERROR, "detail": CUT_OFF_LINE}


async def test_the_status_line_says_why_the_attempt_ended(env: Any) -> None:  # noqa: F811
    status = await run_epic(
        env, EndingWorld({"us1": [passing()]}, client=env.client, ending=CUT_OFF),
        graph=one_node(),
    )

    note = status.nodes["us1"].attempt_note
    assert note is not None and note.startswith("attempt 1 ") and CUT_OFF_LINE in note
    assert CUT_OFF_LINE in _attempt_note_lines({"attempt_note": note})[0]


async def test_a_landing_recovery_that_was_cut_off_says_so_too(env: Any) -> None:  # noqa: F811
    """Its gates failed on a half-made tree, and the page asks what to do about it."""
    world = EndingWorld(
        {"us1": [passing(), failing(2)]}, client=env.client, attempt=2, ending=CUT_OFF,
        delivered=True, press="KILL",
    )
    world.script_landing("us1", checks_failed_snapshot())
    world.script_sync("us1", clean=True, base_ref="c0ffee")

    status = await run_epic(env, world, graph=one_node())

    note = status.nodes["us1"].attempt_note
    assert note is not None and note.startswith("attempt 2 ") and CUT_OFF_LINE in note
    recovery, = [
        closed for closed in world.teardowns
        if closed.lease.attempt == 2 and closed.lease.persona != "judge"
    ]
    assert recovery.launch_reason and CUT_OFF_LINE in recovery.launch_reason
    page, = world.escalation_requests
    assert CUT_OFF_LINE in page.history_summary
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())


async def test_the_page_for_a_spent_ladder_quotes_a_session_that_was_cut_off(env: Any) -> None:  # noqa: F811
    """The gates failed on what the session left half-made, and the page quoted only them."""
    world = EndingWorld(
        {"us1": [failing(n) for n in range(1, 6)]}, client=env.client, attempt=None,
        ending=CUT_OFF, delivered=True, press="KILL",
    )

    await run_epic(env, world, graph=one_node())

    page = world.escalation_requests[0]
    assert "gate" in page.history_summary and CUT_OFF_LINE in page.history_summary


async def test_an_unproved_fence_is_not_reported_as_the_clis_error(env: Any) -> None:  # noqa: F811
    fence = "synthetic: the factory could not prove the process group is gone"
    world = EndingWorld(
        {"us1": [passing()]}, client=env.client,
        ending={"detail": fence, "owner_retained": True},
    )

    status = await run_epic(env, world, graph=one_node())

    assert status.nodes["us1"].state == NodeState.MERGED
    note = status.nodes["us1"].attempt_note or ""
    assert "owner retained" in note and "its CLI reported" not in note

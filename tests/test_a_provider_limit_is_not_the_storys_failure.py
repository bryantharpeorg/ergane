"""An attempt its provider refused for a limit is not a failure of the story.

The records below are the ones Claude Code 2.1.358 and Codex 0.160.0 wrote on
2026-12-24, measured with no network against a local stand-in for a provider
that answers 429. Each launch here is the real activity and the real adapter over
a stub executable, with the session file the CLI would have written in its home.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities.agent_activities import run_agent_attempt
from factory.usage.models import Termination
from factory.workgraph import adapter as adapter_module
from factory.workgraph.adapter import home_path
from factory.workgraph.models import AdapterResult, AttemptContext, pre_agent_note
from tests import stub_agent, stub_codex

EPIC = "095-the-ladder-charges-only-the-story"
NODE = "us1"
SESSION_ID = "0f3c9a71-2b4d-4e18-9a06-5c7d8e2f1b03"
THREAD_ID = "01a2a733-c2f7-7073-9c5f-8ab353b21114"

GATEWAY_REFUSAL = (
    "API Error: Request rejected (429) · litellm.RateLimitError: "
    '{"error":"you have reached your session usage limit"}'
)
#: What an agent can print, about its own work or about this repository's.
REFUSAL_IN_PROSE = "You've hit your 5-hour limit · resets 4:07am"
CODEX_REFUSAL = "exceeded retry limit, last status: 429 Too Many Requests"


def claude_answer() -> dict[str, Any]:
    """One turn a model took."""
    return {
        "type": "assistant",
        "message": {
            "model": "some-model",
            "content": [{"type": "tool_use", "name": "Bash", "input": {"command": "true"}}],
        },
    }


def claude_refusal(**overrides: Any) -> dict[str, Any]:
    """The entry the CLI writes for itself when the provider refuses it."""
    return {
        "type": "assistant",
        "message": {
            "model": "<synthetic>",
            "content": [{"type": "text", "text": GATEWAY_REFUSAL}],
        },
        "isApiErrorMessage": True,
        "apiErrorStatus": 429,
        "error": "rate_limit",
    } | overrides


def codex_turn_end(info: object, message: str = CODEX_REFUSAL) -> dict[str, Any]:
    """The rollout's record of a turn that ended in an error."""
    return {
        "type": "event_msg",
        "payload": {
            "type": "task_complete",
            "last_agent_message": None,
            "error": {"message": message, "codex_error_info": info},
        },
    }


CODEX_WORK = {
    "id": "item_1", "type": "command_execution", "command": "true",
    "aggregated_output": "", "exit_code": 0, "status": "completed",
}

TOO_MANY_REQUESTS = {"response_too_many_failed_attempts": {"http_status_code": 429}}


@pytest.fixture
def launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target_repo: Callable[..., Path]
) -> Callable[..., Any]:
    """One attempt that exits 1 after leaving `records` as its session file."""
    root = tmp_path / ".ergane"
    home = home_path(root, EPIC, NODE)
    worktree = tmp_path / "worktrees" / EPIC / NODE
    worktree.mkdir(parents=True)
    (tmp_path / "home").mkdir()
    bin_dir = tmp_path / "bin"
    stub_agent.install_as(bin_dir)
    stub_codex.install_as(bin_dir)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    # A CLI retries a refusal for about three minutes, so its process outlives
    # the window in which a dead launch is recognised by its age.
    monkeypatch.setattr(adapter_module, "PRE_AGENT_WINDOW_S", 0.0)

    async def run(
        records: list[Any], *, agent: str = "claude-code", route: str = "gateway",
        stdout: str = "",
    ) -> AdapterResult:
        if agent == "codex":
            session = (
                home / ".codex/sessions/2026/12/24"
                / f"rollout-2026-12-24T02-37-53-{THREAD_ID}.jsonl"
            )
            stub_codex.write_control(home, exit_code=1, write_rollout=False, stdout=stdout)
        else:
            session = stub_agent.session_transcript_path(home, worktree, SESSION_ID)
            stub_agent.write_control(home, exit_code=1, write_transcript=False, stdout=stdout)
        session.parent.mkdir(parents=True, exist_ok=True)
        session.write_text(
            "".join(f"{json.dumps(record)}\n" for record in records), encoding="utf-8"
        )
        return await ActivityEnvironment().run(
            run_agent_attempt,
            AttemptContext(
                epic_id=EPIC, node_id=NODE, attempt=1, prompt="Implement US1.",
                worktree_path=str(worktree), home_path=str(home),
                proxy_url="http://litellm.test:4000", virtual_key="sk-virtual-1",
                model_alias="some-model", session_id=SESSION_ID, timeout_s=60,
                target_repo=str(target_repo("passing")), agent=agent, route=route,
            ),
        )

    return run


def codex_stream(*items: dict[str, Any], message: str = CODEX_REFUSAL) -> str:
    events = [
        {"type": "thread.started", "thread_id": THREAD_ID},
        {"type": "turn.started"},
        *({"type": "item.completed", "item": item} for item in items),
        {"type": "error", "message": message},
        {"type": "turn.failed", "error": {"message": message}},
    ]
    return "".join(f"{json.dumps(event)}\n" for event in events)


# --- a provider that never answered -------------------------------------------


async def test_an_attempt_the_provider_never_answered_is_not_charged(
    launch: Callable[..., Any],
) -> None:
    result = await launch([{"type": "user"}, claude_refusal()], stdout=GATEWAY_REFUSAL)

    assert result.termination == Termination.PRE_AGENT_FAILURE
    assert result.detail == GATEWAY_REFUSAL
    assert GATEWAY_REFUSAL in pre_agent_note(result.detail)


@pytest.mark.parametrize("info", [TOO_MANY_REQUESTS, "usage_limit_exceeded"])
async def test_a_codex_attempt_the_provider_never_answered_is_not_charged(
    launch: Callable[..., Any], info: object
) -> None:
    result = await launch([codex_turn_end(info)], agent="codex", stdout=codex_stream())

    assert result.termination == Termination.PRE_AGENT_FAILURE
    assert result.detail == CODEX_REFUSAL


# --- an account whose usage window is spent -------------------------------------
#
# The same request works once the window resets, so the result says so and says
# when, whether or not the agent had worked before the stop.

RESETS_AT = 1798106865
RESETS_AT_ISO = "2026-12-24T10:07:45+00:00"


def spent_quota(**overrides: Any) -> dict[str, Any]:
    return {
        "quotaLimits": {
            "status": "rejected", "resetsAt": RESETS_AT, "rateLimitType": "five_hour",
        } | overrides
    }


def codex_windows(primary: object, secondary: object = None) -> dict[str, Any]:
    return {
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "rate_limits": {"primary": primary, "secondary": secondary},
        },
    }


def window(used: object, resets_at: object = RESETS_AT) -> dict[str, Any]:
    return {"used_percent": used, "window_minutes": 300, "resets_at": resets_at}


@pytest.mark.parametrize(
    ("before", "termination"),
    [
        pytest.param([claude_answer()], Termination.AGENT_ERROR, id="mid-attempt"),
        pytest.param([], Termination.PRE_AGENT_FAILURE, id="at-launch"),
    ],
)
async def test_a_spent_claude_window_is_reported_with_its_reset(
    launch: Callable[..., Any], before: list[dict[str, Any]], termination: Termination
) -> None:
    result = await launch([*before, claude_refusal(**spent_quota())])

    assert result.usage_window_spent is True
    assert result.limit_reset_time == RESETS_AT_ISO
    assert result.termination == termination
    assert result.detail == GATEWAY_REFUSAL


@pytest.mark.parametrize("resets_at", [None, "4:07am", True, 1e30])
async def test_a_reset_time_nobody_can_read_is_reported_as_unknown(
    launch: Callable[..., Any], resets_at: object
) -> None:
    result = await launch(
        [claude_answer(), claude_refusal(**spent_quota(resetsAt=resets_at))]
    )

    assert (result.usage_window_spent, result.limit_reset_time) == (True, "")


@pytest.mark.parametrize(
    ("work", "secondary", "resets"),
    [
        pytest.param([CODEX_WORK], None, RESETS_AT_ISO, id="mid-attempt"),
        pytest.param([], window(40.0, RESETS_AT + 86400), RESETS_AT_ISO, id="one-spent"),
        pytest.param([], window(100, RESETS_AT + 60), "2026-12-24T10:08:45+00:00", id="both-spent"),
    ],
)
async def test_a_spent_codex_window_is_reported_with_its_reset(
    launch: Callable[..., Any], work: list[Any], secondary: object, resets: str
) -> None:
    result = await launch(
        [
            codex_windows(None),
            codex_windows(window(100.0), secondary),
            codex_turn_end("usage_limit_exceeded"),
        ],
        agent="codex", stdout=codex_stream(*work),
    )

    assert result.usage_window_spent is True
    assert result.limit_reset_time == resets


@pytest.mark.parametrize(
    "ending",
    [
        pytest.param(claude_refusal(), id="a-plain-429"),
        pytest.param(claude_refusal(**spent_quota(status="allowed")), id="quota-left"),
        pytest.param(claude_refusal(quotaLimits=["rejected"]), id="an-unexpected-shape"),
    ],
)
async def test_a_429_that_names_no_spent_window_is_no_reason_to_wait(
    launch: Callable[..., Any], ending: dict[str, Any]
) -> None:
    result = await launch([claude_answer(), ending], stdout=REFUSAL_IN_PROSE)

    assert (result.usage_window_spent, result.limit_reset_time) == (False, "")
    assert result.termination == Termination.AGENT_ERROR


# --- controls: everything else is still the story's -----------------------------


@pytest.mark.parametrize(
    "records",
    [
        pytest.param([claude_answer(), claude_refusal()], id="the-agent-had-worked"),
        pytest.param([claude_refusal(), claude_answer()], id="the-provider-came-back"),
        pytest.param([claude_refusal(apiErrorStatus=500)], id="another-error"),
        pytest.param([claude_refusal(isApiErrorMessage="yes")], id="not-the-clis-own-entry"),
        pytest.param([claude_refusal(isSidechain=True)], id="a-subagents-refusal"),
        pytest.param([{"type": "assistant", "message": [429]}], id="an-unexpected-shape"),
        pytest.param([], id="an-empty-session"),
    ],
)
async def test_an_attempt_that_did_not_end_so_is_charged_as_before(
    launch: Callable[..., Any], records: list[dict[str, Any]]
) -> None:
    """The log quotes the refusal every time: a sentence the agent can print is
    not evidence of how the attempt ended."""
    result = await launch(records, stdout=GATEWAY_REFUSAL)

    assert result.termination == Termination.AGENT_ERROR


@pytest.mark.parametrize(
    ("records", "work"),
    [
        pytest.param([codex_turn_end(TOO_MANY_REQUESTS)], [CODEX_WORK], id="had-worked"),
        pytest.param([codex_turn_end("bad_request")], [], id="another-error"),
        pytest.param([codex_turn_end(["usage"])], [], id="an-unexpected-shape"),
        pytest.param([], [], id="no-record"),
    ],
)
async def test_a_codex_attempt_that_did_not_end_so_is_charged_as_before(
    launch: Callable[..., Any], records: list[dict[str, Any]], work: list[dict[str, Any]]
) -> None:
    result = await launch(records, agent="codex", stdout=codex_stream(*work))

    assert result.termination == Termination.AGENT_ERROR

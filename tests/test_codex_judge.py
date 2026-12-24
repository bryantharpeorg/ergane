"""191: the native scorer crosses a real, synthetic CLI process boundary."""

import json
import asyncio
import os
from pathlib import Path
import sys

import pytest
import yaml
from temporalio.testing import ActivityEnvironment

from factory.activities.agent_activities import ResolvePersonaInput, resolve_persona
from factory.activities.verify_activities import RunJudgeInput, run_judge as judge_activity
from factory.attestation import read_scoring_evaluations
from factory.config import ConfigError, load_personas

from factory.verify.judge import JudgeUnavailableError, run_judge
from factory.verify.models import CriteriaSet, Requirement, RequirementKind, Scenario
from tests.judge_proxy import FakeJudgeProxy, verdict_json


CRITERIA = CriteriaSet(
    "191", "191/spec.md",
    [Requirement("US1", RequirementKind.STORY, "subscription scoring", "P1",
                 "Judge only supplied evidence.",
                 [Scenario("US1-S1", ["Then the evidence passes"], "1. exact scenario")])],
    "191/spec.md", "1" * 64, "now",
)


def fake_codex(
    tmp_path: Path,
    monkeypatch,
    *,
    events=None,
    exit_code=0,
    extra_script="",
    model_tool_mode="code_mode_only",
):
    capture = tmp_path / "received.json"
    events = events if events is not None else [
        {"type": "thread.started", "thread_id": "synthetic-scoring-thread"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "agent_message", "text":
            verdict_json(scenarios=(("US1-S1", True),))}},
        {"type": "turn.completed", "usage": {"input_tokens": 123,
            "output_tokens": 45, "cached_input_tokens": 12}},
    ]
    model_catalog = json.dumps({"models": [{
        "slug": "synthetic-sol",
        "tool_mode": model_tool_mode,
        "supported_reasoning_levels": [{"effort": "high"}],
    }]})
    executable = tmp_path / "codex"
    executable.write_text(
        f"#!{sys.executable}\nimport json, os, sys\nfrom pathlib import Path\n"
        "if 'debug' in sys.argv and 'models' in sys.argv:\n"
        f"    print({model_catalog!r})\n"
        "    sys.exit(0)\n"
        f"Path({str(capture)!r}).write_text(json.dumps(dict(argv=sys.argv[1:], "
        "env_keys=sorted(os.environ), prompt=sys.stdin.read(), cwd=os.getcwd())))\n"
        + extra_script + "\n"
        +
        f"print({chr(10).join(json.dumps(row) for row in events)!r})\n"
        f"sys.exit({exit_code})\n"
    )
    executable.chmod(0o700)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(tmp_path / "account"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "account" / ".codex"))
    for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_AUTH_TOKEN", "LITELLM_MASTER_KEY"):
        monkeypatch.setenv(name, "synthetic-parent-credential")
    return capture


async def test_subscription_judge_refuses_a_model_with_a_direct_tool_surface(
    tmp_path, monkeypatch,
):
    fake_codex(tmp_path, monkeypatch, model_tool_mode="function_tools")
    with pytest.raises(JudgeUnavailableError, match="tool-isolated"):
        await run_judge(
            CRITERIA, "diff", proxy_url="", virtual_key="", model_alias="synthetic-sol",
            route="subscription", backend="codex-subscription", reasoning_effort="high",
            timeout=10,
        )


async def test_subscription_judge_uses_declared_model_and_chatgpt_without_gateway(tmp_path, monkeypatch):
    capture = fake_codex(tmp_path, monkeypatch)
    proxy = FakeJudgeProxy()
    records = []
    result = await run_judge(
        CRITERIA, "diff --git a/proof b/proof\n+supplied evidence\n",
        proxy_url=proxy.base_url, virtual_key="", model_alias="synthetic-sol",
        route="subscription", backend="codex-subscription", reasoning_effort="high",
        transport=proxy.transport, timeout=10, evaluation_sink=records.append,
        scoring_job_id="job", invocation_id="invocation", tested_revision="exact-tree",
    )
    assert result.outcome.value == "PASS"
    assert proxy.calls == []
    received = json.loads(capture.read_text())
    assert "synthetic-sol" in received["argv"]
    assert 'model_reasoning_effort="high"' in received["argv"]
    assert 'forced_login_method="chatgpt"' in received["argv"]
    assert "read-only" in received["argv"]
    assert "--ignore-user-config" in received["argv"]
    assert "skip_host_skill_discovery" in received["argv"]
    assert "tools.experimental_request_user_input.enabled=false" in received["argv"]
    assert not {"OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_AUTH_TOKEN", "LITELLM_MASTER_KEY"} & set(received["env_keys"])
    assert "exact scenario" in received["prompt"] and "supplied evidence" in received["prompt"]
    assert received["cwd"] != str(Path.cwd())
    assert len(records) == 1
    record = records[0]
    assert (record.tested_revision, record.route, record.backend) == ("exact-tree", "subscription", "codex-subscription")
    assert (
        record.prompt_tokens,
        record.completion_tokens,
        record.cached_input_tokens,
        record.usage_status,
    ) == (123, 45, 12, "partial")


async def test_declared_judge_settings_survive_resolution_and_activity(tmp_path, monkeypatch):
    capture = fake_codex(tmp_path, monkeypatch)
    registry = tmp_path / "personas.yaml"
    registry.write_text("""judge:
  agent: codex
  route: subscription
  model: synthetic-sol
  fallback: null
  write_scope: read
  needs_worktree: false
  timeout: 60
  reasoning_effort: high
""")
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    journal = tmp_path / "scoring.db"
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    assert load_personas()["judge"].reasoning_effort == "high"
    environment = ActivityEnvironment()
    persona = await environment.run(resolve_persona, ResolvePersonaInput("judge"))
    assert (persona.reasoning_effort, persona.timeout_s) == ("high", 60)
    result = await environment.run(judge_activity, RunJudgeInput(
        criteria=CRITERIA, diff_text="diff", virtual_key="", proxy_url="",
        model_alias=persona.model_alias, route=persona.route, backend="codex-subscription",
        reasoning_effort=persona.reasoning_effort, timeout_s=persona.timeout_s,
        scoring_job_id="declared-job", invocation_id="declared-invocation",
        tested_revision="declared-revision",
    ))
    assert result.outcome.value == "PASS"
    assert 'model_reasoning_effort="high"' in json.loads(capture.read_text())["argv"]
    record, = read_scoring_evaluations(journal)
    assert (record.tested_revision, record.model_alias, record.reasoning_effort) == (
        "declared-revision", "synthetic-sol", "high",
    )
    assert record.cached_input_tokens == 12


async def test_unavailable_tool_surface_is_not_a_failed_scoring_turn(tmp_path, monkeypatch):
    """Codex 0.154 announces denied Code Mode before the tool-free turn starts."""
    fake_codex(tmp_path, monkeypatch, events=[
        {"type": "thread.started", "thread_id": "synthetic-scoring-thread"},
        {"type": "item.completed", "item": {"type": "error", "message":
            "Code Mode is unavailable because code-mode host is disabled. "
            "Code mode will fail closed; enable `features.code_mode_host` "
            "and install `codex-code-mode-host`."}},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "agent_message", "text":
            verdict_json(scenarios=(("US1-S1", True),))}},
        {"type": "turn.completed"},
    ])
    records = []
    result = await run_judge(
        CRITERIA, "diff", proxy_url="", virtual_key="", model_alias="synthetic-sol",
        route="subscription", backend="codex-subscription", reasoning_effort="high",
        timeout=10, evaluation_sink=records.append,
    )
    assert result.outcome.value == "PASS"
    assert records[0].prompt_tokens is None
    assert records[0].completion_tokens is None
    assert records[0].cached_input_tokens is None
    assert records[0].usage_status == "unknown"


async def test_a_cli_that_exits_before_reading_its_input_is_not_unavailable(
    tmp_path, monkeypatch,
):
    """`codex debug models` never reads stdin, so it may exit before the prompt drains.

    Hold the exchange back until the CLI has exited and the loop has seen its stdin
    close. That is the window a stalled event loop opens: CI hit it at one position
    in one partition on three attempts in a row, and reported the test above as
    "could not be started".
    """
    from factory.verify import codex_judge

    spawn = asyncio.create_subprocess_exec

    async def spawn_and_let_it_exit(*args, **kwargs):
        process = await spawn(*args, **kwargs)
        await process.wait()
        for _ in range(3):
            await asyncio.sleep(0)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn_and_let_it_exit)
    stdout = await codex_judge._invoke_cli(
        [sys.executable, "-c", "print('{}')"],
        env=dict(os.environ), cwd=str(tmp_path), prompt=b"", timeout=10,
    )
    assert stdout.strip() == b"{}"


@pytest.mark.parametrize("fault", (
    "tool", "error", "failed-turn", "missing-end", "missing-start", "duplicate-end",
    "duplicate-message", "missing-thread", "wrong-order", "late-item", "changed-notice",
))
async def test_only_one_complete_tool_free_turn_can_deliver(fault, tmp_path, monkeypatch):
    events = [
        {"type": "thread.started", "thread_id": "synthetic-thread"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "agent_message", "text":
            verdict_json(scenarios=(("US1-S1", True),))}},
        {"type": "turn.completed"},
    ]
    if fault == "tool":
        events.insert(2, {"type": "item.started", "item": {"type": "command_execution"}})
    elif fault == "error":
        events.insert(2, {"type": "error", "message": "synthetic-sensitive-text"})
    elif fault == "failed-turn":
        events[-1] = {"type": "turn.failed", "error": {"message": "synthetic-sensitive-text"}}
    elif fault == "missing-end":
        events.pop()
    elif fault == "missing-start":
        events.pop(1)
    elif fault == "duplicate-end":
        events.append(events[-1])
    elif fault == "duplicate-message":
        events.insert(3, events[2])
    elif fault == "missing-thread":
        events.pop(0)
    elif fault == "wrong-order":
        events[2], events[3] = events[3], events[2]
    elif fault == "late-item":
        events.append(events[2])
    elif fault == "changed-notice":
        events.insert(1, {"type": "item.completed", "item": {"type": "error",
            "message": "Code Mode is unavailable: synthetic-sensitive-text"}})
    fake_codex(tmp_path, monkeypatch, events=events)
    records = []
    with pytest.raises(JudgeUnavailableError) as failure:
        await run_judge(
            CRITERIA, "diff", proxy_url="", virtual_key="", model_alias="synthetic-sol",
            route="subscription", backend="codex-subscription", reasoning_effort="high",
            timeout=10, evaluation_sink=records.append,
        )
    assert records[0].status == "unavailable"
    assert "synthetic-sensitive-text" not in str(failure.value) + repr(records)


@pytest.mark.parametrize("finish", ("timeout", "cancel", "success"))
async def test_scoring_reaps_its_own_descendants(finish, tmp_path, monkeypatch):
    child_file = tmp_path / "child.pid"
    extra = (
        "import time\nchild = os.fork()\n"
        "if child == 0:\n    os.close(1)\n    os.close(2)\n    time.sleep(60)\n    sys.exit(0)\n"
        f"Path({str(child_file)!r}).write_text(str(child))\n"
    )
    if finish != "success":
        extra += "time.sleep(60)\n"
    fake_codex(tmp_path, monkeypatch, extra_script=extra)
    task = asyncio.create_task(run_judge(
        CRITERIA, "diff", proxy_url="", virtual_key="", model_alias="synthetic-sol",
        route="subscription", backend="codex-subscription", reasoning_effort="high",
        # Long enough for the fake to start and fork on a busy host.
        timeout=5 if finish == "timeout" else 60,
    ))
    if finish == "cancel":
        async with asyncio.timeout(60):
            # The file is there before what is written to it.
            while not (child_file.exists() and child_file.read_text()):
                await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    elif finish == "timeout":
        with pytest.raises(JudgeUnavailableError, match="declared timeout"):
            await task
    else:
        assert (await task).outcome.value == "PASS"
    child = int(child_file.read_text())
    # Linux may retain an already-dead orphan briefly as a zombie. Inspect
    # only this invocation's recorded child, never scan the shared process set.
    async with asyncio.timeout(30):
        while True:
            stat = Path(f"/proc/{child}/stat")
            try:
                if stat.read_text().split(")", 1)[1].split()[0] == "Z":
                    break
            except (FileNotFoundError, ProcessLookupError):
                # The second is a process that ended between the open and the read.
                break
            await asyncio.sleep(0.01)


@pytest.mark.parametrize("change", (
    {"agent": "antigravity", "model": "gemini-synthetic"}, {"write_scope": "docs"}, {"timeout": None},
    {"timeout": 601}, {"timeout": True}, {"write_scope": "worktree"},
    {"needs_worktree": True}, {"reasoning_effort": None},
    {"reasoning_effort": "guess"}, {"model": None}, {"route": "gateway"},
    {"agent": "claude-code", "reasoning_effort": "minimal"},
))
def test_subscription_judge_requires_a_complete_explicit_declaration(change, tmp_path):
    entry = dict(agent="codex", route="subscription", model="synthetic-sol", fallback=None,
                 timeout=60, write_scope="read", needs_worktree=False, reasoning_effort="high")
    entry.update(change)
    registry = tmp_path / "personas.yaml"
    registry.write_text(yaml.safe_dump({"judge": entry}))
    with pytest.raises(ConfigError):
        load_personas(registry)


@pytest.mark.parametrize("content", (
    "not JSON", verdict_json(scenarios=()),
    verdict_json(verdict="pass", scenarios=(("US1-S1", False),)),
))
async def test_subscription_verdict_still_owes_every_scenario(content, tmp_path, monkeypatch):
    fake_codex(tmp_path, monkeypatch, events=[
        {"type": "thread.started", "thread_id": "synthetic-thread"},
        {"type": "turn.started"},
        {"type": "item.completed", "item": {"type": "agent_message", "text": content}},
        {"type": "turn.completed"},
    ])
    scoring = run_judge(
        CRITERIA, "diff", proxy_url="", virtual_key="", model_alias="synthetic-sol",
        route="subscription", backend="codex-subscription", reasoning_effort="high",
        timeout=10, max_judge_retries=0,
    )
    if '"US1-S1"' in content:
        assert (await scoring).outcome.value == "RETRY"
    else:
        # No re-ask is left, so a reply nobody can read is a judge that did not
        # score (D-130). It answered, so the gateway fallback must not start.
        with pytest.raises(JudgeUnavailableError) as failure:
            await scoring
        assert not failure.value.outage


async def test_oversized_cli_output_is_refused(tmp_path, monkeypatch):
    fake_codex(tmp_path, monkeypatch, extra_script='sys.stdout.write("x" * (3 * 1024 * 1024))\nsys.stdout.flush()\n')
    with pytest.raises(JudgeUnavailableError, match="output reached"):
        await run_judge(
            CRITERIA, "diff", proxy_url="", virtual_key="", model_alias="synthetic-sol",
            route="subscription", backend="codex-subscription", reasoning_effort="high", timeout=10,
        )

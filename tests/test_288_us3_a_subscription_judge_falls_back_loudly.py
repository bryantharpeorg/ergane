"""288 US3: a declared gateway fallback, only for first-call outages, and loud."""

import asyncio
from dataclasses import replace
import importlib
import json
import logging
from pathlib import Path

import pytest
import yaml
from temporalio import activity
from temporalio.worker import Replayer

from factory.activities.usage_activities import IssueKeyInput, TeardownInput
from factory.activities.verify_activities import RunJudgeInput
from factory.attestation import read_scoring_evaluations
from factory.cli.nouns.build import _attempt_note_lines
from factory.config import ConfigError, load_personas
from factory.verify.judge import build_prompt
from factory.verify.judge_transport import JudgeUnavailableError
from factory.verify.models import JudgeOutcome, OverallVerdict, VerificationConfig
from factory.verify.store import connect, node_history, upsert_result
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.workflow import EpicWorkflow
from tests.judge_proxy import verdict_json
from tests.test_288_us1_claude_code_judges_on_the_subscription import (
    fake_claude, success_document,
)
from tests.test_codex_judge import CRITERIA, fake_codex
from tests.test_interpreter import (
    ScriptedWorld, env, judge_pass, judge_retry, judge_unavailable,
    one_node, run_epic, scored, start_epic,
)
from tests.test_subscription_judge_workflow import SubscriptionWorld
from tests.test_verify_store import make_result


FALLBACK = "synthetic-gateway-judge"
CONFIG = VerificationConfig(max_attempts=1, debugger_cycles=0)


class FallbackWorld(SubscriptionWorld):
    """Real subscription scoring; script gateway scoring and its key lifecycle."""

    def activities(self):
        def named(functions):
            return {activity._Definition.must_from_callable(fn).name: fn for fn in functions}

        real = named(super().activities())
        scripted = named(ScriptedWorld.activities(self))

        @activity.defn(name="issue_attempt_key")
        async def issue(request: IssueKeyInput):
            selected = scripted if request.persona == "judge" and request.route == "gateway" else real
            lease = await selected["issue_attempt_key"](request)
            return replace(lease, scoring_job_id=request.scoring_job_id) if selected is scripted else lease

        @activity.defn(name="run_judge")
        async def score(request: RunJudgeInput):
            selected = scripted if request.backend == "litellm-chat-completions" else real
            return await selected["run_judge"](request)

        @activity.defn(name="teardown_attempt")
        async def teardown(request: TeardownInput):
            selected = scripted if request.lease.persona == "judge" and request.lease.key else real
            return await selected["teardown_attempt"](request)

        return list(dict(real, issue_attempt_key=issue, run_judge=score,
                         teardown_attempt=teardown).values())


def registry(tmp_path, monkeypatch, agent="codex", fallback=FALLBACK, **changes):
    entry = dict(agent=agent, route="subscription",
                 model="synthetic-sol" if agent == "codex" else "synthetic-claude",
                 fallback=fallback, write_scope="read", needs_worktree=False,
                 timeout=60, reasoning_effort="high") | changes
    path = tmp_path / "personas.yaml"
    path.write_text(yaml.safe_dump({"judge": entry}))
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(path))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(tmp_path / "scoring.db"))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    monkeypatch.setenv("HOME", str(tmp_path / "account"))
    return path


def unavailable_scorer(tmp_path, monkeypatch, agent):
    if agent == "codex":
        fake_codex(tmp_path, monkeypatch, exit_code=1)
    else:
        fake_claude(tmp_path, monkeypatch)
        monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN")


def world_for(env, verdict=None, *, delivered=False, press=None):
    return FallbackWorld({"us1": [scored(verdict or judge_pass(FALLBACK))]},
                         client=env.client, scenarios=True, delivered=delivered, press=press)


def judge_keys(world):
    return [request for request in world.key_requests if request.persona == "judge"]


def no_gateway(world):
    assert not any(request.route == "gateway" for request in judge_keys(world))


async def replay(world):
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())


@pytest.mark.parametrize("agent", ("codex", "claude-code"))
def test_a_subscription_judge_may_declare_a_gateway_fallback(tmp_path, monkeypatch, agent):
    path = registry(tmp_path, monkeypatch, agent)
    persona = load_personas(path)["judge"]
    assert persona.model == ("synthetic-sol" if agent == "codex" else "synthetic-claude")
    assert persona.fallback == FALLBACK
    registry(tmp_path, monkeypatch, agent, write_scope="docs")
    with pytest.raises(ConfigError):
        load_personas(path)


@pytest.mark.parametrize("agent", ("codex", "claude-code"))
async def test_an_unavailable_subscription_judge_falls_back_to_the_gateway_and_says_so(
    env, tmp_path, monkeypatch, caplog, agent,
):
    unavailable_scorer(tmp_path, monkeypatch, agent)
    registry(tmp_path, monkeypatch, agent)
    world = world_for(env)
    with caplog.at_level(logging.WARNING, logger="temporalio.workflow"):
        status = await run_epic(env, world, graph=one_node(), halt_after_pass=True, config=CONFIG)
    assert status.nodes["us1"].state == NodeState.PASSED
    first, second = judge_keys(world)
    model = "synthetic-sol" if agent == "codex" else "synthetic-claude"
    backend = "codex-subscription" if agent == "codex" else "claude-code-subscription"
    assert first.models == [model, FALLBACK]
    assert (second.route, second.models, second.scoring_backend, second.transition_reason) == (
        "gateway", [FALLBACK], "litellm-chat-completions", "judge fallback scoring job",
    )
    assert second.invocation_id == first.invocation_id + ":fallback"
    assert second.scoring_job_id == first.scoring_job_id + ":fallback"
    subscription, gateway = world.judge_requests
    assert subscription.virtual_key == ""
    assert (gateway.backend, gateway.route, gateway.model_alias) == (
        "litellm-chat-completions", "gateway", FALLBACK,
    )
    assert gateway.virtual_key and gateway.invocation_id == second.invocation_id
    assert gateway.scoring_job_id == second.scoring_job_id
    result, = world.records
    assert result.judge.model_alias == FALLBACK
    reason = result.judge.fallback_reason
    assert reason.startswith(f"{backend} {model} unavailable: subscription judge unavailable: ")
    assert not result.judge_unavailable and not result.judge.subscription_outage
    # These columns keep naming the builder, independently of the deciding judge.
    assert (result.persona, result.model_alias, result.route) == (
        "implementer", world.attempts[0].model_alias, "gateway",
    )
    evaluation, = read_scoring_evaluations(tmp_path / "scoring.db")
    assert (evaluation.status, evaluation.route, evaluation.backend) == (
        "unavailable", "subscription", backend,
    )
    note = status.nodes["us1"].attempt_note
    assert note == f"judge fallback: attempt 1 scored on the gateway by {FALLBACK}; {reason}"
    assert note in "\n".join(_attempt_note_lines({"attempt_note": note}))
    assert any(record.levelno == logging.WARNING and record.getMessage().startswith(note)
               for record in caplog.records)
    assert not world._live_aliases
    await replay(world)


@pytest.mark.parametrize("answer", ("retry", "unavailable"))
async def test_a_failing_or_unavailable_fallback_does_not_pass(
    env, tmp_path, monkeypatch, answer,
):
    unavailable_scorer(tmp_path, monkeypatch, "codex")
    registry(tmp_path, monkeypatch)
    verdict = replace(judge_retry() if answer == "retry" else judge_unavailable(),
                      model_alias=FALLBACK)
    world = world_for(env, verdict, delivered=answer == "unavailable",
                      press="KILL" if answer == "unavailable" else None)
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True, config=CONFIG)
    assert status.nodes["us1"].state == NodeState.KILLED
    *_, result = world.records
    if answer == "unavailable":
        assert len(world.escalation_requests) == 1
        assert len(world.records) == 2
        assert world.records[0].verdict == OverallVerdict.FAIL
    else:
        assert len(world.records) == 1
    assert result.verdict == OverallVerdict.FAIL
    assert result.judge.fallback_reason and result.judge.model_alias == FALLBACK
    assert result.judge_unavailable == (answer == "unavailable")
    assert not result.judge.subscription_outage
    await replay(world)


@pytest.mark.parametrize("agent", ("codex", "claude-code"))
async def test_without_a_fallback_an_unavailable_judge_still_kills_the_node(
    env, tmp_path, monkeypatch, caplog, agent,
):
    unavailable_scorer(tmp_path, monkeypatch, agent)
    registry(tmp_path, monkeypatch, agent, fallback=None)
    world = world_for(env, delivered=True, press="KILL")
    with caplog.at_level(logging.WARNING, logger="temporalio.workflow"):
        status = await run_epic(env, world, graph=one_node(), halt_after_pass=True, config=CONFIG)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].attempt_note.startswith("judge unavailable: attempt 1 is held")
    assert len(world.judge_requests) == 1
    no_gateway(world)
    *_, result = world.records
    assert len(world.records) == 2
    assert world.records[0].verdict == OverallVerdict.FAIL
    assert result.judge_unavailable and result.judge.fallback_reason is None
    assert result.judge.subscription_outage
    assert not any("judge fallback" in record.getMessage() for record in caplog.records)
    await replay(world)


async def test_an_epic_stop_never_falls_back(env, tmp_path, monkeypatch):
    pid_file = tmp_path / "scorer.pid"
    fake_codex(tmp_path, monkeypatch, extra_script=(
        f"Path({str(pid_file)!r}).write_text(str(os.getpid()))\n"
        "import time\ntime.sleep(30)\n"
    ))
    registry(tmp_path, monkeypatch)
    world = world_for(env)
    async with start_epic(env, world, graph=one_node(), halt_after_pass=True,
                          config=CONFIG, heartbeat_throttle_s=0.05) as handle:
        async with asyncio.timeout(5):
            while not pid_file.exists():
                await asyncio.sleep(0.01)
        await handle.signal(EpicWorkflow.kill_epic)
        async with asyncio.timeout(5):
            status = await handle.result()
        stat = Path(f"/proc/{pid_file.read_text()}/stat")
        assert not stat.exists() or stat.read_text().split(")", 1)[1].split()[0] == "Z"
    assert status.epic_state == EpicState.KILLED
    no_gateway(world)
    assert len(world.judge_requests) == 1
    assert not status.nodes["us1"].attempt_note
    await replay(world)


def test_the_stored_verdict_keeps_the_fallback_reason(tmp_path):
    with connect(tmp_path / "verification.db") as store:
        base = make_result()
        judges = [replace(base.judge, fallback_reason="codex-subscription synthetic-sol unavailable: synthetic outage"),
                  replace(base.judge, outcome=JudgeOutcome.UNAVAILABLE, subscription_outage=True),
                  base.judge]
        for attempt, judge in enumerate(judges, 1):
            result = replace(base, attempt=attempt, judge=judge,
                             verdict=OverallVerdict.FAIL if attempt == 2 else OverallVerdict.PASS,
                             judge_unavailable=attempt == 2)
            upsert_result(store, result)
            assert node_history(store, base.epic_id, base.node_id)[-1] == result
            raw, = store.execute("SELECT judge_verdict FROM verification_results WHERE attempt = ?",
                                 (attempt,)).fetchone()
            document = json.loads(raw)
            assert document["fallback_reason"] == judge.fallback_reason
            assert document["subscription_outage"] == judge.subscription_outage
        document.pop("fallback_reason")
        document.pop("subscription_outage")
        store.execute("UPDATE verification_results SET judge_verdict = ? WHERE attempt = 3",
                      (json.dumps(document),))
        store.commit()
        old = node_history(store, base.epic_id, base.node_id)[-1]
        assert old.judge.fallback_reason is None and not old.judge.subscription_outage


async def test_an_outage_on_a_re_ask_keeps_the_answer_already_given(
    env, tmp_path, monkeypatch,
):
    counter = tmp_path / "calls"
    document = json.loads(verdict_json(verdict="retry", scenarios=(("US1-S1", False),)))
    document["scenarios"][0]["reasoning"] = (
        "The test gate would fail, because a synthetic file is absent."
    )
    contradiction = json.dumps(document)
    events = [{"type": "thread.started", "thread_id": "synthetic-thread"},
              {"type": "turn.started"},
              {"type": "item.completed", "item": {"type": "agent_message", "text": contradiction}},
              {"type": "turn.completed"}]
    fake_codex(tmp_path, monkeypatch, events=events, extra_script=(
        f"counter = Path({str(counter)!r})\n"
        "calls = int(counter.read_text()) if counter.exists() else 0\n"
        "counter.write_text(str(calls + 1))\n"
        "if calls: sys.exit(1)\n"
    ))
    registry(tmp_path, monkeypatch)
    world = world_for(env, delivered=True, press="KILL")
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True, config=CONFIG)
    assert counter.read_text() == "2" and len(world.judge_requests) == 2
    no_gateway(world)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert status.nodes["us1"].attempt_note.startswith("judge unavailable: attempt 1 is held")
    *_, result = world.records
    assert len(world.records) == 2
    assert world.records[0].verdict == OverallVerdict.FAIL
    assert result.judge_unavailable and result.judge.judge_attempt == 2
    assert result.judge.fallback_reason is None
    await replay(world)


@pytest.mark.parametrize("agent", ("codex", "claude-code"))
async def test_an_isolation_refusal_never_falls_back_and_says_so(
    env, tmp_path, monkeypatch, caplog, agent,
):
    if agent == "codex":
        fake_codex(tmp_path, monkeypatch, events=[
            {"type": "thread.started", "thread_id": "synthetic-thread"},
            {"type": "turn.started"},
            {"type": "item.completed", "item": {"type": "command_execution"}},
        ])
        refusal = "CLI attempted a tool or non-scoring action"
    else:
        fake_claude(tmp_path, monkeypatch, document=success_document(
            subtype="error_max_turns", is_error=True,
            permission_denials=[{"tool_name": "synthetic-tool"}],
        ), exit_code=1)
        refusal = "CLI reported a permission denial"
    registry(tmp_path, monkeypatch, agent)
    world = world_for(env, delivered=True, press="KILL")
    with caplog.at_level(logging.WARNING, logger="temporalio.workflow"):
        status = await run_epic(env, world, graph=one_node(), halt_after_pass=True, config=CONFIG)
    no_gateway(world)
    assert len(world.judge_requests) == 1
    assert status.nodes["us1"].state == NodeState.KILLED
    *_, result = world.records
    assert len(world.records) == 2
    assert world.records[0].verdict == OverallVerdict.FAIL
    assert result.judge_unavailable and result.judge.fallback_reason is None
    assert not result.judge.subscription_outage
    assert result.judge.feedback.endswith(refusal)
    note = status.nodes["us1"].attempt_note
    assert note.startswith("judge fallback refused: attempt 1; ") and note.endswith(refusal)
    assert any(record.levelno == logging.WARNING and record.getMessage().startswith("judge fallback refused: attempt 1; ")
               for record in caplog.records)
    evaluation, = read_scoring_evaluations(tmp_path / "scoring.db")
    assert evaluation.status == "unavailable" and evaluation.route == "subscription"
    await replay(world)


# Synthetic CLI shapes, including Claude's real exit-1 behavior for is_error.
CASES = [
    ("missing-token", "claude-code", True),
    *[(case, agent, True) for agent in ("codex", "claude-code")
      for case in ("missing-cli", "exit", "timeout", "cap", "failed-turn")],
    ("tool", "codex", False), ("model-tools", "codex", False),
    ("two-messages", "codex", False),
    *[(case, "claude-code", False) for case in ("denial", "two-turns", "max-turns")],
    *[("invalid-json", agent, False) for agent in ("codex", "claude-code")],
    *[(case, "claude-code", False) for case in ("exit-two-turns", "exit-denial", "exit-max-turns")],
    *[(case, "claude-code", True) for case in ("exit-error", "exit-invalid", "exit-wrong-type",
                                             "exit-multiple", "exit-empty", "exit-execution", "exit-budget")],
]


@pytest.mark.parametrize("case,agent,outage", CASES,
                         ids=[f"{agent}-{case}" for case, agent, _ in CASES])
async def test_only_an_outage_is_classed_for_the_fallback(
    tmp_path, monkeypatch, case, agent, outage,
):
    extra_script = ""
    if case == "timeout":
        extra_script = "import time\ntime.sleep(5)\n"
    elif case == "cap":
        extra_script = "print('x' * (2 * 1024 * 1024 + 1))\nsys.exit(0)\n"
    exit_code = 1 if case == "exit" or case.startswith("exit-") else 0
    if agent == "codex":
        events = None
        if case == "failed-turn":
            events = [{"type": "turn.failed"}]
        elif case == "invalid-json":
            extra_script = "print('synthetic-sensitive-text')\nsys.exit(0)\n"
        elif case in ("tool", "two-messages"):
            item = {"type": "command_execution"} if case == "tool" else {
                "type": "agent_message", "text": "synthetic-sensitive-text"}
            events = [{"type": "thread.started", "thread_id": "synthetic-thread"},
                      {"type": "turn.started"},
                      {"type": "item.completed", "item": item},
                      {"type": "item.completed", "item": item}, {"type": "turn.completed"}]
        fake_codex(tmp_path, monkeypatch, events=events, exit_code=exit_code,
                   extra_script=extra_script,
                   model_tool_mode="function_tools" if case == "model-tools" else "code_mode_only")
        module = importlib.import_module("factory.verify.codex_judge")
        model = "synthetic-sol"
    else:
        changes = {}
        if case in ("failed-turn", "exit-error"):
            changes["is_error"] = True
        if case in ("two-turns", "exit-two-turns"):
            changes.update(num_turns=2, is_error=True)
        if case in ("denial", "exit-denial"):
            changes.update(permission_denials=[{"tool_name": "synthetic-tool"}], is_error=True)
        if case in ("max-turns", "exit-max-turns", "exit-execution", "exit-budget"):
            changes.update(subtype={"exit-execution": "error_during_execution",
                                    "exit-budget": "error_max_budget_usd"}.get(case, "error_max_turns"),
                           is_error=True)
        raw = {"invalid-json": "synthetic-sensitive-text", "exit-invalid": "synthetic-sensitive-text",
               "exit-wrong-type": '{"type":"synthetic-other"}', "exit-multiple": '{}\n{}',
               "exit-empty": ""}.get(case)
        fake_claude(tmp_path, monkeypatch, document=success_document(**changes), raw=raw,
                    exit_code=exit_code, extra_script=extra_script)
        if case == "missing-token":
            monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN")
        module = importlib.import_module("factory.verify.claude_judge")
        model = "synthetic-claude"
    if case == "missing-cli":
        # An empty PATH proves no host CLI can be selected, even accidentally.
        empty = tmp_path / "empty-bin"
        empty.mkdir()
        monkeypatch.setenv("PATH", str(empty))
    prompt = build_prompt(CRITERIA, "synthetic diff")
    with pytest.raises(JudgeUnavailableError) as caught:
        await module.complete(prompt, model_alias=model, reasoning_effort="high",
                              timeout=0.05 if case == "timeout" else 5)
    assert caught.value.outage is outage
    assert str(caught.value).startswith("subscription judge unavailable: ")
    assert "synthetic-sensitive-text" not in str(caught.value)
    assert "synthetic-sensitive-text" not in repr(caught.value.deliveries)

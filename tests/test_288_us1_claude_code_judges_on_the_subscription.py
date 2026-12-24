"""288 US1: a tool-free Claude scorer across the real synthetic CLI boundary."""

import asyncio
from dataclasses import replace
import json
import os
from pathlib import Path
import sys

import pytest
import yaml
from temporalio.testing import ActivityEnvironment
from temporalio.worker import Replayer

from factory.activities.agent_activities import ResolvePersonaInput, resolve_persona
from factory.activities.verify_activities import RunJudgeInput, run_judge as judge_activity
from factory.attestation import read_launches, read_scoring_evaluations
from factory.config import ConfigError, load_personas
from factory.verify.judge import JudgeUnavailableError, run_judge
from factory.verify.models import VerificationConfig
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import EpicWorkflow
from tests.judge_proxy import FakeJudgeProxy, verdict_json
from tests.test_codex_judge import CRITERIA
from tests.test_interpreter import env, judge_pass, one_node, run_epic, scored
from tests.test_subscription_judge_workflow import SubscriptionWorld


BACKEND = "claude-code-subscription"
MODEL = "synthetic-claude"
DIFF = "diff --git a/proof b/proof\n+supplied evidence\n"


def success_document(**changes):
    return dict(
        type="result", subtype="success", is_error=False, num_turns=1,
        permission_denials=[], result=verdict_json(scenarios=(("US1-S1", True),)),
        session_id="synthetic-scoring-session",
        usage=dict(input_tokens=100, cache_creation_input_tokens=20,
                   cache_read_input_tokens=30, output_tokens=40),
        total_cost_usd=7.654321,
    ) | changes


def write_registry(tmp_path, monkeypatch, **changes):
    entry = dict(agent="claude-code", route="subscription", model=MODEL,
                 fallback=None, reasoning_effort="high", timeout=60,
                 write_scope="read", needs_worktree=False) | changes
    registry = tmp_path / "personas.yaml"
    registry.write_text(yaml.safe_dump({"judge": entry}))
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    return registry


def fake_claude(tmp_path, monkeypatch, *, document=None, raw=None,
                exit_code=0, extra_script=""):
    """Capture only this invocation, with synthetic parent credentials."""
    capture = tmp_path / "received.json"
    binary_dir = tmp_path / "bin"
    binary_dir.mkdir(exist_ok=True)
    executable = binary_dir / "claude"
    output = raw if raw is not None else json.dumps(
        success_document() if document is None else document,
    )
    executable.write_text(
        f"#!{sys.executable}\nimport json, os, sys\nfrom pathlib import Path\n"
        f"Path({str(capture)!r}).write_text(json.dumps(dict("
        "argv=sys.argv[1:], environment=dict(os.environ), cwd=os.getcwd(), "
        "home_entries=sorted(os.listdir(os.environ['HOME'])), prompt=sys.stdin.read())))\n"
        + extra_script + "\n"
        + f"print({output!r})\nsys.exit({exit_code})\n"
    )
    executable.chmod(0o700)
    monkeypatch.setenv("PATH", f"{binary_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("LANG", "C.UTF-8")
    monkeypatch.setenv("TERM", "synthetic-term")
    account = tmp_path / "account"
    settings_dir = account / ".claude"
    settings_dir.mkdir(parents=True, exist_ok=True)
    (settings_dir / ".credentials.json").write_text('{"token": "synthetic-saved-login"}')
    (settings_dir / "settings.json").write_text('{"synthetic-setting": true}')
    monkeypatch.setenv("HOME", str(account))
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "synthetic-subscription-token")
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                 "LITELLM_MASTER_KEY", "OPENAI_API_KEY", "XDG_CONFIG_HOME",
                 "CLAUDE_CONFIG_DIR"):
        monkeypatch.setenv(name, "synthetic-parent-credential")
    write_registry(tmp_path, monkeypatch)
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(tmp_path / "scoring.db"))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    return capture


async def score(**options):
    arguments = dict(proxy_url="", virtual_key="", model_alias=MODEL,
                     route="subscription", backend=BACKEND, reasoning_effort="high",
                     timeout=10, max_judge_retries=0)
    arguments.update(options)
    return await run_judge(CRITERIA, DIFF, **arguments)


def test_the_registry_admits_a_claude_code_subscription_judge_and_nothing_wider(
    tmp_path, monkeypatch,
):
    for effort in ("low", "medium", "high", "xhigh", "max"):
        for timeout in (1, 600):
            registry = write_registry(tmp_path, monkeypatch, reasoning_effort=effort,
                                      timeout=timeout)
            judge = load_personas(registry)["judge"]
            assert (judge.agent, judge.reasoning_effort, judge.timeout_s) == (
                "claude-code", effort, timeout,
            )
    for change in (
        {"reasoning_effort": None}, {"reasoning_effort": "minimal"},
        {"timeout": 601}, {"timeout": None}, {"write_scope": "worktree"},
        {"needs_worktree": True}, {"agent": "antigravity", "model": "gemini-synthetic"},
    ):
        registry = write_registry(tmp_path, monkeypatch, **change)
        with pytest.raises(ConfigError):
            load_personas(registry)
    registry = write_registry(tmp_path, monkeypatch)
    entry = yaml.safe_load(registry.read_text())
    del entry["judge"]["reasoning_effort"]
    registry.write_text(yaml.safe_dump(entry))
    with pytest.raises(ConfigError):
        load_personas(registry)
    registry = write_registry(tmp_path, monkeypatch, agent="codex",
                              model="synthetic-sol", reasoning_effort="minimal")
    assert load_personas(registry)["judge"].reasoning_effort == "minimal"


async def test_the_judge_runs_claude_with_the_declared_argv_and_the_evidence_on_stdin(
    tmp_path, monkeypatch,
):
    capture = fake_claude(tmp_path, monkeypatch)
    proxy = FakeJudgeProxy()
    result = await score(proxy_url=proxy.base_url, transport=proxy.transport)
    assert result.outcome.value == "PASS"
    assert proxy.calls == []
    received = json.loads(capture.read_text())
    assert received["argv"] == [
        "-p", "--model", MODEL, "--effort", "high", "--output-format", "json",
        "--tools", "", "--permission-mode", "dontAsk", "--permission-prompts", "none",
        "--setting-sources", "", "--safe-mode", "--strict-mcp-config", "--mcp-config",
        '{"mcpServers":{}}', "--disable-slash-commands", "--no-session-persistence",
        "--max-turns", "1",
    ]
    assert received["prompt"].startswith(
        "Score only the supplied evidence. Do not use tools, inspect files, "
        "or ask questions. Return exactly one final JSON verdict.\n\n",
    )
    assert DIFF in received["prompt"]
    for requirement in CRITERIA.requirements:
        for scenario in requirement.scenarios:
            assert scenario.scenario_id in received["prompt"]
            assert scenario.raw_text in received["prompt"]


async def test_the_child_gets_the_token_in_an_empty_scratch_home_and_nothing_else(
    tmp_path, monkeypatch,
):
    capture = fake_claude(tmp_path, monkeypatch)
    parent_home = Path(os.environ["HOME"])
    planted = list((parent_home / ".claude").iterdir())
    before_bytes = {path: path.read_bytes() for path in planted}
    before_stats = {path: path.stat() for path in planted}
    caller = tmp_path / "caller"
    caller.mkdir()
    monkeypatch.chdir(caller)
    await score()
    received = json.loads(capture.read_text())
    child_env = received["environment"]
    home = Path(child_env["HOME"])
    working = Path(received["cwd"])
    assert child_env == {
        **{name: os.environ[name] for name in ("PATH", "LANG", "TERM")},
        "HOME": str(home), "CLAUDE_CODE_OAUTH_TOKEN": os.environ["CLAUDE_CODE_OAUTH_TOKEN"],
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
    }
    assert received["home_entries"] == []
    assert home.parent == working
    assert home not in (parent_home, caller) and working not in (parent_home, caller)
    assert not home.exists() and not working.exists()
    assert {path: path.stat() for path in planted} == before_stats
    assert {path: path.read_bytes() for path in planted} == before_bytes


async def test_no_token_is_unavailable_before_any_child_starts(tmp_path, monkeypatch):
    capture = fake_claude(tmp_path, monkeypatch)
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN")
    proxy = FakeJudgeProxy()
    records = []
    with pytest.raises(JudgeUnavailableError, match="subscription token is not configured"):
        await score(evaluation_sink=records.append, proxy_url=proxy.base_url,
                    transport=proxy.transport)
    assert not capture.exists() and proxy.calls == []
    record, = records
    assert record.status == "unavailable"
    assert (record.route, record.backend) == ("subscription", BACKEND)


async def test_the_activity_heartbeats_while_claude_scores(tmp_path, monkeypatch):
    fake_claude(tmp_path, monkeypatch, extra_script="import time\ntime.sleep(1.5)\n")
    environment = ActivityEnvironment()
    heartbeats = []
    environment.on_heartbeat = lambda *details: heartbeats.append(details)
    persona = await environment.run(resolve_persona, ResolvePersonaInput("judge"))
    result = await environment.run(judge_activity, RunJudgeInput(
        criteria=CRITERIA, diff_text=DIFF, proxy_url="", virtual_key="",
        model_alias=persona.model_alias, route=persona.route, backend=BACKEND,
        reasoning_effort=persona.reasoning_effort, timeout_s=persona.timeout_s,
        scoring_job_id="activity-job", invocation_id="activity-invocation",
        tested_revision="activity-revision",
    ))
    assert result.outcome.value == "PASS"
    assert heartbeats and all(row == ("subscription-scoring",) for row in heartbeats)
    record, = read_scoring_evaluations(tmp_path / "scoring.db")
    assert (record.backend, record.model_alias, record.reasoning_effort) == (
        BACKEND, MODEL, "high",
    )


async def test_a_complete_result_passes_and_records_usage_without_cost(tmp_path, monkeypatch):
    fake_claude(tmp_path, monkeypatch)
    records = []
    result = await score(evaluation_sink=records.append, tested_revision="exact-tree",
                         scoring_job_id="job", invocation_id="invocation")
    assert result.outcome.value == "PASS"
    record, = records
    assert (record.route, record.backend, record.model_alias, record.reasoning_effort) == (
        "subscription", BACKEND, MODEL, "high",
    )
    assert (record.tested_revision, record.criteria_fingerprint, record.invocation_id) == (
        "exact-tree", CRITERIA.source_sha256, "invocation",
    )
    assert record.status == "valid"
    delivery, = record.deliveries
    assert delivery.response_id == "synthetic-scoring-session"
    assert (record.prompt_tokens, record.completion_tokens, record.cached_input_tokens,
            record.usage_status) == (150, 40, 30, "partial")
    assert "7.654321" not in repr(record)
    assert "total_cost_usd" not in repr(record)


@pytest.mark.parametrize("counter", (
    "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens",
))
@pytest.mark.parametrize("value", (None, True, -1, 1.5, "12"))
async def test_unsupported_usage_counts_stay_unknown(counter, value, tmp_path, monkeypatch):
    document = success_document()
    if value is None:
        del document["usage"][counter]
    else:
        document["usage"][counter] = value
    fake_claude(tmp_path, monkeypatch, document=document)
    records = []
    assert (await score(evaluation_sink=records.append)).outcome.value == "PASS"
    record, = records
    assert record.prompt_tokens == (150 if counter == "output_tokens" else None)
    assert record.completion_tokens == (None if counter == "output_tokens" else 40)
    assert record.cached_input_tokens == (None if counter == "cache_read_input_tokens" else 30)
    assert record.usage_status == "unknown"


@pytest.mark.parametrize("usage", (None, [], {}, "synthetic-unknown"))
async def test_absent_usage_stays_unknown(usage, tmp_path, monkeypatch):
    document = success_document(usage=usage)
    if usage is None:
        del document["usage"]
    fake_claude(tmp_path, monkeypatch, document=document)
    records = []
    assert (await score(evaluation_sink=records.append)).outcome.value == "PASS"
    record, = records
    assert (record.prompt_tokens, record.completion_tokens, record.cached_input_tokens,
            record.usage_status) == (None, None, None, "unknown")


@pytest.mark.parametrize("fault", (
    "not-json", "two-objects", "array", "scalar", "type", "missing-type", "subtype",
    "missing-subtype", "is-error", "missing-is-error", "numeric-is-error", "turns",
    "missing-turns", "boolean-turns", "float-turns", "denials", "missing-denials",
    "null-denials", "missing-result", "non-string-result", "missing-session",
    "empty-session", "non-string-session", "nonzero-exit",
))
async def test_any_other_result_is_unavailable_and_echoes_nothing(fault, tmp_path, monkeypatch):
    sensitive = "synthetic-sensitive-text"
    document = success_document(result=sensitive)
    changes = {
        "type": ("type", "other"), "subtype": ("subtype", "other"),
        "is-error": ("is_error", True), "numeric-is-error": ("is_error", 0),
        "turns": ("num_turns", 2), "boolean-turns": ("num_turns", True),
        "float-turns": ("num_turns", 1.0), "denials": ("permission_denials", [sensitive]),
        "null-denials": ("permission_denials", None), "non-string-result": ("result", {}),
        "empty-session": ("session_id", ""), "non-string-session": ("session_id", 1),
    }
    missing = {"missing-type": "type", "missing-subtype": "subtype",
               "missing-is-error": "is_error", "missing-turns": "num_turns",
               "missing-denials": "permission_denials", "missing-result": "result",
               "missing-session": "session_id"}
    if fault in changes:
        name, value = changes[fault]
        document[name] = value
    if fault in missing:
        del document[missing[fault]]
    raw = {"not-json": sensitive, "two-objects": json.dumps(document) * 2,
           "array": json.dumps([document]), "scalar": json.dumps(sensitive)}.get(fault)
    fake_claude(tmp_path, monkeypatch, document=document, raw=raw,
                exit_code=1 if fault == "nonzero-exit" else 0,
                extra_script=f"print({sensitive!r}, file=sys.stderr)\n")
    records = []
    with pytest.raises(JudgeUnavailableError) as failure:
        await score(evaluation_sink=records.append)
    record, = records
    assert record.status == "unavailable"
    assert (record.route, record.backend) == ("subscription", BACKEND)
    assert sensitive not in str(failure.value) + repr(records)


@pytest.mark.parametrize("content", (
    "", "not JSON", verdict_json(scenarios=()),
    verdict_json(verdict="pass", scenarios=(("US1-S1", False),)),
), ids=("empty", "not-json", "no-scenarios", "contradictory"))
async def test_the_shared_parser_still_owes_every_scenario(content, tmp_path, monkeypatch):
    fake_claude(tmp_path, monkeypatch, document=success_document(result=content))
    records = []
    if '"US1-S1"' in content:
        result = await score(evaluation_sink=records.append)
        assert result.outcome.value == "RETRY"
        expected = "valid"
    else:
        # `score` leaves no re-ask, so a reply nobody can read is a judge that
        # did not score (D-130). It answered, so the fallback must not start.
        with pytest.raises(JudgeUnavailableError) as failure:
            await score(evaluation_sink=records.append)
        assert not failure.value.outage
        expected = "parse_error"
    record, = records
    assert record.status == expected


@pytest.mark.parametrize("fault", ("timeout", "stdout", "stderr"))
async def test_timeout_and_oversized_output_are_unavailable(fault, tmp_path, monkeypatch):
    script = ("import time\ntime.sleep(60)\n" if fault == "timeout" else
              f"sys.{fault}.write('x' * (2 * 1024 * 1024 + 1))\nsys.{fault}.flush()\n")
    capture = fake_claude(tmp_path, monkeypatch, extra_script=script)
    records = []
    with pytest.raises(JudgeUnavailableError, match=(
        "declared timeout" if fault == "timeout" else "output reached its declared limit"
    )):
        await score(timeout=0.5 if fault == "timeout" else 10, evaluation_sink=records.append)
    record, = records
    assert record.status == "unavailable"
    assert not Path(json.loads(capture.read_text())["cwd"]).exists()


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
    capture = fake_claude(tmp_path, monkeypatch, extra_script=extra)
    task = asyncio.create_task(score(timeout=0.5 if finish == "timeout" else 10))
    if finish == "cancel":
        async with asyncio.timeout(5):
            while not child_file.exists():
                await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    elif finish == "timeout":
        with pytest.raises(JudgeUnavailableError, match="declared timeout"):
            await task
    else:
        assert (await task).outcome.value == "PASS"
    assert not Path(json.loads(capture.read_text())["cwd"]).exists()
    child = int(child_file.read_text())
    async with asyncio.timeout(3):
        while True:
            try:
                if Path(f"/proc/{child}/stat").read_text().split(")", 1)[1].split()[0] == "Z":
                    break
            except (FileNotFoundError, ProcessLookupError):
                break
            await asyncio.sleep(0.01)


@pytest.mark.parametrize("changes", ({"virtual_key": "synthetic-key"}, {"route": "gateway"}))
async def test_run_judge_refuses_a_key_or_the_gateway_route(changes, tmp_path, monkeypatch):
    capture = fake_claude(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="subscription judge refuses gateway credentials or route"):
        await score(**changes)
    assert not capture.exists()


async def test_an_epic_scores_with_the_claude_judge_on_a_private_target(
    env, tmp_path, monkeypatch,
):
    fake_claude(tmp_path, monkeypatch)
    world = SubscriptionWorld({"us1": [scored(judge_pass())]}, client=env.client,
                              scenarios=True, delivered=False)
    world.onboard_profile = replace(world.onboard_profile, visibility="PRIVATE")
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True,
                           config=VerificationConfig(max_attempts=1, debugger_cycles=0))
    assert status.nodes["us1"].state == NodeState.PASSED
    request, = world.judge_requests
    assert request.virtual_key == ""
    assert (request.backend, request.route, request.model_alias,
            request.reasoning_effort, request.timeout_s) == (
        BACKEND, "subscription", MODEL, "high", 60,
    )
    journal = tmp_path / "scoring.db"
    launch, = read_launches(journal)
    evaluation, = read_scoring_evaluations(journal)
    assert launch.actual_rung.runner == evaluation.backend == BACKEND
    assert launch.actual_rung.route == evaluation.route == "subscription"
    assert launch.invocation_id == evaluation.invocation_id == request.invocation_id
    assert evaluation.tested_revision == request.tested_revision
    assert evaluation.criteria_fingerprint == request.criteria.source_sha256
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())

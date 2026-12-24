"""315 US1: the scored persona owns the key, including overrides and fallback."""

from dataclasses import replace

import httpx
import pytest
import yaml
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment
from temporalio.worker import Replayer

from factory.activities import usage_activities, verify_activities
from factory.activities.agent_activities import ResolvePersonaInput
from factory.activities.usage_activities import IssueKeyInput, issue_attempt_key
from factory.activities.verify_activities import RunJudgeInput, run_judge
from factory.usage.litellm_client import LiteLLMClient
from factory.verify import judge
from factory.verify.judge_transport import JudgeUnavailableError
from factory.verify.models import JudgeOutcome, VerificationConfig
from factory.workgraph.models import NodeState, ResolvedPersona
from factory.workgraph.workflow import EpicWorkflow
from tests.conftest import FakeLiteLLM
from tests.judge_proxy import FakeJudgeProxy, verdict_json
from tests.test_288_us1_claude_code_judges_on_the_subscription import fake_claude
from tests.test_288_us3_a_subscription_judge_falls_back_loudly import unavailable_scorer
from tests.test_codex_judge import CRITERIA, fake_codex
from tests.test_interpreter import env, judge_keys, judge_pass, one_node, run_epic, scored
from tests.test_subscription_judge_workflow import SubscriptionWorld


GATEWAY = "synthetic-gateway-judge"
FALLBACK = "synthetic-fallback-judge"
CONFIG = VerificationConfig(max_attempts=1, debugger_cycles=0)


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(tmp_path / "personas.yaml"))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(tmp_path / "scoring.db"))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))


@pytest.fixture
def proxies(monkeypatch):
    return wire_proxies(monkeypatch)


def wire_proxies(monkeypatch):
    keys = FakeLiteLLM()
    scorer = FakeJudgeProxy()
    scorer.reply(verdict_json(scenarios=(("US1-S1", True),)))
    monkeypatch.setenv("LITELLM_MASTER_KEY", keys.master_key)
    monkeypatch.setenv("LITELLM_PROXY_URL", keys.base_url)
    monkeypatch.setattr(
        usage_activities, "open_client",
        lambda: LiteLLMClient.from_env(transport=keys.transport),
    )
    # The fake publishes a spend row at once, so a teardown has no batch to wait for.
    monkeypatch.setattr(usage_activities, "FINAL_READ_DELAYS", (0, 0))
    monkeypatch.setattr(verify_activities, "judge_transport", lambda: scorer.transport)
    monkeypatch.setattr(verify_activities, "JUDGE_RETRY_BACKOFF_S", 0.0)
    return keys, scorer


def entry(agent="claude-code", *, subscription=False, fallback=None):
    declaration = dict(
        agent=agent,
        model=("synthetic-sol" if agent == "codex" else "synthetic-claude")
        if subscription else GATEWAY,
        fallback=fallback, write_scope="read", needs_worktree=False, timeout=60,
    )
    if subscription:
        declaration.update(route="subscription", reasoning_effort="high")
    return declaration


def registries(tmp_path, shared, target_judge):
    """Keep both declarations beside the test registry, keyed by target name."""
    (tmp_path / "personas.yaml").write_text(yaml.safe_dump({"judge": shared}))
    target = tmp_path / "target"
    target.mkdir()
    overrides = tmp_path / "personas.d"
    overrides.mkdir()
    (overrides / f"{target.name}.yaml").write_text(
        yaml.safe_dump({"judge": target_judge}),
    )
    return replace(one_node(), target_repo=str(target))


class ResolvedJudgeWorld(SubscriptionWorld):
    """Freeze the epic's judge; keep its real key, scoring and teardown calls."""

    def __init__(self, *args, frozen, scorer_proxy, **kwargs):
        super().__init__(*args, **kwargs)
        self.frozen = ResolvedPersona(
            persona="judge", agent=frozen["agent"], route=frozen.get("route", ""),
            model_alias=frozen["model"],
            models=[model for model in (frozen["model"], frozen["fallback"]) if model],
            timeout_s=frozen["timeout"], reasoning_effort=frozen.get("reasoning_effort"),
            write_scope=frozen["write_scope"], needs_worktree=frozen["needs_worktree"],
        )
        self.scorer_proxy = scorer_proxy
        self.judge_leases = []

    def activities(self):
        original = {activity._Definition.must_from_callable(fn).name: fn
                    for fn in super().activities()}

        @activity.defn(name="resolve_persona")
        async def resolve(request: ResolvePersonaInput):
            if request.persona == "judge":
                return self.frozen
            return await original["resolve_persona"](request)

        @activity.defn(name="issue_attempt_key")
        async def issue(request: IssueKeyInput):
            if request.persona != "judge":
                return await original["issue_attempt_key"](request)
            self.key_requests.append(request)
            lease = await issue_attempt_key(request)
            self.judge_leases.append(lease)
            if lease.key:
                # The scorer accepts only the credential the key proxy minted.
                self.scorer_proxy.virtual_key = lease.key
            return lease

        return list(dict(original, resolve_persona=resolve, issue_attempt_key=issue).values())


def world_for(env, frozen, scorer):
    return ResolvedJudgeWorld(
        {"us1": [scored(judge_pass())]}, client=env.client, scenarios=True,
        delivered=False, frozen=frozen, scorer_proxy=scorer,
    )


async def test_gateway_override_mints_its_key_and_scores_with_it_then_replays(
    env, tmp_path, proxies,
):
    """US1-S1: the shared subscription route cannot deprive this judge of a key."""
    keys, scorer = proxies
    frozen = entry()  # No route: claude-code derives gateway.
    graph = registries(tmp_path, entry(subscription=True), frozen)
    world = world_for(env, frozen, scorer)
    status = await run_epic(
        env, world, graph=graph, proxy_url=scorer.base_url,
        halt_after_pass=True, config=CONFIG,
    )

    request, = judge_keys(world)
    assert (request.agent, request.route, request.models) == (
        "claude-code", "gateway", [GATEWAY],
    )
    lease, = world.judge_leases
    assert lease.key
    minted, = keys.calls_to("/key/generate")
    assert minted.body["models"] == [GATEWAY]
    sent, = scorer.calls
    assert sent.headers["authorization"] == f"Bearer {lease.key}"
    assert world.judge_requests[0].virtual_key == lease.key
    assert status.nodes["us1"].state == NodeState.PASSED
    result, = world.records
    assert result.judge.outcome == JudgeOutcome.PASS
    assert result.judge.model_alias == GATEWAY
    assert not result.judge_unavailable
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())


@pytest.mark.parametrize("agent", ("codex", "claude-code"))
async def test_subscription_override_uses_its_backend_without_minting_a_key(
    env, tmp_path, monkeypatch, agent,
):
    """US1-S2: neither subscription backend inherits the shared gateway route."""
    (fake_codex if agent == "codex" else fake_claude)(tmp_path, monkeypatch)
    # The CLI stubs set synthetic parent credentials; restore the fake proxy's.
    keys, scorer = wire_proxies(monkeypatch)
    frozen = entry(agent, subscription=True)
    graph = registries(tmp_path, entry(), frozen)
    world = world_for(env, frozen, scorer)
    status = await run_epic(
        env, world, graph=graph, proxy_url=scorer.base_url,
        halt_after_pass=True, config=CONFIG,
    )

    request, = judge_keys(world)
    assert (request.agent, request.route, request.models) == (
        agent, "subscription", [frozen["model"]],
    )
    lease, = world.judge_leases
    assert lease.key == ""
    assert not keys.calls_to("/key/generate")
    scoring, = world.judge_requests
    expected = "codex-subscription" if agent == "codex" else "claude-code-subscription"
    assert (scoring.backend, scoring.route, scoring.virtual_key) == (expected, "subscription", "")
    assert not scorer.calls
    assert status.nodes["us1"].state == NodeState.PASSED
    assert world.records[0].judge.outcome == JudgeOutcome.PASS


async def test_subscription_outage_mints_a_key_only_for_the_gateway_fallback(
    env, tmp_path, monkeypatch,
):
    """US1-S3: fallback remains a separate gateway job with one allowed alias."""
    unavailable_scorer(tmp_path, monkeypatch, "claude-code")
    keys, scorer = wire_proxies(monkeypatch)
    frozen = entry(subscription=True, fallback=FALLBACK)
    graph = registries(tmp_path, frozen, frozen)
    world = world_for(env, frozen, scorer)
    status = await run_epic(
        env, world, graph=graph, proxy_url=scorer.base_url,
        halt_after_pass=True, config=CONFIG,
    )

    first, fallback = judge_keys(world)
    assert (first.route, first.models) == ("subscription", [frozen["model"], FALLBACK])
    assert (fallback.agent, fallback.route, fallback.models) == (
        "claude-code", "gateway", [FALLBACK],
    )
    subscription_lease, fallback_lease = world.judge_leases
    assert subscription_lease.key == ""
    assert fallback_lease.key
    minted, = keys.calls_to("/key/generate")
    assert minted.body["models"] == [FALLBACK]
    subscription, gateway = world.judge_requests
    assert subscription.backend == "claude-code-subscription"
    assert gateway.virtual_key == fallback_lease.key
    assert (gateway.backend, gateway.model_alias) == ("litellm-chat-completions", FALLBACK)
    assert scorer.last.headers["authorization"] == f"Bearer {fallback_lease.key}"
    assert status.nodes["us1"].state == NodeState.PASSED
    assert world.records[0].judge.outcome == JudgeOutcome.PASS


async def test_legacy_key_request_reads_the_targets_registry_then_the_shared_default(
    tmp_path, monkeypatch, proxies,
):
    """US1-S4: absent route fields resolve against the declared target."""
    # This legacy payload omits routing, so explicitly own its registry here.
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(tmp_path / "personas.yaml"))
    keys, _ = proxies
    graph = registries(tmp_path, entry(subscription=True), entry())
    request = IssueKeyInput(
        node_id="us1", epic_id="epic-315", attempt=1, persona="judge",
        spec_ref="315:US1", models=[GATEWAY], target=graph.target_repo,
    )
    target_lease = await issue_attempt_key(request)
    assert target_lease.key
    assert len(keys.calls_to("/key/generate")) == 1

    shared_lease = await issue_attempt_key(replace(request, target=""))
    assert shared_lease.key == ""
    assert len(keys.calls_to("/key/generate")) == 1


@pytest.mark.parametrize("virtual_key", ("", "  "), ids=("empty", "blank"))
async def test_gateway_without_a_key_refuses_permanently_before_http(
    tmp_path, monkeypatch, virtual_key,
):
    """US1-S5: missing credentials are recorded once and never retried."""
    requests = []

    def record(request):
        requests.append(request)
        return httpx.Response(503)

    transport = httpx.MockTransport(record)
    evaluations = []
    request = RunJudgeInput(
        criteria=CRITERIA, diff_text="diff", proxy_url="http://judge.test",
        virtual_key=virtual_key, model_alias=GATEWAY,
        backend="litellm-chat-completions", route="gateway",
    )
    with pytest.raises(JudgeUnavailableError, match="no key") as error:
        await judge.run_judge(
            request.criteria, request.diff_text, proxy_url=request.proxy_url,
            virtual_key=request.virtual_key, model_alias=request.model_alias,
            backend=request.backend, route=request.route, transport=transport,
            evaluation_sink=evaluations.append, retry_backoff_s=0,
        )
    assert error.value.permanent
    assert requests == []
    evaluation, = evaluations
    assert evaluation.status == "unavailable"
    assert "no key" in evaluation.feedback

    monkeypatch.setattr(verify_activities, "judge_transport", lambda: transport)
    monkeypatch.setattr(verify_activities, "JUDGE_RETRY_BACKOFF_S", 0.0)
    with pytest.raises(ApplicationError, match="no key") as activity_error:
        await ActivityEnvironment().run(run_judge, request)
    assert activity_error.value.type == "JUDGE_UNAVAILABLE"
    assert activity_error.value.non_retryable
    assert requests == []

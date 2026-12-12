"""288 US2: subscription scoring is independent of target visibility."""

from dataclasses import replace

import pytest
import yaml
from temporalio.worker import Replayer

from factory.attestation import read_scoring_evaluations
from factory.verify.models import OverallVerdict, VerificationConfig
from factory.workgraph.models import EpicState, NodeState
from factory.workgraph.workflow import EpicWorkflow
from tests.test_288_us1_claude_code_judges_on_the_subscription import fake_claude
from tests.test_codex_judge import fake_codex
from tests.test_interpreter import env, judge_pass, one_node, run_epic, scored
from tests.test_subscription_judge_workflow import SubscriptionWorld


@pytest.mark.parametrize(
    "agent,model,backend,stub",
    (
        ("codex", "synthetic-sol", "codex-subscription", fake_codex),
        ("claude-code", "synthetic-claude", "claude-code-subscription", fake_claude),
    ),
    ids=("codex", "claude-code"),
)
@pytest.mark.parametrize("visibility", ("PUBLIC", "INTERNAL", "PRIVATE", ""),
                         ids=("public", "internal", "private", "unreported"))
async def test_a_subscription_judge_scores_any_target(
    env, tmp_path, monkeypatch, agent, model, backend, stub, visibility,
):
    stub(tmp_path, monkeypatch)
    registry = tmp_path / "personas.yaml"
    registry.write_text(yaml.safe_dump({"judge": dict(
        agent=agent, route="subscription", model=model, fallback=None,
        reasoning_effort="high", timeout=60, write_scope="read", needs_worktree=False,
    )}))
    journal = tmp_path / "scoring.db"
    monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(registry))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setenv("ERGANE_LEDGER_PATH", str(tmp_path / "usage.db"))
    world = SubscriptionWorld({"us1": [scored(judge_pass())]}, client=env.client,
                              scenarios=True, delivered=False)
    world.onboard_profile = replace(world.onboard_profile, visibility=visibility)

    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True,
                           config=VerificationConfig(max_attempts=1, debugger_cycles=0))

    assert status.epic_state == EpicState.COMPLETED
    assert status.nodes["us1"].state == NodeState.PASSED
    record, = world.records
    assert record.verdict == OverallVerdict.PASS and not record.judge_unavailable
    request, = world.judge_requests
    assert request.virtual_key == ""
    assert (request.backend, request.route, request.model_alias) == (
        backend, "subscription", model,
    )
    evaluation, = read_scoring_evaluations(journal)
    assert (evaluation.backend, evaluation.route, evaluation.status) == (
        backend, "subscription", "valid",
    )
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())

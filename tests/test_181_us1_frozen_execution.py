"""US1: the workflow freezes source provenance before it dispatches."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from factory.activities.verify_activities import SnapshotCriteriaInput, snapshot_criteria
from factory.usage.models import Termination
from factory.workgraph import worktree as worktrees
from factory.workgraph.models import NodeState
from factory.workgraph.workflow import EpicInput, EpicWorkflow

from factory.activities.agent_activities import (
    SPEC_REVISION_PROOF_FAILED,
    PrepareWorktreeInput,
    ProveSpecRevisionInput,
    prepare_worktree,
    prove_spec_revision,
)
from factory.workgraph.worktree import PreparedWorktree
from factory.activities.usage_activities import (
    ERGANE_LEDGER_PATH_ENV,
    IssueKeyInput,
    TeardownInput,
    issue_attempt_key,
    teardown_attempt,
)
from factory.attestation import read_launches, read_scoring_evaluations
from factory.usage.litellm_client import LiteLLMClient
from factory.verify.judge import JudgeOutcome
from tests.conftest import FakeLiteLLM
from tests.judge_proxy import FakeJudgeProxy, verdict_json
from tests.test_attestation_identity import identity_input
from tests.test_interpreter import (
    KILL_SIGNAL,
    QUESTION_BODY,
    ScriptedWorld,
    all_passing,
    judge_pass,
    make_graph,
    make_node,
    one_node,
    passing,
    questioning,
    run_epic,
    scored,
    scored_world,
)
from tests.test_usage_activities import issue_input
from tests.test_usage_activities import ledger_rows
from tests.target_repo import build_target_repo, git

REPLAY_032_FIXTURES = Path(__file__).parent / "fixtures" / "replay-032"

EPIC = "181-frozen-execution"
NODE = "us1"
FEATURE = "181-frozen-execution"
SPEC_PATH = f"specs/{FEATURE}/spec.md"
SPEC_BYTES = (
    b"# Frozen execution\n\n"
    b"## User Story 1 - Freeze execution (Priority: P1)\n\n"
    b"The execution records its frozen revision.\n\n"
    b"**Acceptance Scenarios**\n\n"
    b"1. **Given** exact criteria bytes **When** the dispatch is prepared "
    b"**Then** the pinned revision contains them (US1-S1)\n"
    b"\n## Functional Requirements\n\n"
    b"- **FR-001**: The launch MUST record the pinned revision containing the exact criteria bytes.\n"
)
FINGERPRINT = hashlib.sha256(SPEC_BYTES).hexdigest()


def criteria(source_path: str = SPEC_PATH, fingerprint: str = FINGERPRINT):
    from factory.verify.models import CriteriaSet, Requirement

    from factory.verify.models import Scenario

    return CriteriaSet(
        feature=FEATURE,
        spec_ref=f"{FEATURE}:US1",
        requirements=[Requirement(
            key="US1",
            kind="STORY",
            title="Freeze execution",
            priority="P1",
            body="Exact bytes.",
            scenarios=[Scenario("US1-S1", ["Then the recorded revision contains it"], "Given exact bytes.")],
        )],
        source_path=source_path,
        source_sha256=fingerprint,
        snapshotted_at="2026-09-14T00:00:00Z",
    )


async def prepare(repo: Path, *, factory_root: Path) -> PreparedWorktree:
    env = ActivityEnvironment()
    return await env.run(
        prepare_worktree,
        PrepareWorktreeInput(
            epic_id=EPIC,
            node_id=NODE,
            target_repo=str(repo),
        ),
    )


async def prove(prepared: PreparedWorktree, **overrides):
    env = ActivityEnvironment()
    fields = {"criteria": criteria(), "prepared": prepared}
    fields.update(overrides)
    from factory.activities.agent_activities import ProveSpecRevisionInput
    return await env.run(prove_spec_revision, ProveSpecRevisionInput(**fields))


async def test_absolute_snapshot_path_is_proved_relative_to_the_target_repo(
    repo: Path, factory_root: Path,
) -> None:
    prepared = await prepare(repo, factory_root=factory_root)
    absolute = repo / SPEC_PATH

    proof = await prove(
        prepared,
        criteria=criteria(source_path=str(absolute)),
        target_repo=str(repo),
    )

    assert proof.revision == git(
        repo, "rev-parse", f"{prepared.base_ref}:{SPEC_PATH}"
    ).strip()


async def run_proof_workflow(
    repo: Path,
    factory_root: Path,
    env: Any,
    *,
    mutation: str,
):
    from tests.test_interpreter import (
        PROXY_URL,
        WORKFLOW_ID,
        ScriptedWorld,
        make_graph,
        make_node,
        passing,
    )

    script = ScriptedWorld({"us1": [passing()]}, client=env.client)
    script.prepare_results = []
    script.proof_requests = []

    @activity.defn(name="snapshot_criteria")
    async def observed_snapshot(request: SnapshotCriteriaInput):
        script._node = NODE
        script._log("snapshot_criteria", NODE)
        script.criteria_requests.append(request)
        return await snapshot_criteria(request)

    @activity.defn(name="prepare_worktree")
    async def observed_prepare(request: PrepareWorktreeInput):
        script._log("prepare_worktree", request.node_id)
        script.prepare_requests.append(request)
        prepared = worktrees.ensure(
            request.target_repo,
            request.epic_id,
            request.node_id,
            factory_root=factory_root,
        )
        script.prepare_results.append(prepared)
        if mutation:
            spec = Path(prepared.path) / SPEC_PATH
            if mutation == "absent":
                spec.unlink()
            elif mutation == "dirty":
                spec.write_bytes(b"dirty\n")
            elif mutation == "untracked":
                spec.unlink()
                git(Path(prepared.path), "rm", "--quiet", "--cached", SPEC_PATH)
            else:
                spec.write_bytes(b"mismatched\n")
        return prepared

    @activity.defn(name="prove_spec_revision")
    async def observed_prove(request: ProveSpecRevisionInput):
        script.proof_requests.append(request)
        return await prove_spec_revision(request)

    real = {
        name
        for name in ("snapshot_criteria", "prepare_worktree", "prove_spec_revision")
    }
    activities = [
        candidate
        for candidate in script.activities()
        if activity._Definition.must_from_callable(candidate).name not in real
    ] + [observed_snapshot, observed_prepare, observed_prove]

    async with Worker(
        env.client,
        task_queue="workgraph",
        workflows=[EpicWorkflow],
        activities=activities,
        workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        graph = make_graph(
            [make_node(NODE, "US1")],
            feature=FEATURE,
            specs_root="specs",
            target_repo=str(repo),
        )
        handle = await env.client.start_workflow(
            EpicWorkflow.run,
            EpicInput(graph=graph, proxy_url=PROXY_URL),
            id=f"{WORKFLOW_ID}-{mutation}",
            task_queue="workgraph",
        )
        status = await handle.result()
    return script, status


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    target = build_target_repo(tmp_path / "target")
    spec = target / SPEC_PATH
    spec.parent.mkdir(parents=True, exist_ok=True)
    spec.write_bytes(SPEC_BYTES)
    git(target, "add", SPEC_PATH)
    git(target, "commit", "--quiet", "-m", "add dispatch spec")
    return target


@pytest.fixture
def factory_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / ".ergane"
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    return root


@pytest.fixture
async def workflow_env():
    from temporalio.testing import WorkflowEnvironment

    env = await WorkflowEnvironment.start_time_skipping()
    yield env
    await env.shutdown()


async def test_matching_bytes_are_proven_at_the_pinned_revision(repo, factory_root):
    prepared = await prepare(repo, factory_root=factory_root)
    worktree = Path(prepared.path)
    proof = await prove(prepared)

    assert len(proof.revision) == 40
    assert proof.spec_fingerprint == FINGERPRINT
    blob = git(repo, "rev-parse", f"{prepared.base_ref}:{SPEC_PATH}").strip()
    assert proof.revision == blob
    commit = git(repo, "rev-parse", prepared.base_ref).strip()
    assert len(commit) == 40
    assert Path(worktree / SPEC_PATH).read_bytes() == SPEC_BYTES


@pytest.mark.parametrize(
    "mutation",
    [
        "absent",
        "dirty",
        "untracked",
        "mismatch",
    ],
)
async def test_source_drift_or_absence_refuses_before_issuance(repo, factory_root, mutation):
    prepared = await prepare(repo, factory_root=factory_root)
    worktree = Path(prepared.path)
    spec = worktree / SPEC_PATH
    if mutation == "absent":
        spec.unlink()
    elif mutation == "dirty":
        spec.write_bytes(b"dirty\n")
    elif mutation == "untracked":
        spec.unlink()
        git(worktree, "rm", "--quiet", "--cached", SPEC_PATH)
    else:
        spec.write_bytes(b"mismatched\n")

    with pytest.raises(ApplicationError) as raised:
        await prove(prepared)
    assert SPEC_PATH in str(raised.value)
    assert raised.value.type == SPEC_REVISION_PROOF_FAILED


@pytest.mark.parametrize("mutation", ["", "absent", "dirty", "untracked", "mismatch"])
async def test_real_workflow_proves_source_before_issuing_a_key(
    repo, factory_root, workflow_env, monkeypatch: pytest.MonkeyPatch, mutation
):
    monkeypatch.chdir(repo)
    script, status = await run_proof_workflow(
        repo,
        factory_root,
        workflow_env,
        mutation=mutation,
    )

    assert script.criteria_requests
    if not mutation:
        expected_blob = git(repo, "rev-parse", f"{script.prepare_results[0].base_ref}:{SPEC_PATH}").strip()
        assert status.epic_state.value == "COMPLETED"
        assert script.key_requests[0].spec_revision == expected_blob
        assert script.key_requests[0].spec_revision != SPEC_PATH
    else:
        assert status.nodes[NODE].state == NodeState.KILLED
        assert script.key_requests == []


@pytest.fixture
def judge_stores(
    tmp_path: Path,
    litellm_env: FakeLiteLLM,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Path, Path, FakeLiteLLM]:
    ledger = tmp_path / "ledger.db"
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv(ERGANE_LEDGER_PATH_ENV, str(ledger))
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))
    monkeypatch.setattr(
        "factory.activities.usage_activities.open_client",
        lambda: LiteLLMClient.from_env(transport=litellm_env.transport),
    )
    return ledger, journal, litellm_env


async def test_real_judge_launch_and_evaluations_share_the_http_boundary(
    judge_stores,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, journal, _ = judge_stores
    invocation = "workflow-run:judge:1"
    scoring_job = "workflow-run:score:1"
    revision = "a" * 40
    fingerprint = FINGERPRINT
    request = issue_input(
        epic_id=EPIC,
        node_id=NODE,
        attempt=1,
        persona="judge",
        spec_ref=f"{FEATURE}:US1",
        models=["fake-provider/judge-tier"],
        target="example/target",
        spec_revision=revision,
        spec_fingerprint=fingerprint,
        epic_workflow_id="workflow-run",
        epic_run_id="run",
        invocation_id=invocation,
        launch_ordinal=1,
        ladder_ordinal=2,
        scoring_job_id=scoring_job,
        transition_reason="judge",
        agent="",
        route="gateway",
        scoring_backend="litellm-chat-completions",
    )
    lease = await ActivityEnvironment().run(issue_attempt_key, request)

    scoring_proxy = FakeJudgeProxy(virtual_key=lease.key)
    scoring_proxy.reply(verdict_json(scenarios=(("US1-S1", True),)))
    monkeypatch.setattr(
        "factory.activities.verify_activities.judge_transport",
        lambda: scoring_proxy.transport,
    )
    monkeypatch.setattr("factory.activities.verify_activities.JUDGE_RETRY_BACKOFF_S", 0)
    from factory.activities.verify_activities import RunJudgeInput, run_judge

    verdict = await ActivityEnvironment().run(
        run_judge,
        RunJudgeInput(
            criteria=criteria(),
            diff_text="diff",
            virtual_key=lease.key,
            proxy_url=scoring_proxy.base_url,
            model_alias="fake-provider/judge-tier",
            max_judge_retries=1,
            scoring_job_id=scoring_job,
            invocation_id=invocation,
            tested_revision=revision,
            key_alias=lease.key_alias,
            route="gateway",
            backend="litellm-chat-completions",
        ),
    )

    assert verdict.outcome == JudgeOutcome.PASS
    [launch] = read_launches(journal)
    [evaluation] = read_scoring_evaluations(journal)
    assert launch.invocation_id == evaluation.invocation_id == invocation
    assert launch.scoring_job_id == evaluation.scoring_job_id == scoring_job
    assert launch.actual_rung.runner == evaluation.backend == "litellm-chat-completions"
    assert launch.actual_rung.route == evaluation.route == "gateway"
    assert launch.key_alias == evaluation.key_alias == lease.key_alias
    assert evaluation.tested_revision == revision
    assert evaluation.scoring_call_ordinal == 1
    assert [call.path for call in scoring_proxy.calls] == ["/chat/completions"]


async def test_a_redelivered_teardown_advances_one_launch_once(judge_stores) -> None:
    ledger, journal, proxy = judge_stores
    environment = ActivityEnvironment()
    lease = await environment.run(issue_attempt_key, identity_input())
    proxy.add_spend_row(lease.key, prompt_tokens=3, completion_tokens=2, spend=0.02)
    request = TeardownInput(
        lease=lease,
        termination=Termination.AGENT_ERROR,
        launch_outcome="agent_error",
        launch_reason="attempt one failed",
    )
    first = await environment.run(teardown_attempt, request)
    second = await environment.run(teardown_attempt, request)

    assert second.id == first.id
    [launch] = read_launches(journal)
    assert (launch.outcome, launch.outcome_reason) == ("agent_error", "attempt one failed")
    assert len(ledger_rows(ledger)) == 1
    assert len(proxy.calls_to("/key/generate")) == 1
    assert len(proxy.rows_for(lease.key)) == 1


async def test_old_payloads_decode_without_new_181_fields() -> None:
    from factory.activities.agent_activities import ResolvedPersona
    from factory.activities.verify_activities import RunJudgeInput
    from tests.test_temporal_payload_shape import decode_as, payload_missing

    key = issue_input(
        persona="judge",
        route="gateway",
        scoring_backend="litellm-chat-completions",
    )
    persona = ResolvedPersona(
        persona="judge",
        model_alias="judge-model",
        models=["judge-model"],
        agent="",
        route="gateway",
    )
    judge = RunJudgeInput(
        criteria=criteria(),
        diff_text="diff",
        virtual_key="virtual-key",
        proxy_url="http://litellm.test",
        model_alias="judge-model",
        route="gateway",
        backend="litellm-chat-completions",
    )

    old_key = decode_as(payload_missing(key, "scoring_backend"), IssueKeyInput)
    old_persona = decode_as(payload_missing(persona, "route"), ResolvedPersona)
    old_judge = decode_as(
        payload_missing(judge, "route", "backend"), RunJudgeInput
    )

    assert (old_key.scoring_backend, old_persona.route) == ("", "")
    assert (old_judge.route, old_judge.backend) == ("gateway", "litellm-chat-completions")


async def test_an_old_history_replays_without_a_new_git_or_registry_lookup() -> None:
    from temporalio.worker import Replayer

    fixture_path = next(REPLAY_032_FIXTURES.glob("replay-failure-*.json"))
    from temporalio.client import WorkflowHistory

    history = WorkflowHistory.from_json("replay-032-old", fixture_path.read_text())
    scheduled = [
        event.activity_task_scheduled_event_attributes.activity_type.name
        for event in history.events
        if event.HasField("activity_task_scheduled_event_attributes")
    ]

    assert "prove_spec_revision" not in scheduled
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)


async def test_ordinary_builder_and_judge_endings_reach_teardown(workflow_env) -> None:
    script = scored_world(scored(judge_pass()), client=workflow_env.client)
    await run_epic(workflow_env, script, graph=one_node())

    builder = next(
        request
        for request in script.teardowns
        if request.lease.node_id == "us1"
        and request.lease.attempt == 1
        and request.lease.persona == "implementer"
    )
    assert builder.termination == Termination.COMPLETED
    assert builder.launch_outcome == "completed"
    assert builder.launch_reason is None

    judge_teardown = next(
        request for request in script.teardowns if request.lease.persona == "judge"
    )
    assert judge_teardown.launch_outcome == "completed"
    assert judge_teardown.launch_reason is None


async def test_a_question_reason_is_normalized_and_bounded(workflow_env) -> None:
    reason = "R" * 1_100
    script = questioning(workflow_env.client, body=reason)
    await run_epic(workflow_env, script, graph=one_node())

    teardown = script.teardown_for("us1", 1)
    assert teardown.termination == Termination.QUESTION
    assert teardown.launch_outcome == "question"
    assert teardown.launch_reason == reason[:1_024]


async def test_a_kill_reaches_teardown_without_an_invented_reason(workflow_env) -> None:
    script = ScriptedWorld(
        all_passing(),
        client=workflow_env.client,
        signal_during={"us1": KILL_SIGNAL},
        await_cancel=True,
    )
    await run_epic(workflow_env, script)

    teardown = script.teardown_for("us1", 1)
    assert teardown.termination == Termination.KILLED
    assert teardown.launch_outcome == "cancelled"
    assert teardown.launch_reason is None


async def test_a_timeout_ending_reaches_teardown(workflow_env) -> None:
    script = ScriptedWorld(
        {"us1": [passing(), passing()]},
        client=workflow_env.client,
        heartbeat_then_block=True,
    )
    graph = make_graph(nodes=[make_node("us1", "US1", timeout_override_s=12)])
    await run_epic(workflow_env, script, graph=graph)

    teardown = script.teardown_for("us1", 1)
    assert teardown.termination == Termination.TIMEOUT
    assert teardown.launch_outcome == "timeout"
    assert teardown.launch_reason is None


async def test_a_pre_agent_failure_keeps_the_available_reason(
    workflow_env,
    monkeypatch,
) -> None:
    from factory.activities.agent_activities import AGENT_LAUNCH_FAILED
    from factory.workgraph import workflow as workflow_module
    from factory.workgraph.models import AdapterResult

    original = workflow_module.EpicWorkflow._attempt
    reason = "runner refused before its first token"
    started: list[int] = []

    async def pre_agent_once(self, record, lease, context):
        if started:
            return await original(self, record, lease, context)
        started.append(context.attempt)
        return AdapterResult(
            termination=Termination.PRE_AGENT_FAILURE,
            transcript_path="/tmp/example-attempt",
            detail=reason,
        )

    monkeypatch.setattr(workflow_module.EpicWorkflow, "_attempt", pre_agent_once)
    script = ScriptedWorld(
        {"us1": [passing(), passing()]}, client=workflow_env.client
    )
    await run_epic(workflow_env, script, graph=one_node())

    assert started == [1]
    teardown = script.teardown_for("us1", 1)
    assert teardown.termination == Termination.PRE_AGENT_FAILURE
    assert teardown.launch_outcome == "pre_agent_failure"
    assert teardown.launch_reason == reason


async def test_a_landing_recovery_ending_reaches_its_own_launch(workflow_env) -> None:
    from tests.test_interpreter import checks_failed_snapshot

    script = ScriptedWorld({"us1": [passing()]}, client=workflow_env.client)
    script.script_landing("us1", checks_failed_snapshot(), checks_failed_snapshot())
    script.script_sync("us1", clean=True, base_ref="c0ffee")
    await run_epic(workflow_env, script, graph=one_node())

    [recovery] = [item for item in script.teardowns if item.lease.attempt == 2]
    assert recovery.lease.persona == "implementer"
    assert recovery.termination == Termination.COMPLETED
    assert recovery.launch_outcome == "completed"
    assert recovery.launch_reason is None

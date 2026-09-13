"""US1 freezes the spec revision every launch records.

These tests run the real `EpicWorkflow` with time skipping and hand only
owner-local temporary files to the activities that read the world.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
from temporalio.api.enums.v1 import EventType
from temporalio.client import WorkflowHistory
from temporalio.testing import WorkflowEnvironment
from temporalio.testing import ActivityEnvironment
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer

from factory.activities.agent_activities import (
    ProveSpecRevisionInput,
    prove_spec_revision,
)
from factory.activities import verify_activities
from factory.attestation import read_scoring_evaluations
from factory.workgraph.models import NodeState
from tests import test_interpreter
from tests.test_interpreter import (
    make_graph,
    make_node,
    passing,
    run_epic,
)
from tests.judge_proxy import FakeJudgeProxy, verdict_json


SPEC_BYTES = b"immutable spec bytes for one frozen execution\n"
FINGERPRINT = hashlib.sha256(SPEC_BYTES).hexdigest()
OLD_REPLAY_FIXTURES = sorted(
    (Path(__file__).parent / "fixtures" / "replay-032").glob(
        "replay-failure-*.json"
    )
)[:2]


@pytest.fixture
async def env():
    environment = await WorkflowEnvironment.start_time_skipping()
    yield environment
    await environment.shutdown()


def _git_repo(root: Path) -> Path:
    repository = root / "target"
    repository.mkdir(parents=True)
    repository.joinpath("specs/007-library-loans/spec.md").parent.mkdir(parents=True)
    repository.joinpath("specs/007-library-loans/spec.md").write_bytes(SPEC_BYTES)
    _run_git(repository, "init", "-b", "main")
    _run_git(repository, "config", "user.email", "test@example.invalid")
    _run_git(repository, "config", "user.name", "Test")
    _run_git(repository, "add", ".")
    _run_git(repository, "commit", "-m", "pinned spec")
    return repository


def _run_git(worktree: Path, *arguments: str) -> str:
    import subprocess

    result = subprocess.run(
        ["git", *arguments], cwd=worktree, check=True, text=True, capture_output=True
    )
    return result.stdout.strip()


def _pinned_worktree(worktree: Path, repository: Path) -> Path:
    base_ref = _run_git(repository, "rev-parse", "HEAD")
    worktree.parent.mkdir(parents=True, exist_ok=True)
    _run_git(repository, "worktree", "add", "--detach", worktree, base_ref)
    return worktree


def _teardown_outcomes(
    script: test_interpreter.ScriptedWorld,
) -> dict[str, tuple[str, str | None]]:
    return {
        teardown.lease.persona: (teardown.launch_outcome or "", teardown.launch_reason)
        for teardown in script.teardowns
    }


def _scheduled(history: Any) -> list[str]:
    return [
        event.activity_task_scheduled_event_attributes.activity_type.name
        for event in history.events
        if event.event_type == EventType.EVENT_TYPE_ACTIVITY_TASK_SCHEDULED
    ]


async def test_workflow_proves_the_pinned_base_contains_the_dispatched_spec(
    env: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The key is issued only after the base's spec object proves the snapshot."""
    root = tmp_path / "world"
    repository = _git_repo(root)
    snapshot = root / "snapshot"
    source = snapshot / "specs"
    source.joinpath("007-library-loans").mkdir(parents=True)
    source.joinpath("007-library-loans/spec.md").write_bytes(SPEC_BYTES)
    worktree = root / "worktrees" / test_interpreter.EPIC_ID / "us1"
    _pinned_worktree(worktree, repository)
    monkeypatch.setattr(test_interpreter, "WORKTREE_ROOT", str(root / "worktrees"))
    monkeypatch.setattr(test_interpreter, "SPECS_ROOT", str(snapshot / "specs"))
    original_criteria = test_interpreter.criteria_for
    monkeypatch.setattr(
        test_interpreter,
        "criteria_for",
        lambda node, scenarios=False: test_interpreter.replace(
            original_criteria(node, scenarios=scenarios),
            source_path=str(source.joinpath("007-library-loans/spec.md")),
            source_sha256=FINGERPRINT,
        ),
    )
    script = test_interpreter.ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
        real_spec_proof=True,
        spec_base_ref=_run_git(worktree, "rev-parse", "HEAD"),
    )

    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]))

    assert test_interpreter.states(status) == {"us1": NodeState.MERGED}
    [request] = script.proof_requests
    assert request.base_ref == _run_git(worktree, "rev-parse", "HEAD")
    assert request.fingerprint == FINGERPRINT
    builders = [request for request in script.key_requests if request.persona != "judge"]
    assert builders
    expected_revision = _run_git(
        worktree, "rev-parse", "HEAD:specs/007-library-loans/spec.md"
    )
    assert builders[0].spec_revision == expected_revision
    assert builders[0].spec_revision != builders[0].spec_fingerprint


async def test_a_mismatched_spec_refuses_before_key_issuance(
    env: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A different target-base spec never becomes a guessed revision."""
    root = tmp_path / "world"
    repository = _git_repo(root)
    repository.joinpath("specs/007-library-loans/spec.md").write_bytes(b"wrong bytes\n")
    _run_git(repository, "commit", "-am", "wrong target base")
    wrong_base = _run_git(repository, "rev-parse", "HEAD")
    repository.joinpath("specs/007-library-loans/spec.md").write_bytes(SPEC_BYTES)
    _run_git(repository, "commit", "-am", "restored spec")
    snapshot = root / "snapshot"
    source = snapshot / "specs"
    source = snapshot / "specs"
    source.joinpath("007-library-loans").mkdir(parents=True)
    source.joinpath("007-library-loans/spec.md").write_bytes(SPEC_BYTES)
    worktree = root / "worktrees" / test_interpreter.EPIC_ID / "us1"
    _pinned_worktree(worktree, repository)
    _run_git(worktree, "checkout", "--detach", wrong_base)
    monkeypatch.setattr(test_interpreter, "WORKTREE_ROOT", str(root / "worktrees"))

    script = test_interpreter.ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
        real_spec_proof=True,
        spec_base_ref=_run_git(worktree, "rev-parse", "HEAD"),
    )

    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]))

    assert script.proof_requests
    assert script.key_requests == []
    assert test_interpreter.states(status) == {"us1": NodeState.KILLED}
    assert status.nodes["us1"].terminal_reason


async def test_activity_refuses_absent_or_untracked_spec(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A path is not identity: absent source or base bytes cannot prove a SHA."""
    root = tmp_path
    repository = _git_repo(root)
    snapshot = root / "snapshot"
    source = snapshot / "specs"
    worktree = root / "worktrees" / test_interpreter.EPIC_ID / "us1"
    _pinned_worktree(worktree, repository)
    source.joinpath("007-library-loans").mkdir(parents=True)
    source.joinpath("007-library-loans/spec.md").write_bytes(SPEC_BYTES)
    request = ProveSpecRevisionInput(
        worktree_path=str(worktree),
        base_ref=_run_git(repository, "rev-parse", "HEAD"),
        spec_tree_path="specs/007-library-loans/spec.md",
        source_path=str(source / "007-library-loans/spec.md"),
        fingerprint=FINGERPRINT,
    )
    monkeypatch.delenv("ERGANE_ATTESTATION_DB", raising=False)

    (source / "007-library-loans/spec.md").unlink()
    with pytest.raises(ApplicationError) as absent:
        await ActivityEnvironment().run(prove_spec_revision, request)
    assert absent.value.type == "SPEC_PROVENANCE_INVALID"

    Path(request.source_path).write_bytes(SPEC_BYTES)
    dirty = worktree / "specs/007-library-loans/untracked-spec.md"
    dirty.parent.mkdir(parents=True, exist_ok=True)
    dirty.write_bytes(b"untracked\n")
    proof = await ActivityEnvironment().run(prove_spec_revision, request)
    assert proof.revision == _run_git(
        repository, "rev-parse", "HEAD:specs/007-library-loans/spec.md"
    )


async def test_judge_launch_and_evaluations_name_the_http_boundary(
    env: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The launch is the HTTP scorer itself, routed by its frozen persona."""
    proxy = FakeJudgeProxy(virtual_key="sk-us1-1-judge")
    proxy.reply(verdict_json(scenarios=(("US1-S1", True),)))
    monkeypatch.setattr(verify_activities, "judge_transport", lambda: proxy.transport)
    monkeypatch.setattr(verify_activities, "JUDGE_RETRY_BACKOFF_S", 0.0)
    journal = tmp_path / "attestation.db"
    monkeypatch.setenv("ERGANE_ATTESTATION_DB", str(journal))

    script = test_interpreter.scored_world(
        test_interpreter.scored(test_interpreter.judge_pass()),
        client=env.client,
        real_judge=True,
    )

    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]))

    assert test_interpreter.states(status) == {"us1": NodeState.MERGED}
    [key] = test_interpreter.judge_keys(script)
    [lease] = [
        teardown.lease
        for teardown in script.teardowns
        if teardown.lease.persona == "judge"
    ]
    [request] = script.judge_requests
    [request_call] = proxy.calls
    assert key.scoring_backend == "litellm-chat-completions"
    assert key.route == "gateway"
    assert key.scoring_job_id == "us1:1:score"
    assert request.route == "gateway"
    assert request.backend == "litellm-chat-completions"
    assert request.invocation_id == key.invocation_id
    assert request.scoring_job_id == key.scoring_job_id
    assert key.spec_revision != key.spec_fingerprint
    assert request_call.path == "/chat/completions"
    records = read_scoring_evaluations(journal)
    assert records
    assert all(
        record.backend == request.backend
        and record.route == request.route
        and record.invocation_id == request.invocation_id
        and record.scoring_job_id == request.scoring_job_id
        and record.key_alias == lease.key_alias
        for record in records
    )
async def test_builder_judge_and_recovery_endings_reach_their_launches(
    env: Any,
) -> None:
    """Normal, judge and landing-recovery launches record normalized endings."""
    script = test_interpreter.scored_world(
        test_interpreter.scored(test_interpreter.judge_pass()),
        test_interpreter.passing(),
        client=env.client,
    )
    script.script_landing(
        "us1",
        test_interpreter.checks_failed_snapshot(),
        test_interpreter.merged_snapshot(),
    )
    script.script_sync("us1", clean=False, conflicted_files=("src/calc.py",))

    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]))

    assert test_interpreter.states(status) == {"us1": NodeState.MERGED}
    outcomes = _teardown_outcomes(script)
    assert outcomes["implementer"] == ("completed", None)
    assert outcomes["judge"] == ("completed", None)
    assert outcomes["debugger"] == ("completed", None)
    assert len(script.teardowns) == 4
    assert all(
        key.spec_revision == script.key_requests[0].spec_revision
        for key in test_interpreter.judge_keys(script)
    )


async def test_the_ordinary_builder_error_and_question_endings_reach_their_launches(
    env: Any,
) -> None:
    """Known builder endings are normalized, and a question carries its reason."""
    script = test_interpreter.ScriptedWorld(
        {
            "us1": [
                test_interpreter.Attempt(
                    gates=[test_interpreter.gate_fail(1)],
                    termination=test_interpreter.Termination.AGENT_ERROR,
                ),
                passing(),
            ],
            "us2": [passing()],
            "us3": [passing()],
        },
        client=env.client,
    )

    status = await run_epic(env, script)
    builder_teardowns = [
        teardown
        for teardown in script.teardowns
        if teardown.lease.node_id == "us1" and teardown.lease.persona == "implementer"
    ]
    assert builder_teardowns[0].launch_outcome == "agent_error"
    assert builder_teardowns[0].launch_reason is None
    assert builder_teardowns[1].launch_outcome == "completed"
    assert test_interpreter.states(status) == {
        "us1": NodeState.MERGED,
        "us2": NodeState.MERGED,
        "us3": NodeState.MERGED,
    }

    marker = "## OPERATOR QUESTION\nneed access to the staging service"
    question_script = test_interpreter.questioning(env.client)
    question_script.question_bodies["us1"] = marker
    async with test_interpreter.start_epic(env, question_script) as handle:
        await test_interpreter.wait_for_status(
            handle,
            lambda status: test_interpreter.states(status).get("us1")
            == NodeState.WAITING_OPERATOR,
            what="us1 to park on its operator question",
        )
        [question_teardown] = [
            teardown
            for teardown in question_script.teardowns
            if teardown.lease.node_id == "us1"
            and teardown.lease.persona == "implementer"
        ]
        assert question_teardown.launch_outcome == "question"
        assert question_teardown.launch_reason == marker

        await handle.signal(test_interpreter.RESUME_SIGNAL)
        await handle.result()
        [answered] = [
            teardown
            for teardown in question_script.teardowns
            if teardown.lease.node_id == "us1"
            and teardown.lease.persona == "implementer"
        ][-1:]
        assert answered.launch_outcome == "completed"


async def test_kill_timeout_and_pre_agent_endings_reach_their_launches(
    env: Any,
) -> None:
    """Operator, liveness and pre-agent reasons reach their matching launches."""
    kill_script = test_interpreter.ScriptedWorld(
        test_interpreter.all_passing(),
        client=env.client,
        signal_during={"us1": test_interpreter.KILL_SIGNAL},
        await_cancel=True,
    )

    status = await run_epic(env, kill_script)

    assert status.epic_state == test_interpreter.EpicState.KILLED
    [builder] = [
            teardown
            for teardown in kill_script.teardowns
            if teardown.lease.node_id == "us1"
    ]
    assert builder.launch_outcome == "cancelled"
    assert builder.launch_reason == "operator requested epic stop"

    timeout_script = test_interpreter.ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
        heartbeat_then_block=True,
    )
    timeout_graph = make_graph([make_node("us1", "US1", timeout_override_s=12)])

    status = await run_epic(env, timeout_script, graph=timeout_graph)

    assert timeout_script.teardown_for("us1", 1).launch_outcome == "timeout"
    assert timeout_script.teardown_for("us1", 1).launch_reason == (
        "agent heartbeat timed out"
    )
    assert test_interpreter.states(status) == {"us1": NodeState.MERGED}

    pre_agent_script = test_interpreter.ScriptedWorld(
        {
            "us1": [
                test_interpreter.Attempt(
                    termination=test_interpreter.Termination.PRE_AGENT_FAILURE
                )
            ]
        },
        client=env.client,
        adapter_detail={"us1": "authentication: session refused"},
        press="KILL",
    )

    await run_epic(env, pre_agent_script)

    [pre_agent_teardown] = [
        teardown
        for teardown in pre_agent_script.teardowns
        if teardown.lease.node_id == "us1"
    ]
    assert pre_agent_teardown.launch_outcome == "pre_agent_failure"
    assert pre_agent_teardown.launch_reason == "authentication: session refused"
@pytest.mark.parametrize(
    "fixture_path",
    OLD_REPLAY_FIXTURES,
    ids=lambda path: path.name,
)
async def test_old_payload_histories_replay_without_current_identity_lookups(
    fixture_path: Path,
) -> None:
    """Old histories decode additively and never schedule the new lookups."""
    history = WorkflowHistory.from_json(
        "old-181-payload", fixture_path.read_text()
    )
    names = _scheduled(history)
    assert "prove_spec_revision" not in names
    assert "run_judge" not in names

    await Replayer(
        workflows=[test_interpreter.EpicWorkflow],
        workflow_runner=test_interpreter.UnsandboxedWorkflowRunner(),
    ).replay_workflow(history)


async def test_a_current_provenance_history_replays_without_git(
    env: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The recorded proof result is replayed instead of re-running Git."""
    root = tmp_path / "world"
    repository = _git_repo(root)
    snapshot = root / "snapshot"
    source = snapshot / "specs"
    source.joinpath("007-library-loans").mkdir(parents=True)
    source.joinpath("007-library-loans/spec.md").write_bytes(SPEC_BYTES)
    worktree = root / "worktrees" / test_interpreter.EPIC_ID / "us1"
    _pinned_worktree(worktree, repository)
    monkeypatch.setattr(test_interpreter, "WORKTREE_ROOT", str(root / "worktrees"))
    monkeypatch.setattr(test_interpreter, "SPECS_ROOT", str(snapshot / "specs"))
    original_criteria = test_interpreter.criteria_for
    monkeypatch.setattr(
        test_interpreter,
        "criteria_for",
        lambda node, scenarios=False: test_interpreter.replace(
            original_criteria(node, scenarios=scenarios),
            source_path=str(source.joinpath("007-library-loans/spec.md")),
            source_sha256=FINGERPRINT,
        ),
    )
    script = test_interpreter.ScriptedWorld(
        {"us1": [passing()]},
        client=env.client,
        real_spec_proof=True,
        spec_base_ref=_run_git(worktree, "rev-parse", "HEAD"),
    )

    status = await run_epic(env, script, graph=make_graph([make_node("us1", "US1")]))

    assert test_interpreter.states(status) == {"us1": NodeState.MERGED}
    history = await script.handle.fetch_history()
    assert _scheduled(history).count("prove_spec_revision") == 1
    before = len(script.calls)
    await Replayer(
        workflows=[test_interpreter.EpicWorkflow],
        workflow_runner=test_interpreter.UnsandboxedWorkflowRunner(),
    ).replay_workflow(history)
    assert len(script.calls) == before

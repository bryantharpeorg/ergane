"""Answered questions reserve durable, bounded resumes without spending slots."""

from dataclasses import asdict, replace
import hashlib
import json

import pytest
from temporalio import activity
from temporalio.converter import DataConverter
from temporalio.exceptions import ApplicationError
import yaml

from factory.activities.agent_activities import AGENT_LAUNCH_FAILED
from factory.cli.nouns.build import render_status
from factory.usage.models import Termination
from factory.workgraph import builder_allowance as allowance
from factory.workgraph.models import AdapterResult, AttemptContext, NodeRecord, NodeState
from factory.workgraph.workflow import EpicWorkflow, NodeStatus
from tests.stub_codex import write_control
from tests.test_builder_launch_allowance import (
    bounded, scrub_credentials, adapter, attempt, codex_bin, factory_root,
    node_home, operator_home, worktree, worker_env,
)
from tests.test_239_recorded_persona_snapshot import RecordedWorld, registry_file
from tests.test_interpreter import (
    ANSWER_HEADING, ANSWER_TEXT, EPIC_ID, QUESTION_BODY,
    conflict_snapshot, env, failing, make_graph, make_node, merged_snapshot,
    passing, run_epic, without_collision_rerun,
)

def test_answered_question_is_admitted_after_all_charged_slots(bounded, factory_root):
    context, _, _ = bounded
    for slot in range(1, 4):
        assert allowance.reserve_launch(factory_root, replace(
            context, invocation_id=f"charged-{slot}", session_id=f"session-{slot}")) == slot
    resume = replace(context, resumes_question="answered-question")
    assert allowance.reserve_launch(factory_root, resume) == 0
    state = allowance.read_allowance(factory_root, context.launch_allowance)
    assert [row["slot"] for row in state["launches"]] == [1, 2, 3]
    [row] = state["resumes"]
    assert row == dict(question_id="answered-question", invocation_id=context.invocation_id,
                       session_id=context.session_id, reserved_at=row["reserved_at"])
    assert row["reserved_at"]


@pytest.mark.parametrize("limit", [1, 2, 3])
def test_resume_bound_counts_redeliveries_and_new_invocations(bounded, factory_root, limit):
    context, policy, _ = bounded
    policy = {**policy, "limit": limit}
    token = allowance.initialize_allowance(factory_root, policy)
    context = replace(context, launch_allowance=token)
    for slot in range(1, limit + 1):
        assert allowance.reserve_launch(factory_root, replace(
            context, invocation_id=f"charged-{slot}", session_id=f"charged-{slot}")) == slot
    resumes = [replace(context, resumes_question="q1", session_id="first"),
               replace(context, resumes_question="q1", session_id="redelivery"),
               replace(context, resumes_question="q1", invocation_id="new-invocation",
                       session_id="new-session")]
    for resume in resumes[:limit]:
        assert allowance.reserve_launch(factory_root, resume) == 0
        with pytest.raises(allowance.AllowanceRefused, match="already reserved"):
            allowance.reserve_launch(factory_root, resume)
    path = allowance.allowance_path(factory_root, token)
    before = path.read_bytes()
    with pytest.raises(allowance.AllowanceRefused, match="resume.*exhausted"):
        allowance.reserve_launch(factory_root, replace(
            context, resumes_question="q1", invocation_id="over-bound", session_id="over-bound"))
    with pytest.raises(allowance.AllowanceRefused, match="exhausted"):
        allowance.reserve_launch(factory_root, context)
    assert path.read_bytes() == before  # Neither refusal refunds or rewrites.
    assert allowance.initialize_allowance(factory_root, policy) == token
    assert path.read_bytes() == before
    # Another answered question has its own bound, without altering spent slots.
    assert allowance.reserve_launch(factory_root, replace(
        context, resumes_question="q2", invocation_id="second-question", session_id="second")) == 0
    state = allowance.read_allowance(factory_root, token)
    assert len(state["launches"]) == limit
    assert len(state["resumes"]) == limit + 1


def test_identities_are_unique_across_charges_and_questions(bounded, factory_root):
    context, _, _ = bounded
    assert allowance.reserve_launch(factory_root, context) == 1
    with pytest.raises(allowance.AllowanceRefused, match="already reserved"):
        allowance.reserve_launch(factory_root, replace(context, resumes_question="q1"))
    resume = replace(context, resumes_question="q1", session_id="resume-session")
    assert allowance.reserve_launch(factory_root, resume) == 0
    for question in (None, "q1", "q2"):
        with pytest.raises(allowance.AllowanceRefused, match="already reserved"):
            allowance.reserve_launch(factory_root, replace(resume, resumes_question=question))
    assert len(allowance.read_allowance(factory_root, context.launch_allowance)["launches"]) == 1


def test_old_file_read_reserve_and_rewrite_preserves_exact_policy_digest(bounded, factory_root):
    context, policy, _ = bounded
    path = allowance.allowance_path(factory_root, context.launch_allowance)
    original = allowance.read_allowance(factory_root, context.launch_allowance)
    assert set(original) == {"policy", "launches"}  # Actual pre-change format.
    assert allowance.reserve_launch(factory_root, context) == 1
    assert allowance.reserve_launch(factory_root, replace(
        context, resumes_question="q1", session_id="resume")) == 0
    state = allowance.read_allowance(factory_root, context.launch_allowance)
    assert state["policy"] == original["policy"] == policy
    digest = hashlib.sha256(json.dumps(state["policy"], sort_keys=True,
                                      separators=(",", ":")).encode()).hexdigest()
    assert digest == context.launch_allowance
    assert allowance.initialize_allowance(factory_root, policy) == digest
    assert json.loads(path.read_text()) == state


def _resume_row(**changes):
    return {"question_id": "q1", "invocation_id": "resume-invocation",
            "session_id": "resume-session", "reserved_at": "2026-10-30T00:00:00+00:00",
            **changes}


_DAMAGED = [
    {"resumes": None}, {"resumes": {}}, {"resumes": [None]},
    {"resumes": [{"question_id": "q1"}]},
    {"resumes": [_resume_row(extra="unknown")]},
    {"resumes": [_resume_row(), _resume_row()]},
    {"resumes": [_resume_row(invocation_id="charged", session_id="charged")]},
    {"resumes": [_resume_row(session_id=str(i)) for i in range(4)]},
    {"resumes": [], "unknown": []},
] + [
    {"resumes": [{k: v for k, v in _resume_row().items() if k != field}]}
    for field in _resume_row()
] + [
    {"resumes": [_resume_row(**{field: value})]}
    for field in _resume_row() for value in ("", None, 1, "x" * 2049)
]


@pytest.mark.parametrize("damage", _DAMAGED)
def test_damaged_resume_state_never_resets_or_authorizes(bounded, factory_root, damage):
    context, policy, _ = bounded
    assert allowance.reserve_launch(factory_root, replace(
        context, invocation_id="charged", session_id="charged")) == 1
    state = allowance.read_allowance(factory_root, context.launch_allowance)
    path = allowance.allowance_path(factory_root, context.launch_allowance)
    path.write_text(json.dumps({**state, **damage}))
    before = path.read_bytes()
    with pytest.raises(allowance.AllowanceRefused):
        allowance.read_allowance(factory_root, context.launch_allowance)
    with pytest.raises(allowance.AllowanceRefused):
        allowance.reserve_launch(factory_root, replace(context, resumes_question="q2"))
    with pytest.raises(allowance.AllowanceRefused):
        allowance.initialize_allowance(factory_root, policy)
    assert path.read_bytes() == before


@pytest.mark.parametrize("change", [
    {"model_alias": "other"}, {"reasoning_effort": "high"}, {"route": "gateway"},
    {"agent": "claude-code"}, {"target_repo": "/wrong-target"},
    {"invocation_id": ""}, {"session_id": ""}, {"codex_owner": None},
    {"resumes_question": ""}, {"resumes_question": 123},
    {"resumes_question": "q" * 2049},
])
def test_resume_keeps_all_admission_checks(bounded, factory_root, change):
    context, _, _ = bounded
    context = replace(context, **{"resumes_question": "q1", **change})
    path = allowance.allowance_path(factory_root, context.launch_allowance)
    before = path.read_bytes()
    with pytest.raises(allowance.AllowanceRefused):
        allowance.reserve_launch(factory_root, context)
    assert path.read_bytes() == before




@pytest.fixture
def subscription_registry(tmp_path, monkeypatch):
    path, entries = registry_file(tmp_path, monkeypatch)
    entries["implementer"] = dict(entries["debugger"], write_scope="worktree")
    path.write_text(yaml.safe_dump(entries))
    return path


class AnswerWorld(RecordedWorld):
    def __init__(self, *args, fail_at=None, second_question_at=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.launches = []
        self.fail_at = fail_at
        self.second_question_at = second_question_at

    def activities(self):
        functions = {activity._Definition.must_from_callable(fn).name: fn
                     for fn in super().activities()}
        original = functions["run_agent_attempt"]

        @activity.defn(name="run_agent_attempt")
        async def launch(context: AttemptContext) -> AdapterResult:
            self.launches.append(context)
            if context.attempt == self.fail_at:
                raise ApplicationError("scripted failure before agent start",
                                       type=AGENT_LAUNCH_FAILED, non_retryable=True)
            if context.attempt == self.second_question_at:
                self.question_bodies["us1"] = "Which second-question option should I use?"
                self.question_answer = "Choose the second option verbatim."
            return await original(context)

        functions["run_agent_attempt"] = launch
        return list(functions.values())


@pytest.mark.parametrize("fail_at", [None, 2])
async def test_answer_context_and_verbatim_exchange_survive_pre_start_retry(
    env, subscription_registry, fail_at,
):
    last = 3 if fail_at is None else 4
    attempts = [passing() for _ in range(last)]
    attempts[-2] = failing(last - 1)
    world = AnswerWorld({"us1": attempts}, client=env.client, fail_at=fail_at)
    world.question_bodies["us1"] = QUESTION_BODY
    world.question_answer = ANSWER_TEXT
    status = await run_epic(env, world, graph=make_graph([make_node("us1", "US1")]),
                            halt_after_pass=True)
    assert status.nodes["us1"].state == NodeState.PASSED
    [question] = world.question_requests
    expected = [None, question.question_id, None] if fail_at is None else [
        None, question.question_id, question.question_id, None]
    assert [c.resumes_question for c in world.launches] == expected
    assert all((c.agent, c.route) == ("codex", "subscription") for c in world.launches)
    assert len({(c.invocation_id, c.session_id) for c in world.launches}) == last
    for context in world.launches[1:-1]:
        assert ANSWER_HEADING in context.prompt
        assert QUESTION_BODY in context.prompt
        assert ANSWER_TEXT in context.prompt
    assert ANSWER_HEADING not in world.launches[0].prompt
    assert ANSWER_HEADING not in world.launches[-1].prompt  # Started answer was consumed.
    assert status.nodes["us1"].launch_ordinal == last
    assert status.nodes["us1"].ladder_ordinal == 2


async def test_another_question_starts_with_a_clean_exchange(env, subscription_registry):
    world = AnswerWorld({"us1": [passing(), passing(), passing()]},
                        client=env.client, second_question_at=2)
    world.question_bodies["us1"] = QUESTION_BODY
    world.question_answer = ANSWER_TEXT
    status = await run_epic(env, world, graph=make_graph([make_node("us1", "US1")]),
                            halt_after_pass=True)
    assert status.nodes["us1"].state == NodeState.PASSED
    first, second = world.question_requests
    assert first.question_id != second.question_id
    assert [c.resumes_question for c in world.launches] == [
        None, first.question_id, second.question_id]
    last_prompt = world.launches[-1].prompt
    assert second.question_text in last_prompt
    assert "Choose the second option verbatim." in last_prompt
    assert QUESTION_BODY not in last_prompt
    assert ANSWER_TEXT not in last_prompt


async def test_expired_question_keeps_every_launch_charged(env, subscription_registry):
    world = AnswerWorld({"us1": [passing(), passing()]}, client=env.client)
    world.question_bodies["us1"] = QUESTION_BODY
    status = await run_epic(env, world, graph=make_graph([make_node("us1", "US1")]),
                            halt_after_pass=True)
    assert status.nodes["us1"].state == NodeState.PASSED
    assert world.question_expirations == [world.question_requests[0].question_id]
    assert len(world.launches) == 2
    assert [c.resumes_question for c in world.launches] == [None, None]
    assert all(ANSWER_HEADING not in c.prompt for c in world.launches)
    assert len(status.nodes["us1"].history) == 2  # Expiry still spends a FAIL.


@pytest.mark.usefixtures("without_collision_rerun")
async def test_plain_launch_retry_and_conflict_recovery_name_no_question(
    env, subscription_registry,
):
    """FR-017 keeps this debugger route for histories without collision-rerun-v1."""
    world = AnswerWorld({"us1": [passing(), passing(), passing()]},
                        client=env.client, fail_at=1)
    world.script_landing("us1", conflict_snapshot(), merged_snapshot())
    world.script_sync("us1", clean=False, base_ref="c0ffee", conflicted_files=("src/calc.py",))
    status = await run_epic(env, world, graph=make_graph([make_node("us1", "US1")]))
    assert status.nodes["us1"].state == NodeState.MERGED
    assert len(world.launches) == 3
    assert [c.resumes_question for c in world.launches] == [None, None, None]
    assert all(ANSWER_HEADING not in c.prompt for c in world.launches)
    assert "## Landing rejection" in world.launches[-1].prompt
    assert world.key_requests[-1].persona == "debugger"


async def test_legacy_attempt_context_decodes_without_a_question(attempt):
    payload = asdict(attempt())
    payload.pop("resumes_question")
    converter = DataConverter.default
    [context] = await converter.decode(await converter.encode([payload]), [AttemptContext])
    assert context.resumes_question is None


def test_status_json_shows_launch_and_ladder_counts():
    flow = EpicWorkflow()
    flow._nodes["us1"] = NodeRecord(node_id="us1", branch="factory/252/us1",
                                   state=NodeState.RUNNING, attempt=4,
                                   launch_ordinal=4, ladder_ordinal=3)
    document = json.loads(json.dumps(asdict(flow.epic_status())))
    assert document["nodes"]["us1"]["launch_ordinal"] == 4
    assert document["nodes"]["us1"]["ladder_ordinal"] == 3
    line = next(line for line in render_status(EPIC_ID, document, "RUNNING").splitlines()
                if line.startswith("us1 "))
    assert line == "us1  RUNNING  attempt 4  ladder 3  factory/252/us1"
    print(line)
    flow._nodes["us1"].ladder_ordinal = 4
    equal = json.loads(json.dumps(asdict(flow.epic_status())))
    assert "ladder 4" not in render_status(EPIC_ID, equal, "RUNNING")
    legacy = document["nodes"]["us1"]
    del legacy["launch_ordinal"], legacy["ladder_ordinal"]
    assert "ladder 3" not in render_status(EPIC_ID, document, "RUNNING")


async def test_old_status_payload_defaults_the_new_ordinals():
    payload = dict(state="PENDING", attempt=0, branch="factory/252/us1")
    converter = DataConverter.default
    [status] = await converter.decode(await converter.encode([payload]), [NodeStatus])
    assert status.launch_ordinal == status.ladder_ordinal == 0


@pytest.mark.parametrize("spawn_fails", [False, True])
async def test_real_adapter_reserves_resume_before_spawn_and_never_refunds(
    bounded, adapter, factory_root, node_home, monkeypatch, spawn_fails,
):
    context, _, _ = bounded
    for slot in range(1, 4):
        allowance.reserve_launch(factory_root, replace(
            context, invocation_id=f"charged-{slot}", session_id=f"charged-{slot}"))
    write_control(node_home)
    original = adapter._backend.launch
    observed = []

    async def observed_spawn(invocation):
        state = allowance.read_allowance(factory_root, context.launch_allowance)
        assert len(state["launches"]) == 3
        [row] = state["resumes"]  # Durable before the actual backend launch.
        assert (row["question_id"], row["invocation_id"], row["session_id"]) == (
            "answered", context.invocation_id, context.session_id)
        observed.append(True)
        if spawn_fails:
            raise OSError("reserved-resume-but-no-process")
        return await original(invocation)

    monkeypatch.setattr(adapter._backend, "launch", observed_spawn)
    context = replace(context, resumes_question="answered")
    converter = DataConverter.default
    [transported] = await converter.decode(await converter.encode([context]), [AttemptContext])
    result = await adapter.run_attempt(transported, factory_root=factory_root)
    assert observed == [True]
    assert result.termination == (Termination.PRE_AGENT_FAILURE if spawn_fails else Termination.COMPLETED)
    state = allowance.read_allowance(factory_root, context.launch_allowance)
    assert len(state["launches"]) == 3
    assert len(state["resumes"]) == 1
    with pytest.raises(allowance.AllowanceRefused, match="already reserved"):
        allowance.reserve_launch(factory_root, context)


def test_resume_rows_share_the_state_file_byte_bound(bounded, factory_root):
    context, _, _ = bounded
    path = allowance.allowance_path(factory_root, context.launch_allowance)
    for index in range(20):
        before = path.read_bytes()
        current = replace(context, resumes_question=f"question-{index}-" + "x" * 2000,
                          invocation_id=f"invocation-{index}-" + "x" * 2000,
                          session_id=f"session-{index}-" + "x" * 2000)
        try:
            allowance.reserve_launch(factory_root, current)
        except allowance.AllowanceRefused as error:
            assert "exceeds its bound" in str(error)
            assert path.read_bytes() == before
            assert len(allowance.read_allowance(factory_root, context.launch_allowance)["resumes"]) == index
            break
    else:
        pytest.fail("resume rows escaped the 32 KiB state bound")

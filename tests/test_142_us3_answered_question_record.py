"""142-US3: an answered operator question leaves a record, not a hole.

An answered question appends an uncharged FAIL that names the pause, so the
history stops disagreeing with the attempt number (FR-009). It costs no rung of
the ordinary allowance and does not move `ladder_ordinal`. An expired question
still appends its charged FAIL (FR-010: 008-US2 charges an expiry on purpose).

The scripted world is the one 252-US1 builds for the answered path, copied here
so this module owns its fixture.
"""

from dataclasses import asdict
import json

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
import yaml

from factory.activities.agent_activities import AGENT_LAUNCH_FAILED
from factory.verify.ladder import _attempts_spent, next_action
from factory.verify.models import UNCHARGED_ANSWERED_QUESTION, OverallVerdict, VerificationConfig
from factory.workgraph.models import AdapterResult, AttemptContext, NodeState
from tests.test_239_recorded_persona_snapshot import RecordedWorld, registry_file
from tests.test_interpreter import (
    ANSWER_TEXT, QUESTION_BODY,
    env, failing, make_graph, make_node, passing, run_epic,
)

#: The answer a second question gets when the world answers it (252-US1's text).
SECOND_ANSWER = "Choose the second option verbatim."


@pytest.fixture
def subscription_registry(tmp_path, monkeypatch):
    path, entries = registry_file(tmp_path, monkeypatch)
    entries["implementer"] = dict(entries["debugger"], write_scope="worktree")
    path.write_text(yaml.safe_dump(entries))
    return path


class AnswerWorld(RecordedWorld):
    """252-US1's world, with one switch added: `second_answer=None` lets the second
    question go unanswered, so it expires while the first is answered."""

    def __init__(self, *args, fail_at=None, second_question_at=None,
                 second_answer=SECOND_ANSWER, **kwargs):
        super().__init__(*args, **kwargs)
        self.launches = []
        self.fail_at = fail_at
        self.second_question_at = second_question_at
        self.second_answer = second_answer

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
                self.question_answer = self.second_answer
            return await original(context)

        functions["run_agent_attempt"] = launch
        return list(functions.values())


async def test_an_answered_question_leaves_an_uncharged_fail_record(
    env, subscription_registry,
):
    world = AnswerWorld({"us1": [passing(), failing(2), passing()]}, client=env.client)
    world.question_bodies["us1"] = QUESTION_BODY
    world.question_answer = ANSWER_TEXT
    status = await run_epic(env, world, graph=make_graph([make_node("us1", "US1")]),
                            halt_after_pass=True)
    assert status.nodes["us1"].state == NodeState.PASSED
    [question] = world.question_requests
    assert [c.resumes_question for c in world.launches] == [None, question.question_id, None]

    node = status.nodes["us1"]
    # US3-S1: the parked attempt (1) has its own record, named for the pause and
    # failed, so a PASS can never be read as a landing (ladder.py next_action).
    answered, failed, passed = node.history
    assert answered.attempt == 1
    assert answered.verdict == OverallVerdict.FAIL
    assert answered.uncharged_reason == UNCHARGED_ANSWERED_QUESTION
    assert answered.pre_agent is False
    assert answered.persona == failed.persona
    assert (failed.attempt, failed.uncharged_reason) == (2, "")
    assert passed.verdict == OverallVerdict.PASS

    # US3-S2 (T027): the ordinary allowance reads what it read before the question,
    # and the answered record on its own spends nothing.
    before_question = tuple(r for r in node.history if r is not answered)
    assert _attempts_spent(node.history) == _attempts_spent(before_question) == 2
    assert _attempts_spent((answered,)) == 0
    # The decision straight after the answer is the one the node would have made
    # with no question in its history at all.
    config = VerificationConfig(max_attempts=2)
    assert next_action((answered,), config) == next_action((), config)

    # trap 15: the answered branch moves no ladder count, so the ladder still reads
    # 2 — the two charged records, the failed retry and the landing (252-US1 pins it).
    assert node.launch_ordinal == 3
    assert node.ladder_ordinal == 2


async def test_an_answered_and_an_expired_question_on_one_node_are_recorded_apart(
    env, subscription_registry,
):
    world = AnswerWorld({"us1": [passing(), passing(), passing()]}, client=env.client,
                        second_question_at=2, second_answer=None)
    world.question_bodies["us1"] = QUESTION_BODY
    world.question_answer = ANSWER_TEXT
    status = await run_epic(env, world, graph=make_graph([make_node("us1", "US1")]),
                            halt_after_pass=True)
    assert status.nodes["us1"].state == NodeState.PASSED
    first, second = world.question_requests
    assert world.question_expirations == [second.question_id]
    assert [c.resumes_question for c in world.launches] == [None, first.question_id, None]

    node = status.nodes["us1"]
    answered, expired, passed = node.history
    # US3-S1: the answered attempt is uncharged and names the pause.
    assert (answered.attempt, answered.verdict, answered.uncharged_reason) == (
        1, OverallVerdict.FAIL, UNCHARGED_ANSWERED_QUESTION)
    # US3-S3 (FR-010, trap 8): the expired attempt is a charged FAIL, unchanged.
    assert (expired.attempt, expired.verdict, expired.uncharged_reason) == (
        2, OverallVerdict.FAIL, "")
    assert (passed.attempt, passed.verdict) == (3, OverallVerdict.PASS)
    # The ordinary allowance counts the expiry and the landing, not the answer.
    assert _attempts_spent(node.history) == 2
    assert _attempts_spent((expired, passed)) == 2
    assert _attempts_spent((answered,)) == 0
    # Only the charged records move the ladder: the expiry and the landing.
    assert node.launch_ordinal == 3
    assert node.ladder_ordinal == 2

    # T030 evidence: the status document the operator reads (`nodes.<node>.history`,
    # factory/workgraph/workflow.py:1213), with the ordinary-allowance count beside
    # each record, printed for the committed artifact.
    document = json.loads(json.dumps(asdict(status)))["nodes"]["us1"]
    for index, record in enumerate(document["history"]):
        record["ordinary_allowance_after"] = _attempts_spent(node.history[: index + 1])
    print(json.dumps({"launch_ordinal": document["launch_ordinal"],
                      "ladder_ordinal": document["ladder_ordinal"],
                      "history": document["history"]}, indent=2, sort_keys=True))

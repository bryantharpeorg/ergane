"""Ordinary scoring carries complete evidence or stops before transport."""

import asyncio
from dataclasses import replace
import hashlib
import json
import logging
from pathlib import Path
import re
import subprocess
from unittest.mock import Mock

import httpx
import pytest
from temporalio.exceptions import ActivityError, ApplicationError
from temporalio.testing import ActivityEnvironment

from factory.activities import verify_activities as va
from factory.usage.models import KeyLease
from factory.verify import diffbounds, judge
from factory.verify.criteria import CriteriaParseError, parse_spec
from factory.verify.models import CompleteInputRefused, CriteriaSet, GateResult, GateStatus
from factory.workgraph import workflow as wm
from factory.workgraph.models import NodeRecord, NodeState, ResolvedPersona
from tests.test_092_two_limits import sized_diff
from tests.test_116_judge_sees_gates import CRITERIA, GREEN_GATES
from tests.test_interpreter import make_graph, make_node


ROOT = Path(__file__).resolve().parents[1]
BASE = "6c7711513364c0f6a9066b736df13e7141779aa9"


def evidence_at(total):
    """Keep the maximum admitted diff; vary a gate command by exact UTF-8 bytes."""
    patch = sized_diff(98_304)
    gates = [GateResult("test", "true é😀", GateStatus.PASS, 0, 1, "")]
    blocks = judge._gate_blocks(gates)
    initial = diffbounds.assembled(patch)[0] + sum(
        len(block.encode("utf-8")) + 1 for block in blocks
    )
    gates[0] = replace(gates[0], command=gates[0].command + "x" * (total - initial))
    return patch, gates


def test_maximum_admitted_diff_and_every_gate_block_are_whole():
    patch = sized_diff(98_304)
    prompt = judge.build_prompt(CRITERIA, patch, gate_results=GREEN_GATES)
    assert not prompt.truncated_input and prompt.gates_shown
    assert patch in prompt.messages[-1]["content"]
    assert "\n".join(judge._gate_blocks(GREEN_GATES)) in prompt.messages[-1]["content"]
    diff_bytes, gate_bytes = diffbounds.review_evidence_size(
        patch, judge._gate_blocks(GREEN_GATES)
    )
    assert diff_bytes == 98_304
    assert diff_bytes + gate_bytes <= diffbounds.JUDGE_EVIDENCE_LIMIT == 131_072


@pytest.mark.parametrize("total", [131_072, 131_073])
async def test_exact_evidence_boundary_through_prompt_and_activity(monkeypatch, total):
    patch, gates = evidence_at(total)
    blocks = judge._gate_blocks(gates)
    diff_bytes, gate_bytes = diffbounds.review_evidence_size(patch, blocks)
    assert diff_bytes == diffbounds.assembled(patch)[0] == 98_304
    assert gate_bytes == sum(len(block.encode("utf-8")) + 1 for block in blocks)
    assert diff_bytes + gate_bytes == total
    if total == 131_072:
        prompt = judge.build_prompt(CRITERIA, patch, gate_results=gates)
        assert not prompt.truncated_input
        assert patch in prompt.messages[-1]["content"]
        assert "\n".join(blocks) in prompt.messages[-1]["content"]
    else:
        with pytest.raises(CompleteInputRefused) as refused:
            judge.build_prompt(CRITERIA, patch, gate_results=gates)
        for part in (
            f"diff={diff_bytes}", f"gates={gate_bytes}", f"total={total}", "limit=131072"
        ):
            assert part in str(refused.value)
        assert refused.value.kind == "INCOMPLETE_REVIEW_INPUT"

    from tests.judge_proxy import verdict_json

    calls = []

    def respond(request):
        calls.append(request)
        body = json.loads(request.content)
        assert body["model"] == "fixture-model"
        assert patch in body["messages"][-1]["content"]
        assert "\n".join(blocks) in body["messages"][-1]["content"]
        content = verdict_json(
            verdict="pass",
            scenarios=[(s, True) for s in judge.dispatched_scenario_ids(CRITERIA)],
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(va, "judge_transport", lambda: httpx.MockTransport(respond))
    request = va.RunJudgeInput(
        CRITERIA, patch, "fixture-key", "http://fixture.test", "fixture-model",
        gate_results=gates,
    )
    env = ActivityEnvironment()
    if total == 131_072:
        result = await env.run(va.run_judge, request)
        assert result.outcome == "PASS" and not result.truncated_input
        assert len(calls) == 1
    else:
        with pytest.raises(ApplicationError) as error:
            await env.run(va.run_judge, request)
        assert error.value.non_retryable
        assert error.value.type == "INCOMPLETE_REVIEW_INPUT" != va.JUDGE_UNAVAILABLE
        assert calls == []
        for part in (
            f"diff={diff_bytes}", f"gates={gate_bytes}", f"total={total}", "limit=131072"
        ):
            assert part in error.value.message


async def test_overflow_propagates_through_score_and_reap_without_a_pass(monkeypatch):
    patch, gates = evidence_at(131_073)
    engine = wm.EpicWorkflow()
    engine._nodes["us1"] = NodeRecord("us1", "fixture")
    monkeypatch.setattr(wm.workflow, "patched", lambda _: True)
    monkeypatch.setattr(wm.workflow, "logger", logging.getLogger(__name__))
    transport = Mock(side_effect=AssertionError("overflow reached transport"))
    monkeypatch.setattr(va, "judge_transport", lambda: httpx.MockTransport(transport))

    async def execute(fn, request, **kwargs):
        assert fn is va.run_judge
        try:
            return await ActivityEnvironment().run(fn, request)
        except ApplicationError as exc:
            raise ActivityError(
                "activity failed", scheduled_event_id=1, started_event_id=2,
                identity="fixture", activity_type="run_judge", activity_id="score",
                retry_state=None,
            ) from exc

    monkeypatch.setattr(wm.workflow, "execute_activity", execute)
    graph = make_graph([make_node("us1", "US1")])
    lease = KeyLease(
        "key", "alias", "us1", graph.epic_id, 1, "judge", "fixture:US1", "now"
    )
    task = asyncio.create_task(engine._score(
        wm.EpicInput(graph, "http://fixture.test"), CRITERIA, patch, lease,
        ResolvedPersona("judge", "fixture-model", []), 1, None, gates, "revision",
    ))
    # Wait for the actual scoring failure; _reap_finished retrieves its chain.
    await asyncio.wait([task])
    await engine._reap_finished("us1", task, {"us1": task}, [])
    record = engine._nodes["us1"]
    assert record.state == NodeState.KILLED
    assert "total=131073" in record.terminal_reason
    assert "limit=131072" in record.terminal_reason
    transport.assert_not_called()


def largest_base_prompt(patch, gates):
    """Render all parser-valid base specs, including every story and FR."""
    paths = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", BASE, "specs"], cwd=ROOT, text=True
    ).splitlines()
    candidates = []
    for path in paths:
        if not re.fullmatch(r"specs/[^/]+/spec\.md", path):
            continue
        raw = subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=ROOT)
        try:
            requirements = parse_spec(raw.decode())
        except CriteriaParseError:
            continue  # Invalid drafts cannot be dispatched by the production parser.
        criteria = CriteriaSet(
            Path(path).parent.name, path + ":all", requirements, path,
            hashlib.sha256(raw).hexdigest(), "frozen",
        )
        if not judge.dispatched_scenario_ids(criteria):
            continue
        prompt = judge.build_prompt(criteria, patch, gate_results=gates)
        full_bytes = sum(len(m["content"].encode("utf-8")) for m in prompt.messages)
        candidates.append((full_bytes, path, criteria, prompt))
    assert len(candidates) > 200
    return max(candidates, key=lambda item: item[0])


def test_largest_corpus_prompt_fit_preserves_persona_and_judge_count():
    patch = sized_diff(98_304)
    full_bytes, path, criteria, prompt = largest_base_prompt(patch, GREEN_GATES)
    assert not prompt.truncated_input and patch in prompt.messages[-1]["content"]
    for requirement in criteria.requirements:
        assert requirement.body in prompt.messages[-1]["content"]
        for scenario in requirement.scenarios:
            assert scenario.raw_text in prompt.messages[-1]["content"]
    before = repr(prompt)
    message_bytes = sum(
        len(value.encode("utf-8"))
        for message in prompt.messages for value in message.values()
    )
    assert message_bytes == full_bytes + len("systemuser")
    required = message_bytes + judge.CHAT_TEMPLATE_ALLOWANCE_TOKENS + judge.MAX_OUTPUT_TOKENS
    assert judge.check_prompt_fit(prompt, required) == required
    for window in (None, required - 1, 0, True):
        with pytest.raises(CompleteInputRefused):
            judge.check_prompt_fit(prompt, window)
    assert repr(prompt) == before
    original = subprocess.check_output(["git", "show", f"{BASE}:personas.yaml"], cwd=ROOT)
    current = (ROOT / "personas.yaml").read_bytes()
    pattern = rb"^judge:\n.*?(?=^[a-z][^\n]*:\n|\Z)"
    assert (
        re.search(pattern, current, re.M | re.S)[0]
        == re.search(pattern, original, re.M | re.S)[0]
    )
    assert current.count(b"\njudge:\n") == original.count(b"\njudge:\n") == 1
    assert judge.DEFAULT_MAX_JUDGE_RETRIES == 2

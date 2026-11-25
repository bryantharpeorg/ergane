"""272-US5: landed contract interfaces stay fixed for all their descendants."""

import asyncio
import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities import verify_activities as va
from factory.mergequeue.models import LandingConfig
from factory.usage.models import Termination
from factory.verify import diffcheck
from factory.verify.diffcheck import check_output
from factory.verify.models import HygieneViolation
from factory.workgraph import workflow as wm
from factory.workgraph.models import NodeState, WorkNode
from factory.workgraph.prompt import AttemptEvidence
from tests.target_repo import add_worktree, build_target_repo, git
from tests.test_interpreter import (
    ScriptedWorld, checks_failed_snapshot, env, make_graph, merged_snapshot,
    passing, run_epic,
)
from tests.test_prompt import build, conflict_evidence, make_result
from tests.test_temporal_payload_shape import decode_as, payload_missing, payload_of
from tests.test_238_complete_review_input import admitted, cell, criteria_for, roundtrip


FROZEN = {"factory/x.py": "US1", "factory/y.py": "US1"}
HEADING = "## Frozen contract files"
RULE = (
    "frozen contract: US1 lands this file for the stories built on it; "
    "if it must change, ask under ## OPERATOR QUESTION"
)


def make_node(node_id, story_key, **kwargs):
    return WorkNode(node_id, story_key, "implementer", f"contract:{story_key}",
                    [story_key], **{"depends_on": [], **kwargs})


def contract_graph():
    return make_graph([
        make_node("us1", "US1", kind="contract"),
        make_node("us2", "US2", depends_on_merged=["us1"], consumes={
            "us1": ["factory/x.py::Widget", "factory/y.py::Gadget"],
        }),
        make_node("us3", "US3", depends_on_merged=["us2"]),
        make_node("us4", "US4"),
    ])


def test_every_descendant_gets_all_consumed_contract_paths():
    from factory.workgraph.contract import frozen_contract_files

    graph = contract_graph()
    assert {node.id: frozen_contract_files(graph, node.id) for node in graph.nodes} == {
        "us1": {}, "us2": FROZEN, "us3": FROZEN, "us4": {},
    }
    # Walk both kinds of parent, rather than just the direct consumer map.
    pass_descendant = replace(graph.nodes[2], depends_on=["us2"], depends_on_merged=[])
    graph = replace(graph, nodes=[*graph.nodes[:2], pass_descendant, graph.nodes[3]])
    assert frozen_contract_files(graph, "us3") == FROZEN


def test_paths_consumed_by_other_stories_and_first_declared_contract_win():
    from factory.workgraph.contract import frozen_contract_files

    graph = make_graph([
        make_node("us2", "US2", kind="contract"),
        make_node("us1", "US1", kind="contract"),
        make_node("us3", "US3", depends_on_merged=["us1", "us2"], consumes={
            "us1": ["factory/x.py::Widget", "factory/first.py::First"],
            "us2": ["factory/x.py::Other"],
        }),
        make_node("us4", "US4", depends_on_merged=["us2"], consumes={
            "us2": ["factory/elsewhere.py::Elsewhere", "factory/x.py::Another"],
        }),
    ])
    assert frozen_contract_files(graph, "us3") == {
        "factory/x.py": "US2", "factory/first.py": "US1",
        "factory/elsewhere.py": "US2",
    }
    assert frozen_contract_files(graph, "us4") == {
        "factory/x.py": "US2", "factory/elsewhere.py": "US2",
    }


@pytest.mark.parametrize("opted_in", [False, True])
def test_graphs_without_a_contract_freeze_nothing(opted_in):
    from factory.workgraph.contract import frozen_contract_files

    graph = make_graph([
        make_node("us1", "US1"),
        make_node("us2", "US2", depends_on_merged=["us1"],
                  consumes={"us1": ["factory/x.py"]} if opted_in else {}),
    ])
    assert all(frozen_contract_files(graph, n.id) == {} for n in graph.nodes)


@pytest.mark.parametrize("contract", [False, True])
def test_nodes_reconstructed_as_payload_mappings_keep_the_same_freeze(contract):
    from factory.workgraph.contract import frozen_contract_files
    from factory.workgraph.models import WorkGraph

    graph = contract_graph()
    if not contract:
        graph = replace(graph, nodes=[replace(n, kind=None) for n in graph.nodes])
    # The existing interpreter subclasses reconstruct WorkGraph this way. Its
    # nested nodes remain dicts, as on an untyped workflow entry point.
    restored = WorkGraph(**asdict(graph))
    for node in graph.nodes:
        assert frozen_contract_files(restored, node.id) == frozen_contract_files(graph, node.id)


@pytest.fixture
def scratch_tree(tmp_path):
    repo = build_target_repo(tmp_path / "repo")
    return add_worktree(repo, tmp_path / "node")


@pytest.mark.parametrize("scope", ["worktree", "docs"])
@pytest.mark.parametrize("change", ["edit", "delete", "rename", "commit", "untracked"])
def test_diff_scopes_refuse_a_changed_frozen_path(scratch_tree, scope, change):
    path = "docs/notes.md" if scope == "docs" else "src/calc.py"
    frozen = {path: "US1"}
    target = scratch_tree / path
    base = git(scratch_tree, "rev-parse", "HEAD").strip()
    if change == "untracked":
        path = "factory/new.py"
        frozen = {path: "US1"}
        target = scratch_tree / path
        target.parent.mkdir(exist_ok=True)
        target.write_text("new interface\n")
    elif change == "delete":
        target.unlink()
    elif change == "rename":
        git(scratch_tree, "mv", path, path + ".moved")
    else:
        target.write_text("changed interface\n")
        if change == "commit":
            git(scratch_tree, "add", "-A")
            git(scratch_tree, "commit", "-qm", "attempt committed interface edit")
    ordinary = check_output(scratch_tree, scope, base_ref=base)
    assert ordinary.passed and not ordinary.hygiene_violations
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
    assert not frozen_result.passed
    assert [(v.path, v.rule) for v in frozen_result.hygiene_violations] == [(path, RULE)]
    assert check_output(scratch_tree, scope, base_ref=base, frozen_files={}) == ordinary
    assert check_output(scratch_tree, scope, base_ref=base, frozen_files=None) == ordinary


def test_other_files_and_read_scopes_are_unaffected(scratch_tree):
    (scratch_tree / "src/calc.py").write_text("changed implementation\n")
    assert check_output(scratch_tree, "worktree", frozen_files=FROZEN).passed
    assert not check_output(scratch_tree, "worktree", frozen_files=FROZEN).hygiene_violations
    # A read node is judged on its declared report, even if its diff has a freeze.
    result = check_output(scratch_tree, "read", ["src/calc.py"],
                          frozen_files={"src/calc.py": "US1"})
    assert result.passed and not result.hygiene_violations


def test_prompt_lists_sorted_files_between_slice_and_landing():
    prompt = build(frozen_files={"factory/y.py": "US2", "factory/x.py": "US1"},
                   landing_evidence=conflict_evidence())
    section = """## Frozen contract files

These files are landed by a contract story that other stories build
against in parallel. Build against them; do not edit them.

- `factory/x.py` — landed by `US1`
- `factory/y.py` — landed by `US2`

If one of them must change for your story to work, stop and ask under
`## OPERATOR QUESTION`, naming the file and the change. An attempt that
edits one is refused."""
    assert section in prompt
    assert prompt.index("## Your task slice") < prompt.index(HEADING)
    assert prompt.index(HEADING) < prompt.index("## Landing rejection")
    assert prompt.count(HEADING) == 1


def test_no_frozen_files_preserves_the_exact_prompt_bytes():
    original = build()
    assert build(frozen_files=None).encode() == original.encode()
    assert build(frozen_files={}).encode() == original.encode()
    assert HEADING not in original


def test_retry_quotes_the_actual_frozen_file_refusal(scratch_tree):
    (scratch_tree / "src/calc.py").write_text("changed interface\n")
    output = check_output(scratch_tree, "worktree", frozen_files={"src/calc.py": "US1"})
    result = replace(make_result(1, [], None), output_check=output)
    prompt = build(prior_attempts=[AttemptEvidence(Termination.COMPLETED, result)])
    assert f"src/calc.py — {RULE}" in prompt
    assert RULE in prompt
    assert "Output check — FAIL" in prompt


def test_one_violation_per_changed_path_and_exact_path_matching():
    assert diffcheck.frozen_contract_violations(
        ["factory/x.py", "factory/x.py", "factory/x.py.backup", "factory/y.py"], FROZEN,
    ) == [HygieneViolation("factory/x.py", RULE), HygieneViolation("factory/y.py", RULE)]


class FrozenWorld(ScriptedWorld):
    """Read the requests captured by the shared world, without changing its fakes."""

    def output_for(self, node_id):
        return [r for r in self.output_requests if Path(r.worktree_path).name == node_id]


def workflow_graph(*, contract):
    # The shared prompt source declares three stories. Keep its spec references
    # and requirement keys, while adding only the graph data under test.
    graph = make_graph()
    nodes = graph.nodes
    return replace(graph, nodes=[
        replace(nodes[0], kind="contract" if contract else None),
        replace(nodes[1], depends_on=[], depends_on_merged=["us1"], consumes={
            "us1": ["factory/x.py::Widget", "factory/y.py::Gadget"],
        } if contract else {}),
        replace(nodes[2], depends_on_merged=["us2"]),
    ])


@pytest.mark.parametrize("contract", [False, True])
async def test_dispatch_and_recovery_send_the_same_frozen_files(env, monkeypatch, contract):
    graph = workflow_graph(contract=contract)
    world = FrozenWorld({"us1": [passing()], "us2": [passing(), passing()],
                         "us3": [passing()]}, client=env.client)
    # A NODE_CODE rejection also exercises the second build_attempt_prompt
    # call, in landing recovery, without changing the shared world's fakes.
    world.script_landing("us2", checks_failed_snapshot(), merged_snapshot())
    assembled = []
    original = wm.build_attempt_prompt

    def assemble(**kwargs):
        prompt = original(**kwargs)
        frozen = kwargs.pop("frozen_files", None)
        if not frozen:
            assert prompt.encode() == original(**kwargs).encode()
        assembled.append((kwargs["node"].id, frozen, prompt))
        return prompt

    monkeypatch.setattr(wm, "build_attempt_prompt", assemble)
    status = await asyncio.wait_for(run_epic(
        env, world, graph=graph, landing_config=LandingConfig(poll_interval_s=1),
    ), timeout=30)
    assert all(n.state == NodeState.MERGED for n in status.nodes.values())
    for node in graph.nodes:
        expected = FROZEN if contract and node.id != "us1" else {}
        requests = world.output_for(node.id)
        assert len(requests) == (2 if node.id == "us2" else 1)
        assert all(r.frozen_files == expected for r in requests)
        for request in requests:
            # With no contract, every serialized byte is the legacy input,
            # apart from the new field's empty default.
            legacy = asdict(request)
            del legacy["frozen_files"]
            if not expected:
                assert request == decode_as(payload_of(legacy), va.CheckOutputInput)
        prompts = world.prompts_for(node.id)
        assert len(prompts) == len(requests)
        for prompt in prompts:
            assert (HEADING in prompt) == bool(expected)
            for path, story in expected.items():
                assert f"- `{path}` — landed by `{story}`" in prompt
    assert len(assembled) == 4
    assert world.prompts_for("us2")[0] == next(p for n, _, p in assembled if n == "us2")


async def test_activity_passes_frozen_files_to_both_output_readers(cell, monkeypatch):
    complete, binding, environment, _ = admitted(cell, monkeypatch)
    (cell.root / "code.py").write_text("changed contract\n")
    original = diffcheck.check_output
    calls = []

    def checked(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(diffcheck, "check_output", checked)
    request = va.CheckOutputInput(str(cell.root), "worktree", cell.base,
                                 frozen_files={"code.py": "US1"})
    ordinary = await environment.run(va.check_output, await roundtrip(request))
    admitted_request = replace(request, complete_input=complete, review_binding=binding,
                               criteria=criteria_for(cell))
    full = await environment.run(va.check_output, await roundtrip(admitted_request))
    assert len(calls) == 2
    assert all(c["frozen_files"] == {"code.py": "US1"} for c in calls)
    assert calls[1]["strict"] is True
    assert full.complete_input is not None
    for output in (ordinary, full):
        assert not output.passed
        assert output.hygiene_violations == [HygieneViolation("code.py", RULE)]


def test_old_output_input_decodes_to_an_independent_empty_mapping():
    request = va.CheckOutputInput("/node", "worktree", frozen_files=FROZEN)
    old = payload_missing(request, "frozen_files")
    decoded = decode_as(old, va.CheckOutputInput)
    assert decoded.frozen_files == {}
    decoded.frozen_files["only-in-one-payload"] = "US1"
    assert decode_as(old, va.CheckOutputInput).frozen_files == {}


@pytest.mark.parametrize("old", [True, False])
async def test_histories_replay_on_both_sides_of_the_new_field(env, monkeypatch, old):
    """Record the old prompt/input shape, then replay it on the current code.

    This field adds no workflow command and needs no patch marker. Recording
    with the old constructors omits it from real history, rather than merely
    checking that a current payload with an empty field replays.
    """
    graph = workflow_graph(contract=not old)
    world = FrozenWorld({node.id: [passing()] for node in graph.nodes}, client=env.client)
    current_input = wm.CheckOutputInput
    current_prompt = wm.build_attempt_prompt
    with monkeypatch.context() as before:
        if old:
            def old_input(**kwargs):
                kwargs.pop("frozen_files")
                encoded = asdict(current_input(**kwargs))
                del encoded["frozen_files"]
                return encoded

            def old_prompt(**kwargs):
                kwargs.pop("frozen_files")
                return current_prompt(**kwargs)

            before.setattr(wm, "CheckOutputInput", old_input)
            before.setattr(wm, "build_attempt_prompt", old_prompt)
        status = await asyncio.wait_for(run_epic(
            env, world, graph=graph, landing_config=LandingConfig(poll_interval_s=1),
        ), timeout=30)
        assert all(n.state == NodeState.MERGED for n in status.nodes.values())
        history = await world.handle.fetch_history()
    inputs = [
        json.loads(e.activity_task_scheduled_event_attributes.input.payloads[0].data)
        for e in history.events if e.HasField("activity_task_scheduled_event_attributes")
        and e.activity_task_scheduled_event_attributes.activity_type.name == "check_output"
    ]
    assert len(inputs) == 3
    assert all(("frozen_files" not in value) == old for value in inputs)
    if not old:
        assert inputs[1]["frozen_files"] == FROZEN
    await Replayer(workflows=[wm.EpicWorkflow],
                   workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)

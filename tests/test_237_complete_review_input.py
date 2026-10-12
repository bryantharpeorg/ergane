"""237 uses the accepted 238 reader; fixture grants never create live authority."""
from dataclasses import replace
import ast
from pathlib import Path
import subprocess

import pytest

from factory.verify import diffcheck, judge
from factory.verify.criteria import load_criteria
from factory.verify.models import CompleteInputRefused, GateResult, GateStatus
from tests.test_238_complete_review_input import cell, large_patch

ROOT = Path(__file__).resolve().parents[1]
FEATURE = '237-combined-pipeline-verification'
# Exact qualified deployment in the fresh integration admission. Its parent
# reader remains the rollback; the candidate cannot author its own upgrade.
READER = 'd511a60b8312bd5c3feabef7aa4ed6caff4d19a2'


def qualified_source(name):
    return subprocess.check_output(['git', 'show', f'{READER}:{name}'], cwd=ROOT).decode()


def reader_owners(source, names):
    tree = ast.parse(source)
    return {node.name: node for node in ast.walk(tree)
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in names}


def assert_composite_reader(name, source):
    # The qualified commit remains independent of the candidate. Pin entire
    # reader owners, including command order, rather than the unrelated router.
    names = ({'ReadWorktreeDiffInput', 'read_worktree_diff'} if 'activities' in name
             else {'EpicInput', '_attempt_output_limit', '_output_preflight_command', '_verify', '_judge'})
    expected = reader_owners(qualified_source(name), names)
    actual = reader_owners(source, names)
    assert set(expected) == set(actual) == names
    if '_verify' in expected:
        # The sole admitted reader orchestration change is the recorded rung's
        # write scope. All grant checks, evidence and commands remain pinned.
        owner = expected['_verify']
        for node in ast.walk(owner):
            for field, value in ast.iter_fields(node):
                if (isinstance(value, ast.Attribute) and ast.unparse(value) == 'resolved.write_scope'):
                    setattr(node, field, ast.Name(id='write_scope', ctx=ast.Load()))
                elif isinstance(value, list):
                    for index, child in enumerate(value):
                        if isinstance(child, ast.Attribute) and ast.unparse(child) == 'resolved.write_scope':
                            value[index] = ast.Name(id='write_scope', ctx=ast.Load())
        dispatch = next(index for index, node in enumerate(owner.body)
                        if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == 'dispatch')
        owner.body.insert(dispatch + 1, ast.parse('write_scope = self._attempt_scope(resolved, routing)').body[0])
    for symbol in sorted(names):
        assert ast.dump(actual[symbol]) == ast.dump(expected[symbol]), f'{name} — {symbol}'


def test_accepted_reader_is_reused_without_candidate_upgrade():
    for name in ('factory/verify/judge.py', 'factory/verify/diffcheck.py',
                 'factory/verify/factory_yaml.py', 'factory/activities/verify_activities.py',
                 'factory/workgraph/worktree.py', 'tests/test_238_complete_review_input.py'):
        assert (ROOT / name).read_bytes() == subprocess.check_output(
            ['git', 'show', f'{READER}:{name}'], cwd=ROOT), name
    for name in ('factory/activities/agent_activities.py', 'factory/workgraph/workflow.py'):
        assert_composite_reader(name, (ROOT / name).read_text())


@pytest.mark.parametrize('name,before,after', [
    ('factory/activities/agent_activities.py', 'proof.tested_revision != revision', 'proof.tested_revision == revision'),
    ('factory/workgraph/workflow.py', 'output_first = True', 'output_first = False'),
])
def test_composite_reader_protection_refuses_real_mutation(tmp_path, name, before, after):
    source = (ROOT / name).read_text()
    assert source.count(before) == 1
    owned = tmp_path / 'mutated_reader.py'
    owned.write_text(source.replace(before, after))
    with pytest.raises(AssertionError, match='read_worktree_diff|_verify'):
        assert_composite_reader(name, owned.read_text())


@pytest.mark.parametrize('scope', ['worktree', 'docs'])
async def test_recorded_scope_reaches_the_real_complete_input_refusal(cell, monkeypatch, scope):
    from types import SimpleNamespace
    from temporalio.exceptions import ApplicationError
    from factory.activities import verify_activities as va
    from factory.workgraph import workflow as wm, worktree
    from factory.workgraph.models import ResolvedNode, ResolvedPersona, NodeRecord
    from tests.test_238_complete_review_input import admitted, criteria_for, roundtrip
    frozen, binding, environment, _ = admitted(cell, monkeypatch)
    large_patch(cell)
    engine = wm.EpicWorkflow()
    engine._recorded_routing = True
    engine._nodes['us1'] = NodeRecord('us1', 'fixture', launch_ordinal=1)
    monkeypatch.setattr(wm, '_now', lambda: '2026-10-05T00:00:00Z')
    monkeypatch.setattr(wm.workflow, 'patched', lambda _: True)
    monkeypatch.setattr(wm.workflow, 'info', lambda: SimpleNamespace(workflow_id=binding.workflow_id, run_id=binding.run_id))
    class OutputChecked(Exception):
        pass
    async def execute(fn, request, **kwargs):
        assert fn is va.check_output
        assert request.write_scope == request.review_binding.write_scope == scope
        result = await environment.run(fn, await roundtrip(request))
        assert result.passed and result.complete_input.binding == binding
        raise OutputChecked
    monkeypatch.setattr(wm.workflow, 'execute_activity', execute)
    resolved = ResolvedNode(cell.graph.nodes[0], 'builder-fixture', [], 'worktree', 100)
    routing = ResolvedPersona('implementer', 'builder-fixture', [], write_scope=scope)
    with pytest.raises(OutputChecked if scope == 'worktree' else ApplicationError):
        await engine._verify(wm.EpicInput(cell.graph, '', complete_input=frozen), resolved,
            criteria_for(cell), worktree.PreparedWorktree(str(cell.root), 'fixture', cell.base),
            1, routing, None, routing=routing)


def test_full_237_criteria_and_multibyte_patch_reach_the_same_reader(cell):
    criteria = load_criteria(ROOT / 'specs' / FEATURE / 'spec.md', feature=FEATURE,
        spec_ref=FEATURE + ':US1', requirement_keys=['US1', *[f'FR-{i:03}' for i in range(1, 11)]])
    grant = replace(cell.grant, feature=FEATURE)
    patch = large_patch(cell)
    gates = [GateResult('test', 'uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400',
        GateStatus.FAIL, -2147483648, 0,
        'x' * (32768 - 4 * judge.GATE_OUTPUT_TAIL_LIMIT) + '😀' * judge.GATE_OUTPUT_TAIL_LIMIT)]
    prompt = judge.build_prompt(criteria, patch, complete_input=grant, gate_results=gates)
    assert not prompt.truncated_input
    assert patch in prompt.messages[-1]['content']
    output, gate_bytes, full = judge.complete_review_preflight(criteria, patch, grant, gates)
    assert 98304 < output < grant.output_bytes
    assert output + gate_bytes < grant.review_bytes
    assert output + gate_bytes < full < grant.provider_input_bytes
    ordinary = judge.build_prompt(criteria, patch, gate_results=gates)
    assert ordinary.truncated_input
    assert diffcheck.check_output(cell.root, 'worktree', base_ref=cell.base).size_refusal is not None
    for insufficient in (replace(grant, output_bytes=98304),
                         replace(grant, review_bytes=output),
                         replace(grant, provider_input_bytes=full - 1)):
        with pytest.raises(CompleteInputRefused):
            judge.complete_review_preflight(criteria, patch, insufficient, gates)

"""237 uses the accepted 238 reader; fixture grants never create live authority."""
from dataclasses import replace
from pathlib import Path

import pytest

from factory.verify import diffcheck, judge
from factory.verify.criteria import load_criteria
from factory.verify.models import CompleteInputRefused, GateResult, GateStatus
from tests.test_238_complete_review_input import cell, large_patch

ROOT = Path(__file__).resolve().parents[1]
FEATURE = '237-combined-pipeline-verification'
# The byte and symbol pins that froze this reader at the 237 integration's
# qualified deployment (d511a60b) were retired on 2026-10-14, after v0.7.0
# shipped. They kept that one D-066 admission from authoring its own reader
# upgrade, and had become a freeze on every later change to these modules.
# The behaviour they protected is still proven by the tests below and by 238.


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
    with pytest.raises(CompleteInputRefused, match="incomplete review input"):
        judge.build_prompt(criteria, patch, gate_results=gates)
    assert diffcheck.check_output(cell.root, 'worktree', base_ref=cell.base).size_refusal is not None
    for insufficient in (replace(grant, output_bytes=98304),
                         replace(grant, review_bytes=output),
                         replace(grant, provider_input_bytes=full - 1)):
        with pytest.raises(CompleteInputRefused):
            judge.complete_review_preflight(criteria, patch, insufficient, gates)

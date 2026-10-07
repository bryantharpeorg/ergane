"""237 uses the accepted 238 reader; fixture grants never create live authority."""
from dataclasses import replace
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


def test_accepted_reader_is_reused_without_candidate_upgrade():
    for name in ('factory/verify/judge.py', 'factory/verify/diffcheck.py',
                 'factory/verify/factory_yaml.py', 'factory/activities/verify_activities.py',
                 'factory/activities/agent_activities.py', 'factory/workgraph/workflow.py',
                 'factory/workgraph/worktree.py', 'tests/test_238_complete_review_input.py'):
        assert (ROOT / name).read_bytes() == subprocess.check_output(
            ['git', 'show', f'{READER}:{name}'], cwd=ROOT), name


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

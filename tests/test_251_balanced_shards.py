"""Reviewed module splits preserve exact ownership and individual costs."""
import json
import subprocess
from pathlib import Path

import pytest

from scripts.ci_evidence import partition, timing_history
from tests.test_220_partition_inventory import (
    IDENTITY, _assert_exact_assignment, _groups, _timings, _write_suite,
)


@pytest.fixture
def split_inputs(tmp_path):
    suite = _write_suite(tmp_path / 'suite')
    inventory = partition.collect_inventory(suite, ('-q',))
    ids = [entry['nodeid'] for entry in inventory['selected']]
    costs = dict(zip(ids, (30, 2, 5, 7, 20, 3), strict=True))
    return inventory, costs, _timings(tmp_path, inventory, costs)


def test_declared_modules_split_every_case_at_its_own_cost(split_inputs, tmp_path):
    inventory, costs, timings = split_inputs
    groups = _groups(tmp_path, value={'version': 1,
        'split_modules': ['test_alpha.py', 'test_gamma.py']})
    arguments = dict(inventory=inventory, timings_path=timings, groups_path=groups, **IDENTITY)
    plan = partition.build_plan(**arguments, workers=4)
    _assert_exact_assignment(plan, inventory)
    assert partition.validate_plan(plan=plan, **arguments) == []
    weights = plan['report']['group_seconds']
    for node, cost in costs.items():
        if node.startswith(('test_alpha.py::', 'test_gamma.py::')):
            assert weights[f'split:{node}']['planned'] == cost
        else:
            assert f'split:{node}' not in weights
    assert weights['module:test_beta.py']['planned'] == 12
    assert plan['report']['longest_group']['seconds'] == 30


@pytest.mark.parametrize('policy,message', [
    ({'split_modules': ['test_absent.py']}, 'unknown split module: test_absent.py'),
    ({'split_modules': ['test_alpha.py', 'test_alpha.py']}, 'duplicate split module'),
    ({'split_modules': 'test_alpha.py'}, 'group policy lists'),
    ({'split_modules': ['test_alpha.py'], 'coupled_groups': [
        {'id': 'shared', 'nodeids': ['test_alpha.py::test_alpha_slow',
                                    'test_alpha.py::test_alpha_fast']}]}, 'more than one group'),
    ({'corpus_splits': [{'nodeid': 'test_alpha.py::test_alpha_slow', 'proof': {}}]},
     'undeclared module split'),
    ({'corpus_splits': [{'nodeid': 'test_gamma.py::test_gamma_member[a]', 'proof': {}}]},
     'undeclared module split'),
])
def test_invalid_split_declarations_refuse(split_inputs, tmp_path, policy, message):
    inventory, _, timings = split_inputs
    groups = _groups(tmp_path, value={'version': 1, **policy})
    with pytest.raises(partition.PartitionError, match=message):
        partition.build_plan(inventory=inventory, timings_path=timings,
            groups_path=groups, workers=4, **IDENTITY)


def test_split_policy_drift_refuses_previously_valid_plan(split_inputs, tmp_path):
    inventory, _, timings = split_inputs
    groups = _groups(tmp_path, value={'version': 1, 'split_modules': ['test_alpha.py']})
    arguments = dict(inventory=inventory, timings_path=timings, groups_path=groups, **IDENTITY)
    plan = partition.build_plan(**arguments, workers=4)
    assert partition.validate_plan(plan=plan, **arguments) == []
    groups.write_text(json.dumps({'version': 1}))
    assert partition.validate_plan(plan=plan, **arguments)


def test_declared_module_deselected_by_lane_remains_known(split_inputs, tmp_path):
    full, costs, _ = split_inputs
    selected = partition.collect_inventory(Path(full['rootdir']), ('-q', '-k', 'not gamma'))
    assert len(selected['deselected']) == 2
    groups = _groups(tmp_path, value={'version': 1, 'split_modules': ['test_alpha.py', 'test_gamma.py']})
    timings = _timings(tmp_path, selected, costs)
    arguments = dict(inventory=selected, timings_path=timings, groups_path=groups, **IDENTITY)
    plan = partition.build_plan(**arguments, workers=2)
    _assert_exact_assignment(plan, selected)
    assert partition.validate_plan(plan=plan, **arguments) == []
    assert not any('gamma' in node for p in plan['partitions'] for node in p['nodeids'])


def test_repository_hosted_plan_is_complete_and_within_target(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    head = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    inventory = partition.collect_inventory(repo, ('tests', '-q'))
    lock = repo / 'uv.lock'
    record = timing_history.scheduling_record(timing_history.declared(repo), inventory,
        partition._timing_binding(inventory, head, lock.read_bytes()), runner_class='hosted')
    timings = tmp_path / 'timings.json'
    timings.write_bytes(partition._canonical_bytes(record))
    groups = repo / 'scripts/ci_evidence/groups.json'
    arguments = dict(inventory=inventory, timings_path=timings, groups_path=groups,
        checkout_sha=head, dependency_lock_path=lock)
    plan = partition.build_plan(**arguments, workers=8, profile='hosted-8')
    _assert_exact_assignment(plan, inventory)
    assert partition.validate_plan(plan=plan, **arguments) == []
    assert len(plan['partitions']) == 8
    assert max(p['planned_seconds'] for p in plan['partitions']) <= 780
    modules = {entry['nodeid'].split('::', 1)[0] for entry in inventory['selected']}
    assert len(record['estimates']['known_modules']) / len(modules) >= .95
    policy = json.loads(groups.read_bytes())
    assert set(policy['split_modules']) == {'tests/test_219_validator_parity.py',
        'tests/test_237_combined_pipeline.py', 'tests/test_233_activation_stage_regression.py'}
    local_record = timing_history.scheduling_record(timing_history.declared(repo), inventory,
        partition._timing_binding(inventory, head, lock.read_bytes()), runner_class='local')
    local_timings = tmp_path / 'local-timings.json'
    local_timings.write_bytes(partition._canonical_bytes(local_record))
    local_plan = partition.build_plan(**{**arguments, 'timings_path': local_timings}, workers=4, profile='local-4')
    for declaration in policy['coupled_groups']:
        scoped = local_plan if declaration.get('scope', 'external') == 'host-local' else plan
        owners = [p for p in scoped['partitions'] if set(p['nodeids']) & set(declaration['nodeids'])]
        assert len(owners) == 1
        assert set(declaration['nodeids']) <= set(owners[0]['nodeids'])

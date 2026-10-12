"""Reviewed module splits preserve exact ownership and individual costs."""
import json

import pytest

from scripts.ci_evidence import partition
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

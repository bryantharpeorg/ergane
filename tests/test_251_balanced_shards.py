"""Reviewed module splits affect hosted scheduling, with exact ownership."""
import json

import pytest

from scripts.ci_evidence import execution_profiles, partition
from tests.test_220_partition_inventory import (
    IDENTITY, _assert_exact_assignment, _groups, _timings,
)


@pytest.fixture
def split_inputs(tmp_path):
    suite = tmp_path / 'suite'
    suite.mkdir()
    (suite / 'test_heavy.py').write_text(
        "import pytest\n"
        "@pytest.mark.parametrize('value', ['a', 'b'])\n"
        "def test_member(value): pass\n"
        "def test_plain(): pass\n")
    (suite / 'test_whole.py').write_text(
        'def test_one(): pass\ndef test_two(): pass\n')
    inventory = partition.collect_inventory(suite, ('-q',))
    ids = [e['nodeid'] for e in inventory['selected']]
    costs = dict(zip(ids, [700.0, 20.0, 5.0, 2.0, 3.0], strict=True))
    arguments = dict(inventory=inventory, timings_path=_timings(tmp_path, inventory, costs),
        groups_path=_groups(tmp_path, value={'version': 1, 'split_modules': ['test_heavy.py']}),
        workers=8, profile=execution_profiles.HOSTED, **IDENTITY)
    return arguments, ids, costs


def test_declared_module_splits_plain_and_parametrized_cases_with_individual_weights(split_inputs):
    arguments, ids, costs = split_inputs
    plan = partition.build_plan(**arguments)
    _assert_exact_assignment(plan, arguments['inventory'])
    groups = plan['report']['group_seconds']
    assert set(groups) == {*(f'split:{n}' for n in ids[:3]), 'module:test_whole.py'}
    assert {n: groups[f'split:{n}']['planned'] for n in ids[:3]} == {n: costs[n] for n in ids[:3]}
    assert groups['module:test_whole.py']['planned'] == 5
    assert partition.validate_plan(plan=plan, **{k: v for k, v in arguments.items()
        if k not in ('workers', 'profile')}) == []


@pytest.mark.parametrize('policy,message', [
    ({'split_modules': ['test_absent.py']}, 'unknown split module'),
    ({'split_modules': ['test_heavy.py', 'test_heavy.py']}, 'duplicate split module'),
    ({'split_modules': ['test_heavy.py'], 'coupled_groups': [{
        'id': 'shared', 'scope': 'host-local', 'nodeids': [
            'test_heavy.py::test_member[a]', 'test_heavy.py::test_member[b]',
            'test_heavy.py::test_plain']} ]}, 'split module.*coupled'),
    ({'corpus_splits': [{'nodeid': 'test_whole.py::test_one', 'proof': {}}]},
        'undeclared.*split'),
    ({'coupled_groups': [
        {'id': 'one', 'nodeids': ['test_whole.py::test_one', 'test_whole.py::test_two']},
        {'id': 'two', 'nodeids': ['test_whole.py::test_one', 'test_whole.py::test_two']}]},
        'more than one group'),
])
def test_invalid_declarations_refuse_attributably(split_inputs, policy, message):
    arguments, _, _ = split_inputs
    arguments['groups_path'].write_text(json.dumps({'version': 1, **policy}))
    with pytest.raises(partition.PartitionError, match=message):
        partition.build_plan(**arguments)


def test_local_profile_keeps_declared_modules_whole_with_identical_membership(split_inputs):
    arguments, ids, _ = split_inputs
    arguments.update(workers=4, profile=execution_profiles.LOCAL)
    declared = partition.build_plan(**arguments)
    _assert_exact_assignment(declared, arguments['inventory'])
    assert set(declared['report']['group_seconds']) == {
        'module:test_heavy.py', 'module:test_whole.py'}
    arguments['groups_path'].write_text(json.dumps({'version': 1}))
    whole = partition.build_plan(**arguments)
    assert declared['partitions'] == whole['partitions']
    assert declared['report'] == whole['report']
    assert {n for p in declared['partitions'] for n in p['nodeids']} == set(ids)

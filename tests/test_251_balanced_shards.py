"""Reviewed module splits affect hosted scheduling, with exact ownership."""
import json
import subprocess
from pathlib import Path

import pytest

from scripts.ci_evidence import execution_profiles, partition, timing_history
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


def test_committed_policy_balances_fresh_hosted_inventory_and_preserves_local_membership(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    checkout = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    inventory = partition.collect_inventory(repo, ('-o', 'addopts=', '-q'))
    ids = [entry['nodeid'] for entry in inventory['selected']]
    policy_path = repo / 'scripts/ci_evidence/groups.json'
    policy = json.loads(policy_path.read_text())
    assert policy['split_modules'] == [
        'tests/test_219_validator_parity.py', 'tests/test_237_combined_pipeline.py']
    observations = timing_history.declared(repo)
    hosted = [o for o in observations if o['provenance']['runner_class'] == 'hosted']
    covered = {m for o in hosted for m in o.get('modules', {})} | {
        n.split('::', 1)[0] for o in hosted for n in o.get('nodes', {})}
    modules = {n.split('::', 1)[0] for n in ids}
    assert len(covered & modules) / len(modules) >= .95
    binding = partition._timing_binding(inventory, checkout, (repo / 'uv.lock').read_bytes())
    arguments = dict(inventory=inventory, checkout_sha=checkout,
        dependency_lock_path=repo / 'uv.lock', groups_path=policy_path)
    plans = {}
    for runner, profile, workers in [('hosted', execution_profiles.HOSTED, 8),
                                     ('local', execution_profiles.LOCAL, 4)]:
        timings = tmp_path / f'{runner}.json'
        timings.write_bytes(partition._canonical_bytes(timing_history.scheduling_record(
            observations, inventory, binding, runner_class=runner)))
        plan = partition.build_plan(**arguments, timings_path=timings, profile=profile, workers=workers)
        _assert_exact_assignment(plan, inventory)
        assert partition.validate_plan(plan=plan, **arguments, timings_path=timings) == []
        plans[runner] = plan
    assert len(plans['hosted']['partitions']) == 8
    assert max(plans['hosted']['report']['worker_seconds']) <= 780
    groups = plans['hosted']['report']['group_seconds']
    observed_nodes = {n: c for o in hosted for n, c in o.get('nodes', {}).items()}
    for node in ids:
        if node.split('::', 1)[0] in policy['split_modules']:
            assert groups[f'split:{node}']['planned'] == observed_nodes[node]['total_seconds']
    assert 'module:tests/test_233_activation_stage_regression.py' in groups
    for module in policy['split_modules']:
        assert f'module:{module}' in plans['local']['report']['group_seconds']
    del policy['split_modules']
    whole = tmp_path / 'whole-groups.json'
    whole.write_text(json.dumps(policy))
    local_whole = partition.build_plan(**{**arguments, 'groups_path': whole},
        timings_path=tmp_path / 'local.json', profile=execution_profiles.LOCAL, workers=4)
    assert local_whole['partitions'] == plans['local']['partitions']

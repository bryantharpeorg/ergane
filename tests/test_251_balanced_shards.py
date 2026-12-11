"""Reviewed module splits affect hosted and local scheduling with exact ownership."""
import json
import math
import os
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

from scripts.ci_evidence import execution_profiles, partition, timing_history
from tests.test_220_partition_inventory import (
    IDENTITY, _assert_exact_assignment, _groups, _timings,
)

#: The hosted shard budget: the largest of the 8 hosted workers' planned seconds.
HOSTED_WORKER_BUDGET_S = 780


class HostedBudgetWarning(UserWarning):
    """The planned hosted max worker is over its budget. This flags; it never fails."""


def _flag_hosted_budget(seconds, label):
    # Bryan, 2026-10-15: a slow plan is flagged, not failed. The planned time
    # comes from committed hints that charge every new or changed module a
    # flat estimate until they are refreshed, so a hard bound failed builders'
    # handoffs over checks outside their Writes (257 on 10-14, 258 on 10-15).
    # Correctness (exact assignment, balance and allowance) still asserts.
    if seconds > HOSTED_WORKER_BUDGET_S:
        warnings.warn(HostedBudgetWarning(
            f'{label}: planned hosted max worker {seconds:.3f}s exceeds the '
            f'{HOSTED_WORKER_BUDGET_S}s budget; refresh '
            'scripts/ci_evidence/hosted-timings.json (251 FR-003)'), stacklevel=2)


#: The share of collected test modules the committed hosted timings should cover.
HOSTED_COVERAGE_FLOOR = 0.95


class HostedCoverageWarning(UserWarning):
    """The committed hosted timings cover too few collected modules. This flags; it never fails."""


def _flag_hosted_coverage(covered, collected, label):
    # D-091, 2026-12-06: a missing timing degrades the balance, not the gate.
    # A committed hosted observation covers its own run completely
    # (ingest_junit refuses less), so coverage under 100% only counts modules
    # added since the refresh. The planner charges each of them the hosted
    # unknown-group estimate. A worktree pinned before a refresh cannot see it,
    # so a hard floor failed correct work (275 US1, 276 US1 and US2, #941).
    ratio = covered / collected
    if ratio < HOSTED_COVERAGE_FLOOR:
        warnings.warn(HostedCoverageWarning(
            f'{label}: committed hosted timings cover {covered} of {collected} '
            f'collected test modules ({ratio:.4f}), under the '
            f'{HOSTED_COVERAGE_FLOOR} floor; refresh '
            'scripts/ci_evidence/hosted-timings.json (251 FR-003)'), stacklevel=2)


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


def test_local_profile_applies_declared_splits_and_keeps_other_modules_whole(split_inputs):
    arguments, ids, costs = split_inputs
    arguments.update(workers=4, profile=execution_profiles.LOCAL)
    declared = partition.build_plan(**arguments)
    _assert_exact_assignment(declared, arguments['inventory'])
    assert set(declared['report']['group_seconds']) == {
        *(f'split:{n}' for n in ids[:3]), 'module:test_whole.py'}
    assert {n: declared['report']['group_seconds'][f'split:{n}']['planned']
        for n in ids[:3]} == {n: costs[n] for n in ids[:3]}
    arguments['groups_path'].write_text(json.dumps({'version': 1}))
    whole = partition.build_plan(**arguments)
    _assert_exact_assignment(whole, arguments['inventory'])
    assert set(whole['report']['group_seconds']) == {'module:test_heavy.py', 'module:test_whole.py'}
    assert {n for p in declared['partitions'] for n in p['nodeids']} == set(ids)


def _committed_plans(repo, tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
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
    assert hosted, 'no hosted timing observation is declared'
    _flag_hosted_coverage(len(covered & modules), len(modules), 'committed policy')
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
    _flag_hosted_budget(max(plans['hosted']['report']['worker_seconds']), 'committed policy')
    groups = plans['hosted']['report']['group_seconds']
    observed_nodes = {n: c for o in hosted for n, c in o.get('nodes', {}).items()}
    for node in ids:
        if node.split('::', 1)[0] in policy['split_modules']:
            expected = (observed_nodes[node]['total_seconds'] if node in observed_nodes
                else plans['hosted']['timing_records']['estimates']['durations'][node])
            assert groups[f'split:{node}']['planned'] == expected
    assert 'module:tests/test_233_activation_stage_regression.py' in groups
    local_groups = plans['local']['report']['group_seconds']
    for module in policy['split_modules']:
        assert f'module:{module}' not in local_groups
        for node in ids:
            if node.split('::', 1)[0] == module:
                assert local_groups[f'split:{node}']['planned'] == groups[f'split:{node}']['planned']
    assert 'module:tests/test_233_activation_stage_regression.py' in local_groups
    assert not any(g.startswith('split:tests/test_233_activation_stage_regression.py') for g in local_groups)
    del policy['split_modules']
    whole = tmp_path / 'whole-groups.json'
    whole.write_text(json.dumps(policy))
    local_whole = partition.build_plan(**{**arguments, 'groups_path': whole},
        timings_path=tmp_path / 'local.json', profile=execution_profiles.LOCAL, workers=4)
    _assert_exact_assignment(local_whole, inventory)
    assert local_whole['partitions'] != plans['local']['partitions']
    return plans


def test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only(tmp_path):
    _committed_plans(Path(__file__).resolve().parents[1], tmp_path)


def _copy_current_source(repo, scratch):
    scratch.mkdir()
    # Copy current source, including uncommitted implementation, without caches.
    paths = subprocess.check_output(['git', '-C', str(repo), 'ls-files', '-z',
        '--cached', '--others', '--exclude-standard'], text=True).split('\0')
    for name in sorted(set(paths) - {''}):
        source = repo / name
        if not os.path.lexists(source):
            # Listed by the index but gone from the tree: a staged file the
            # builder then moved or deleted (276 US2, 2026-12-06). The tree as
            # it stands is what this copies, so it is left out.
            continue
        target = scratch / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target, follow_symlinks=False)
    subprocess.run(['git', 'init', '-q', str(scratch)], check=True)
    subprocess.run(['git', '-C', str(scratch), 'add', '-A'], check=True)
    subprocess.run(['git', '-C', str(scratch), '-c', 'user.name=fixture',
        '-c', 'user.email=fixture@example.test', 'commit', '-qm', 'scratch'], check=True)


def test_extra_spec_keeps_hosted_balance_and_live_repository_check(tmp_path):
    repo = Path(__file__).resolve().parents[1]
    scratch = tmp_path / 'repository'
    _copy_current_source(repo, scratch)
    plans = []
    for label in ('unchanged', 'extra-spec'):
        if label == 'extra-spec':
            extra = scratch / 'specs/999-251-growth-control'
            extra.mkdir()
            (extra / 'spec.md').write_text('# Throwaway spec for collection growth\n')
            # Grow one whole module by construction. Once the committed hints are
            # refreshed from a current run (FR-003), no module has grown on its
            # own, and the grown-module check below must still be exercised. The
            # module is whole, uncoupled and cheap.
            grown = scratch / 'tests/test_env_rename.py'
            grown.write_text(grown.read_text() + '\n\ndef test_251_growth_control_case():\n    pass\n')
        plans.append(_committed_plans(scratch, tmp_path / label)['hosted'])
        # Exercise the suite's controls in each copy, excluding this test to
        # avoid recursive scratch copies. Heavy modules are only collected. The
        # other two scratch-copy tests are excluded for the same reason.
        result = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-o', 'addopts=',
            'tests/test_251_balanced_shards.py', '-k',
            'not extra_spec and not added_since and not no_declared'],
            cwd=scratch, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        assert result.returncode == 0, result.stdout
        print(f'{label} live check: {result.stdout.strip().splitlines()[-1]}')
    before, after = plans
    old_ids = {e['nodeid'] for e in before['inventory']['selected']}
    new_ids = {e['nodeid'] for e in after['inventory']['selected']}
    added = new_ids - old_ids
    assert old_ids < new_ids
    estimates = after['timing_records']['estimates']
    observed_nodes = {n: c for o in timing_history.declared(scratch)
        if o['provenance']['runner_class'] == 'hosted' for n, c in o.get('nodes', {}).items()}
    for node in added:
        module = node.split('::', 1)[0]
        recorded = [c['total_seconds'] for n, c in observed_nodes.items()
                    if n.split('::', 1)[0] == module]
        if recorded:
            assert estimates['durations'][node] == pytest.approx(max(
                sum(recorded) / len(recorded), estimates['growth_unknown_seconds']))
    allowance = sum(estimates['durations'][node] for node in added)
    before_max = max(before['report']['worker_seconds'])
    after_max = max(after['report']['worker_seconds'])
    print(f'scratch hosted-8: before={before_max:.3f}s after={after_max:.3f}s '
        f'added_cases={len(added)} allowance={allowance:.3f}s')
    for label, plan in zip(('unchanged', 'extra-spec'), plans, strict=True):
        print(f"{label} worker_seconds={plan['report']['worker_seconds']}")
    print(f"growth_unknown_seconds={estimates['growth_unknown_seconds']:.9f} "
          f"grown_modules={estimates['grown_modules']}")
    _flag_hosted_budget(after_max, 'extra spec')
    assert after_max <= before_max + allowance
    historical = {m: c for o in timing_history.declared(scratch)
        if o['provenance']['runner_class'] == 'hosted' for m, c in o.get('modules', {}).items()}
    # Check every grown whole module, including modules already enlarged by
    # this story's tests. The extra spec's case itself is in a split module,
    # whose node-level allowance is checked above.
    grew = {module for module, cost in historical.items()
            if sum(n.split('::', 1)[0] == module for n in new_ids) > cost['count']}
    assert grew
    for module in grew:
        cost = historical[module]
        count = sum(n.split('::', 1)[0] == module for n in new_ids)
        assert module in estimates['grown_modules']
        assert estimates['module_estimates'][module] == pytest.approx(
            cost['total_seconds'] + (count - cost['count']) * max(
                cost['total_seconds'] / cost['count'], estimates['growth_unknown_seconds']))


def test_an_over_budget_hosted_plan_is_flagged_not_failed():
    with pytest.warns(HostedBudgetWarning, match='781.000s exceeds the 780s budget'):
        _flag_hosted_budget(781.0, 'control')
    with warnings.catch_warnings():
        warnings.simplefilter('error', HostedBudgetWarning)
        _flag_hosted_budget(float(HOSTED_WORKER_BUDGET_S), 'control')


def test_a_short_hosted_coverage_is_flagged_not_failed():
    with pytest.warns(HostedCoverageWarning, match=(
            r'control: committed hosted timings cover 501 of 528 collected test modules '
            r'\(0\.9489\), under the 0\.95 floor; refresh '
            r'scripts/ci_evidence/hosted-timings\.json \(251 FR-003\)')):
        _flag_hosted_coverage(501, 528, 'control')
    with warnings.catch_warnings():
        warnings.simplefilter('error', HostedCoverageWarning)
        _flag_hosted_coverage(95, 100, 'control')
        _flag_hosted_coverage(528, 528, 'control')


def test_modules_added_since_the_refresh_flag_and_still_plan(tmp_path):
    scratch = tmp_path / 'repository'
    _copy_current_source(Path(__file__).resolve().parents[1], scratch)
    # The counts _committed_plans flags, counted the way it counts them.
    inventory = partition.collect_inventory(scratch, ('-o', 'addopts=', '-q'))
    modules = {e['nodeid'].split('::', 1)[0] for e in inventory['selected']}
    hosted = [o for o in timing_history.declared(scratch)
        if o['provenance']['runner_class'] == 'hosted']
    covered = {m for o in hosted for m in o.get('modules', {})} | {
        n.split('::', 1)[0] for o in hosted for n in o.get('nodes', {})}
    covered &= modules
    # The fewest modules that take coverage under the floor. Exactly at the
    # floor does not flag.
    missing = max(1, math.floor(len(covered) / HOSTED_COVERAGE_FLOOR - len(modules)) + 1)
    added = []
    for n in range(missing):
        module = f'tests/test_277_added_since_refresh_{n}.py'
        (scratch / module).write_text('def test_case():\n    pass\n')
        added.append(module)
    subprocess.run(['git', '-C', str(scratch), 'add', '-A'], check=True)
    subprocess.run(['git', '-C', str(scratch), '-c', 'user.name=fixture',
        '-c', 'user.email=fixture@example.test', 'commit', '-qm', 'added'], check=True)
    with pytest.warns(HostedCoverageWarning, match=(
            f'committed hosted timings cover {len(covered)} of {len(modules) + missing} '
        )) as flagged:
        plans = _committed_plans(scratch, tmp_path / 'plans')
    print(f'{HostedCoverageWarning.__name__}: {flagged[0].message.args[0]}')
    estimates = plans['hosted']['timing_records']['estimates']
    for module in added:
        assert estimates['module_estimates'][module] == estimates['unknown_group_seconds']


def test_no_declared_hosted_observation_still_fails(tmp_path):
    scratch = tmp_path / 'repository'
    _copy_current_source(Path(__file__).resolve().parents[1], scratch)
    policy_path = scratch / 'scripts/ci_evidence/groups.json'
    policy = json.loads(policy_path.read_text())
    del policy['timing_history_file']
    policy_path.write_text(json.dumps(policy))
    subprocess.run(['git', '-C', str(scratch), 'add', '-A'], check=True)
    subprocess.run(['git', '-C', str(scratch), '-c', 'user.name=fixture',
        '-c', 'user.email=fixture@example.test', 'commit', '-qm', 'no history'], check=True)
    with pytest.raises(AssertionError, match='no hosted timing observation is declared'):
        _committed_plans(scratch, tmp_path / 'plans')


def test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy(tmp_path):
    repo = tmp_path / 'repository'
    repo.mkdir()
    (repo / 'kept.txt').write_text('kept')
    (repo / 'gone.txt').write_text('gone')
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), 'add', 'kept.txt', 'gone.txt'], check=True)
    subprocess.run(['git', '-C', str(repo), '-c', 'user.name=fixture',
        '-c', 'user.email=fixture@example.test', 'commit', '-qm', 'files'], check=True)
    # Deleted from the tree, with the deletion left unstaged.
    (repo / 'gone.txt').unlink()
    (repo / 'new.txt').write_text('untracked')
    (repo / 'link').symlink_to('kept.txt')
    copy = tmp_path / 'copy'
    _copy_current_source(repo, copy)
    assert (copy / 'kept.txt').read_text() == 'kept'
    assert (copy / 'new.txt').read_text() == 'untracked'
    assert os.readlink(copy / 'link') == 'kept.txt'
    assert not os.path.lexists(copy / 'gone.txt')

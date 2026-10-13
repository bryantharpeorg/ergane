"""Host declarations, relative history and exact local allocations."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.ci_evidence import execution_profiles as profiles
from scripts.ci_evidence import parallel_gate as gate, partition, timing_history
from tests.test_237_parallel_gate import fixture_repo
from tests.test_220_partition_inventory import _assert_exact_assignment

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('name,width', [(None, 4), ('local-4', 4), ('local-8', 8), ('local-12', 12)])
def test_local_declaration_is_reviewed_and_defaults_to_four(name, width):
    environment = {} if name is None else {'ERGANE_LOCAL_PROFILE': name}
    allocation = profiles.local_profile(environment, usable_cpus=20)
    assert allocation == profiles.profile(f'local-{width}')
    assert allocation['workers'] == allocation['total_cpus'] == width
    assert allocation['vms'] == 1 and allocation['executors_per_vm'] == width


@pytest.mark.parametrize('name', ['local-16', 'hosted-8', '', '12'])
def test_foreign_and_unknown_host_declarations_refuse(name):
    with pytest.raises(ValueError, match='profile'):
        profiles.local_profile({'ERGANE_LOCAL_PROFILE': name}, usable_cpus=20)


@pytest.mark.parametrize('width', [4, 8, 12])
def test_declared_profile_never_oversubscribes(width):
    with pytest.raises(ValueError, match='CPU'):
        profiles.local_profile({'ERGANE_LOCAL_PROFILE': f'local-{width}'}, usable_cpus=width - 1)
    assert profiles.local_profile({'ERGANE_LOCAL_PROFILE': f'local-{width}'}, usable_cpus=width)['workers'] == width


def test_hosted_history_is_relative_local_fallback_and_local_history_wins():
    ids = ['tests/test_split.py::test_a', 'tests/test_whole.py::test_b']
    hosted = {'schema': timing_history.SCHEMA, 'provenance': {'runner_class': 'hosted'},
        'nodes': {ids[0]: {'total_seconds': 17, 'observed_seconds': 17},
                  ids[1]: {'total_seconds': 31, 'observed_seconds': 31}},
        'diagnostic': False, 'acceptance': 'not-evidence-of-current-pass'}
    before = copy.deepcopy(hosted)
    hints = timing_history.estimates([hosted], ids, runner_class='local')
    assert hints['durations'] == dict(zip(ids, [17, 31], strict=True))
    assert hints['module_estimates'] == {'tests/test_split.py': 17, 'tests/test_whole.py': 31}
    assert hints['unknown_count'] == 0
    assert hints['weight_source'] == 'hosted-relative-fallback'
    assert hints['acceptance'] == 'not-evidence-of-current-pass'
    assert hosted == before
    local = copy.deepcopy(hosted)
    local['provenance']['runner_class'] = 'local'
    for cost in local['nodes'].values():
        cost.update(total_seconds=3, observed_seconds=3)
    own = timing_history.estimates([hosted, local], ids, runner_class='local')
    assert own['weight_source'] == 'local'
    assert set(own['durations'].values()) == {3}


def test_local_record_requires_matching_inventory_before_preferring_local_history():
    node = 'tests/test_one.py::test_one'
    inventory = {'selected': [{'nodeid': node}]}
    binding = {'inventory_sha256': 'current'}
    local = {'schema': timing_history.SCHEMA,
        'provenance': {'runner_class': 'local', 'inventory_sha256': 'old'},
        'nodes': {node: {'total_seconds': 999, 'observed_seconds': 999}},
        'diagnostic': False, 'acceptance': 'not-evidence-of-current-pass'}
    hosted = copy.deepcopy(local)
    hosted['provenance']['runner_class'] = 'hosted'
    hosted['nodes'][node].update(total_seconds=7, observed_seconds=7)
    record = timing_history.scheduling_record([local, hosted], inventory, binding, runner_class='local')
    assert record['estimates']['durations'][node] == 7
    assert record['estimates']['weight_source'] == 'hosted-relative-fallback'
    local['provenance']['inventory_sha256'] = 'current'
    own = timing_history.scheduling_record([local, hosted], inventory, binding, runner_class='local')
    assert own['estimates']['durations'][node] == 999
    assert own['estimates']['weight_source'] == 'local'


@pytest.mark.parametrize('width', [4, 8, 12])
@pytest.mark.parametrize('scaled', [False, True])
def test_run_uses_resolved_budget_before_launch(tmp_path, monkeypatch, width, scaled):
    repo = fixture_repo(tmp_path / 'repo')
    monkeypatch.setenv('ERGANE_LOCAL_PROFILE', f'local-{width}')
    monkeypatch.delenv('ERGANE_PARALLEL_EXECUTOR', raising=False)
    monkeypatch.setattr(gate.os, 'sched_getaffinity', lambda pid: set(range(20)))
    monkeypatch.setattr(gate, 'snapshot', lambda *args: None)
    launches = []
    def spawn(command, cwd, root, environment, timeout, cpus, policy, deadline):
        launches.append(cpus)
        read_fd, producer_fd = gate.os.pipe()
        gate.os.close(read_fd)
        return SimpleNamespace(pid=100 + len(launches), poll=lambda: 0, wait=lambda: 0), producer_fd, SimpleNamespace(close=lambda: None)
    monkeypatch.setattr(gate, 'spawn_owned', spawn)
    monkeypatch.setattr(gate, 'consume', lambda repo, output: gate.read(output / 'supervisor.json'))
    output = repo / '.cache/result'
    result = gate.run(repo, output, timeout=30, scaled=scaled)
    bound = 1 if scaled else width
    assert result['maximum_workers'] == bound
    assert result['cpu_budget'] == list(range(bound))
    assert launches and all(cpus == result['cpu_budget'] for cpus in launches)
    assert gate.read(output / 'plan.json')['execution_profile'] == profiles.profile(f'local-{width}')


@pytest.mark.parametrize('name,cpus', [('local-16', 20), ('local-12', 8)])
def test_bad_declaration_refuses_before_collection_or_execution(tmp_path, monkeypatch, name, cpus):
    monkeypatch.setenv('ERGANE_LOCAL_PROFILE', name)
    monkeypatch.delenv('ERGANE_PARALLEL_EXECUTOR', raising=False)
    monkeypatch.setattr(gate.os, 'sched_getaffinity', lambda pid: set(range(cpus)))
    monkeypatch.setattr(partition, 'collect_inventory', lambda *args: pytest.fail('must refuse before collection'))
    with pytest.raises((gate.Refusal, ValueError), match='profile|CPU'):
        gate.run(tmp_path, tmp_path / '.cache/result', timeout=30)


@pytest.mark.parametrize('width', [4, 8, 12])
@pytest.mark.parametrize('bound', [1, 4, 8, 12, 5, True])
def test_consumer_accepts_only_the_recorded_declared_bound(tmp_path, monkeypatch, width, bound):
    monkeypatch.setenv('ERGANE_LOCAL_PROFILE', f'local-{width}')
    monkeypatch.setattr(gate.os, 'sched_getaffinity', lambda pid: set(range(20)))
    source = {'head': 'a' * 40}
    monkeypatch.setattr(gate, 'source_identity', lambda repo: source)
    gate.write(tmp_path / 'supervisor.json', {'schema': gate.SCHEMA, 'source': source,
        'cancelled': False, 'maximum_workers': bound, 'cpu_budget': list(range(int(bound)))})
    gate.write(tmp_path / 'plan.json', {'workers': width, 'execution_profile': profiles.profile(f'local-{width}')})
    # Crossing this seam proves the resource/profile checks accepted; the
    # existing real-consumer controls audit all downstream raw evidence.
    collected = []
    policy = tmp_path / 'scripts/ci_evidence/groups.json'
    policy.parent.mkdir(parents=True)
    policy.write_text('{}')
    (tmp_path / 'groups.json').write_text('{}')
    def collect(*args):
        collected.append(True)
        raise gate.Refusal('resource checks passed')
    monkeypatch.setattr(partition, 'collect_inventory', collect)
    report = gate.consume(tmp_path, tmp_path)
    allowed = type(bound) is int and bound in (1, width)
    assert bool(collected) is allowed, report
    assert report['errors'] == ['resource checks passed' if allowed else 'invalid supervisor worker bound']


@pytest.mark.parametrize('width', [4, 8, 12])
def test_production_local_plan_uses_hosted_weights_and_reviewed_splits(tmp_path, width):
    inventory = partition.collect_inventory(ROOT, gate.ARGS)
    source = gate.source_identity(ROOT)
    observations = timing_history.declared(ROOT)
    assert any(o['provenance']['runner_class'] == 'hosted' for o in observations)
    assert not any(o['provenance']['runner_class'] == 'local'
        and o['provenance']['inventory_sha256'] == inventory['binding']['inventory_sha256'] for o in observations)
    record = timing_history.scheduling_record(observations, inventory,
        partition._timing_binding(inventory, source['head'], (ROOT / 'uv.lock').read_bytes()), runner_class='local')
    timings = tmp_path / 'timings.json'
    gate.write(timings, record)
    plan = partition.build_plan(inventory=inventory, timings_path=timings,
        groups_path=ROOT / 'scripts/ci_evidence/groups.json', workers=width, profile=f'local-{width}',
        checkout_sha=source['head'], dependency_lock_path=ROOT / 'uv.lock')
    _assert_exact_assignment(plan, inventory)
    assert record['estimates']['weight_source'] == 'hosted-relative-fallback'
    assert record['estimates']['known_modules']
    assert record['acceptance'] == 'not-evidence-of-current-pass'
    groups = plan['report']['group_seconds']
    for node in [e['nodeid'] for e in inventory['selected']]:
        module = node.split('::', 1)[0]
        if module in ('tests/test_219_validator_parity.py', 'tests/test_237_combined_pipeline.py'):
            assert groups[f'split:{node}']['planned'] == record['estimates']['durations'][node]
    assert 'module:tests/test_233_activation_stage_regression.py' in groups
    assert not any(g.startswith('split:tests/test_233_activation_stage_regression.py') for g in groups)
    exclusive = [p for p in plan['partitions'] if any(g.startswith('coupled:exclusive-') for g in p['group_ids'])]
    assert len(exclusive) == 1 and all(g.startswith('coupled:exclusive-') for g in exclusive[0]['group_ids'])
    concurrent = [p for p in plan['partitions'] if p not in exclusive]
    assert len(concurrent) == width - 1
    loads = [p['planned_seconds'] for p in concurrent]
    largest_group = max(groups[g]['planned'] for p in concurrent for g in p['group_ids'])
    # Operator's interpretation: the lower bound includes indivisible work,
    # excluding the exclusive group's reserved executor and weight.
    ideal = max(sum(loads) / len(concurrent), largest_group)
    assert max(loads) <= 1.15 * ideal

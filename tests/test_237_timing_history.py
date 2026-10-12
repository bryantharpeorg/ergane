"""Historical phase costs are hints, never a current execution verdict."""
import copy
import hashlib
import json
from xml.etree import ElementTree as ET

import pytest

from scripts.ci_evidence import timing_history as history
from tests.test_220_partition_inventory import regression_inputs


def sample(tmp_path, *, partial=False, failed=False):
    ids = ['tests/test_a.py::test_one', 'tests/test_b.py::test_two']
    rows = [dict(event='collection', nodeids=ids, duration_ms=500, mono_ns=0)]
    for index, node in enumerate(ids):
        for phase, ms in zip(('setup', 'call', 'teardown'), (1000, 2000, 3000)):
            if partial and index == 1 and phase != 'setup':
                continue
            rows.append(dict(event='phase', phase=phase, nodeid=node,
                outcome='failed' if failed and phase == 'call' else 'passed',
                duration_ms=ms, mono_ns=len(rows)))
    if not partial:
        rows.append(dict(event='sessionfinish', exitstatus=int(failed), mono_ns=len(rows)))
    path = tmp_path / 'events.jsonl'
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows))
    provenance = dict(source_head='a'*40, source_tree='b'*40,
        source_sha256='c'*64, dependency_lock_sha256='d'*64,
        inventory_sha256='e'*64, configuration_sha256='f'*64,
        runner_class='local', resources={'cpus': 4, 'outer_executors': 4},
        identity={'workflow': 'historical', 'run_id': '1', 'attempt': '1', 'job_id': '0'},
        raw_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        completion='incomplete' if partial else 'failed' if failed else 'complete',
        observed_exit=None if partial else int(failed), elapsed_seconds=None if partial else 14.0)
    return path, provenance, ids


def test_all_phases_and_overhead_keep_original_binding(tmp_path):
    path, provenance, ids = sample(tmp_path)
    before = copy.deepcopy(provenance), path.read_bytes()
    result = history.ingest(path, provenance)
    assert result['provenance'] == provenance
    assert result['nodes'][ids[0]] == {'observed_seconds': 6.0, 'total_seconds': 6.0}
    assert result['collection_seconds'] == .5
    assert result['startup_and_other_seconds'] == 1.5
    assert result['acceptance'] == 'not-evidence-of-current-pass'
    assert (provenance, path.read_bytes()) == before


def test_partial_total_is_unknown_and_failed_costs_are_diagnostic(tmp_path):
    path, provenance, ids = sample(tmp_path, partial=True)
    result = history.ingest(path, provenance)
    assert result['nodes'][ids[1]] == {'observed_seconds': 1.0, 'total_seconds': None}
    assert result['startup_and_other_seconds'] is None
    assert result['diagnostic'] is True
    hints = history.estimates([result], ids, runner_class='local')
    assert hints['durations'][ids[1]] >= hints['unknown_seconds'] >= 6
    assert hints['unknown_count'] == 1
    path, provenance, ids = sample(tmp_path, failed=True)
    assert history.ingest(path, provenance)['diagnostic'] is True


def test_runner_classes_do_not_rebind_old_measurements(tmp_path):
    path, provenance, ids = sample(tmp_path)
    result = history.ingest(path, provenance)
    hints = history.estimates([result], ids, runner_class='hosted')
    assert hints['unknown_count'] == 2
    assert hints['matched_observations'] == 0
    assert result['provenance']['runner_class'] == 'local'


def test_unknown_functional_groups_use_conservative_group_cost_not_case_count(tmp_path):
    path, provenance, ids = sample(tmp_path)
    result = history.compact(history.ingest(path, provenance))
    ids += ['tests/test_small.py::test_one'] + [f'tests/test_many.py::test_{i}' for i in range(100)]
    hints = history.estimates([result], ids, runner_class='local')
    assert hints['module_estimates']['tests/test_small.py'] == hints['module_estimates']['tests/test_many.py']
    assert hints['module_estimates']['tests/test_small.py'] >= 60
    assert hints['unknown_count'] == 101


def test_compact_module_hints_preserve_raw_binding_and_uncertainty(tmp_path):
    path, provenance, ids = sample(tmp_path)
    observation = history.ingest(path, provenance)
    compact = history.compact(observation)
    assert compact['provenance'] == observation['provenance']
    assert compact['raw_bytes'] == path.stat().st_size
    assert history.estimates([compact], ids, runner_class='local') == history.estimates([observation], ids, runner_class='local')
    changed = ids + ['tests/test_a.py::test_new']
    hints = history.estimates([compact], changed, runner_class='local')
    assert hints['unknown_count'] == 2
    assert hints['known_modules'] == ['tests/test_b.py']
    assert hints['durations'][changed[-1]] > 0


@pytest.mark.parametrize('field,value', [('raw_sha256','0'*64), ('source_tree',''),
    ('completion','PASS'), ('observed_exit',False), ('elapsed_seconds',float('nan'))])
def test_invalid_provenance_refuses_after_valid_control(tmp_path, field, value):
    path, provenance, _ = sample(tmp_path)
    history.ingest(path, provenance)
    provenance[field] = value
    with pytest.raises(history.Refusal):
        history.ingest(path, provenance)


def test_repeated_phases_and_false_completion_refuse(tmp_path):
    path, provenance, _ = sample(tmp_path, partial=True)
    history.ingest(path, provenance)
    provenance['completion'] = 'complete'
    provenance['observed_exit'] = 0
    with pytest.raises(history.Refusal, match='complete'):
        history.ingest(path, provenance)
    path, provenance, _ = sample(tmp_path)
    lines = path.read_text().splitlines()
    path.write_text('\n'.join(lines[:-1] + [lines[-2], lines[-1]])+'\n')
    provenance['raw_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(history.Refusal, match='duplicate'):
        history.ingest(path, provenance)


def test_historical_hints_balance_without_claiming_current_measurements(regression_inputs, tmp_path):
    from scripts.ci_evidence import partition
    _, inventory, arguments, timings, _ = regression_inputs
    path, provenance, _ = sample(tmp_path)
    observation = history.ingest(path, provenance)
    nodeids = [e['nodeid'] for e in inventory['selected']]
    original = copy.deepcopy(observation)
    record = history.scheduling_record([observation], inventory,
        partition._timing_binding(inventory, arguments['checkout_sha'], arguments['dependency_lock_path'].read_bytes()),
        runner_class='local')
    timings.write_text(json.dumps(record))
    plan = partition.build_plan(**arguments, workers=4, timings_path=timings)
    assert plan['timing_records']['history'] == [original]
    assert all(p['measured_seconds'] == 0 and p['estimated_seconds'] > 0 for p in plan['partitions'])
    assert sorted(n for p in plan['partitions'] for n in p['nodeids']) == sorted(nodeids)
    assert partition.validate_plan(plan=plan, **arguments, timings_path=timings) == []
    altered = copy.deepcopy(plan)
    altered['timing_records']['estimates']['durations'][nodeids[0]] += 99
    assert partition.validate_plan(plan=altered, **arguments, timings_path=timings)
    assert observation == original


def junit_inputs(tmp_path):
    """Exact node properties preserve classes, parameters and Unicode."""
    ids = ['tests/test_split.py::test_plain',
           'tests/test_split.py::TestCases::test_param[x.é]',
           'tests/test_whole.py::test_one', 'tests/test_whole.py::test_two']
    paths = []
    for index, cases in enumerate((ids[:2], ids[2:])):
        root = ET.Element('testsuites')
        suite = ET.SubElement(root, 'testsuite', tests='2', errors='0', failures='0')
        for node, seconds in zip(cases, (70 + index, 2 + index)):
            case = ET.SubElement(suite, 'testcase', classname='irrelevant', name='irrelevant', time=str(seconds))
            props = ET.SubElement(case, 'properties')
            ET.SubElement(props, 'property', name='test_lanes_nodeid', value=node)
        path = tmp_path / f'junit-{index}.xml'
        path.write_bytes(ET.tostring(root))
        paths.append(path)
    plan = tmp_path / 'source-plan.json'
    plan.write_text(json.dumps({'binding': {'checkout_sha': 'a'*40,
        'dependency_lock_sha256': 'b'*64, 'inventory_sha256': 'c'*64,
        'configuration_sha256': 'd'*64},
        'inventory': {'selected': [{'nodeid': node} for node in ids]}}))
    groups = tmp_path / 'groups.json'
    groups.write_text(json.dumps({'version': 1, 'split_modules': ['tests/test_split.py']}))
    return paths, plan, groups, ids


def junit_command(paths, plan, groups, output):
    return ['junit', '--junit', *map(str, paths), '--plan', str(plan),
        '--groups', str(groups), '--run-id', '42', '--attempt', '1',
        '--workflow', 'CI', '--output', str(output)]


def test_junit_regeneration_is_byte_identical_and_accepted(tmp_path, capsys):
    paths, plan, groups, ids = junit_inputs(tmp_path)
    output = tmp_path / 'history.json'
    command = junit_command(paths, plan, groups, output)
    assert history.main(command) == 0
    sealed = output.read_bytes()
    observation = json.loads(sealed)
    assert observation['provenance']['runner_class'] == 'hosted'
    assert observation['provenance']['source_head'] == 'a'*40
    assert observation['acceptance'] == 'not-evidence-of-current-pass'
    hints = history.estimates([observation], ids, runner_class='hosted')
    assert hints['durations'][ids[0]] == 70
    assert hints['durations'][ids[1]] == 2
    assert hints['module_estimates']['tests/test_whole.py'] == 74
    assert hints['known_modules'] == ['tests/test_split.py', 'tests/test_whole.py']
    assert history.estimates([observation], ids, runner_class='local')['matched_observations'] == 0
    assert history.main(junit_command(paths[::-1], plan, groups, output)) == 0
    assert output.read_bytes() == sealed
    assert json.loads(capsys.readouterr().out.splitlines()[0])['modules'] == 2


def test_unseen_split_case_uses_its_module_cost_and_stays_unknown(tmp_path):
    paths, plan, groups, ids = junit_inputs(tmp_path)
    output = tmp_path / 'history.json'
    assert history.main(junit_command(paths, plan, groups, output)) == 0
    observation = json.loads(output.read_bytes())
    observation['modules']['stage.py'] = 700
    new = 'tests/test_split.py::test_new'
    hints = history.estimates([observation], ids + [new, 'tests/test_stage.py::test_slow'], runner_class='hosted')
    assert hints['durations'][new] == 70
    assert hints['unknown_count'] == 1
    assert 'tests/test_split.py' not in hints['known_modules']
    assert observation['acceptance'] == 'not-evidence-of-current-pass'


@pytest.mark.parametrize('field', ['modules', 'split_nodes', 'module_prefix'])
def test_malformed_junit_hints_refuse_after_valid_control(tmp_path, field):
    paths, plan, groups, ids = junit_inputs(tmp_path)
    output = tmp_path / 'history.json'
    assert history.main(junit_command(paths, plan, groups, output)) == 0
    observation = json.loads(output.read_bytes())
    history.estimates([observation], ids, runner_class='hosted')
    observation[field] = []
    with pytest.raises(history.Refusal, match='invalid JUnit'):
        history.estimates([observation], ids, runner_class='hosted')


@pytest.mark.parametrize('mutation', ['failed', 'error', 'missing-node', 'duplicate-node',
    'missing-file', 'invalid-time', 'negative-time', 'unknown-node', 'truncated', 'count',
    'duplicate-property', 'unknown-split', 'source-identity'])
def test_junit_import_refuses_incomplete_or_malformed_history(tmp_path, mutation):
    paths, plan, groups, ids = junit_inputs(tmp_path)
    root = ET.parse(paths[0]).getroot()
    suite = root.find('testsuite')
    case = suite.find('testcase')
    if mutation in ('failed', 'error'):
        ET.SubElement(case, 'failure' if mutation == 'failed' else 'error')
    elif mutation == 'missing-node':
        case.remove(case.find('properties'))
    elif mutation == 'duplicate-node':
        suite.findall('testcase')[1].find('properties/property').set('value', ids[0])
    elif mutation == 'invalid-time':
        case.set('time', 'nan')
    elif mutation == 'negative-time':
        case.set('time', '-1')
    elif mutation == 'unknown-node':
        case.find('properties/property').set('value', 'tests/test_foreign.py::test_one')
    elif mutation == 'count':
        suite.set('tests', '3')
    elif mutation == 'duplicate-property':
        ET.SubElement(case.find('properties'), 'property', name='test_lanes_nodeid', value=ids[0])
    elif mutation == 'unknown-split':
        groups.write_text(json.dumps({'version': 1, 'split_modules': ['tests/test_absent.py']}))
    elif mutation == 'source-identity':
        source = json.loads(plan.read_text())
        source['binding']['checkout_sha'] = 'unknown'
        plan.write_text(json.dumps(source))
    paths[0].write_bytes(ET.tostring(root))
    if mutation == 'missing-file':
        paths = paths[:1]
    elif mutation == 'truncated':
        paths[0].write_bytes(b'<testsuites>')
    output = tmp_path / 'refused.json'
    assert history.main(junit_command(paths, plan, groups, output)) == 2
    assert not output.exists()


def test_declared_sibling_hints_are_bounded_and_cannot_escape(tmp_path):
    paths, plan, groups, _ = junit_inputs(tmp_path)
    output = tmp_path / 'hints.json'
    assert history.main(junit_command(paths, plan, groups, output)) == 0
    policy_dir = tmp_path / 'scripts/ci_evidence'
    policy_dir.mkdir(parents=True)
    (policy_dir / output.name).write_bytes(output.read_bytes())
    policy = policy_dir / 'groups.json'
    policy.write_text(json.dumps({'version': 1, 'timing_history_file': output.name}))
    assert history.declared(tmp_path) == [json.loads(output.read_bytes())]
    for name in ('../hints.json', str(output), 'missing.json'):
        policy.write_text(json.dumps({'version': 1, 'timing_history_file': name}))
        with pytest.raises((history.Refusal, history.partition.PartitionError)):
            history.declared(tmp_path)

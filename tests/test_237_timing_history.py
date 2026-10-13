"""Historical phase costs are hints, never a current execution verdict."""
import copy
import base64
import hashlib
import json

import pytest

from scripts.ci_evidence import partition, timing_history as history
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


def test_hosted_unknown_groups_use_upper_quantile_without_discounting_observed_costs(tmp_path):
    path, provenance, _ = sample(tmp_path)
    provenance['runner_class'] = 'hosted'
    observation = history.ingest(path, provenance)
    observation['nodes'] = {
        f'tests/test_{i}.py::test_one': {'observed_seconds': float(i), 'total_seconds': float(i)}
        for i in range(1, 101)}
    heavy = 'tests/test_driver.py::test_stage'
    observation['nodes'][heavy] = {'observed_seconds': 700.0, 'total_seconds': 700.0}
    compact = history.compact(observation)
    unknown = 'tests/test_new.py::test_new'
    changed = 'tests/test_1.py::test_added'
    ids = [*observation['nodes'], unknown, changed]
    original = copy.deepcopy(compact)
    hints = history.estimates([compact], ids, runner_class='hosted')
    # Nearest-rank 95th percentile of 101 observed scheduling groups is 96 s.
    # A rare nested driver keeps its real weight; it does not price every new module.
    assert hints['unknown_group_seconds'] == 96
    assert hints['module_estimates']['tests/test_new.py'] == 96
    assert hints['module_estimates']['tests/test_1.py'] == 97
    assert hints['module_estimates']['tests/test_driver.py'] == 700
    assert hints['durations'][heavy] == 700
    assert hints['unknown_count'] == 3
    assert 'tests/test_1.py' not in hints['known_modules']
    assert compact == original
    local = copy.deepcopy(compact)
    local['provenance']['runner_class'] = 'local'
    local_hints = history.estimates([local], ids, runner_class='local')
    assert local_hints['unknown_group_seconds'] == 700
    assert local_hints['module_estimates']['tests/test_1.py'] == 701


def test_hosted_upper_quantile_has_positive_floor_without_history(tmp_path):
    paths, plan, ids = junit_inputs(tmp_path)
    observation = history.ingest_junit(paths, plan, run_id='123', attempt='1', split_modules=[])
    observation['modules'].pop('tests/test_a.py')
    unknown = 'tests/test_new.py::test_new'
    assert history.estimates([observation], [ids[-1], unknown],
        runner_class='hosted')['module_estimates']['tests/test_new.py'] == 60
    assert history.estimates([], [unknown],
        runner_class='hosted')['module_estimates']['tests/test_new.py'] == 60
    empty = history.estimates([], [unknown], runner_class='hosted')
    assert empty['growth_unknown_seconds'] == 1
    assert empty['grown_modules'] == []


@pytest.mark.parametrize('compact', [False, True])
def test_hosted_grown_module_charges_history_plus_each_added_case(tmp_path, compact):
    paths, plan, ids = junit_inputs(tmp_path)
    observation = history.ingest_junit(paths, plan, run_id='123', attempt='1',
        split_modules=[] if compact else ['tests/test_a.py'])
    original = copy.deepcopy(observation)
    added = ['tests/test_a.py::test_three', 'tests/test_a.py::test_four']
    hints = history.estimates([observation], ids + added, runner_class='hosted')
    assert hints['module_estimates']['tests/test_a.py'] == 703 + 2 * max(
        703 / 2, hints['growth_unknown_seconds'])
    assert hints['grown_modules'] == ['tests/test_a.py']
    assert 'tests/test_a.py' not in hints['known_modules']
    assert hints['unknown_count'] > 0
    assert observation == original
    assert observation['acceptance'] == 'not-evidence-of-current-pass'


@pytest.mark.parametrize('compact', [False, True])
@pytest.mark.parametrize('scale,expected_p95', [(1, 20), (.01, 1)])
def test_hosted_growth_uses_nearest_rank_per_node_p95_with_one_second_floor(
        tmp_path, compact, scale, expected_p95):
    path, provenance, _ = sample(tmp_path)
    provenance['runner_class'] = 'hosted'
    observation = history.ingest(path, provenance)
    observation['nodes'] = {
        f'tests/test_known.py::test_{i}': {
            'observed_seconds': i * scale, 'total_seconds': i * scale}
        for i in range(1, 21)}
    observation['nodes']['tests/test_outlier.py::test_one'] = {
        'observed_seconds': 700.0, 'total_seconds': 700.0}
    recorded = ['tests/test_grown.py::test_one', 'tests/test_grown.py::test_two']
    observation['nodes'].update({n: {'observed_seconds': .1, 'total_seconds': .1}
                                for n in recorded})
    # Keep known node costs individually in a hybrid hint so p95 cannot be
    # confused with the scheduling-group quantile or the largest known node.
    if compact:
        nodes = observation['nodes']
        observation = history.compact(observation)
        observation['modules'] = {'tests/test_grown.py': observation['modules']['tests/test_grown.py']}
        observation['nodes'] = {n: c for n, c in nodes.items() if n not in recorded}
    ids = [*observation.get('nodes', {}), *recorded,
           'tests/test_grown.py::test_added', 'tests/test_grown.py::test_other']
    ids = list(dict.fromkeys(ids))
    hints = history.estimates([observation], ids, runner_class='hosted')
    # 21 known costs (or 23 with the recorded .1 s nodes): nearest-rank p95
    # selects 20 * scale, excluding the single 700 s outlier.
    assert hints['growth_unknown_seconds'] == expected_p95
    assert hints['unknown_seconds'] == 700
    assert hints['module_estimates']['tests/test_grown.py'] == pytest.approx(.2 + 2 * expected_p95)
    assert hints['grown_modules'] == ['tests/test_grown.py']
    if not compact:
        # With recorded IDs, the production planner can also use the growth
        # rate for an added node in a declared split module.
        assert hints['durations']['tests/test_grown.py::test_added'] == expected_p95
        assert hints['durations'][recorded[0]] == .1
    else:
        # Count-only records cannot identify which individual nodes are new.
        assert hints['durations']['tests/test_grown.py::test_added'] >= hints['unknown_seconds']
    local = copy.deepcopy(observation)
    local['provenance']['runner_class'] = 'local'
    local_hints = history.estimates([local], ids, runner_class='local')
    assert local_hints['module_estimates']['tests/test_grown.py'] == 700.2


@pytest.mark.parametrize('compact', [False, True])
@pytest.mark.parametrize('change', ['shrunk', 'replaced', 'unrecorded'])
def test_hosted_changed_modules_keep_unknown_group_fallback(tmp_path, compact, change):
    paths, plan, ids = junit_inputs(tmp_path)
    observation = history.ingest_junit(paths, plan, run_id='123', attempt='1',
        split_modules=[] if compact else ['tests/test_a.py'])
    current = {
        'shrunk': [ids[0]],
        'replaced': ['tests/test_a.py::test_replacement', ids[1]],
        'unrecorded': ['tests/test_new.py::test_new'],
    }[change]
    hints = history.estimates([observation], current + [ids[-1]], runner_class='hosted')
    module = current[0].split('::', 1)[0]
    assert hints['module_estimates'][module] == hints['unknown_group_seconds'] + (
        0 if change == 'unrecorded' else 703)
    assert hints['grown_modules'] == []


def test_known_members_replaced_with_more_cases_are_not_growth(tmp_path):
    paths, plan, ids = junit_inputs(tmp_path)
    observation = history.ingest_junit(paths, plan, run_id='123', attempt='1',
        split_modules=['tests/test_a.py'])
    current = [ids[0], 'tests/test_a.py::test_new', 'tests/test_a.py::test_other', ids[-1]]
    hints = history.estimates([observation], current, runner_class='hosted')
    assert hints['module_estimates']['tests/test_a.py'] == 703 + hints['unknown_group_seconds']
    assert hints['grown_modules'] == []
    assert hints['durations']['tests/test_a.py::test_new'] == hints['unknown_seconds']


@pytest.mark.parametrize('compact', [False, True])
def test_incomplete_grown_module_keeps_partial_fallback(tmp_path, compact):
    paths, plan, ids = junit_inputs(tmp_path)
    observation = history.ingest_junit(paths, plan, run_id='123', attempt='1',
        split_modules=[] if compact else ['tests/test_a.py'])
    if compact:
        observation['modules']['tests/test_a.py']['total_seconds'] = None
    else:
        observation['nodes'][ids[0]]['total_seconds'] = None
    observation['diagnostic'] = True
    added = 'tests/test_a.py::test_added'
    hints = history.estimates([observation], ids + [added], runner_class='hosted')
    assert hints['grown_modules'] == []
    assert hints['module_estimates']['tests/test_a.py'] == 703 + hints['unknown_group_seconds']
    assert hints['durations'][added] >= hints['unknown_seconds']
    assert hints['diagnostic_observations'] == 1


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
    """JUnit's class/name pair resolves against the source run's inventory."""
    ids = ['tests/test_a.py::TestCases::test_one[x.y::z]', 'tests/test_a.py::test_two',
           'tests/test_b.py::test_plain']
    plan = {'binding': {'checkout_sha': 'a'*40, 'dependency_lock_sha256': 'b'*64,
        'inventory_sha256': 'c'*64, 'configuration_sha256': 'd'*64},
        'execution_profile': {'runner_class': 'hosted'},
        'inventory': {'selected': [{'nodeid': n} for n in ids], 'deselected': []}}
    paths = [tmp_path / 'one.xml', tmp_path / 'two.xml']
    paths[0].write_text('<testsuites><testsuite tests="2" errors="0" failures="0" time="704">'
        '<testcase classname="tests.test_a.TestCases" name="test_one[x.y::z]" time="700"/>'
        '<testcase classname="tests.test_a" name="test_two" time="3"/>'
        '</testsuite></testsuites>')
    paths[1].write_text('<testsuites><testsuite tests="1" errors="0" failures="0" time="3">'
        '<testcase classname="tests.test_b" name="test_plain" time="2"><skipped/></testcase>'
        '</testsuite></testsuites>')
    return paths, plan, ids


def test_junit_regeneration_preserves_case_weights_and_is_byte_identical(tmp_path):
    paths, plan, ids = junit_inputs(tmp_path)
    result = history.ingest_junit(paths, plan, run_id='123', attempt='1', split_modules=['tests/test_a.py'])
    assert result == history.ingest_junit(list(reversed(paths)), plan,
        run_id='123', attempt='1', split_modules=['tests/test_a.py'])
    assert result['provenance']['runner_class'] == 'hosted'
    assert result['provenance']['source_head'] == 'a'*40
    assert result['acceptance'] == 'not-evidence-of-current-pass'
    hints = history.estimates([result], ids, runner_class='hosted')
    assert hints['durations'][ids[0]] == 700
    assert hints['durations'][ids[1]] == 3
    assert hints['module_estimates']['tests/test_b.py'] == 2
    assert hints['unknown_count'] == 0
    packed = history.pack(result)
    assert history.unpack(packed) == result
    assert history.estimates([packed], ids, runner_class='hosted') == hints
    assert history.estimates([packed], ids, runner_class='local')['matched_observations'] == 0
    plan_path = tmp_path / 'plan.json'
    plan_path.write_text(json.dumps(plan))
    outputs = [tmp_path / 'hint-one.json', tmp_path / 'hint-two.json']
    for xmls, output in zip((paths, list(reversed(paths))), outputs):
        assert history.main(['from-junit', '--plan', str(plan_path), '--run-id', '123',
            '--attempt', '1', '--split-module', 'tests/test_a.py', '--output', str(output),
            *(part for p in xmls for part in ('--junit', str(p)))]) == 0
    assert outputs[0].read_bytes() == outputs[1].read_bytes()


def test_junit_unknown_modules_use_largest_scheduling_group_not_split_module_sum(tmp_path):
    paths, plan, ids = junit_inputs(tmp_path)
    result = history.ingest_junit(paths, plan, run_id='123', attempt='1',
        split_modules=['tests/test_a.py'])
    unknown = 'tests/test_new.py::test_new'
    hints = history.estimates([result], ids + [unknown], runner_class='hosted')
    assert hints['unknown_group_seconds'] == 700
    assert hints['module_estimates']['tests/test_new.py'] == 700
    assert hints['module_estimates']['tests/test_a.py'] == 703


@pytest.mark.parametrize('mutation,message', [
    ('missing', 'incomplete'), ('duplicate', 'duplicate'), ('unknown', 'unknown JUnit'),
    ('failed', 'failed JUnit'), ('duration', 'duration'), ('malformed', 'JUnit XML'),
])
def test_junit_refuses_bad_and_incomplete_sources_after_valid_control(tmp_path, mutation, message):
    paths, plan, _ = junit_inputs(tmp_path)
    arguments = dict(run_id='123', attempt='1', split_modules=['tests/test_a.py'])
    history.ingest_junit(paths, plan, **arguments)
    if mutation == 'missing':
        paths.pop()
    elif mutation == 'duplicate':
        paths.append(paths[0])
    else:
        text = paths[0].read_text()
        if mutation == 'unknown':
            text = text.replace('test_two', 'test_absent')
        elif mutation == 'failed':
            text = text.replace('failures="0"', 'failures="1"')
        elif mutation == 'duration':
            text = text.replace('time="700"', 'time="nan"')
        else:
            text = '<not-valid'
        paths[0].write_text(text)
    with pytest.raises(history.Refusal, match=message):
        history.ingest_junit(paths, plan, **arguments)


def test_packed_hint_and_declared_file_refuse_drift_and_unsafe_paths(tmp_path):
    paths, plan, ids = junit_inputs(tmp_path)
    result = history.ingest_junit(paths, plan, run_id='123', attempt='1', split_modules=[])
    directory = tmp_path / 'scripts/ci_evidence'
    directory.mkdir(parents=True)
    packed = history.pack(result)
    (directory / 'hosted.json').write_text(json.dumps(packed))
    policy = directory / 'groups.json'
    policy.write_text(json.dumps({'version': 1, 'timing_history_file': 'hosted.json'}))
    assert history.estimates(history.declared(tmp_path), ids, runner_class='hosted')['unknown_count'] == 0
    changed = copy.deepcopy(packed)
    changed['sha256'] = '0'*64
    with pytest.raises(history.Refusal, match='packed'):
        history.estimates([changed], ids, runner_class='hosted')
    for name in ('../hosted.json', '/hosted.json'):
        policy.write_text(json.dumps({'version': 1, 'timing_history_file': name}))
        with pytest.raises(history.Refusal, match='timing history file'):
            history.declared(tmp_path)


@pytest.mark.parametrize('mutation', ['encoding', 'truncated', 'trailing', 'oversized'])
def test_packed_hints_preserve_input_refusals(tmp_path, monkeypatch, mutation):
    paths, plan, _ = junit_inputs(tmp_path)
    result = history.ingest_junit(paths, plan, run_id='123', attempt='1', split_modules=[])
    packed = history.pack(result)
    assert history.unpack(packed) == result
    compressed = base64.b85decode(packed['payload'])
    if mutation == 'encoding':
        packed['payload'] = '"'
    elif mutation == 'truncated':
        packed['payload'] = base64.b85encode(compressed[:-1]).decode()
    elif mutation == 'trailing':
        packed['payload'] = base64.b85encode(compressed + b'foreign').decode()
    else:
        monkeypatch.setattr(partition, 'MAX_JSON_BYTES', len(partition._canonical_bytes(result)) - 1)
    with pytest.raises(history.Refusal, match='packed timing history'):
        history.unpack(packed)

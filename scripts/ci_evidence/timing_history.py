"""Immutable historical phase observations, used only for scheduling estimates.

The recorder and its raw schema are unchanged. Missing phases, missing process
exits and failed runs remain visible; no historical record supplies a verdict.
Local and hosted observations are never silently pooled or rebound to HEAD.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts.ci_evidence import partition, run_partition as raw

Refusal = raw.Refusal
SCHEMA = 'ergane.timing-history/1'
MODULE_SCHEMA = 'ergane.timing-history.modules/1'
JUNIT_SCHEMA = 'ergane.timing-history.junit/1'
FIELDS = {'source_head', 'source_tree', 'source_sha256', 'dependency_lock_sha256',
    'inventory_sha256', 'configuration_sha256', 'runner_class', 'resources',
    'identity', 'raw_sha256', 'completion', 'observed_exit', 'elapsed_seconds'}


def _seconds(value, name, *, unknown=False):
    if value is None and unknown:
        return None
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise Refusal(f'invalid {name}')
    return float(value)


def ingest(events: Path, provenance: dict) -> dict:
    """Read a complete or partial original stream with its original identities."""
    if set(provenance) != FIELDS:
        raise Refusal('historical provenance fields are incomplete or unknown')
    for name in FIELDS:
        if name.endswith('sha256') or name in ('source_head', 'source_tree'):
            size = 40 if name in ('source_head', 'source_tree') else 64
            value = provenance[name]
            if not isinstance(value, str) or len(value) != size or set(value) - set('0123456789abcdef'):
                raise Refusal(f'invalid historical {name}')
    if provenance['runner_class'] not in ('local', 'hosted'):
        raise Refusal('unknown runner class')
    resources = provenance['resources']
    if not isinstance(resources, dict) or set(resources) != {'cpus', 'outer_executors'} or any(
            type(v) is not int or v <= 0 for v in resources.values()):
        raise Refusal('invalid historical resources')
    identity = provenance['identity']
    if not isinstance(identity, dict) or set(identity) != {'workflow', 'run_id', 'attempt', 'job_id'} or any(
            not isinstance(v, str) or not v for v in identity.values()):
        raise Refusal('missing historical runner identity')
    state, exit_code = provenance['completion'], provenance['observed_exit']
    if state not in raw.STATES or (exit_code is not None and type(exit_code) is not int):
        raise Refusal('invalid historical completion or observed exit')
    elapsed = _seconds(provenance['elapsed_seconds'], 'elapsed time', unknown=True)
    rows, size, digest, _ = raw._read_events(events)
    if digest != provenance['raw_sha256']:
        raise Refusal('historical raw hash drift')
    raw._check_rows(rows)
    collection, session = raw._collection_facts(rows)
    by_node = raw._by_node(rows)
    if collection is not None:
        raw._check_assignment_rows(rows, collection, collection)
    nodes = {}
    for node in collection or sorted(by_node):
        phases = by_node.get(node, {})
        observed = sum(row['duration_ms'] for row in phases.values()) / 1000
        setup = phases.get('setup', {})
        accounted = (set(phases) == set(raw.PHASES) or
            (set(phases) == {'setup', 'teardown'} and setup.get('outcome') in ('skipped', 'failed')))
        nodes[node] = {'observed_seconds': observed,
                       'total_seconds': observed if accounted else None}
    failed = any(row['event'] == 'collecterror' or
        (row['event'] == 'phase' and row['outcome'] == 'failed' and not row.get('wasxfail')) for row in rows)
    session_exit = next((r['exitstatus'] for r in rows if r['event'] == 'sessionfinish'), None)
    if state == 'complete' and (not collection or not session or session_exit != 0 or exit_code != 0
            or failed or any(v['total_seconds'] is None for v in nodes.values())):
        raise Refusal('historical complete claim contradicts original phases/exit')
    collection_seconds = next((r['duration_ms']/1000 for r in rows if r['event'] == 'collection'), None)
    observed = sum(n['observed_seconds'] for n in nodes.values())
    overhead = None if elapsed is None or collection_seconds is None else elapsed - observed - collection_seconds
    if overhead is not None and overhead < -0.001:
        raise Refusal('historical elapsed time is smaller than measured phases')
    return {'schema': SCHEMA, 'provenance': copy.deepcopy(provenance),
        'raw_bytes': size, 'nodes': nodes, 'collection_seconds': collection_seconds,
        'startup_and_other_seconds': None if overhead is None else max(0, overhead),
        'diagnostic': state != 'complete', 'acceptance': 'not-evidence-of-current-pass'}


def estimates(observations: list[dict], nodeids: list[str], *, runner_class: str) -> dict:
    """Conservative estimates, with coverage rather than invented zero totals.

    A diagnostic complete case can inform scheduling but remains diagnostic.
    An interrupted case contributes its observed lower bound plus the largest
    complete phase total (at least one second), never a false measured total.
    """
    if runner_class not in ('local', 'hosted'):
        raise Refusal('unknown scheduling runner class')
    matching = [o for o in observations if o['provenance']['runner_class'] == runner_class]
    if any(o.get('schema') not in (SCHEMA, MODULE_SCHEMA, JUNIT_SCHEMA) or o.get('acceptance') != 'not-evidence-of-current-pass' for o in observations):
        raise Refusal('unrecognized historical observation')
    known, partial, historical_groups, split_fallbacks = {}, {}, {}, {}
    for observation in matching:
        if observation['schema'] == JUNIT_SCHEMA:
            prefix = observation['module_prefix']
            if not isinstance(prefix, str):
                raise Refusal('invalid JUnit module prefix')
            if any(not isinstance(observation[field], dict) or
                   any(not isinstance(key, str) for key in observation[field])
                   for field in ('modules', 'split_nodes')):
                raise Refusal('invalid JUnit module hints')
            modules = {prefix + module: cost for module, cost in observation['modules'].items()}
            splits = {prefix + module: cases for module, cases in observation['split_nodes'].items()}
            if not modules or not splits.keys() <= modules.keys():
                raise Refusal('invalid JUnit module hints')
            for module, seconds in modules.items():
                _module(module)
                total = _seconds(seconds, 'JUnit module total')
                members = [n for n in nodeids if n.split('::', 1)[0] == module]
                if module in splits:
                    cases = _expand_cases(splits[module])
                    costs = {partition._nodeid(module + '::' + case): _seconds(cost, 'JUnit case total')
                             for case, cost in cases.items() if isinstance(case, str) and case}
                    if len(costs) != len(cases) or not math.isclose(math.fsum(costs.values()), total, abs_tol=1e-9):
                        raise Refusal('JUnit split totals differ from module total')
                    for node, cost in costs.items():
                        known[node] = max(known.get(node, 0), cost)
                    # New corpus cases inherit the largest observed case in
                    # their own module, never an unrelated nested stage driver.
                    # Keep them unknown: this is an estimate, not a measurement.
                    for node in set(members) - costs.keys():
                        split_fallbacks[node] = max(split_fallbacks.get(node, 0), 1.0, *costs.values())
                else:
                    # A whole-module historical sum remains a scheduling hint
                    # when tests change. It does not claim current phase costs.
                    historical_groups[module] = max(historical_groups.get(module, 0), total)
                    for node in members:
                        known[node] = max(known.get(node, 0), total / len(members))
            continue
        if observation['schema'] == MODULE_SCHEMA:
            for module, cost in observation['modules'].items():
                members = [n for n in nodeids if n.split('::', 1)[0] == module]
                total = _seconds(cost['total_seconds'], 'module total', unknown=True)
                observed = _seconds(cost['observed_seconds'], 'module observed phases')
                historical_groups[module] = max(historical_groups.get(module, 0), observed)
                count = cost['count']
                if type(count) is not int or count <= 0 or (total is not None and total != observed):
                    raise Refusal('invalid historical module cost')
                exact = raw._canonical_sha256(sorted(members)) == cost['nodeids_sha256']
                for node in members:
                    if total is not None and exact:
                        known[node] = max(known.get(node, 0), total/count)
                    else:
                        partial[node] = max(partial.get(node, 0), observed/count)
            continue
        observed_groups = {}
        for node, cost in observation['nodes'].items():
            total = _seconds(cost['total_seconds'], 'phase total', unknown=True)
            observed = _seconds(cost['observed_seconds'], 'observed phases')
            module = node.split('::', 1)[0]
            observed_groups[module] = observed_groups.get(module, 0) + observed
            if total is not None:
                if total != observed:
                    raise Refusal('historical total differs from observed phases')
                known[node] = max(known.get(node, 0), total)
            else:
                partial[node] = max(partial.get(node, 0), observed)
        for module, observed in observed_groups.items():
            historical_groups[module] = max(historical_groups.get(module, 0), observed)
    unknown = max(1.0, *known.values()) if known else 1.0
    durations = {node: max(known.get(node, unknown), partial[node] + unknown)
                 if node in partial else known.get(node, split_fallbacks.get(node, unknown)) for node in nodeids}
    current_modules = {}
    for node in nodeids:
        current_modules.setdefault(node.split('::', 1)[0], []).append(node)
    known_modules = sorted(module for module, members in current_modules.items()
        if all(node in known and node not in partial for node in members))
    unknown_group = max(60.0, *historical_groups.values()) if historical_groups else 60.0
    # An expensive nested stage-driver case is not a per-test estimate for
    # unrelated modules. Unknown indivisible groups get the largest observed
    # group cost, with a separate allowance above a partial lower bound.
    module_estimates = {module: sum(durations[n] for n in members) if module in known_modules
        else unknown_group + historical_groups.get(module, 0)
        for module, members in current_modules.items()}
    return {'durations': durations, 'unknown_seconds': unknown,
        'unknown_count': sum(node not in known or node in partial for node in nodeids),
        'matched_observations': len(matching),
        'diagnostic_observations': sum(o['diagnostic'] for o in matching),
        'unknown_group_seconds': unknown_group, 'module_estimates': module_estimates,
        'known_modules': known_modules}


def compact(observation):
    """Lossless module phase sums for indivisible scheduling, not phase evidence.

    Raw hashes and original bindings survive. The complete raw stream remains
    the evidence; a compact hint is never sufficient for acceptance.
    """
    result = copy.deepcopy(observation)
    nodes = result.pop('nodes')
    modules = {}
    for module in sorted({n.split('::', 1)[0] for n in nodes}):
        members = sorted(n for n in nodes if n.split('::', 1)[0] == module)
        observed = sum(nodes[n]['observed_seconds'] for n in members)
        modules[module] = {'count': len(members), 'nodeids_sha256': raw._canonical_sha256(members),
            'observed_seconds': observed,
            'total_seconds': observed if all(nodes[n]['total_seconds'] is not None for n in members) else None}
    result.update(schema=MODULE_SCHEMA, modules=modules)
    return result


def declared(repo: Path) -> list[dict]:
    """Optional committed hints belong to the reviewed group declaration."""
    policy = partition._read_json(repo / 'scripts/ci_evidence/groups.json', 'group policy')
    history = policy.get('timing_history', [])
    if not isinstance(history, list):
        raise Refusal('declared timing history must be a list')
    filename = policy.get('timing_history_file')
    if filename is None:
        return history
    if not isinstance(filename, str) or not filename or Path(filename).name != filename or filename in ('.', '..') or '\\' in filename:
        raise Refusal('timing history file must name a sibling committed file')
    observation = partition._read_json(repo / 'scripts/ci_evidence' / filename, 'declared timing history')
    return history + [observation]


def _module(value):
    if not isinstance(value, str) or '::' in value or not value.endswith('.py'):
        raise Refusal('invalid JUnit module path')
    partition._nodeid(value)


def _expand_cases(functions):
    """Parameters share their callable prefix; reconstruct exact node suffixes."""
    if not isinstance(functions, dict) or not functions:
        raise Refusal('invalid JUnit split hints')
    result = {}
    for function, parameters in functions.items():
        if not isinstance(function, str) or not function or '[' in function or not isinstance(parameters, dict) or not parameters:
            raise Refusal('invalid JUnit split callable')
        for parameter, cost in parameters.items():
            if not isinstance(parameter, str) or parameter and not (parameter.startswith('[') and parameter.endswith(']')):
                raise Refusal('invalid JUnit split parameter')
            result[function + parameter] = cost
    return result


def import_junit(paths, plan_path, groups_path, identity):
    """Import exact JUnit node properties from a completed historical plan.

    Whole-module sums and individual split costs keep the committed hint small.
    Digests identify original XML bytes; filenames and input order have no effect.
    This is a scheduling observation, never execution or acceptance evidence.
    """
    inputs = partition._Inputs()
    plan = partition._decode_json(inputs.read(plan_path, 'historical plan'), 'historical plan')
    binding = plan['binding']
    source = {}
    for name in ('checkout_sha', 'dependency_lock_sha256', 'inventory_sha256', 'configuration_sha256'):
        value = binding[name]
        size = 40 if name == 'checkout_sha' else 64
        if not isinstance(value, str) or len(value) != size or set(value) - set('0123456789abcdef'):
            raise Refusal(f'invalid JUnit source {name}')
        source['source_head' if name == 'checkout_sha' else name] = value
    selected = [partition._nodeid(entry['nodeid']) for entry in plan['inventory']['selected']]
    if not selected or len(selected) > partition.MAX_NODE_IDS or len(selected) != len(set(selected)):
        raise Refusal('invalid historical plan membership')
    if any(not isinstance(value, str) or not value for value in identity.values()):
        raise Refusal('missing hosted run identity')
    policy = partition._decode_json(inputs.read(groups_path, 'group policy'), 'group policy')
    split_modules = policy.get('split_modules', [])
    if not isinstance(split_modules, list) or any(not isinstance(m, str) for m in split_modules):
        raise Refusal('invalid declared split modules')
    if len(set(split_modules)) != len(split_modules) or not set(split_modules) <= {n.split('::', 1)[0] for n in selected}:
        raise Refusal('unknown or duplicate split module in historical plan')
    nodes, digests = {}, []
    for path in paths:
        payload = inputs.read(path, 'hosted JUnit XML')
        digests.append(hashlib.sha256(payload).hexdigest())
        root = ET.fromstring(payload)
        if root.tag not in ('testsuites', 'testsuite'):
            raise Refusal('unrecognized JUnit root')
        cases = list(root.iter('testcase'))
        if not cases:
            raise Refusal('empty hosted JUnit report')
        for suite in root.iter('testsuite'):
            if int(suite.get('errors', '0')) or int(suite.get('failures', '0')):
                raise Refusal('hosted JUnit report contains failures')
            if int(suite.get('tests', '-1')) != len(list(suite.iter('testcase'))):
                raise Refusal('hosted JUnit case count is incomplete')
        for case in cases:
            if case.find('failure') is not None or case.find('error') is not None:
                raise Refusal('hosted JUnit case failed')
            properties = case.findall('properties/property[@name="test_lanes_nodeid"]')
            if len(properties) != 1:
                raise Refusal('JUnit case needs one exact test_lanes_nodeid property')
            node = partition._nodeid(properties[0].get('value'))
            if node in nodes:
                raise Refusal(f'duplicate JUnit node: {node}')
            nodes[node] = _seconds(float(case.attrib['time']), 'JUnit duration')
    if set(nodes) != set(selected):
        raise Refusal('JUnit membership differs from historical plan: missing or unknown node')
    modules, split_nodes = {}, {}
    prefix = os.path.commonprefix(sorted({n.split('::', 1)[0] for n in nodes}))
    for module in sorted({n.split('::', 1)[0] for n in nodes}):
        _module(module)
        members = sorted(n for n in nodes if n.split('::', 1)[0] == module)
        key = module[len(prefix):]
        modules[key] = round(math.fsum(nodes[n] for n in members), 9)
        if module in split_modules:
            functions = {}
            for node in members:
                suffix = node.split('::', 1)[1]
                function, bracket, parameter = suffix.partition('[')
                functions.setdefault(function, {})[bracket + parameter] = nodes[node]
            split_nodes[key] = functions
    return {'schema': JUNIT_SCHEMA,
        'provenance': {**source, 'runner_class': 'hosted', 'identity': dict(identity)},
        'junit_sha256': sorted(digests), 'node_count': len(nodes),
        'module_prefix': prefix, 'modules': modules, 'split_nodes': split_nodes,
        'diagnostic': False, 'acceptance': 'not-evidence-of-current-pass'}


def _junit_main(argv):
    parser = argparse.ArgumentParser(description='Regenerate hosted scheduling hints from completed JUnit artifacts.')
    parser.add_argument('--junit', nargs='+', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--groups', type=Path, required=True)
    parser.add_argument('--workflow', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--attempt', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = import_junit(args.junit, args.plan, args.groups,
            {'workflow': args.workflow, 'run_id': args.run_id, 'attempt': args.attempt})
        partition._seal_output(args.output, partition._canonical_bytes(result) + b'\n')
        print(json.dumps({'status': 'RECORDED', 'run_id': args.run_id,
            'runner_class': 'hosted', 'junit_files': len(args.junit),
            'nodes': result['node_count'], 'modules': len(result['modules']),
            'split_nodes': sum(len(_expand_cases(cases)) for cases in result['split_nodes'].values()),
            'sha256': hashlib.sha256(args.output.read_bytes()).hexdigest()}))
        return 0
    except (OSError, ValueError, OverflowError, KeyError, TypeError, ET.ParseError, Refusal, partition.PartitionError) as error:
        print(json.dumps({'status': 'HOLD', 'error': str(error)}))
        return 2


def scheduling_record(observations, inventory, binding, *, runner_class):
    """The current selection is bound separately from immutable old sources."""
    nodeids = [entry['nodeid'] for entry in inventory['selected']]
    return {'schema_version': 2, 'binding': dict(binding), 'durations': {},
        'runner_class': runner_class, 'history': copy.deepcopy(observations),
        'estimates': estimates(observations, nodeids, runner_class=runner_class)}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == 'junit':
        return _junit_main(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--events', type=Path, required=True)
    parser.add_argument('--provenance', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = ingest(args.events, partition._read_json(args.provenance, 'historical provenance'))
        partition._seal_output(args.output, partition._canonical_bytes(result) + b'\n')
        return 0
    except (OSError, ValueError, KeyError, TypeError, Refusal, partition.PartitionError) as error:
        print(json.dumps({'status': 'HOLD', 'error': str(error)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

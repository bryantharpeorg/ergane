"""Immutable historical phase observations, used only for scheduling estimates.

The recorder and its raw schema are unchanged. Missing phases, missing process
exits and failed runs remain visible; no historical record supplies a verdict.
Local and hosted observations are never silently pooled or rebound to HEAD.
Without local history, hosted observations provide labelled relative weights.
"""
from __future__ import annotations

import argparse
import base64
import bz2
import copy
import hashlib
import json
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.ci_evidence import partition, run_partition as raw

Refusal = raw.Refusal
SCHEMA = 'ergane.timing-history/1'
MODULE_SCHEMA = 'ergane.timing-history.modules/1'
PACKED_SCHEMA = 'ergane.timing-history.packed/1'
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


def estimates(observations: list[dict], nodeids: list[str], *, runner_class: str,
              inventory_sha256: str | None = None) -> dict:
    """Conservative estimates, with coverage rather than invented zero totals.

    A diagnostic complete case can inform scheduling but remains diagnostic.
    An interrupted case contributes its observed lower bound plus the largest
    complete phase total (at least one second), never a false measured total.
    Hosted unknown modules use the nearest-rank 95th percentile scheduling
    group, floored at 60 seconds. Rare nested stage drivers retain their full
    recorded costs without becoming the default for every new test module.
    Hosted module growth retains history plus a per-added-node allowance:
    the recorded mean or nearest-rank known-node p95, floored at one second.
    Local scheduling retains the largest-group fallback for local history.
    Without it, hosted history supplies relative weights and hosted growth
    allowances, not measured local execution seconds.
    """
    if runner_class not in ('local', 'hosted'):
        raise Refusal('unknown scheduling runner class')
    observations = [unpack(o) for o in observations]
    matching = [o for o in observations if o['provenance']['runner_class'] == runner_class]
    if runner_class == 'local' and inventory_sha256 is not None:
        # Old local subset controls are retained, but cannot displace the
        # complete hosted observation for a different current inventory.
        matching = [o for o in matching if o['provenance'].get('inventory_sha256') == inventory_sha256]
    matched_count = len(matching)
    fallback = runner_class == 'local' and not matching
    if fallback:
        matching = [o for o in observations if o['provenance']['runner_class'] == 'hosted']
    fallback = fallback and bool(matching)
    weight_runner = 'hosted' if fallback else runner_class
    if any(o.get('schema') not in (SCHEMA, MODULE_SCHEMA) or o.get('acceptance') != 'not-evidence-of-current-pass' for o in observations):
        raise Refusal('unrecognized historical observation')
    known, partial, historical_groups = {}, {}, {}
    scheduling_groups = []
    current_modules = {}
    for node in nodeids:
        current_modules.setdefault(node.split('::', 1)[0], []).append(node)
    grown_records, grown_nodes, changed_modules = {}, {}, set()
    for observation in matching:
        if observation['schema'] == MODULE_SCHEMA:
            for module, cost in observation['modules'].items():
                members = current_modules.get(module, [])
                total = _seconds(cost['total_seconds'], 'module total', unknown=True)
                observed = _seconds(cost['observed_seconds'], 'module observed phases')
                historical_groups[module] = max(historical_groups.get(module, 0), observed)
                scheduling_groups.append(observed)
                count = cost['count']
                if type(count) is not int or count <= 0 or (total is not None and total != observed):
                    raise Refusal('invalid historical module cost')
                exact = raw._canonical_sha256(sorted(members)) == cost['nodeids_sha256']
                # Compact hints have no recorded IDs: count growth is the
                # declared proxy, and the old hash remains unknown. Never
                # infer membership from test names or alter the hint schema.
                if weight_runner == 'hosted' and total is not None and len(members) > count:
                    grown_records.setdefault(module, []).append((total, count))
                for node in members:
                    if total is not None and exact:
                        known[node] = max(known.get(node, 0), total/count)
                    else:
                        partial[node] = max(partial.get(node, 0), observed/count)
        observed_groups = {}
        recorded_members, complete_modules = {}, {}
        for node, cost in observation.get('nodes', {}).items():
            total = _seconds(cost['total_seconds'], 'phase total', unknown=True)
            observed = _seconds(cost['observed_seconds'], 'observed phases')
            module = node.split('::', 1)[0]
            observed_groups[module] = observed_groups.get(module, 0) + observed
            recorded_members.setdefault(module, set()).add(node)
            complete_modules[module] = complete_modules.get(module, True) and total is not None
            if observation['schema'] == MODULE_SCHEMA:
                # Hybrid JUnit hints retain nodes only for declared splits.
                # Their scheduling groups are individual cases, not modules.
                scheduling_groups.append(observed)
            if total is not None:
                if total != observed:
                    raise Refusal('historical total differs from observed phases')
                known[node] = max(known.get(node, 0), total)
            else:
                partial[node] = max(partial.get(node, 0), observed)
        for module, observed in observed_groups.items():
            historical_groups[module] = max(historical_groups.get(module, 0), observed)
            if observation['schema'] == SCHEMA:
                scheduling_groups.append(observed)
            if weight_runner == 'hosted':
                current = set(current_modules.get(module, []))
                recorded = recorded_members[module]
                if current != recorded:
                    changed_modules.add(module)
                if recorded < current and complete_modules[module]:
                    grown_records.setdefault(module, []).append((observed, len(recorded)))
                    for node in current - recorded:
                        grown_nodes.setdefault(node, []).append(observed / len(recorded))
    unknown = max(1.0, *known.values()) if known else 1.0
    durations = {node: max(known.get(node, unknown), partial[node] + unknown)
                 if node in partial else known.get(node, unknown) for node in nodeids}
    known_modules = sorted(module for module, members in current_modules.items()
        if module not in changed_modules and all(node in known and node not in partial for node in members))
    unknown_group = max(60.0, *scheduling_groups) if scheduling_groups else 60.0
    if weight_runner == 'hosted' and scheduling_groups:
        ranked = sorted(scheduling_groups)
        unknown_group = max(60.0, ranked[math.ceil(.95 * len(ranked)) - 1])
    # An expensive nested stage-driver case is not a per-test estimate for
    # unrelated modules. Unknown indivisible groups get the runner's fallback,
    # with a separate allowance above a partial lower bound. Their uncertainty
    # remains visible; neither this allowance nor historical costs are a pass.
    module_estimates = {module: sum(durations[n] for n in members) if module in known_modules
        else unknown_group + historical_groups.get(module, 0)
        for module, members in current_modules.items()}
    growth = {}
    if weight_runner == 'hosted':
        ranked_nodes = sorted(known.values())
        growth_unknown = max(1.0, ranked_nodes[math.ceil(.95 * len(ranked_nodes)) - 1]) if ranked_nodes else 1.0
        grown_modules = sorted(module for module in grown_records if module not in known_modules)
        for module in grown_modules:
            module_estimates[module] = max(historical_groups[module], *(
                total + (len(current_modules[module]) - count) * max(total / count, growth_unknown)
                for total, count in grown_records[module]))
        # Node-level hints identify added members exactly, including cases in
        # declared split modules. Keep measured/partial costs and the ordinary
        # unknown fallback; only new members of a complete superset use growth.
        for node, means in grown_nodes.items():
            if node not in known and node not in partial:
                durations[node] = max(growth_unknown, *means)
        growth = {'growth_unknown_seconds': growth_unknown, 'grown_modules': grown_modules}
    return {'durations': durations, 'unknown_seconds': unknown,
        'unknown_count': sum(node not in known or node in partial for node in nodeids),
        'matched_observations': matched_count,
        'fallback_observations': len(matching) if fallback else 0,
        'weight_source': 'hosted-relative-fallback' if fallback else runner_class,
        'acceptance': 'not-evidence-of-current-pass',
        'diagnostic_observations': sum(o['diagnostic'] for o in matching),
        'unknown_group_seconds': unknown_group, 'module_estimates': module_estimates,
        'known_modules': known_modules, **growth}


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


def pack(observation: dict) -> dict:
    """Lossless bounded storage for a reviewed hint, never execution evidence."""
    payload = partition._canonical_bytes(observation)
    if len(payload) > partition.MAX_JSON_BYTES:
        raise Refusal('packed timing history exceeds input bound')
    return {'schema': PACKED_SCHEMA, 'sha256': hashlib.sha256(payload).hexdigest(),
        'payload': base64.b85encode(bz2.compress(payload, compresslevel=9)).decode('ascii')}


def unpack(observation: dict) -> dict:
    if observation.get('schema') != PACKED_SCHEMA:
        return observation
    try:
        if set(observation) != {'schema', 'sha256', 'payload'}:
            raise ValueError('unknown packed fields')
        compressed = base64.b85decode(observation['payload'])
        inflater = bz2.BZ2Decompressor()
        payload = inflater.decompress(compressed, max_length=partition.MAX_JSON_BYTES + 1)
        if len(payload) > partition.MAX_JSON_BYTES or not inflater.eof or inflater.unused_data:
            raise ValueError('truncated, trailing or oversized packed observation')
        if hashlib.sha256(payload).hexdigest() != observation['sha256']:
            raise ValueError('packed observation digest drift')
        result = partition._decode_json(payload, 'packed timing history')
        if not isinstance(result, dict) or result.get('schema') not in (SCHEMA, MODULE_SCHEMA):
            raise ValueError('unrecognized packed observation')
        return result
    except (OSError, ValueError, TypeError, KeyError, partition.PartitionError) as error:
        raise Refusal(f'invalid packed timing history: {error}') from error


def ingest_junit(paths: list[Path], plan: dict, *, run_id: str, attempt: str,
                 split_modules: list[str]) -> dict:
    """Resolve JUnit names against the original hosted inventory, never HEAD.

    Keep individual costs for reviewed split modules and lossless module sums
    elsewhere. Missing, repeated, foreign and failed results cannot seed hints.
    JUnit times include pytest setup/call/teardown, but not collection/startup.
    """
    if plan.get('execution_profile', {}).get('runner_class') != 'hosted':
        raise Refusal('JUnit source plan must declare hosted runners')
    if not run_id or not attempt or not paths or plan['inventory'].get('deselected'):
        raise Refusal('JUnit needs an identified complete hosted run')
    nodeids = [partition._nodeid(e['nodeid']) for e in plan['inventory']['selected']]
    lookup = {}
    for node in nodeids:
        address, bracket, parameters = node.partition('[')
        parts = address.split('::')
        key = ('.'.join([parts[0].removesuffix('.py').replace('/', '.'), *parts[1:-1]]),
               parts[-1] + bracket + parameters)
        if key in lookup:
            raise Refusal(f'ambiguous or duplicate JUnit source node: {node}')
        lookup[key] = node
    if not set(split_modules) <= {n.split('::', 1)[0] for n in nodeids}:
        raise Refusal('unknown JUnit split module')
    inputs = partition._Inputs(plan=plan)
    nodes, digests, byte_count = {}, [], 0
    for path in sorted(paths):
        payload = inputs.read(path, 'JUnit XML')
        digests.append(hashlib.sha256(payload).hexdigest())
        byte_count += len(payload)
        try:
            if b'<!DOCTYPE' in payload or b'<!ENTITY' in payload:
                raise ValueError('DTD/entity declarations are unsupported')
            root = ET.fromstring(payload)
            suites = list(root.iter('testsuite'))
            if root.tag not in ('testsuite', 'testsuites') or not suites:
                raise ValueError('missing test suite')
            for suite in suites:
                if any(int(suite.get(field, '-1')) != 0 for field in ('errors', 'failures')):
                    raise Refusal(f'failed JUnit suite: {path.name}')
                if int(suite.get('tests', '-1')) != len(suite.findall('testcase')):
                    raise Refusal(f'incomplete JUnit suite: {path.name}')
            for case in root.iter('testcase'):
                node = lookup.get((case.get('classname'), case.get('name')))
                if node is None:
                    raise Refusal(f'unknown JUnit case: {case.get("classname")}::{case.get("name")}')
                if node in nodes:
                    raise Refusal(f'duplicate JUnit node: {node}')
                if case.find('failure') is not None or case.find('error') is not None:
                    raise Refusal(f'failed JUnit case: {node}')
                seconds = _seconds(float(case.attrib['time']), 'JUnit duration')
                nodes[node] = {'observed_seconds': seconds, 'total_seconds': seconds}
        except (ET.ParseError, ValueError, KeyError) as error:
            raise Refusal(f'invalid JUnit XML/duration in {path.name}: {error}') from error
    if set(nodes) != set(nodeids):
        raise Refusal('incomplete JUnit inventory coverage')
    binding = plan['binding']
    provenance = {name: binding[name] for name in
        ('dependency_lock_sha256', 'inventory_sha256', 'configuration_sha256')}
    provenance.update(source_head=binding['checkout_sha'], runner_class='hosted',
        identity={'workflow': 'test', 'run_id': run_id, 'attempt': attempt, 'job_id': 'all-partitions'},
        raw_sha256=partition._sha256(sorted(digests)), completion='complete', observed_exit=0)
    observation = {'schema': SCHEMA, 'provenance': provenance, 'raw_bytes': byte_count,
        'nodes': dict(sorted(nodes.items())), 'collection_seconds': None,
        'startup_and_other_seconds': None, 'diagnostic': False,
        'acceptance': 'not-evidence-of-current-pass'}
    result = compact(observation)
    result['nodes'] = {n: cost for n, cost in observation['nodes'].items()
        if n.split('::', 1)[0] in split_modules}
    for module in split_modules:
        result['modules'].pop(module)
    return result


def declared(repo: Path) -> list[dict]:
    """Optional committed hints belong to the reviewed group declaration."""
    policy = partition._read_json(repo / 'scripts/ci_evidence/groups.json', 'group policy')
    history = policy.get('timing_history', [])
    if not isinstance(history, list):
        raise Refusal('declared timing history must be a list')
    history = list(history)
    if 'timing_history_file' in policy:
        name = policy['timing_history_file']
        if not isinstance(name, str) or not name or Path(name).name != name or '\\' in name:
            raise Refusal('invalid declared timing history file: expected a sibling filename')
        history.append(partition._read_json(repo / 'scripts/ci_evidence' / name, 'timing history'))
    return [unpack(o) for o in history]


def scheduling_record(observations, inventory, binding, *, runner_class):
    """The current selection is bound separately from immutable old sources."""
    nodeids = [entry['nodeid'] for entry in inventory['selected']]
    return {'schema_version': 2, 'binding': dict(binding), 'durations': {},
        'acceptance': 'not-evidence-of-current-pass',
        'runner_class': runner_class, 'history': copy.deepcopy(observations),
        'estimates': estimates(observations, nodeids, runner_class=runner_class,
            inventory_sha256=binding.get('inventory_sha256'))}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    junit = bool(argv and argv[0] == 'from-junit')
    parser = argparse.ArgumentParser(description=(
        'from-junit: regenerate a deterministic hosted scheduling hint from all partition '
        'JUnit files and the completed run\'s original hosted plan. Repeat --junit and '
        '--split-module as needed. The output is losslessly packed with BZ2/base85; '
        'it never supplies evidence of a current pass.' if junit else __doc__))
    if junit:
        argv.pop(0)
        parser.add_argument('--junit', type=Path, action='append', required=True)
        parser.add_argument('--plan', type=Path, required=True)
        parser.add_argument('--run-id', required=True)
        parser.add_argument('--attempt', required=True)
        parser.add_argument('--split-module', action='append', default=[])
    else:
        parser.add_argument('--events', type=Path, required=True)
        parser.add_argument('--provenance', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if junit:
            result = ingest_junit(args.junit, partition._read_json(args.plan, 'historical hosted plan'),
                run_id=args.run_id, attempt=args.attempt, split_modules=args.split_module)
            result = pack(result)
        else:
            result = ingest(args.events, partition._read_json(args.provenance, 'historical provenance'))
        partition._seal_output(args.output, partition._canonical_bytes(result) + b'\n')
        if junit:
            observation = unpack(result)
            print(json.dumps({'status': 'OK', 'run_id': args.run_id,
                'modules': len(observation['modules']) + len(set(args.split_module)),
                'per_test_durations': len(observation['nodes']),
                'output_sha256': hashlib.sha256(args.output.read_bytes()).hexdigest()}, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, Refusal, partition.PartitionError) as error:
        print(json.dumps({'status': 'HOLD', 'error': str(error)}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())

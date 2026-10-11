"""One cold serial/eight-VM comparison after exact local/native prerequisites.

This reader never submits, retries, activates protection or grants authority.
Operator-owned admission and genuine exported native evidence are inputs. Raw
recorder streams, independent exits and GitHub job conclusions are re-read;
historical timing hints cannot establish correctness. Missing cost or overlap
makes performance inconclusive, even when all correctness checks pass.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import platform
import re
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from scripts.ci_evidence import aggregate, execution_profiles, parallel_gate as gate
from scripts.ci_evidence import partition, run_partition as raw

GATE = 'uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400'
BRANCH = 'qualification/237-combined-pipeline-verification'
SCHEMA = 'ergane.qualification-pair/1'
CURRENT_SCHEMA = 'ergane.qualification-pair.current-ordinary/1'
CURRENT_BRANCH = 'factory/239-recovery-pilot-admission/us2'
CURRENT_FEATURE = '239-recovery-pilot-admission'
CURRENT_TARGET_REPOSITORY = 'bryantharpeorg/ergane'
CURRENT_LANDING_BRANCH = 'ergane-buildout'
CURRENT_NODE_ID = 'us2'
CURRENT_STORY = 'US2'
CURRENT_SPEC_REF = f'{CURRENT_FEATURE}:{CURRENT_STORY}'
CURRENT_REVIEW_SCHEMA = 'ergane.ci-evidence.pilot-comparison-review/1'
CURRENT_ORDINARY_BYTES = 98304
CURRENT_REFERENCES = ('authority','native_result','native_criteria','subject')


class Hold(RuntimeError):
    pass


def _require(condition, message):
    if not condition:
        raise Hold(message)


def _read(path):
    return partition._read_json(Path(path), 'qualification evidence')


def _hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def audit_record(record: Path, source: dict, entries: list[dict], *, pytest_args: list[str]) -> dict:
    """Fresh raw audit; neither the recorder summary nor its seal is a verdict."""
    try:
        observed = _read(record/'observed.json')
        _require(observed['source_before'] == observed['source_after'] == source, 'recorded source changed')
        _require(type(observed['exit_code']) is int and observed['exit_code'] == 0, 'actual exit is not zero')
        packet = raw._load_packet(record)
        _, rows, _, _, _ = raw._events_binding(record,packet,'qualification')
        raw._check_rows(rows)
        ids = [entry['nodeid'] for entry in entries]
        collection,session = raw._collection_facts(rows)
        raw._check_assignment_rows(rows,collection,ids)
        raw._check_session_rows(packet,rows,session,'qualification')
        identity = packet['identity']
        _require(identity['checkout_sha'] == identity['source_head'] == identity['event_sha'] == source['head'], 'serial checkout drift')
        _require(identity['dependency_lock']['sha256'] == source['files']['uv.lock'][1], 'serial lock drift')
        _require(identity['run_inputs']['pytest_args'] == pytest_args, 'serial selection or pytest arguments drift')
        _require(identity['run_inputs'].get('source_sha256') == source['sha256'], 'serial source binding missing')
        raw._check_process(packet,observed['exit_code'])
        state,reasons = raw._derive_terminal(rows,collection,session,ids,packet)
        raw._check_summary(packet,state,rows,collection,session)
        raw._check_seal(packet)
        by_node = raw._by_node(rows)
        raw._check_policy({e['nodeid']:e for e in entries},by_node,ids)
        _require(state == 'complete' and not reasons, 'serial phases are not complete')
        outcomes = {node:{phase:{k:v for k,v in row.items() if k in ('outcome','wasxfail','xfail_strict')}
            for phase,row in by_node[node].items()} for node in ids}
        return {'status':'PASS','source':source,'identity':identity,'outcomes':outcomes,
            'packet_sha256':_hash(record/'packet.json'),'events_sha256':_hash(record/'events.jsonl'),
            'observed_sha256':_hash(record/'observed.json'),'process':packet['process'],
            'phase_seconds':sum(row['duration_ms'] for row in rows if row['event']=='phase')/1000}
    except (OSError,KeyError,TypeError,ValueError,raw.Refusal,partition.PartitionError) as error:
        raise Hold(f'raw qualification record refused: {error}') from error


def audit_serial(repo: Path, record: Path, source: dict, *, local_inventory: Path | None = None) -> dict:
    """Audit hosted phases against fresh policy, or local phases against their export.

    A local export is captured before execution and hash-bound in the recorder's
    run inputs. Admission additionally freezes the export and all three raw
    documents. Consumer capabilities may resolve conditions differently; only
    that local boundary uses original policy. Hosted pair policy stays fresh.
    """
    _require(gate.source_identity(repo) == source, 'current source differs from frozen local serial')
    fresh = partition.collect_inventory(repo,('-q',))
    _require(not fresh['deselected'] and bool(fresh['selected']), 'serial full inventory is missing')
    inventory = fresh
    if local_inventory is not None:
        exported = _read(local_inventory)
        partition._closed(exported, {'schema','source','inventory','captured_at'}, set(), 'local inventory export')
        _require(exported['schema']=='ergane.local-serial-inventory/1'
            and exported['source']==source, 'local inventory source drift')
        inventory = exported['inventory']
        partition._validate_inventory(inventory)
        _require(inventory['args']==['-q'] and not inventory['deselected'], 'local inventory is not full serial')
        def members(value):
            return [(entry['nodeid'],entry['markers']) for entry in value['selected']]
        _require(members(inventory)==members(fresh), 'local inventory node or marker drift')
        # Root and tool version strings describe the original machine. All
        # pytest selection/configuration policy must still match fresh source.
        tools = {'python_version','pytest_version'}
        _require({k:v for k,v in inventory['configuration'].items() if k not in tools}
            == {k:v for k,v in fresh['configuration'].items() if k not in tools},
            'local inventory configuration drift')
        packet = raw._load_packet(record)
        identity = packet['identity']
        _require(identity['run_inputs'].get('local_inventory_sha256')==_hash(local_inventory),
            'local inventory is not bound to recorder invocation')
        _require(Path(identity['dependency_lock']['path'])==Path(inventory['rootdir'])/'uv.lock',
            'local inventory execution root differs')
        versions = identity['tool_versions']
        _require(versions['pytest']==inventory['configuration']['pytest_version']
            and versions['python']==inventory['configuration']['python_version'].split()[0],
            'local inventory execution toolchain differs')
        _require(_epoch(exported['captured_at'])<=_epoch(packet['process']['utc_started']),
            'local inventory was captured after execution')
    result = audit_record(record,source,inventory['selected'],pytest_args=['-q'])
    _require(gate.source_identity(repo)==source, 'source changed during serial audit')
    result['inventory_binding'] = inventory['binding']
    if local_inventory is not None:
        result['local_inventory_sha256'] = _hash(local_inventory)
    return result


def audit_union(serial: dict, workers: list[dict]) -> dict:
    _require(len(workers) == execution_profiles.profile(execution_profiles.HOSTED)['workers'], 'missing or extra worker')
    outcomes = {}
    jobs = set()
    for worker in workers:
        _require(worker.get('status') == 'PASS' and worker.get('source') == serial['source'], 'failed or foreign worker')
        identity = worker['identity']
        job = (identity['workflow'],identity['run_id'],identity['attempt'],identity['job_id'])
        _require(job not in jobs, 'repeated worker identity')
        jobs.add(job)
        _require(not set(outcomes).intersection(worker['outcomes']), 'repeated raw assignment')
        outcomes.update(worker['outcomes'])
    _require(outcomes == serial['outcomes'], 'parallel union differs from serial phase/skip/xfail outcomes')
    return outcomes


def audit_native(result: dict, admission: dict) -> None:
    _require(result.get('verdict') == 'PASS' and result.get('judge_unavailable') is False
        and result.get('criteria_drift') is False, 'native result or judgment unavailable')
    for field,expected in {'dispatch':admission['native_dispatch'],'base_ref':admission['base_ref'],
        'criteria_sha256':admission['criteria_sha256'],'node_id':'us1',
        'spec_ref':'237-combined-pipeline-verification:US1'}.items():
        _require(result.get(field) == expected, f'native identity drift: {field}')
    gates = result.get('gate_results',[])
    _require(bool(gates) and any(g.get('name')=='test' and g.get('command')==GATE for g in gates)
        and all(g.get('status')=='PASS' and g.get('exit_code')==0 for g in gates), 'complete native gates absent')
    output = result.get('output_check',{})
    measured = output.get('abridgement')
    _require(output.get('passed') is True and not output.get('hygiene_violations')
        and output.get('size_refusal') is None and isinstance(measured,dict)
        and type(measured.get('total_bytes')) is int and type(measured.get('limit_bytes')) is int
        and 0 < measured['total_bytes'] <= measured['limit_bytes'], 'native output refused, unmeasured or abridged')
    complete = output.get('complete_input') or {}
    _require(complete.get('provider_receipt') and complete.get('grant_digest'), 'native complete-input qualification missing')
    binding = complete.get('binding',{})
    _require(binding.get('feature')=='237-combined-pipeline-verification' and binding.get('story')=='US1'
        and binding.get('base_ref')==admission['base_ref'] and binding.get('run_id')==admission['native_dispatch']
        and binding.get('write_scope')=='worktree' and binding.get('producing_invocation')
        and binding.get('scoring_invocation'), 'native complete-input invocation binding differs')
    judge = result.get('judge') or {}
    _require(judge.get('outcome')=='PASS' and judge.get('truncated_input') is False
        and judge.get('gates_shown') is True and judge.get('model_alias')==admission['judge_model'],
        'complete independent judgment absent')
    findings = judge.get('findings',[])
    _require(len(findings)==len(admission['scenario_ids']) and
        {f.get('scenario') for f in findings}==set(admission['scenario_ids']) and
        all(f.get('passed') is True for f in findings), 'independent scenario agreement incomplete')


def _sha(value) -> bool:
    return isinstance(value,str) and bool(re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',value))


def _current_criteria(repo: Path):
    from factory.workgraph.derive import derive_workgraph
    from factory.verify.criteria import load_criteria
    spec = repo/'specs'/CURRENT_FEATURE/'spec.md'
    graph = derive_workgraph(spec.read_text(),epic_id=CURRENT_FEATURE,feature=CURRENT_FEATURE,
        specs_root=str(repo/'specs'),target_repo=CURRENT_TARGET_REPOSITORY,
        tasks_text=(repo/'specs'/CURRENT_FEATURE/'tasks.md').read_text())
    nodes = [node for node in graph.nodes if node.story_key==CURRENT_STORY]
    _require(len(nodes)==1,'current work graph does not declare exactly US2')
    node = nodes[0]
    _require(node.id==CURRENT_NODE_ID and node.spec_ref==CURRENT_SPEC_REF
        and node.requirement_keys==[CURRENT_STORY,'FR-004','FR-005'],
        'current work graph requirement keys differ')
    return load_criteria(spec,feature=CURRENT_FEATURE,spec_ref=CURRENT_SPEC_REF,
        requirement_keys=node.requirement_keys)


def _audit_current_native(result: dict, admission: dict) -> None:
    _require(result.get('verdict')=='PASS' and result.get('judge_unavailable') is False
        and result.get('criteria_drift') is False,'current native result unavailable')
    for field,expected in {'feature':CURRENT_FEATURE,'node_id':CURRENT_NODE_ID,
        'story':CURRENT_STORY,'spec_ref':CURRENT_SPEC_REF,
        'dispatch':admission['native_dispatch']}.items():
        _require(result.get(field)==expected,f'current native identity drift: {field}')
    gates = result.get('gate_results',[])
    _require(bool(gates) and any(g.get('name')=='test' and g.get('command')==GATE for g in gates)
        and all(g.get('status')=='PASS' and g.get('exit_code')==0 for g in gates),'current native gates absent')
    output = result.get('output_check',{})
    measured = output.get('abridgement')
    _require(output.get('passed') is True and not output.get('hygiene_violations')
        and output.get('size_refusal') is None and isinstance(measured,dict)
        and measured.get('limit_bytes')==CURRENT_ORDINARY_BYTES
        and type(measured.get('total_bytes')) is int
        and 0 < measured['total_bytes'] <= CURRENT_ORDINARY_BYTES,'current ordinary output differs')
    _require('complete_input' not in output,'legacy complete-input grant is forbidden for current admission')
    ordinary = output.get('ordinary_input')
    _require(isinstance(ordinary,dict) and set(ordinary)=={
        'tested_revision','candidate_sha256','criteria_sha256','gates_sha256',
        'output_bytes','review_bytes','gate_bytes','provider_input_bytes','prompt_sha256'},
        'current ordinary prompt evidence is incomplete')
    judgment = result.get('judge') or {}
    _require(judgment.get('outcome')=='PASS' and judgment.get('truncated_input') is False
        and judgment.get('gates_shown') is True and judgment.get('model_alias')==admission['judge_model'],
        'current independent judgment absent')
    findings = judgment.get('findings',[])
    _require(len(findings)==len(admission['scenario_ids'])
        and {f.get('scenario') for f in findings}==set(admission['scenario_ids'])
        and all(f.get('passed') is True for f in findings),'current independent scenario agreement incomplete')


def _consume_current_admission(path: Path, admission_id: str) -> None:
    document = (_read(path) if path.exists() else {'schema':'ergane.current-admission-store/1','consumed':[]})
    consumed = document.get('consumed')
    _require(document.get('schema')=='ergane.current-admission-store/1'
        and isinstance(consumed,list) and admission_id not in consumed
        and len(consumed)==len(set(consumed)),'current admission replay or malformed store')
    consumed.append(admission_id)
    partition._seal_output(path,partition._canonical_bytes(document)+b'\n')


def audit_budget(ledger: dict) -> dict:
    _require(type(ledger.get('unexplained_sigterm_recurrences')) is int
        and ledger['unexplained_sigterm_recurrences']==0, 'unexplained SIGTERM recurrence holds qualification')
    historical,pair,other = (ledger[k] for k in ('historical_cells','pair_cells','other_consumed_cells'))
    _require(historical==['C01','C02','C03','C04'] and len(pair)==2, 'four consumed cells and two hosted cells required')
    cells = historical+pair+other
    _require(all(isinstance(cell,str) and cell in {f'C{i:02}' for i in range(1,19)} for cell in cells), 'foreign comparison cell')
    _require(len(cells)==len(set(cells)) and len(cells)<=18, 'cell replay or aggregate exhaustion')
    charges = ledger['charges']
    _require(charges and len({r['id'] for r in charges})==len(charges), 'missing or repeated cost record')
    values = [r['executor_hours'] for r in charges]+[ledger['reserved_executor_hours']]
    _require(all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in values), 'unknown or invalid measured-hour admission')
    _require(math.isfinite(sum(values)), 'nonfinite aggregate executor hours')
    _require(sum(values[:-1])>=1.6737946761733478, 'recorded historical charges were lost')
    costs = [r['cost_usd'] for r in charges]
    _require(all(v is None or (type(v) in (int,float) and math.isfinite(v) and v>=0) for v in costs), 'invalid cost')
    _require(math.isfinite(sum(v for v in costs if v is not None)), 'nonfinite aggregate cost')
    return {'remaining_cells':18-len(cells),'measured_executor_hours':sum(values[:-1]),
        'reserved_executor_hours':values[-1], 'known_cost_usd':None if None in costs else sum(costs),
        'pair_jobs':9,'pair_peak_cpus':18,'live_cohort_authorized':False}


def _epoch(value):
    instant = datetime.fromisoformat(value.replace('Z','+00:00'))
    _require(instant.tzinfo is not None, 'timestamp has no declared timezone')
    return instant.timestamp()


def performance(jobs: list[dict], images: list[str], *, billed_minutes: float | None) -> dict:
    _require({j['name'] for j in jobs}=={'serial',*[f'parallel-{i}' for i in range(8)]}
        and len(jobs)==9, 'comparison requires exactly one serial and eight parallel jobs')
    intervals = {j['name']:(_epoch(j['started_at']),_epoch(j['completed_at'])) for j in jobs}
    _require(all(end>start for start,end in intervals.values()), 'non-positive observed job interval')
    serial = intervals['serial']; parallel = [v for k,v in intervals.items() if k!='serial']
    overlap = min([serial[1],*[end for _,end in parallel]])-max([serial[0],*[start for start,_ in parallel]])
    serial_wall = serial[1]-serial[0]
    parallel_wall = max(end for _,end in parallel)-min(start for start,_ in parallel)
    skew = max(start for start,_ in intervals.values())-min(start for start,_ in intervals.values())
    enough_overlap = overlap >= .5*min(serial_wall, min(end-start for start,end in parallel))
    comparable = enough_overlap and len(images)==9 and len(set(images))==1 and all(images) and billed_minutes is not None
    if billed_minutes is not None:
        _require(type(billed_minutes) in (int,float) and math.isfinite(billed_minutes) and billed_minutes>0, 'invalid billed minutes')
    return {'status':'COMPARABLE' if comparable else 'INCONCLUSIVE','queue_skew_seconds':skew,
        'common_overlap_seconds':max(0,overlap),'serial_wall_seconds':serial_wall,
        'parallel_wall_seconds':parallel_wall,'wall_ratio':parallel_wall/serial_wall if comparable else None,
        'measured_executor_seconds':sum(end-start for start,end in intervals.values()),
        'billed_runner_minutes':billed_minutes,
        'cost_ratio':sum(end-start for start,end in parallel)/serial_wall if comparable else None,
        'cost_ratio_basis':'measured job seconds; final monetary charges remain separate',
        'p95_claim':False,'warm_cache_claim':False,'delivery_cohort_claim':False}


def admit(repo: Path, prerequisites: Path, *, branch: str) -> dict:
    _require(branch==BRANCH, 'qualification is restricted to the explicit branch')
    admission = _read(prerequisites/'admission.json')
    source = gate.source_identity(repo)
    _require(admission['schema']==SCHEMA and admission['source']==source, 'qualification admission source drift')
    _require(admission['qualification_only'] is True and admission['live_activation'] is False, 'qualification authority is missing')
    _require(admission['expires_at']>datetime.now(timezone.utc).timestamp(), 'qualification admission expired')
    for name in ('consolidated_approval','standing_delegation','native_result','native_source','native_criteria'):
        reference = admission[name]
        path = raw._contained_path(prerequisites,reference['path'],name)
        _require(_hash(path)==reference['sha256'], f'{name} receipt hash drift')
    for name,state in [('consolidated_approval','APPROVED_BOUNDED_RECOVERY_ONLY'),
                       ('standing_delegation','APPROVED_STANDING_OPERATIONAL_DELEGATION')]:
        approval = _read(prerequisites/admission[name]['path'])
        _require(approval.get('state')==state and approval.get('owner_task_id')==admission['owner_task_id'],
            'foreign or unapproved qualification authority')
    # The ledger reports costs; only the separately staged authority removes
    # the hour cap. Original host paths are provenance, never hosted read paths.
    try:
        reference = admission.get('recovery_budget_override')
        _require(isinstance(reference,dict) and {'path','sha256','origin'} <= reference.keys(),
            'recovery_budget_override reference missing or malformed')
        delegation = admission['standing_delegation']
        for ref in (reference,delegation):
            _require(isinstance(ref.get('origin'),str) and Path(ref['origin']).is_absolute(),
                'recovery_budget_override original authority path missing')
        path = raw._contained_path(prerequisites,reference['path'],'recovery_budget_override')
        _require(_hash(path)==reference['sha256'], 'recovery_budget_override receipt hash drift')
        override = _read(path)
        _require(isinstance(override,dict)
            and override.get('state')=='APPROVED_AGGREGATE_RECOVERY_HOUR_CAP_REMOVAL'
            and override.get('owner_task_id')==admission['owner_task_id'],
            'recovery_budget_override authority differs')
        _require(all(key in override and override[key] is None for key in
            ('aggregate_measured_executor_hour_ceiling','replacement_hour_ceiling'))
            and override.get('aggregate_executor_hour_approval_required') is False,
            'recovery_budget_override contains a cap or approval requirement')
        _require(override.get('standing_delegation')=={
            'path':delegation['origin'],'sha256':delegation['sha256']},
            'recovery_budget_override standing delegation differs')
    except (OSError,KeyError,TypeError,ValueError,raw.Refusal,partition.PartitionError) as error:
        raise Hold(f'recovery_budget_override refused: {error}') from error
    _require(_read(prerequisites/admission['native_source']['path'])==source, 'native tested source differs')
    from factory.verify.criteria import load_criteria
    criteria = load_criteria(repo/'specs/237-combined-pipeline-verification/spec.md',
        feature='237-combined-pipeline-verification',spec_ref='237-combined-pipeline-verification:US1',
        requirement_keys=['US1',*[f'FR-{i:03}' for i in range(1,11)]])
    _require(admission['criteria_sha256']==criteria.source_sha256 and
        admission['scenario_ids']==[s.scenario_id for r in criteria.requirements for s in r.scenarios],
        'qualification criteria do not equal the frozen complete story')
    native = _read(prerequisites/admission['native_result']['path'])
    audit_native(native,admission)
    # This is a pure re-read of exported evidence, not a grant claim. Rebuild
    # the exact complete input instead of trusting a neighboring source row.
    from factory.verify import diffcheck, judge
    from factory.verify.factory_yaml import complete_input_bytes
    from factory.verify.models import GateResult
    snapshot = _read(prerequisites/admission['native_criteria']['path'])
    criteria = replace(criteria,source_path=snapshot['source_path'],snapshotted_at=snapshot['snapshotted_at'])
    _require(complete_input_bytes(asdict(criteria))==complete_input_bytes(snapshot), 'native criteria snapshot differs from current story')
    _require(not gate.git(repo,'status','--porcelain','--untracked-files=all').strip(), 'qualification candidate is not frozen')
    patch = diffcheck.judge_input(repo,admission['base_ref'],strict=True)
    proof = native['output_check']['complete_input']
    # Native verification snapshots through a scratch index, excluding ignored
    # files even when force-tracked. Keep the full source binding above as well.
    from factory.verify.git_evidence import _tree_or_commit
    try:
        tested_revision = _tree_or_commit(repo,'worktree')
    except (OSError, RuntimeError) as error:
        raise Hold(f'native candidate snapshot unavailable: {error}') from error
    _require(proof['tested_revision']==tested_revision
        and proof['candidate_sha256']==hashlib.sha256(patch.encode()).hexdigest(), 'native tested candidate differs')
    _require(proof['criteria_sha256']==hashlib.sha256(complete_input_bytes(asdict(criteria))).hexdigest()
        and proof['gates_sha256']==hashlib.sha256(complete_input_bytes(native['gate_results'])).hexdigest(),
        'native complete criteria or gates changed')
    sizes = judge.complete_review_preflight(criteria,patch,
        SimpleNamespace(output_bytes=524288,review_bytes=786432,provider_input_bytes=800000),
        [GateResult(**g) for g in native['gate_results']])
    _require((proof['output_bytes'],proof['review_bytes'],proof['gate_bytes'],proof['provider_input_bytes'])
        == (sizes[0],sizes[0]+sizes[1],sizes[1],sizes[2]), 'native complete message measurements differ')
    references = admission.get('local_serial_evidence')
    _require(isinstance(references,dict) and set(references)=={
        'inventory.json','packet.json','events.jsonl','observed.json'},
        'local serial evidence references are incomplete')
    for name,reference in references.items():
        _require(isinstance(reference,dict) and set(reference)=={'path','sha256'}
            and reference['path']=='local-serial/'+name, 'local serial evidence path differs')
        path = raw._contained_path(prerequisites,reference['path'],'local serial evidence')
        _require(path.is_file(), 'local serial evidence is absent: '+name)
        _require(_hash(path)==reference['sha256'], 'local serial evidence hash drift: '+name)
    serial = audit_serial(repo,prerequisites/'local-serial',source,
        local_inventory=prerequisites/'local-serial/inventory.json')
    for name,expected in admission['local_serial_identity'].items():
        _require(serial['identity'].get(name)==expected,'local serial belongs to a foreign invocation')
    _require(set(admission['local_serial_identity'])=={'workflow','run_id','attempt','job_id','runner'},
        'local serial invocation identity is incomplete')
    _require(_epoch(serial['process']['utc_finished'])<=_epoch(native['started_at'])
        <=_epoch(native['finished_at']), 'local serial did not precede independent native verification')
    budget = audit_budget(admission['ledger'])
    policy = admission['environment_policy']
    _require(policy['cpus']==2 and policy['dependency_cache']=='cold'
        and policy['platform']=='x86_64', 'hosted environment exceeds the approved Linux two-CPU profile')
    return {'schema':SCHEMA,'status':'ADMITTED','source':source,'local_serial':serial,
        'admission_sha256':_hash(prerequisites/'admission.json'),'budget':budget,
        'environment_policy':admission['environment_policy'],'admission_id':admission['admission_id']}


def admit_current(repo: Path, prerequisites: Path, *, branch: str, base_ref: str,
                   admissions: Path) -> dict:
    _require(branch==CURRENT_BRANCH,'current admission is restricted to the explicit branch')
    admission = _read(prerequisites/'admission.json')
    source = gate.source_identity(repo)
    required = {'schema','source','target','node','native_dispatch','base_ref',
        'criteria_sha256','scenario_ids','judge_model','qualification_only','live_activation',
        'hosted_comparison_authorized','expires_at','owner_task_id','admission_id','attempt',
        'replay_nonce','local_serial_identity','local_serial_evidence','ledger',*CURRENT_REFERENCES}
    partition._closed(admission,required,set(),'current qualification admission')
    _require(admission['schema']==CURRENT_SCHEMA and admission['source']==source
        and admission['base_ref']==base_ref and _sha(base_ref),'current admission source or base drift')
    _require(admission['target']=={'repository':CURRENT_TARGET_REPOSITORY,
        'landing_branch':CURRENT_LANDING_BRANCH,'protected':True},'current target differs')
    _require(admission['node']=={'id':CURRENT_NODE_ID,'story':CURRENT_STORY,
        'feature':CURRENT_FEATURE},'current admission names a foreign subject')
    _require(admission['qualification_only'] is True and admission['live_activation'] is False
        and admission['hosted_comparison_authorized'] is False
        and admission['expires_at']>datetime.now(timezone.utc).timestamp()
        and admission['attempt']==1 and bool(admission['replay_nonce']),
        'current admission authority, expiry or replay control differs')
    documents = {}
    for name in CURRENT_REFERENCES:
        reference = admission[name]
        partition._closed(reference,{'path','sha256'},set(),'current admission reference')
        path = raw._contained_path(prerequisites,reference['path'],name)
        _require(path.is_file() and _hash(path)==reference['sha256'],f'current {name} receipt hash drift')
        documents[name] = _read(path)
    authority = documents['authority']
    partition._closed(authority,{'schema','owner_task_id','consolidated_approval',
        'standing_delegation','recovery_budget_override','comparison_review','permitted_base_refs'},
        set(),'current authority')
    expected_authority = {'schema':'ergane.current-ordinary-authority/1',
        'owner_task_id':admission['owner_task_id'],
        'consolidated_approval':'APPROVED_BOUNDED_RECOVERY_ONLY',
        'standing_delegation':'APPROVED_STANDING_OPERATIONAL_DELEGATION',
        'recovery_budget_override':{'aggregate_measured_executor_hour_ceiling':None,
            'replacement_hour_ceiling':None,'aggregate_executor_hour_approval_required':False},
        'comparison_review':{'schema':CURRENT_REVIEW_SCHEMA,
            'prospective_receipt_sha256':'a'*64,'source':{'commit':base_ref},
            'qualification':{'status':'PENDING'},'authority':{
                'automatic_application':False,'execution_authorized':False,
                'hosted_comparison_authorized':False,'pilot_authorized':False}},
        'permitted_base_refs':[base_ref]}
    _require(authority==expected_authority,'current authority, source chain or review differs')
    criteria = _current_criteria(repo)
    scenario_ids = [scenario.scenario_id for requirement in criteria.requirements
                    for scenario in requirement.scenarios]
    _require(admission['criteria_sha256']==criteria.source_sha256
        and admission['scenario_ids']==scenario_ids,'current criteria are not the complete declared story')
    snapshot = documents['native_criteria']
    expected_snapshot = asdict(replace(criteria,source_path=snapshot['source_path'],
        snapshotted_at=snapshot['snapshotted_at']))
    _require(snapshot==json.loads(partition._canonical_bytes(expected_snapshot).decode()),
        'current criteria snapshot differs from the declared graph')
    subject = documents['subject']
    partition._closed(subject,{'schema','native_git_head','files','source_sha256',
        'dependency_lock_sha256','landing_branch','native_tested_tree','actual_pr_head',
        'landing_commit','hosted_checkout'},set(),'current subject')
    _require(subject['schema']=='ergane.current-ordinary-subject/1'
        and subject['files']==source['files'] and subject['source_sha256']==source['sha256']
        and subject['dependency_lock_sha256']==source['files']['uv.lock'][1]
        and subject['landing_branch']==CURRENT_LANDING_BRANCH
        and subject['native_git_head']==source['head']
        and subject['native_git_head']==subject['actual_pr_head']==subject['landing_commit']
        and subject['hosted_checkout']['head']==source['head']
        and all(_sha(subject[field]) for field in ('native_git_head','native_tested_tree',
            'actual_pr_head','landing_commit'))
        and subject['hosted_checkout']=={'head':subject['hosted_checkout']['head'],
            'files':source['files'],'source_sha256':source['sha256']},
        'current native and protected source provenance differs')
    native = documents['native_result']
    _audit_current_native(native,admission)
    _require(not gate.git(repo,'status','--porcelain','--untracked-files=all').strip(),
        'current candidate is not frozen')
    from factory.verify import diffcheck,judge
    from factory.verify.factory_yaml import complete_input_bytes
    from factory.verify.git_evidence import _tree_or_commit
    from factory.verify.models import GateResult
    output = diffcheck.check_output(repo,'worktree',base_ref=base_ref,strict=True,
        diff_size_limit=CURRENT_ORDINARY_BYTES)
    _require(output.passed and not output.hygiene_violations and output.size_refusal is None,
        'current ordinary output check refused')
    patch = diffcheck.judge_input(repo,base_ref,strict=True)
    gates = [GateResult(**item) for item in native['gate_results']]
    sizes = judge.complete_review_preflight(criteria,patch,
        SimpleNamespace(output_bytes=CURRENT_ORDINARY_BYTES,review_bytes=CURRENT_ORDINARY_BYTES,
            provider_input_bytes=2**31-1),gates)
    prompt = judge.build_prompt(criteria,patch,gate_results=gates)
    expected = {'tested_revision':_tree_or_commit(repo,'worktree'),
        'candidate_sha256':hashlib.sha256(patch.encode()).hexdigest(),
        'criteria_sha256':hashlib.sha256(complete_input_bytes(expected_snapshot)).hexdigest(),
        'gates_sha256':hashlib.sha256(complete_input_bytes(native['gate_results'])).hexdigest(),
        'output_bytes':sizes[0],'review_bytes':sizes[0]+sizes[1],'gate_bytes':sizes[1],
        'provider_input_bytes':sizes[2],
        'prompt_sha256':hashlib.sha256(complete_input_bytes(prompt.messages)).hexdigest()}
    _require(subject['native_tested_tree']==expected['tested_revision'],
        'current native tested tree differs from the protected subject')
    _require(native['output_check']['ordinary_input']==expected,
        'current ordinary prompt, candidate, criteria, gates or capacity differs')
    references = admission['local_serial_evidence']
    _require(isinstance(references,dict) and set(references)=={
        'inventory.json','packet.json','events.jsonl','observed.json'},
        'current local serial evidence references are incomplete')
    for name,reference in references.items():
        partition._closed(reference,{'path','sha256'},set(),'current local serial evidence')
        _require(reference['path']==f'local-serial/{name}','current local serial evidence path differs')
        path = raw._contained_path(prerequisites,reference['path'],'current local serial evidence')
        _require(path.is_file() and _hash(path)==reference['sha256'],f'current local serial evidence drift: {name}')
    serial = audit_serial(repo,prerequisites/'local-serial',source,
        local_inventory=prerequisites/'local-serial/inventory.json')
    _require(admission['local_serial_identity']=={
        key:serial['identity'][key] for key in ('workflow','run_id','attempt','job_id','runner')},
        'current local serial belongs to a foreign invocation')
    _require(_epoch(serial['process']['utc_finished'])<=_epoch(native['started_at'])
        <=_epoch(native['finished_at']),'current local serial did not precede native verification')
    budget = audit_budget(admission['ledger'])
    result = {'schema':CURRENT_SCHEMA,'status':'ADMITTED','source':source,
        'ordinary_input':native['output_check']['ordinary_input'],
        'local_serial':serial,'budget':budget,'qualification_status':'PENDING',
        'live_activation':False,'hosted_comparison_authorized':False,
        'admission_id':admission['admission_id'],'admission_sha256':_hash(prerequisites/'admission.json')}
    _consume_current_admission(Path(admissions),admission['admission_id'])
    return result


def first_invocation(pages, *, source_head, admission_id, run_id, attempt):
    """A nonce belongs to the earliest actual run, including failed runs.

    The caller downloads every API page. GitHub reruns do not become a free
    comparison: a diagnosed retry needs a new recorded intent and nonce.
    """
    _require(attempt==1, 'a retry requires a fresh qualification intent')
    runs = [run for page in pages for run in page['workflow_runs']]
    _require(pages and all(page['total_count']==len(runs) for page in pages)
        and len({r['id'] for r in runs})==len(runs), 'GitHub invocation history is clipped or repeated')
    matches = [r for r in runs if r.get('head_sha')==source_head and r.get('head_branch')==BRANCH
        and r.get('display_title')=='qualification-'+admission_id]
    _require(matches and min(r['id'] for r in matches)==run_id, 'qualification intent is missing or already consumed')


def snapshot(repo: Path, namespace: str, admitted: dict) -> dict:
    _require(bool(namespace), 'explicit external namespace is required')
    result = {'source':gate.source_identity(repo), 'at':datetime.now(timezone.utc).isoformat(),
        'environment':{'python':platform.python_version(),'platform':platform.machine(),
            'uv':subprocess.check_output(['uv','--version'],text=True).strip(),
            'image_os':os.environ.get('ImageOS'),'image_version':os.environ.get('ImageVersion'),
            'namespace':namespace,'dependency_cache':'cold','cpus':len(os.sched_getaffinity(0))}}
    _require(result['source']==admitted['source'], 'hosted source differs before execution')
    policy = admitted['environment_policy']
    _require(platform.system()=='Linux' and policy['cpus']==2 and policy['platform']=='x86_64', 'hosted runner class differs')
    for field in ('python','uv','platform','dependency_cache','cpus'):
        _require(result['environment'][field]==policy[field], f'hosted environment differs before execution: {field}: '
            f'observed={result["environment"][field]!r}, expected={policy[field]!r}')
    return result


def finish(repo: Path, before: dict, record: Path, exit_code: int) -> dict:
    result = {'exit_code':exit_code,'source_before':before['source'],
        'source_after':gate.source_identity(repo),'environment':before['environment'],
        'started_at':before['at'],'finished_at':datetime.now(timezone.utc).isoformat()}
    record.mkdir(parents=True,exist_ok=True)
    partition._seal_output(record/'observed.json',partition._canonical_bytes(result)+b'\n')
    return result


def compare(repo: Path, work: Path, run: dict, jobs_document: dict, *, billing=None) -> dict:
    """Re-read the full raw pair against independently obtained GitHub facts.

    A later invocation can supply final billing once the whole hosted workflow
    has ended. The in-workflow consumer must leave that reading unavailable.
    """
    from scripts.ci_evidence import prepare_activation as active
    admitted = admit(repo,work/'prerequisites',branch=run['head_branch'])
    source = admitted['source']
    _require(run['head_sha']==source['head'] and type(run['id']) is int
        and type(run['run_attempt']) is int, 'GitHub run identity differs')
    collected = _read(work/'admitted.json')
    _require(collected['admission_sha256']==admitted['admission_sha256']
        and collected['source']==source, 'prerequisites changed after collection')
    first_invocation(_read(work/'runs.json'),source_head=source['head'],
        admission_id=admitted['admission_id'],run_id=run['id'],attempt=run['run_attempt'])
    jobs = jobs_document['jobs']
    _require(jobs_document.get('total_count')==len(jobs)==11
        and len({j['id'] for j in jobs})==11, 'GitHub job history is clipped, repeated or expanded')
    expected = {'collect','serial',*[f'parallel-{i}' for i in range(8)]}
    selected = [j for j in jobs if j.get('name') in expected]
    _require(len(selected)==len(expected) and {j['name'] for j in selected}==expected,
        'missing or repeated trusted GitHub job')
    for job in selected:
        _require(job.get('conclusion')=='success' and job.get('status')=='completed'
            and job.get('head_sha')==source['head'] and job.get('run_id')==run['id']
            and job.get('run_attempt')==run['run_attempt'], 'failed, cancelled, skipped or foreign GitHub dependency')
    plan = _read(work/'collection/plan.json')
    execution_profiles.validate(plan.get('execution_profile'),plan.get('workers'),expected=execution_profiles.HOSTED)
    binding = _read(work/'collection/activation-binding.json')
    _require(binding['run_id']==str(run['id']) and str(binding['run_attempt'])==str(run['run_attempt'])
        and binding['workflow']=='pipeline-qualification' and binding.get('full') is True,
        'pair plan is not this complete qualification run')
    active._aggregate(SimpleNamespace(repo=repo,plan=work/'collection/plan.json',workers=8,
        profile=execution_profiles.HOSTED,work_root=work,output=work/'parallel-aggregate.json'))
    serial = audit_serial(repo,work/'serial',source)
    results,environments = [],[_read(work/'serial/observed.json')['environment']]
    for assignment in plan['partitions']:
        index = assignment['index'];record = work/f'worker-{index}/record'
        entries = [e for e in plan['inventory']['selected'] if e['nodeid'] in set(assignment['nodeids'])]
        # _aggregate above independently derives and checks these CLI arguments.
        packet = raw._load_packet(record)
        result = audit_record(record,source,entries,pytest_args=packet['identity']['run_inputs']['pytest_args'])
        results.append(result)
        environments.append(_read(work/f'worker-{index}/environment.json')['environment'])
    outcomes = audit_union(serial,results)
    for result,job_name,record_name in [(serial,'serial','serial'),
            *[(r,f'parallel-{i}',f'worker-{i}') for i,r in enumerate(results)]]:
        identity = result['identity']
        job = next(j for j in selected if j['name']==job_name)
        _require(identity['run_id']==str(run['id']) and identity['attempt']==str(run['run_attempt'])
            and identity['workflow']=='pipeline-qualification' and identity['job_id']==record_name
            and identity['runner']==job['runner_name'], 'raw recorder identity differs from trusted job')
        _require(_epoch(job['started_at'])<=_epoch(result['process']['utc_started'])
            <_epoch(result['process']['utc_finished'])<=_epoch(job['completed_at']), 'raw run lies outside the actual job')
    policy = admitted['environment_policy']
    _require(len({e['namespace'] for e in environments})==9, 'external namespace reused across VMs')
    for environment in environments:
        for field in ('python','uv','platform','dependency_cache','cpus'):
            _require(environment.get(field)==policy[field],f'environment policy mismatch: {field}')
    billed_minutes = None
    if billing is not None:
        _require(billing['run_id']==run['id'] and billing['attempt']==run['run_attempt'], 'foreign billing receipt')
        _require(all(j.get('status')=='completed' for j in jobs), 'final billing requires every hosted job to finish')
        billed = billing['timing']['billable']
        billed_jobs = [j for runner in billed.values() for j in runner['job_runs']]
        _require({j['job_id'] for j in billed_jobs}=={j['id'] for j in jobs}
            and len(billed_jobs)==len(jobs), 'billing omits or repeats a hosted job')
        billed_minutes = sum(r['total_ms'] for r in billed.values())/60000
    timing = performance([j for j in selected if j['name']!='collect'],
        [f"{e['image_os']}@{e['image_version']}" if e.get('image_os') and e.get('image_version') else ''
         for e in environments],billed_minutes=billed_minutes)
    return {'schema':SCHEMA,'correctness':'PASS','performance':timing,
        'source':source,'inventory_binding':serial['inventory_binding'],
        'outcome_sha256':raw._canonical_sha256(outcomes),'run_id':run['id'],'attempt':run['run_attempt'],
        'jobs':selected,'budget':admitted['budget'],'cost_usd':None,
        'qualification_only':True,'live_activation':False,'delivery_cohort':'pending'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command',required=True)
    local = commands.add_parser('local-proof')
    local.add_argument('--repo',type=Path,required=True)
    local.add_argument('--record',type=Path,required=True)
    local.add_argument('--source',type=Path,required=True)
    local.add_argument('--local-inventory',type=Path,required=True)
    local.add_argument('--output',type=Path,required=True)
    admission = commands.add_parser('admit')
    admission.add_argument('--repo',type=Path,required=True)
    admission.add_argument('--prerequisites',type=Path,required=True)
    admission.add_argument('--branch',required=True)
    admission.add_argument('--output',type=Path,required=True)
    admission.add_argument('--runs',type=Path,required=True)
    admission.add_argument('--run-id',type=int,required=True)
    admission.add_argument('--attempt',type=int,required=True)
    admission.add_argument('--admission-id',required=True)
    current = commands.add_parser('admit-current')
    current.add_argument('--repo',type=Path,required=True)
    current.add_argument('--prerequisites',type=Path,required=True)
    current.add_argument('--branch',required=True)
    current.add_argument('--base-ref',required=True)
    current.add_argument('--admissions',type=Path,required=True)
    current.add_argument('--output',type=Path,required=True)
    current.add_argument('--admission-id',required=True)
    capture = commands.add_parser('snapshot')
    capture.add_argument('--repo',type=Path,required=True)
    capture.add_argument('--namespace',required=True)
    capture.add_argument('--admitted',type=Path,required=True)
    capture.add_argument('--output',type=Path,required=True)
    observed = commands.add_parser('finish')
    observed.add_argument('--repo',type=Path,required=True)
    observed.add_argument('--before',type=Path,required=True)
    observed.add_argument('--record',type=Path,required=True)
    observed.add_argument('--exit-code',type=int,required=True)
    comparison = commands.add_parser('compare')
    comparison.add_argument('--repo',type=Path,required=True)
    comparison.add_argument('--work',type=Path,required=True)
    comparison.add_argument('--run',type=Path,required=True)
    comparison.add_argument('--jobs',type=Path,required=True)
    comparison.add_argument('--billing',type=Path)
    comparison.add_argument('--output',type=Path,required=True)
    args = parser.parse_args(argv)
    try:
        if args.command=='local-proof':
            result = audit_serial(args.repo,args.record,_read(args.source),local_inventory=args.local_inventory)
        elif args.command=='admit':
            result = admit(args.repo,args.prerequisites,branch=args.branch)
            _require(result['admission_id']==args.admission_id, 'foreign qualification nonce')
            first_invocation(_read(args.runs),source_head=result['source']['head'],
                admission_id=args.admission_id,run_id=args.run_id,attempt=args.attempt)
        elif args.command=='admit-current':
            result = admit_current(args.repo,args.prerequisites,branch=args.branch,
                base_ref=args.base_ref,admissions=args.admissions)
            _require(result['admission_id']==args.admission_id,'foreign current qualification nonce')
        elif args.command=='snapshot':
            result = snapshot(args.repo,args.namespace,_read(args.admitted))
            args.output.parent.mkdir(parents=True,exist_ok=True)
        elif args.command=='finish':
            finish(args.repo,_read(args.before),args.record,args.exit_code)
            return 0
        else:
            result = compare(args.repo,args.work,_read(args.run),_read(args.jobs),
                             billing=_read(args.billing) if args.billing else None)
        partition._seal_output(args.output,partition._canonical_bytes(result)+b'\n')
        print(json.dumps({'status':result.get('status',result.get('correctness','RECORDED'))}))
        return 0
    except (Hold,OSError,KeyError,TypeError,ValueError,raw.Refusal,partition.PartitionError) as error:
        print(json.dumps({'status':'HOLD','reason':str(error)}))
        return 2


if __name__=='__main__':
    raise SystemExit(main())

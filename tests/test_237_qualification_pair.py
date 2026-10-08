"""Real recorder inputs and fail-closed qualification prerequisites."""
import copy
import json
import os
import subprocess
import sys
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.ci_evidence import qualification_pair as pair, parallel_gate as gate
from tests.test_237_parallel_gate import fixture_repo, git
from factory.verify import git_evidence
from factory.verify.worktree_snapshot import TreeSnapshot


def install_story(repo):
    relative = 'specs/237-combined-pipeline-verification/spec.md'
    target = repo/relative
    target.parent.mkdir(parents=True)
    shutil.copyfile(Path(__file__).resolve().parents[1]/relative,target)


def serial_record(repo, source, record, *, workflow='fixture', run_id='local-237', job='local-serial'):
    inventory = capture_local_inventory(repo, source, record)
    command = [sys.executable,str(repo/'scripts/ci_evidence/record_serial.py')]
    for key,value in {'record-dir':record,'repo':'fixture','checkout-sha':source['head'],
        'source-head':source['head'],'event-sha':source['head'],'workflow':workflow,
        'run-id':run_id,'attempt':'1','job-id':job,'runner':'fixture-vm',
        'dependency-lock':repo/'uv.lock','timeout-seconds':30}.items():
        command += ['--'+key,str(value)]
    command += ['--run-input','source_sha256='+source['sha256'],
        '--run-input','local_inventory_sha256='+pair._hash(inventory),'--','-q']
    observed = subprocess.run(command,cwd=repo,capture_output=True,text=True)
    assert observed.returncode == 0,observed.stdout+observed.stderr
    gate.write(record/'observed.json',{'exit_code':observed.returncode,
        'source_before':source,'source_after':gate.source_identity(repo)})
    shutil.copyfile(inventory, record/'inventory.json')


def capture_local_inventory(repo, source, record):
    path = record.with_name(record.name+'-inventory.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    gate.write(path, {'schema':'ergane.local-serial-inventory/1', 'source':source,
        'inventory':gate.partition.collect_inventory(repo, ('-q',)),
        'captured_at':datetime.now(timezone.utc).isoformat()})
    return path


def prerequisite_fixture(repo, source, record, directory):
    """Explicit synthetic operator/native receipts around a real local recorder.

    These are unit fixtures, never exported as native qualification evidence.
    """
    from factory.verify.criteria import load_criteria
    from factory.verify import diffcheck, judge
    from factory.verify.factory_yaml import complete_input_bytes
    from factory.verify.models import GateResult
    from dataclasses import asdict
    from types import SimpleNamespace
    directory.mkdir(parents=True,exist_ok=True)
    if record != directory/'local-serial': shutil.copytree(record,directory/'local-serial')
    criteria = load_criteria(repo/'specs/237-combined-pipeline-verification/spec.md',
        feature='237-combined-pipeline-verification',spec_ref='237-combined-pipeline-verification:US1',
        requirement_keys=['US1',*[f'FR-{i:03}' for i in range(1,11)]])
    scenarios = [s.scenario_id for r in criteria.requirements for s in r.scenarios]
    # Receipt construction reads the original local environment, before export.
    serial = pair.audit_serial(repo,record,source)
    native = native_fixture() | {'criteria_sha256':criteria.source_sha256,
        'started_at':serial['process']['utc_finished'],'finished_at':serial['process']['utc_finished']}
    native['judge']['findings'] = [{'scenario':s,'passed':True} for s in scenarios]
    base = git(repo,'rev-parse','HEAD^')
    native['base_ref'] = base
    patch = diffcheck.judge_input(repo,base,strict=True)
    sizes = judge.complete_review_preflight(criteria,patch,
        SimpleNamespace(output_bytes=524288,review_bytes=786432,provider_input_bytes=800000),
        [GateResult(**g) for g in native['gate_results']])
    proof = native['output_check']['complete_input']
    proof.update(tested_revision=git_evidence._tree_or_commit(repo,'worktree'),candidate_sha256=pair.hashlib.sha256(patch.encode()).hexdigest(),
        criteria_sha256=pair.hashlib.sha256(complete_input_bytes(asdict(criteria))).hexdigest(),
        gates_sha256=pair.hashlib.sha256(complete_input_bytes(native['gate_results'])).hexdigest(),
        output_bytes=sizes[0],review_bytes=sizes[0]+sizes[1],gate_bytes=sizes[1],provider_input_bytes=sizes[2])
    proof['binding']['base_ref'] = base
    native['output_check']['abridgement'] = {'total_bytes':sizes[0],'limit_bytes':786432-sizes[1]}
    documents = {'native_result':native,'native_source':source,'native_criteria':asdict(criteria),
        'consolidated_approval':{'state':'APPROVED_BOUNDED_RECOVERY_ONLY','owner_task_id':'fixture-owner'},
        'standing_delegation':{'state':'APPROVED_STANDING_OPERATIONAL_DELEGATION','owner_task_id':'fixture-owner'}}
    refs = {}
    for name,value in documents.items():
        path = directory/(name+'.json');gate.write(path,value)
        refs[name] = {'path':path.name,'sha256':pair._hash(path)}
    # Preserve private source provenance while reading only the staged bytes.
    refs['standing_delegation']['origin'] = '/private/fixture/delegation.json'
    override = dict(state='APPROVED_AGGREGATE_RECOVERY_HOUR_CAP_REMOVAL',
        owner_task_id='fixture-owner',aggregate_measured_executor_hour_ceiling=None,
        replacement_hour_ceiling=None,aggregate_executor_hour_approval_required=False,
        standing_delegation={'path':refs['standing_delegation']['origin'],
            'sha256':refs['standing_delegation']['sha256']})
    path = directory/'recovery_budget_override.json';gate.write(path,override)
    refs['recovery_budget_override'] = {'path':path.name,'sha256':pair._hash(path),
        'origin':'/private/fixture/override.json'}
    admission = dict(schema=pair.SCHEMA,source=source,qualification_only=True,live_activation=False,
        expires_at=time.time()+3600,owner_task_id='fixture-owner',native_dispatch='native-run',
        base_ref=base,criteria_sha256=criteria.source_sha256,judge_model='independent/fixture',
        scenario_ids=scenarios,admission_id='fixture-C05-C06',**refs,
        local_serial_identity={k:serial['identity'][k] for k in ('workflow','run_id','attempt','job_id','runner')},
        local_serial_evidence={name:{'path':'local-serial/'+name,
            'sha256':pair._hash(directory/'local-serial'/name)}
            for name in ('inventory.json','packet.json','events.jsonl','observed.json')},
        ledger={'unexplained_sigterm_recurrences':0,'historical_cells':['C01','C02','C03','C04'],'pair_cells':['C05','C06'],
            'other_consumed_cells':[],'charges':[{'id':'historical','executor_hours':1.6737946761733478,'cost_usd':None}],
            'reserved_executor_hours':10.366667},
        environment_policy={'cpus':2,'dependency_cache':'cold','platform':'x86_64','python':'fixture','uv':'fixture'})
    gate.write(directory/'admission.json',admission)
    return admission


@pytest.fixture(scope='module')
def recorded(tmp_path_factory):
    repo = fixture_repo(tmp_path_factory.mktemp('qualification')/'repo')
    install_story(repo)
    # These tests have no local-supervisor dependency; the serial CLI is direct.
    for index in range(8):
        (repo/f'tests/test_{index}.py').write_text('def test_owned(): assert True\n')
    ignored = repo/'.cache/tracked-source.txt'
    ignored.parent.mkdir()
    ignored.write_text('force-tracked source outside the native snapshot\n')
    git(repo,'add','-f','.cache/tracked-source.txt')
    git(repo,'add','.');git(repo,'commit','-qm','eight independent fixture modules')
    source = gate.source_identity(repo)
    inventory = gate.partition.collect_inventory(repo,('-q',))
    output = repo/'.cache/qualification';output.mkdir(parents=True)
    gate.write(output/'source.json',source)
    def record(name, ids=()):
        root = output/name
        local_inventory = capture_local_inventory(repo,source,root)
        cmd = [sys.executable,str(repo/'scripts/ci_evidence/record_serial.py')]
        for key,value in {'record-dir':root,'repo':'fixture','checkout-sha':source['head'],
            'source-head':source['head'],'event-sha':source['head'],'workflow':'qualification',
            'run-id':'fixture-237','attempt':'1','job-id':name,'runner':'fixture-vm',
            'dependency-lock':repo/'uv.lock','timeout-seconds':20}.items():
            cmd += ['--'+key,str(value)]
        cmd += ['--run-input','source_sha256='+source['sha256'],
            '--run-input','local_inventory_sha256='+pair._hash(local_inventory),'--','-q',*ids]
        result = subprocess.run(cmd,cwd=repo,capture_output=True,text=True)
        assert result.returncode == 0,result.stdout+result.stderr
        gate.write(root/'observed.json',{'exit_code':result.returncode,'source_before':source,'source_after':gate.source_identity(repo)})
        shutil.copyfile(local_inventory,root/'inventory.json')
        return root
    serial = record('local-serial')
    workers = [record('parallel-'+str(i),[entry['nodeid']]) for i,entry in enumerate(inventory['selected'])]
    return repo,source,inventory,serial,workers


def test_real_local_proof_and_complete_admission_refuse_stale_or_unavailable(recorded):
    repo,source,_,serial,_ = recorded
    root = repo/'.cache/prerequisites'
    admission = prerequisite_fixture(repo,source,serial,root)
    assert pair.admit(repo,root,branch=pair.BRANCH)['status'] == 'ADMITTED'
    for mutation in ({'expires_at':0},{'source':source|{'head':'a'*40}},
        {'local_serial_identity':admission['local_serial_identity']|{'run_id':'foreign'}},
        {'scenario_ids':admission['scenario_ids'][:-1]},{'live_activation':True}):
        gate.write(root/'admission.json',admission|mutation)
        with pytest.raises(pair.Hold): pair.admit(repo,root,branch=pair.BRANCH)
    gate.write(root/'admission.json',admission)
    with pytest.raises(pair.Hold): pair.admit(repo,root,branch='main')
    path = root/'native_result.json';original=path.read_bytes()
    path.write_bytes(original+b' ')
    with pytest.raises(pair.Hold,match='hash drift'):pair.admit(repo,root,branch=pair.BRANCH)
    path.write_bytes(original)
    for key,value in [('tested_revision','e'*40),('candidate_sha256','e'*64),
                      ('provider_input_bytes',1),('gates_sha256','e'*64)]:
        native = json.loads(original);native['output_check']['complete_input'][key]=value
        gate.write(path,native)
        changed = copy.deepcopy(admission);changed['native_result']['sha256']=pair._hash(path)
        gate.write(root/'admission.json',changed)
        with pytest.raises(pair.Hold):pair.admit(repo,root,branch=pair.BRANCH)
    path.write_bytes(original);gate.write(root/'admission.json',admission)
    override_path = root/'recovery_budget_override.json'
    override_bytes = override_path.read_bytes()
    override = json.loads(override_bytes)
    reference = admission['recovery_budget_override']
    missing = copy.deepcopy(admission);del missing['recovery_budget_override']
    gate.write(root/'admission.json',missing)
    with pytest.raises(pair.Hold,match='recovery_budget_override'):
        pair.admit(repo,root,branch=pair.BRANCH)
    for ref in (None, {}, 'self-authorized', reference|{'path':'../override.json'},
        reference|{'path':str(override_path)}, reference|{'path':'absent.json'},
        reference|{'path':'standing_delegation.json'}, reference|{'sha256':'f'*64},
        reference|{'sha256':None}, reference|{'origin':None}):
        gate.write(root/'admission.json',admission|{'recovery_budget_override':ref})
        with pytest.raises(pair.Hold,match='recovery_budget_override'):
            pair.admit(repo,root,branch=pair.BRANCH)
    for change in ({'state':'PENDING'},{'owner_task_id':'foreign'},
        {'aggregate_measured_executor_hour_ceiling':24},{'replacement_hour_ceiling':29},
        {'aggregate_executor_hour_approval_required':True},
        {'aggregate_executor_hour_approval_required':0}, {'standing_delegation':None},
        {'standing_delegation':override['standing_delegation']|{'path':'/foreign/delegation'}},
        {'standing_delegation':override['standing_delegation']|{'sha256':'f'*64}}):
        gate.write(override_path,override|change)
        gate.write(root/'admission.json',admission|{'recovery_budget_override':
            reference|{'sha256':pair._hash(override_path)}})
        with pytest.raises(pair.Hold,match='recovery_budget_override'):
            pair.admit(repo,root,branch=pair.BRANCH)
    for key in ('aggregate_measured_executor_hour_ceiling','replacement_hour_ceiling'):
        changed = dict(override);del changed[key];gate.write(override_path,changed)
        gate.write(root/'admission.json',admission|{'recovery_budget_override':
            reference|{'sha256':pair._hash(override_path)}})
        with pytest.raises(pair.Hold,match='recovery_budget_override'):
            pair.admit(repo,root,branch=pair.BRANCH)
    override_path.write_bytes(override_bytes)
    for change in ({'origin':'/foreign/delegation'}, {'origin':None}, {'sha256':'f'*64}):
        gate.write(root/'admission.json',admission|{'standing_delegation':
            admission['standing_delegation']|change})
        with pytest.raises(pair.Hold):pair.admit(repo,root,branch=pair.BRANCH)
    gate.write(root/'admission.json',admission)
    assert pair.admit(repo,root,branch=pair.BRANCH)['status']=='ADMITTED'
    assert override_path.read_bytes()==override_bytes


@pytest.mark.parametrize('replacement', ['head-tree', 'foreign-snapshot'])
def test_native_snapshot_admission_rejects_other_trees(recorded, tmp_path, replacement):
    repo,source,_,serial,_ = recorded
    root = tmp_path/'prerequisites'
    admission = prerequisite_fixture(repo,source,serial,root)
    native_path = root/'native_result.json'
    native = pair._read(native_path)
    tested = native['output_check']['complete_input']['tested_revision']
    head_tree = git(repo,'rev-parse','HEAD^{tree}')
    assert tested == git_evidence._tree_or_commit(repo,'worktree')
    assert tested != head_tree
    assert git(repo,'diff-tree','--no-commit-id','--name-status','-r',head_tree,tested) == 'D\t.cache/tracked-source.txt'
    admitted = pair.admit(repo,root,branch=pair.BRANCH)
    assert admitted['status'] == 'ADMITTED'
    assert admitted['local_serial']['status'] == 'PASS'
    assert gate.source_identity(repo) == source
    # Rebind only this synthetic receipt so the candidate check, rather than
    # the outer file-hash check, must reject the substituted tree.
    native['output_check']['complete_input']['tested_revision'] = (
        head_tree if replacement == 'head-tree' else git(repo,'rev-parse','HEAD^1^{tree}'))
    gate.write(native_path,native)
    admission['native_result']['sha256'] = pair._hash(native_path)
    gate.write(root/'admission.json',admission)
    with pytest.raises(pair.Hold,match='native tested candidate differs'):
        pair.admit(repo,root,branch=pair.BRANCH)


@pytest.mark.parametrize('failure', ['git-refusal', 'missing-tree', 'scratch-unavailable'])
def test_native_snapshot_failure_holds_admission(recorded, tmp_path, monkeypatch, failure):
    repo,source,_,serial,_ = recorded
    root = tmp_path/'prerequisites'
    prerequisite_fixture(repo,source,serial,root)
    assert pair.admit(repo,root,branch=pair.BRANCH)['status'] == 'ADMITTED'
    calls = []
    def refuse_snapshot(worktree, *, env):
        calls.append(worktree)
        if failure == 'scratch-unavailable':
            raise OSError('snapshot scratch unavailable')
        return TreeSnapshot(error='git snapshot refused' if failure == 'git-refusal' else '')
    monkeypatch.setattr(git_evidence,'snapshot_tree',refuse_snapshot)
    with pytest.raises(pair.Hold,match='native candidate snapshot unavailable'):
        pair.admit(repo,root,branch=pair.BRANCH)
    assert calls == [repo]
    assert gate.source_identity(repo) == source


def test_tracked_ignored_source_drift_still_refuses_admission(recorded, tmp_path):
    repo,source,_,serial,_ = recorded
    root = tmp_path/'prerequisites'
    prerequisite_fixture(repo,source,serial,root)
    assert pair.admit(repo,root,branch=pair.BRANCH)['status'] == 'ADMITTED'
    snapshot = git_evidence._tree_or_commit(repo,'worktree')
    path = repo/'.cache/tracked-source.txt'
    original = path.read_bytes()
    try:
        path.write_bytes(original+b'changed ignored source\n')
        assert git_evidence._tree_or_commit(repo,'worktree') == snapshot
        assert gate.source_identity(repo) != source
        with pytest.raises(pair.Hold,match='qualification admission source drift'):
            pair.admit(repo,root,branch=pair.BRANCH)
    finally:
        path.write_bytes(original)
    assert gate.source_identity(repo) == source


def test_hosted_environment_is_checked_before_the_suite(recorded,monkeypatch):
    repo,source,_,_,_ = recorded
    monkeypatch.setattr(pair.platform,'machine',lambda:'x86_64')
    monkeypatch.setattr(pair.platform,'system',lambda:'Linux')
    monkeypatch.setattr(pair.os,'sched_getaffinity',lambda pid:{0,1})
    policy = {'cpus':2,'platform':'x86_64','dependency_cache':'cold',
        'python':pair.platform.python_version(),'uv':subprocess.check_output(['uv','--version'],text=True).strip()}
    admitted = {'source':source,'environment_policy':policy}
    assert pair.snapshot(repo,'run-attempt-serial',admitted)['source']==source
    for field,value in [('cpus',16),('python','foreign'),('dependency_cache','warm'),('uv','foreign')]:
        changed = copy.deepcopy(admitted);changed['environment_policy'][field]=value
        with pytest.raises(pair.Hold) as refused:pair.snapshot(repo,'run-attempt-serial',changed)
        if field!='cpus':
            assert str(refused.value)==(f'hosted environment differs before execution: {field}: '
                f'observed={policy[field]!r}, expected={value!r}')


def test_local_serial_requires_actual_complete_frozen_source(recorded):
    repo,source,inventory,serial,_ = recorded
    proof = pair.audit_serial(repo,serial,source)
    assert proof['status'] == 'PASS' and len(proof['outcomes']) == 8
    assert proof['source'] == source
    before = (serial/'observed.json').read_bytes()
    for mutation in ({'exit_code':1},{'source_after':source|{'head':'a'*40}}):
        gate.write(serial/'observed.json',json.loads(before)|mutation)
        with pytest.raises(pair.Hold):pair.audit_serial(repo,serial,source)
    (serial/'observed.json').write_bytes(before)
    original = (repo/'tests/test_0.py').read_bytes()
    (repo/'tests/test_0.py').write_bytes(original+b'# changed source\n')
    try:
        with pytest.raises(pair.Hold,match='source'):pair.audit_serial(repo,serial,source)
    finally:(repo/'tests/test_0.py').write_bytes(original)


def test_raw_parallel_union_is_exhaustive_and_not_an_old_pass(recorded):
    repo,source,inventory,serial,workers = recorded
    baseline = pair.audit_serial(repo,serial,source)
    results = [pair.audit_record(root,source,[entry],pytest_args=['-q',entry['nodeid']])
        for root,entry in zip(workers,inventory['selected'],strict=True)]
    assert pair.audit_union(baseline,results) == baseline['outcomes']
    for broken in (results[:-1],results+[results[0]],results[:-1]+[results[0]]):
        with pytest.raises(pair.Hold):pair.audit_union(baseline,broken)
    corrupted = copy.deepcopy(results)
    node = next(iter(corrupted[0]['outcomes']))
    corrupted[0]['outcomes'][node]['setup']['outcome'] = 'skipped'
    with pytest.raises(pair.Hold):pair.audit_union(baseline,corrupted)


def native_fixture():
    return {'verdict':'PASS','judge_unavailable':False,'criteria_drift':False,
        'dispatch':'native-run','base_ref':'b'*40,'node_id':'us1',
        'spec_ref':'237-combined-pipeline-verification:US1','criteria_sha256':'c'*64,
        'gate_results':[{'name':'test','status':'PASS','exit_code':0,'command':pair.GATE,'duration_s':1,'output_tail':'fixture'}],
        'output_check':{'passed':True,'hygiene_violations':[],'size_refusal':None,
            'abridgement':{'total_bytes':400000,'limit_bytes':780000},
            'complete_input':{'provider_receipt':'fixture-qualified','grant_digest':'f'*64,
                'binding':{'feature':'237-combined-pipeline-verification','story':'US1','base_ref':'b'*40,
                    'run_id':'native-run','write_scope':'worktree','producing_invocation':'producer','scoring_invocation':'judge'}}},
        'judge':{'outcome':'PASS','truncated_input':False,'gates_shown':True,
            'model_alias':'independent/fixture','findings':[{'scenario':'US1-S1','passed':True}]}}


def test_native_requires_actual_judge_agreement_and_complete_input():
    declaration = {'native_dispatch':'native-run','base_ref':'b'*40,'criteria_sha256':'c'*64,
        'judge_model':'independent/fixture','scenario_ids':['US1-S1']}
    result = native_fixture()
    pair.audit_native(result,declaration)
    for value in (None,{'total_bytes':800000,'limit_bytes':780000}):
        corrupt = copy.deepcopy(result);corrupt['output_check']['abridgement']=value
        with pytest.raises(pair.Hold):pair.audit_native(corrupt,declaration)
    for field,value in [('outcome','UNAVAILABLE'),('truncated_input',True),('model_alias','foreign')]:
        corrupt = copy.deepcopy(result);corrupt['judge'][field]=value
        with pytest.raises(pair.Hold):pair.audit_native(corrupt,declaration)
    for field,value in [('dispatch','old-run'),('judge_unavailable',True),('criteria_drift',True)]:
        with pytest.raises(pair.Hold):pair.audit_native(result|{field:value},declaration)


def test_budget_keeps_consumed_failures_and_pair_peak():
    ledger = {'unexplained_sigterm_recurrences':0,'historical_cells':['C01','C02','C03','C04'],
        'pair_cells':['C05','C06'],'other_consumed_cells':[],
        'charges':[{'id':'historical','executor_hours':1.6737946761733478,'cost_usd':None}],
        'reserved_executor_hours':10.366667}
    result = pair.audit_budget(ledger)
    assert result['remaining_cells'] == 12
    assert result['pair_peak_cpus'] == 18 and result['pair_jobs'] == 9
    assert result['known_cost_usd'] is None
    for hours in (24,29,100):
        charges = ledger['charges']+[{'id':'failed-run','executor_hours':hours,'cost_usd':2.5}]
        result = pair.audit_budget(ledger|{'charges':charges})
        assert result['measured_executor_hours']==1.6737946761733478+hours
        assert result['reserved_executor_hours']==10.366667
        assert result['known_cost_usd'] is None and result['remaining_cells']==12
        known = [dict(row,cost_usd=2.5) for row in charges]
        assert pair.audit_budget(ledger|{'charges':known})['known_cost_usd']==5
    assert pair.audit_budget(ledger|{'reserved_executor_hours':100})['reserved_executor_hours']==100
    for value in (-1,True,None,'2',float('nan'),float('inf'),-float('inf')):
        for field in ('executor_hours','cost_usd','reserved_executor_hours'):
            if field=='cost_usd' and value is None: continue
            changed = copy.deepcopy(ledger)
            if field=='reserved_executor_hours':changed[field]=value
            else:changed['charges'][0][field]=value
            with pytest.raises(pair.Hold):pair.audit_budget(changed)
    for field in ('executor_hours','cost_usd'):
        charges = [dict(id=str(i),executor_hours=2,cost_usd=1) for i in range(2)]
        for row in charges:row[field]=1e308
        with pytest.raises(pair.Hold):pair.audit_budget(ledger|{'charges':charges})
    with pytest.raises(pair.Hold):pair.audit_budget(ledger|{
        'charges':[dict(ledger['charges'][0],executor_hours=1e308)],'reserved_executor_hours':1e308})
    for change in ({'historical_cells':[]},{'pair_cells':['C04','C05']},
                   {'charges':[]},{'charges':ledger['charges']*2},
                   {'charges':[dict(ledger['charges'][0],executor_hours=0)]},
                   {'pair_cells':['C05']},{'pair_cells':['C05','C05']},
                   {'other_consumed_cells':['C07','C07']},
                   {'other_consumed_cells':[f'C{i}' for i in range(7,21)]},
                   {'unexplained_sigterm_recurrences':1}):
        with pytest.raises(pair.Hold):pair.audit_budget(ledger|change)


def test_comparison_needs_real_overlap_matching_images_and_costs():
    jobs = [{'name':'serial','started_at':'2026-10-06T00:00:00Z','completed_at':'2026-10-06T00:10:00Z'}]
    jobs += [{'name':f'parallel-{i}','started_at':'2026-10-06T00:00:10Z','completed_at':'2026-10-06T00:05:10Z'} for i in range(8)]
    images = ['image-v1']*9
    result = pair.performance(jobs,images,billed_minutes=51)
    assert result['status'] == 'COMPARABLE' and result['wall_ratio'] < 1
    assert result['cost_ratio'] > 1 and result['p95_claim'] is False
    assert pair.performance(jobs,images,billed_minutes=None)['status'] == 'INCONCLUSIVE'
    assert pair.performance(jobs,['image-v2']+images[1:],billed_minutes=51)['status'] == 'INCONCLUSIVE'
    sequential = copy.deepcopy(jobs)
    for j in sequential[1:]:
        j['started_at']='2026-10-06T00:11:00Z';j['completed_at']='2026-10-06T00:16:00Z'
    assert pair.performance(sequential,images,billed_minutes=51)['status'] == 'INCONCLUSIVE'


def test_failed_intent_is_spent_and_reruns_need_a_fresh_nonce():
    run = {'id':10,'head_sha':'a'*40,'head_branch':pair.BRANCH,
        'display_title':'qualification-C05-C06','conclusion':'failure'}
    pages = [{'workflow_runs':[run],'total_count':1}]
    args = dict(source_head='a'*40,admission_id='C05-C06',run_id=10,attempt=1)
    pair.first_invocation(pages,**args)
    with pytest.raises(pair.Hold):pair.first_invocation(pages,**(args|{'attempt':2}))
    pages[0]['total_count']=2
    pages.append({'workflow_runs':[run|{'id':11,'conclusion':None}], 'total_count':2})
    with pytest.raises(pair.Hold):pair.first_invocation(pages,**(args|{'run_id':11}))
    with pytest.raises(pair.Hold):pair.first_invocation([],**args)


def test_branch_workflow_has_one_concurrent_pair_and_always_keeps_failures(tmp_path):
    import yaml
    root = Path(__file__).resolve().parents[1]
    workflow = yaml.safe_load((root/'.github/workflows/pipeline-qualification.yml').read_text())
    triggers = workflow.get('on',workflow.get(True))
    assert triggers['push']['branches'] == [pair.BRANCH]
    assert 'admission_ref' in triggers['workflow_dispatch']['inputs']
    jobs = workflow['jobs']
    assert set(jobs) == {'collect','serial','parallel','aggregate'}
    assert jobs['serial']['needs'] == jobs['parallel']['needs'] == ['collect']
    assert jobs['aggregate']['needs'] == ['collect','serial','parallel']
    assert jobs['aggregate']['if'] == 'always()'
    assert jobs['parallel']['strategy'] == {'fail-fast':False,'max-parallel':8,
        'matrix':{'partition':'${{ fromJSON(needs.collect.outputs.matrix) }}'}}
    assert jobs['collect']['timeout-minutes'] == jobs['aggregate']['timeout-minutes'] == 6
    caches = set()
    for name,job in jobs.items():
        assert job['runs-on'] == 'ubuntu-latest'
        # Only the serial comparison arm has the admitted finite extension.
        assert job['timeout-minutes'] == {
            'collect': 6, 'serial': 96, 'parallel': 61, 'aggregate': 6,
        }[name]
        setup = next(s for s in job['steps'] if s.get('uses','').startswith('astral-sh/setup-uv'))
        assert setup['with']['enable-cache'] is False
        assert setup['with']['cache-local-path']=='${{ env.UV_CACHE_DIR }}'
        diagnostic = next(s for s in job['steps'] if s.get('run')=='uv --version')
        assert job['steps'].index(setup) < job['steps'].index(diagnostic)
        assert all(job['steps'].index(diagnostic) < i for i,s in enumerate(job['steps'])
            if s.get('run','').startswith(('uv sync','uv run')))
        upload = next(s for s in job['steps'] if s.get('id')=='upload')
        assert upload['if']=='always()' and upload['with']['if-no-files-found']=='error'
        assert all(not s.get('continue-on-error') for s in job['steps'])
        assert 'UV_CACHE_DIR' not in job.get('env',{})
        initializer = next(s for s in job['steps'] if s.get('id')=='cold-cache')
        assert initializer['shell']=='bash'
        position = job['steps'].index(initializer)
        assert position < job['steps'].index(setup)
        assert all(position < i for i,s in enumerate(job['steps']) if 'uv ' in s.get('run',''))
        assert initializer.get('env',{}) == ({'PARTITION':'${{ matrix.partition }}'} if name=='parallel' else {})
        for run,attempt in (('101','1'),('102','1'),('101','2')):
            for part in (range(8) if name=='parallel' else ['single']):
                envfile = tmp_path/'github-env';envfile.write_text('')
                temporary = tmp_path/'runner temp'
                environment = dict(os.environ,RUNNER_TEMP=str(temporary),GITHUB_RUN_ID=run,
                    GITHUB_RUN_ATTEMPT=attempt,GITHUB_JOB=name,GITHUB_ENV=str(envfile),PARTITION=str(part))
                observed = subprocess.run(['bash','--noprofile','--norc','-e','-o','pipefail','-c',
                    initializer['run']],env=environment,capture_output=True,text=True)
                assert observed.returncode==0,observed.stderr
                expected = temporary/f'237-cold-{run}-{attempt}-{name}-{part}'
                assert envfile.read_text()==f'UV_CACHE_DIR={expected}\n'
                assert expected.is_absolute() and '$' not in str(expected)
                assert str(expected) not in caches
                caches.add(str(expected))
    serial = next(s for s in jobs['serial']['steps'] if s.get('id')=='record')['run']
    assert 'python scripts/ci_evidence/record_serial.py' in serial
    assert '--timeout-seconds 5400 -- -q' in serial
    assert 'observed_exit=$?' in serial and 'exit "$observed_exit"' in serial
    parallel = next(s for s in jobs['parallel']['steps'] if s.get('id')=='record')['run']
    assert 'prepare_activation worker' in parallel and '--profile hosted-8' in parallel
    assert '--timeout-seconds 3300 --profile hosted-8' in parallel
    assert 'parallel_gate --repo' not in parallel
    collector = '\n'.join(s.get('run','') for s in jobs['collect']['steps'])
    assert 'qualification_pair admit' in collector and '--paginate --slurp' in collector
    final = next(s for s in jobs['aggregate']['steps'] if s.get('id')=='compare')['run']
    for name in ('collect','serial','parallel'):
        assert '${{ needs.'+name+'.result }}' in final


def test_prerequisite_checkout_does_not_persist_authentication():
    import yaml
    root = Path(__file__).resolve().parents[1]
    jobs = yaml.safe_load((root/'.github/workflows/pipeline-qualification.yml').read_text())['jobs']
    checkout = next(s for s in jobs['collect']['steps'] if s.get('id') == 'prerequisites')
    assert checkout['uses'] == 'actions/checkout@v4'
    assert checkout['with']['persist-credentials'] is False
    assert checkout['with']['path'] == '.cache/qualification/prerequisites'


@pytest.mark.parametrize('job_name', ['collect', 'aggregate'])
def test_qualification_upload_preserves_evidence_but_excludes_git_metadata(tmp_path, job_name):
    """Exercise declared include/exclude paths on inert directory and gitfile fixtures.

    The pinned uploader's actual discovery is separately witnessed in the story
    artifact. This offline control needs no action download or upload credentials.
    """
    import yaml
    root = Path(__file__).resolve().parents[1]
    jobs = yaml.safe_load((root/'.github/workflows/pipeline-qualification.yml').read_text())['jobs']
    upload = next(s for s in jobs[job_name]['steps'] if s.get('id') == 'upload')
    assert upload['uses'] == 'actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02'
    assert upload['if'] == 'always()'
    assert upload['with']['include-hidden-files'] is True
    assert upload['with']['if-no-files-found'] == 'error'
    evidence = {
        'admitted.json', 'collection/plan.json', 'prerequisites/admission.json',
        'prerequisites/native_result.json', 'prerequisites/.receipt.json',
        'prerequisites/local-serial/events.jsonl', 'serial/artifacts/child-output.txt',
        'serial/.raw-phase.json', 'worker-0/record/events.jsonl',
        'download/worker-1/record/.raw-phase.json', 'comparison.json',
        'github-jobs.json', '.git-proof.json',
    }
    metadata = {
        'prerequisites/.git/config', 'prerequisites/.git/objects/ab/fixture',
        'prerequisites/nested/.git/config', 'download/checkout/.git',
        '.git/config',
    }
    work = tmp_path/'.cache/qualification'
    for name in evidence | metadata:
        path = work/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('inert fixture, no credentials\n')
    selected = set()
    for line in upload['with']['path'].splitlines():
        pattern = line.strip()
        if not pattern:
            continue
        exclude = pattern.startswith('!')
        matched = set()
        for path in tmp_path.glob(pattern.removeprefix('!')):
            if path.is_file():
                matched.add(path)
            elif path.is_dir():
                matched.update(p for p in path.rglob('*') if p.is_file())
        if exclude:
            selected.difference_update(matched)
        else:
            selected.update(matched)
    assert {p.relative_to(work).as_posix() for p in selected} == evidence
    # The common artifact root must preserve the download paths both arms read.
    assert upload['with']['path'].splitlines()[0] == '.cache/qualification'


@pytest.mark.parametrize('local_capability', ['present', 'absent'])
def test_local_admission_uses_bound_original_policy_across_environments(tmp_path, monkeypatch, local_capability):
    repo = fixture_repo(tmp_path/'repo')
    install_story(repo)
    for index in range(4):
        (repo/f'tests/test_{index}.py').write_text('def test_owned(): assert True\n')
    (repo/'tests/test_0.py').write_text(
        "import os, pytest\n"
        "missing = os.environ.get('QUALIFICATION_FIXTURE_CAPABILITY') == 'absent'\n"
        "@pytest.mark.skipif(missing, reason='fixture capability unavailable')\n"
        "def test_owned(): assert not missing\n")
    (repo/'tests/test_1.py').write_text(
        "import os, pytest\n"
        "missing = os.environ.get('QUALIFICATION_FIXTURE_CAPABILITY') == 'absent'\n"
        "@pytest.mark.xfail(missing, reason='fixture capability unavailable', strict=True)\n"
        "def test_owned(): assert not missing\n")
    git(repo,'add','.');git(repo,'commit','-qm','environment-sensitive original policies')
    source = gate.source_identity(repo)
    monkeypatch.setenv('QUALIFICATION_FIXTURE_CAPABILITY', local_capability)
    record = repo/'.cache/serial'
    serial_record(repo,source,record)
    prerequisites = repo/'.cache/export'
    admission = prerequisite_fixture(repo,source,record,prerequisites)
    original = pair.audit_serial(repo,record,source)
    monkeypatch.setenv('QUALIFICATION_FIXTURE_CAPABILITY',
        'absent' if local_capability == 'present' else 'present')
    # Reproduce the actual lower reader's refusal on substituted consumer policy.
    # Hosted comparison must retain this strict path in both directions.
    if local_capability == 'present':
        with pytest.raises(pair.Hold, match='skip|xfail'):
            pair.audit_serial(repo,record,source)
    else:
        assert pair.audit_serial(repo,record,source)['inventory_binding'] != original['inventory_binding']
    admitted = pair.admit(repo,prerequisites,branch=pair.BRANCH)
    assert admitted['status'] == 'ADMITTED'
    assert admitted['local_serial']['outcomes'] == original['outcomes']
    assert admitted['local_serial']['inventory_binding'] == original['inventory_binding']
    assert gate.source_identity(repo) == source
    # Hash/absence failures at the real admission boundary cannot fall back to
    # fresh consumer policy or trust a neighboring operator success summary.
    for name in admission['local_serial_evidence']:
        path = prerequisites/admission['local_serial_evidence'][name]['path']
        before = path.read_bytes()
        try:
            path.write_bytes(before+b' ')
            with pytest.raises(pair.Hold,match='hash drift'):
                pair.admit(repo,prerequisites,branch=pair.BRANCH)
            path.unlink()
            with pytest.raises((pair.Hold,pair.raw.Refusal,pair.partition.PartitionError)):
                pair.admit(repo,prerequisites,branch=pair.BRANCH)
        finally:
            path.write_bytes(before)
    for refs in (None, {}, {k:v for k,v in admission['local_serial_evidence'].items() if k!='inventory.json'}):
        gate.write(prerequisites/'admission.json',admission|{'local_serial_evidence':refs})
        with pytest.raises(pair.Hold,match='local serial evidence'):
            pair.admit(repo,prerequisites,branch=pair.BRANCH)
    gate.write(prerequisites/'admission.json',admission)


@pytest.mark.parametrize('defect', [
    'source', 'inventory-digest', 'configuration-digest', 'incomplete', 'duplicate',
    'marker', 'selection', 'root', 'toolchain', 'late-capture', 'unbound',
    'policy', 'phase', 'exit', 'observed-source', 'packet-source',
])
def test_original_local_evidence_refuses_corruption_after_receipt_rebinding(recorded, tmp_path, defect):
    repo,source,_,serial,_ = recorded
    directory = tmp_path/'prerequisites'
    admission = prerequisite_fixture(repo,source,serial,directory)
    assert pair.admit(repo,directory,branch=pair.BRANCH)['status']=='ADMITTED'
    record = directory/'local-serial'
    original = pair._read(record/'inventory.json')
    inventory = original['inventory']
    packet = pair._read(record/'packet.json')
    observed = pair._read(record/'observed.json')
    if defect=='source': original['source']['head']='a'*40
    elif defect=='inventory-digest': inventory['binding']['inventory_sha256']='a'*64
    elif defect=='configuration-digest': inventory['binding']['configuration_sha256']='a'*64
    elif defect=='incomplete': inventory['selected'].pop()
    elif defect=='duplicate': inventory['selected'].append(inventory['selected'][0])
    elif defect=='marker': inventory['selected'][0]['markers']=['foreign']
    elif defect=='selection': inventory['args']=['-q','-k','owned']
    elif defect=='root': inventory['rootdir']='/foreign-checkout'
    elif defect=='toolchain': inventory['configuration']['python_version']='0.0.0'
    elif defect=='late-capture': original['captured_at']='2999-01-01T00:00:00Z'
    elif defect=='policy': inventory['selected'][0]['outcome_policy']['skip']={'reason':'contradictory policy'}
    elif defect=='phase':
        events = record/'events.jsonl'
        rows = [json.loads(line) for line in events.read_text().splitlines()]
        rows = [row for row in rows if not (row['event']=='phase' and row['phase']=='call')]
        events.write_text(''.join(json.dumps(row)+'\n' for row in rows))
    elif defect=='exit': observed['exit_code']=1
    elif defect=='observed-source': observed['source_after']['head']='b'*40
    elif defect=='packet-source': packet['identity']['source_head']='b'*40
    # Structural cases are internally sealed, so they must reach semantic checks.
    if defect not in ('inventory-digest','configuration-digest'):
        inventory['binding'] = {
            'inventory_sha256':pair.partition._sha256({k:inventory[k] for k in ('selected','deselected')}),
            'configuration_sha256':pair.partition._sha256({'rootdir':inventory['rootdir'],
                'arguments':inventory['args'],'configuration':inventory['configuration']})}
    gate.write(record/'inventory.json',original)
    packet['identity']['run_inputs']['local_inventory_sha256']=pair._hash(record/'inventory.json')
    if defect=='unbound': del packet['identity']['run_inputs']['local_inventory_sha256']
    body = {k:v for k,v in packet.items() if k!='seal'}
    packet['seal']['packet_sha256']=pair.hashlib.sha256((json.dumps(body,sort_keys=True,indent=2)+'\n').encode()).hexdigest()
    gate.write(record/'packet.json',packet)
    gate.write(record/'observed.json',observed)
    for name,reference in admission['local_serial_evidence'].items():
        reference['sha256']=pair._hash(record/name)
    gate.write(directory/'admission.json',admission)
    with pytest.raises((pair.Hold,pair.partition.PartitionError)):
        pair.admit(repo,directory,branch=pair.BRANCH)

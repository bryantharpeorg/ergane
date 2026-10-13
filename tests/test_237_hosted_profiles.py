"""The eight-VM policy is explicit; the four-worker historical profile survives."""
import copy
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts.ci_evidence import execution_profiles as profiles, partition
from tests.test_220_partition_inventory import regression_inputs, _timing_record
from tests.test_221_activation_patch import activation_repo, _git_commit


@pytest.mark.parametrize('name,width', [('local-4',4), ('local-8',8), ('local-12',12)])
def test_one_profile_owns_matrix_cpu_and_fanout(name, width):
    local = profiles.profile(name)
    hosted = profiles.profile('hosted-8')
    assert local['workers'] == local['total_cpus'] == width
    assert local['vms'] == 1 and local['executors_per_vm'] == width
    assert hosted['workers'] == hosted['vms'] == 8
    assert hosted['executors_per_vm'] == 1 and hosted['cpus_per_vm'] == 2
    assert hosted['total_cpus'] == 16 and hosted['matrix'] == list(range(8))
    assert profiles.profile('hosted-8') == hosted
    hosted['matrix'].append(8)
    assert profiles.profile('hosted-8')['matrix'] == list(range(8))
    with pytest.raises(ValueError):
        profiles.profile('hosted-16')


def test_profile_is_sealed_and_recomputed_by_planner(regression_inputs):
    _, inventory, arguments, timings, legacy = regression_inputs
    assert 'execution_profile' not in legacy and legacy['workers'] == 4
    assert partition.validate_plan(plan=legacy, **arguments) == []
    plan = partition.build_plan(**arguments, workers=8, timings_path=timings, profile='hosted-8')
    assert plan['execution_profile'] == profiles.profile('hosted-8')
    assert partition.validate_plan(plan=plan, **arguments) == []
    for field, value in [('workers',16), ('cpus_per_vm',4), ('executors_per_vm',4), ('matrix',[0])]:
        corrupt = copy.deepcopy(plan)
        corrupt['execution_profile'][field] = value
        assert partition.validate_plan(plan=corrupt, **arguments)
    with pytest.raises(partition.PartitionError):
        partition.build_plan(**arguments, workers=16, timings_path=timings, profile='hosted-8')
    with pytest.raises(partition.PartitionError):
        partition.build_plan(**arguments, workers=8, timings_path=timings)


def test_host_local_coupling_does_not_serialize_independent_vms(regression_inputs):
    _, inventory, arguments, timings, _ = regression_inputs
    nodes = [e['nodeid'] for e in inventory['selected']]
    policy = {'version':1, 'coupled_groups':[{'id':'exclusive-processes',
        'scope':'host-local', 'nodeids':nodes, 'reason':'observes host process identities'}]}
    arguments['groups_path'].write_text(json.dumps(policy))
    local = partition.build_plan(**arguments, workers=4, timings_path=timings, profile='local-4')
    hosted = partition.build_plan(**arguments, workers=8, timings_path=timings, profile='hosted-8')
    assert len(local['partitions']) == 1
    assert len(hosted['partitions']) == 4
    assert all(p['group_ids'][0].startswith('module:') for p in hosted['partitions'])
    policy['coupled_groups'][0]['scope'] = 'external'
    arguments['groups_path'].write_text(json.dumps(policy))
    external = partition.build_plan(**arguments, workers=8, timings_path=timings, profile='hosted-8')
    assert len(external['partitions']) == 1
    assert partition.validate_plan(plan=external, **arguments) == []


@pytest.mark.parametrize('name,width', [('local-4',4), ('local-8',8), ('local-12',12)])
def test_local_exclusive_work_does_not_collect_unrelated_modules(regression_inputs, name, width):
    suite,_,arguments,timings,_ = regression_inputs
    (suite/'test_extra.py').write_text('def test_extra(): assert True\n')
    inventory = partition.collect_inventory(suite,('-q',))
    arguments['inventory'] = inventory
    nodes = [e['nodeid'] for e in inventory['selected']]
    owned = [n for n in nodes if n.startswith('test_a.py::')]
    arguments['groups_path'].write_text(json.dumps({'version':1,'coupled_groups':[
        {'id':'exclusive-observer','scope':'host-local','nodeids':owned}]}))
    timings.write_text(json.dumps(_timing_record(inventory,{n:1 if n in owned else 100 for n in nodes})))
    plan = partition.build_plan(**arguments,workers=width,timings_path=timings,profile=name)
    exclusive = [p for p in plan['partitions'] if 'coupled:exclusive-observer' in p['group_ids']]
    assert len(exclusive)==1 and exclusive[0]['nodeids']==owned
    assert partition.validate_plan(plan=plan,**arguments,timings_path=timings)==[]


def test_cross_vm_source_identity_uses_git_permissions(tmp_path):
    from scripts.ci_evidence import parallel_gate as gate
    from tests.test_237_parallel_gate import fixture_repo
    repo = fixture_repo(tmp_path/'repo')
    path = repo/'uv.lock'
    path.chmod(0o664)
    source = gate.source_identity(repo)
    path.chmod(0o644)
    assert gate.source_identity(repo) == source
    path.chmod(0o755)
    assert gate.source_identity(repo) != source


def test_local_deadline_includes_sequential_exclusive_and_nested_waves(tmp_path, monkeypatch):
    from scripts.ci_evidence import parallel_gate as gate
    from tests.test_237_parallel_gate import fixture_repo
    repo = fixture_repo(tmp_path/'deadline')
    for path in (repo/'tests').glob('test_*.py'):
        # Keep the first nested allocation alive past the command deadline;
        # expiry must not race the gap between two short allocations.
        path.write_text('import time\ndef test_owned(): time.sleep(10)\n')
    monkeypatch.setenv('ERGANE_PARALLEL_EXECUTOR','outer-control')
    output = repo/'.cache/deadline'
    result = gate.run(repo,output,timeout=4,scaled=True)
    assert result['status']=='FAIL' and result['cancelled'] is True
    assert result['workers'] and any(w['exit_code'] != 0 for w in result['workers'])
    assert len(result['workers']) < 4
    assert list(output.glob('worker-*/record/events.jsonl'))
    assert all(not gate.read(p)['remaining'] for p in output.glob('worker-*/ownership.json'))


def test_supervisor_reaps_adopted_zombies_while_the_recorder_is_alive(tmp_path):
    from scripts.ci_evidence import parallel_gate as gate
    from tests.test_237_parallel_gate import fixture_repo
    repo = fixture_repo(tmp_path/'adoption')
    (repo/'tests/test_0.py').write_text('''import subprocess,sys,time
from pathlib import Path
def test_owned():
    spawner = subprocess.Popen([sys.executable, '-c',
        "import subprocess,sys; p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(.2)']); print(p.pid,flush=True)"], stdout=subprocess.PIPE, text=True)
    grandchild = int(spawner.stdout.readline())
    spawner.wait(timeout=3)
    deadline = time.monotonic()+3
    while Path(f'/proc/{grandchild}').exists() and time.monotonic()<deadline: time.sleep(.02)
    assert not Path(f'/proc/{grandchild}').exists(), 'dead adopted child must be reaped before this pytest process exits'
''')
    output=repo/'.cache/adoption';output.mkdir(parents=True)
    node='tests/test_0.py::test_owned'
    entries=partition.collect_inventory(repo,('-q',node))['selected']
    result=gate.run_owned([sys.executable,'-m','pytest','-q',node],repo,output,10,entries)
    assert result.returncode==0,(output/'supervisor-output.txt').read_text()
    assert gate.read(output/'ownership.json')['remaining']==[]


def test_full_hosted_runtime_audits_all_eight_and_static_skip(activation_repo, tmp_path, monkeypatch):
    from scripts.ci_evidence import prepare_activation as active
    from scripts.ci_evidence import qualification_pair as pair, parallel_gate as gate
    from tests.test_237_qualification_pair import install_story, serial_record, prerequisite_fixture
    repo = activation_repo.root
    install_story(repo)
    with (repo/'.gitignore').open('a') as stream: stream.write('.cache/\n')
    (repo / 'tests/test_static.py').write_text("import pytest\n@pytest.mark.skip(reason='declared fixture')\ndef test_skipped(): assert False\n")
    head = _git_commit(repo, 'explicit static skip contract')
    event = tmp_path / 'event.json'
    event.write_text(json.dumps({'after': head}))
    work = repo / '.cache/hosted-control'
    work.mkdir(parents=True)
    source = gate.source_identity(repo)
    serial_record(repo,source,work/'prerequisites/local-serial')
    admission = prerequisite_fixture(repo,source,work/'prerequisites/local-serial',work/'prerequisites')
    gate.write(work/'admitted.json',pair.admit(repo,work/'prerequisites',branch=pair.BRANCH))
    gate.write(work/'runs.json',[{'total_count':1,'workflow_runs':[{'id':237,'head_sha':head,
        'head_branch':pair.BRANCH,'display_title':'qualification-'+admission['admission_id']}]}])
    args = SimpleNamespace(repo=repo, checkout_sha=head, source_head=head, event_sha=head,
        event_name='qualification', event_file=event, workflow='pipeline-qualification', run_id='237', run_attempt=1,
        profile='hosted-8', output=work/'collection')
    plan = active._full_plan(args)
    assert plan['workers'] == len(plan['partitions']) == 8
    assert plan['inventory']['deselected'] == []
    monkeypatch.setenv('GITHUB_RUN_ID',args.run_id)
    monkeypatch.setenv('GITHUB_RUN_ATTEMPT','1')
    # Each invocation represents a separate VM. The local fixture executes
    # them sequentially and never claims a hosted performance observation.
    for index in range(8):
        command = [sys.executable,'-m','scripts.ci_evidence.prepare_activation','worker']
        for flag,value in {'plan':work/'collection/plan.json','partition-index':index,
            'repo':repo,'checkout-sha':head,'source-head':head,'event-sha':head,
            'workflow':args.workflow,'run-id':args.run_id,'run-attempt':1,'job-id':f'worker-{index}',
            'runner':'fixture-vm','profile':'hosted-8','timeout-seconds':30,
            'output':work/f'worker-{index}'}.items():
            command += ['--'+flag,str(value)]
        result = subprocess.run(command,cwd=repo,capture_output=True,text=True)
        assert result.returncode == 0, result.stdout+result.stderr
    aggregate_args = SimpleNamespace(repo=repo,plan=work/'collection/plan.json',workers=8,
        profile='hosted-8',work_root=work,output=work/'aggregate.json')
    report = active._aggregate(aggregate_args)
    assert report['verdict'] == 'PASS'
    assert len(report['worker_records']) == 8
    assert set(report['selected_nodeids']) == {e['nodeid'] for e in plan['inventory']['selected']}
    serial_record(repo,source,work/'serial',workflow=args.workflow,run_id=args.run_id,job='serial')
    environment = admission['environment_policy']|{'image_os':'fixture-linux','image_version':'fixture-v1'}
    observed = gate.read(work/'serial/observed.json')
    gate.write(work/'serial/observed.json',observed|{'environment':environment|{'namespace':'serial'}})
    # This is a local correctness fixture. Job API facts below are synthetic;
    # the deliberately sequential runs cannot earn a performance comparison.
    jobs = []
    for name,record in [('serial',work/'serial'),*[(f'parallel-{i}',work/f'worker-{i}/record') for i in range(8)]]:
        packet = gate.read(record/'packet.json')
        jobs.append({'id':len(jobs)+1,'name':name,'head_sha':head,'run_id':237,'run_attempt':1,
            'status':'completed','conclusion':'success','runner_name':'fixture-vm',
            'started_at':packet['process']['utc_started'],'completed_at':packet['process']['utc_finished']})
        if name!='serial':gate.write(record.parent/'environment.json',{'environment':environment|{'namespace':name}})
    jobs += [jobs[0]|{'id':10,'name':'collect'},jobs[0]|{'id':11,'name':'aggregate','status':'in_progress','conclusion':None}]
    run = {'id':237,'run_attempt':1,'head_sha':head,'head_branch':pair.BRANCH}
    report = pair.compare(repo,work,run,{'total_count':11,'jobs':jobs})
    assert report['correctness']=='PASS' and report['performance']['status']=='INCONCLUSIVE'
    gate.write(work/'github-run.json',run)
    gate.write(work/'github-jobs.json',{'total_count':11,'jobs':jobs})
    command = [sys.executable,'-m','scripts.ci_evidence.qualification_pair','compare',
        '--repo',str(repo),'--work',str(work),'--run',str(work/'github-run.json'),
        '--jobs',str(work/'github-jobs.json'),'--output',str(work/'cli-positive.json')]
    invoked = subprocess.run(command,capture_output=True,text=True)
    assert invoked.returncode == 0,invoked.stdout+invoked.stderr
    assert gate.read(work/'cli-positive.json')['correctness']=='PASS'
    for state in ('failure','cancelled','skipped'):
        broken = copy.deepcopy(jobs);broken[1]['conclusion']=state
        with pytest.raises(pair.Hold):pair.compare(repo,work,run,{'total_count':11,'jobs':broken})
    gate.write(work/'github-jobs.json',{'total_count':11,'jobs':broken})
    command[-1] = str(work/'cli-refused.json')
    invoked = subprocess.run(command,capture_output=True,text=True)
    assert invoked.returncode == 2 and 'HOLD' in invoked.stdout
    assert not (work/'cli-refused.json').exists()
    original = (work/'worker-7/result.json').read_bytes()
    (work/'worker-7/result.json').unlink()
    with pytest.raises(active.ActivationError,match='worker 7'):
        active._aggregate(aggregate_args)
    (work/'worker-7/result.json').write_bytes(original)
    aggregate_args.workers = 16
    with pytest.raises(active.ActivationError,match='profile'):
        active._aggregate(aggregate_args)

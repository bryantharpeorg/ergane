"""Owned Temporal histories use the production registry boundary, never providers."""
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest
from temporalio import activity
from temporalio.client import WorkflowFailureError, WorkflowQueryFailedError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner
from temporalio.service import RPCError, RPCStatusCode
import yaml

from factory.activities import agent_activities as agents
from factory.config import load_personas
from factory.verify.models import VerificationConfig
from factory.workgraph.models import WorkGraph, NodeState, AttemptContext
from factory.workgraph.workflow import EpicWorkflow
from tests.test_interpreter import (
    ScriptedWorld, env, one_node, run_epic, scored, judge_pass, judge_retry,
    passing, start_epic, wait_for, make_graph, make_node, conflict_snapshot, merged_snapshot,
    without_collision_rerun,
)
from tests.test_ergane_build_status_refusal import _invoke
import factory.cli.nouns as nouns


def registry_file(tmp_path, monkeypatch):
    entries = {
        'implementer': dict(agent='claude-code', route='gateway', model='owned-glm',
                            fallback='owned-local', timeout=61, context_window=12000,
                            write_scope='worktree', needs_worktree=True),
        'debugger': dict(agent='codex', route='subscription', model='owned-sol',
                         fallback=None, reasoning_effort='xhigh', timeout=73,
                         context_window=24000, write_scope='worktree', needs_worktree=True),
        'judge': dict(agent='claude-code', route='gateway', model='owned-kimi',
                      fallback=None, timeout=47, write_scope='read', needs_worktree=False),
    }
    entries['closer'] = dict(entries['debugger'], model='owned-closer', reasoning_effort='medium',
                             timeout=89, context_window=28000, write_scope='docs')
    path = tmp_path / 'personas.yaml'
    path.write_text(yaml.safe_dump(entries))
    monkeypatch.setenv('ERGANE_PERSONAS_PATH', str(path))
    return path, entries


class RecordedWorld(ScriptedWorld):
    def activities(self):
        functions = {activity._Definition.must_from_callable(fn).name: fn
                     for fn in super().activities()}

        @activity.defn(name='resolve_graph')
        async def resolve(graph: WorkGraph):
            self._log('resolve_graph')
            self.graphs.append(graph)
            resolved = await agents.resolve_graph(graph)
            return self.transform(resolved) if hasattr(self, "transform") else resolved

        functions['resolve_graph'] = resolve
        functions.update(getattr(self, 'overrides', {}))
        return list(functions.values())


@pytest.mark.parametrize('rung', ['debugger', 'closer'])
@pytest.mark.parametrize('registry_change', ['changed', 'missing', 'unreadable'])
async def test_production_history_freezes_nodes_judge_and_selected_rung(
    env, tmp_path, monkeypatch, registry_change, rung,
):
    path, entries = registry_file(tmp_path, monkeypatch)
    reads = []
    original = agents.load_personas
    def counted():
        reads.append(path.read_bytes())
        return original()
    monkeypatch.setattr(agents, 'load_personas', counted)
    world = RecordedWorld({'us1': [scored(judge_retry()), scored(judge_pass())]},
                          client=env.client, scenarios=True, delivered=False)
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True,
                           config=VerificationConfig(max_attempts=1, debugger_cycles=int(rung == 'debugger'),
                               promotion_cycles=int(rung == 'closer'),
                               promotion_persona='closer' if rung == 'closer' else None))
    assert status.nodes['us1'].state == NodeState.PASSED
    assert len(reads) == 1
    assert world.persona_requests == []
    assert [(c.agent, c.route, c.model_alias, c.reasoning_effort, c.timeout_s, c.context_window)
            for c in world.attempts] == [
        ('claude-code', 'gateway', entries['implementer']['model'], None, 61, 12000),
        ('codex', 'subscription', entries[rung]['model'], entries[rung]['reasoning_effort'],
         entries[rung]['timeout'], entries[rung]['context_window']),
    ]
    assert [r.models for r in world.key_requests] == [
        ['owned-glm', 'owned-local'], ['owned-kimi'], [entries[rung]['model']], ['owned-kimi']]
    assert all(request.model_alias == entries['judge']['model'] for request in world.judge_requests)
    assert [request.write_scope for request in world.output_requests] == ['worktree', entries[rung]['write_scope']]
    history = await world.handle.fetch_history()
    before = list(world.attempts)
    if registry_change == 'changed':
        entries['implementer'].update(agent='codex', route='subscription', model='new-sol', fallback=None)
        entries['judge']['model'] = 'new-judge'
        path.write_text(yaml.safe_dump(entries))
    elif registry_change == 'missing':
        path.unlink()
    else:
        path.write_text('[]')
    def forbidden(*args):
        raise AssertionError('new-history workflow read the live registry')
    monkeypatch.setattr(EpicWorkflow, '_read_registry', forbidden)
    monkeypatch.setattr(agents, 'load_personas', forbidden)
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)
    assert world.attempts == before
    assert len(reads) == 1


@pytest.mark.parametrize('as_json', [False, True])
def test_completed_status_uses_exact_terminal_result_without_query(monkeypatch, as_json):
    calls = []
    terminal = {'epic_state': 'COMPLETED', 'nodes': {'us1': {
        'state': 'KILLED', 'attempt': 1, 'branch': 'original-branch', 'persona': 'implementer',
        'model_alias': 'original-glm', 'terminal_reason': 'operator kill',
    }}, 'worker_revision': 'original-source'}
    class Handle:
        async def describe(self):
            calls.append('describe')
            return SimpleNamespace(id='epic-owned', run_id='closed-run',
                                   status=SimpleNamespace(name='COMPLETED'))
        async def query(self, *args):
            raise AssertionError('completed status queried a replaying workflow')
        async def result(self, *, follow_runs):
            assert follow_runs is False
            calls.append('result')
            return terminal
    class Client:
        def get_workflow_handle(self, identity, **kwargs):
            assert identity == 'epic-owned'
            calls.append(kwargs)
            return Handle()
    async def connect():
        return Client()
    monkeypatch.setattr(nouns, '_open_client', connect)
    outcome = _invoke('build', 'status', 'owned', *(['--json'] if as_json else []))
    assert outcome.code == 0, outcome.stderr
    assert 'original-glm' in outcome.stdout and 'KILLED' in outcome.stdout
    assert {'run_id': 'closed-run'} in calls
    if as_json:
        assert outcome.json['nodes'] == terminal['nodes']
        assert outcome.json['execution_status'] == 'COMPLETED'


@pytest.mark.parametrize('fault', [
    'version', 'foreign-graph', 'foreign-node', 'foreign-persona', 'node-model',
    'empty-agent', 'empty-route', 'empty-models', 'unavailable-runner', 'bad-effort', 'bad-allowance',
    'missing-judge', 'missing-node', 'missing-scope',
    'missing-graph', 'missing-personas',
])
async def test_recorded_resolution_refuses_before_owner_key_or_child(
    env, tmp_path, monkeypatch, fault,
):
    registry_file(tmp_path, monkeypatch)
    world = RecordedWorld({'us1': [passing()]}, client=env.client)
    def corrupt(resolved):
        first = resolved[0]
        snapshot = first.routing_snapshot
        roles = dict(snapshot.personas)
        if fault == 'version':
            snapshot = replace(snapshot, version=0)
        elif fault == 'foreign-graph':
            snapshot = replace(snapshot, graph=replace(snapshot.graph, epic_id='foreign-epic'))
        elif fault == 'foreign-node':
            first = replace(first, node=replace(first.node, id='foreign-node'))
        elif fault == 'node-model':
            first = replace(first, model_alias='unrecorded-model')
        elif fault == 'missing-graph':
            snapshot = replace(snapshot, graph=None)
        elif fault == 'missing-personas':
            roles = {}
        elif fault.startswith('missing-'):
            if fault == 'missing-scope':
                roles['implementer'] = replace(roles['implementer'], write_scope=None)
            else:
                roles.pop('judge' if fault == 'missing-judge' else 'implementer')
        else:
            changes = {
                'foreign-persona': {'persona': 'foreign-persona'},
                'empty-agent': {'agent': ''}, 'empty-route': {'route': ''},
                'empty-models': {'models': []}, 'unavailable-runner': {'agent': 'subscription'}, 'bad-effort': {'reasoning_effort': 'guess'},
                'bad-allowance': {'launch_allowance': 'unapproved'},
            }[fault]
            roles['implementer'] = replace(roles['implementer'], **changes)
        return [replace(first, routing_snapshot=replace(snapshot, personas=roles))]
    world.transform = corrupt
    with pytest.raises(WorkflowFailureError) as failure:
        await run_epic(env, world, graph=one_node(), halt_after_pass=True)
    assert 'recorded routing' in str(failure.value.cause)
    assert not world.key_requests and not world.attempts and not world.prepare_requests


@pytest.mark.parametrize('selected', [False, True])
@pytest.mark.parametrize('unavailable', ['missing', 'no-timeout', 'deterministic', 'unavailable-runner'])
async def test_optional_recovery_role_refuses_only_when_selected(
    env, tmp_path, monkeypatch, selected, unavailable,
):
    path, entries = registry_file(tmp_path, monkeypatch)
    if unavailable == 'missing':
        del entries['debugger']
    elif unavailable == 'unavailable-runner':
        entries['debugger'].update(agent='subscription', route='subscription', reasoning_effort=None)
    elif unavailable == 'deterministic':
        entries['debugger'] = dict(agent='none', model=None, write_scope='read', needs_worktree=False)
    else:
        entries['debugger'].pop('timeout')
    path.write_text(yaml.safe_dump(entries))
    world = RecordedWorld({'us1': [scored(judge_retry() if selected else judge_pass())]},
                          client=env.client, scenarios=True, delivered=False)
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True,
                           config=VerificationConfig(max_attempts=1, debugger_cycles=1))
    node = status.nodes['us1']
    assert node.state == (NodeState.KILLED if selected else NodeState.PASSED)
    assert len(world.attempts) == 1
    assert len(world.key_requests) == len(world.teardowns) == 2
    assert world.salvages and world.removals
    if selected:
        assert node.persona == 'debugger'
        assert 'debugger' in node.terminal_reason
        expected = {'no-timeout': 'no recorded timeout', 'unavailable-runner': 'unavailable runner'}
        assert expected.get(unavailable, 'not in') in node.terminal_reason


async def test_owned_legacy_history_replays_only_under_its_original_declaration(env, tmp_path, monkeypatch):
    path, entries = registry_file(tmp_path, monkeypatch)
    world = RecordedWorld({'us1': [passing()]}, client=env.client)
    world.transform = lambda resolved: [replace(item, routing_snapshot=None) for item in resolved]
    world.overrides = {'resolve_persona': agents.resolve_persona}
    from factory.workgraph.codex_credential import CodexOwnerDeclaration
    owner = CodexOwnerDeclaration(owner_id='owned', source_path=str(tmp_path / 'unused-auth'),
                                  generation=1, host_id='owned-host', operator_state_root=str(tmp_path), operator_uid=os.getuid())
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True, codex_owner=owner)
    assert status.nodes['us1'].model_alias == entries['implementer']['model']
    history = await world.handle.fetch_history()
    replayer = Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner())
    await replayer.replay_workflow(history)
    original = path.read_bytes()
    entries['implementer'].update(agent='codex', route='subscription', model='switched-sol', fallback=None,
                                  reasoning_effort='xhigh', launch_allowance='f' * 64)
    path.write_text(yaml.safe_dump(entries))
    from temporalio.workflow import NondeterminismError
    with pytest.raises(NondeterminismError):
        await replayer.replay_workflow(history)
    path.write_bytes(original)
    await replayer.replay_workflow(history)
    assert len(world.attempts) == 1


@pytest.mark.parametrize('fault', ['foreign-run', 'foreign-epic', 'malformed', 'malformed-history', 'missing', 'failed-result', 'missing-run', 'foreign-description'])
@pytest.mark.parametrize('as_json', [False, True])
def test_unusable_completion_results_preserve_query_refusal(monkeypatch, fault, as_json):
    result_calls = []
    document = {'epic_state': 'COMPLETED', 'nodes': {}}
    if fault == 'foreign-run':
        document['run_id'] = 'new-run'
    elif fault == 'foreign-epic':
        document['epic_id'] = 'foreign'
    elif fault == 'malformed':
        document['nodes'] = {'us1': {'state': 'RUNNING'}}
    elif fault == 'malformed-history':
        document['nodes'] = {'us1': {'state': 'KILLED', 'attempt': 1, 'branch': 'owned', 'history': 17}}
    elif fault == 'missing':
        document = None
    elif fault == 'failed-result':
        document = WorkflowFailureError(cause=ValueError('closed result failed'))
    class Handle:
        async def describe(self):
            return SimpleNamespace(id='epic-foreign' if fault == 'foreign-description' else 'epic-owned',
                                   run_id=None if fault == 'missing-run' else 'closed-run',
                                   status=SimpleNamespace(name='COMPLETED'))
        async def result(self, *, follow_runs):
            assert follow_runs is False
            result_calls.append('closed-run')
            if isinstance(document, Exception):
                raise document
            return document
        async def query(self, *args):
            raise WorkflowQueryFailedError('legacy replay refused')
    class Client:
        def get_workflow_handle(self, identity, **kwargs):
            if kwargs:
                assert kwargs == {'run_id': 'closed-run'}
            return Handle()
    async def connect():
        return Client()
    monkeypatch.setattr(nouns, '_open_client', connect)
    outcome = _invoke('build', 'status', 'owned', *(['--json'] if as_json else []))
    assert outcome.code == 0
    assert 'legacy replay refused' in outcome.stdout and 'completion result unavailable' in outcome.stdout
    assert bool(result_calls) == (fault not in ('missing-run', 'foreign-description'))
    if as_json:
        assert outcome.json['nodes'] == {} and outcome.json['execution_status'] == 'COMPLETED'


async def test_the_stub_is_up_only_once_its_whole_record_can_be_read(tmp_path):
    from tests.stub_codex import (
        PROCESS_FILE, RECORD_DIRNAME, STUB_CODEX_PATH, is_up, last_invocation,
    )

    assert not is_up(tmp_path)
    stub = subprocess.Popen(
        [sys.executable, str(STUB_CODEX_PATH)], cwd=tmp_path, env={'HOME': str(tmp_path)},
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)
    try:
        # The prompt has not all arrived, so the stub has said who it is and no more.
        said_who = tmp_path / RECORD_DIRNAME / '1' / PROCESS_FILE
        await wait_for(lambda: said_who.exists() and said_who.read_text().endswith('}'),
                       what='the stub to record its process')
        assert not is_up(tmp_path)
        with pytest.raises(FileNotFoundError):
            last_invocation(tmp_path)
        stub.stdin.write('the prompt')
        stub.stdin.close()
        await wait_for(lambda: is_up(tmp_path), what='the stub to finish its record')
        assert last_invocation(tmp_path)['pid'] == stub.pid
    finally:
        stub.kill()
        stub.wait()


@pytest.mark.parametrize('cancel', [False, True])
async def test_recorded_subscription_launch_uses_exact_owned_credential_and_finite_allowance(
    env, tmp_path, monkeypatch, litellm_env, cancel,
):
    from factory.activities import usage_activities as usage
    from factory.attestation import read_launches
    from factory.usage.litellm_client import LiteLLMClient
    from factory.workgraph import builder_allowance, workflow as workflow_module
    from factory.workgraph.adapter import CodexAdapter, HostAgentBackend, pid_file
    from factory.workgraph.codex_credential import (
        CredentialDeclaration, CredentialOwnerRoots, admit_codex_owner, release_codex_owner,
    )
    from tests.stub_codex import install_as, is_up, last_invocation, write_control
    from tests.test_155_us3_codex_subscription import _write_auth_json

    path, entries = registry_file(tmp_path, monkeypatch)
    entries['implementer']['agent'] = 'codex'
    root, target = tmp_path / 'runtime', tmp_path / 'target'
    target.mkdir()
    graph = replace(make_graph([make_node('us1', 'US1'), make_node('us2', 'US2', persona='debugger', depends_on=['us1'])]),
                    target_repo=str(target))
    source = _write_auth_json(tmp_path / 'synthetic-login')
    declaration = CredentialDeclaration('factory-owned', source, 1)
    owners = CredentialOwnerRoots(tmp_path / 'owners', 'owned-host', os.getuid())
    owner = owners.owner_directory(declaration)
    initial = await owners.admit(owner, declaration)
    await owners.release(initial, owner_directory=owner)
    token = builder_allowance.initialize_allowance(root, dict(
        version=1, trial_id='owned-history', target_repo=str(target), model_alias=entries['debugger']['model'],
        reasoning_effort=entries['debugger']['reasoning_effort'], owner_directory=str(owner),
        owner_id=declaration.owner_id, host_id=owners.host_id, limit=1))
    entries['debugger']['launch_allowance'] = token
    path.write_text(yaml.safe_dump(entries))
    monkeypatch.setenv('ERGANE_CODEX_OWNER_PATH', str(owner))
    monkeypatch.setenv('ERGANE_CODEX_BOOTSTRAP_SOURCE', str(source))
    monkeypatch.delenv('CODEX_HOME', raising=False)
    monkeypatch.setattr(agents, 'factory_root', lambda: root)
    monkeypatch.setattr(workflow_module, 'DEFAULT_FACTORY_ROOT', root)
    journal = root / 'attestation.db'
    monkeypatch.setenv('ERGANE_ATTESTATION_DB', str(journal))
    monkeypatch.setenv('ERGANE_LEDGER_PATH', str(root / 'usage.db'))
    monkeypatch.setattr(usage, 'open_client', lambda: LiteLLMClient.from_env(transport=litellm_env.transport))
    binary = install_as(tmp_path / 'bin')
    monkeypatch.setenv('PATH', str(binary.parent) + os.pathsep + os.environ['PATH'])
    adapter = CodexAdapter(executable='codex', grace_s=.2, backend=HostAgentBackend(executable='codex'))
    monkeypatch.setattr(agents, 'adapter_for', lambda name: adapter)
    world = RecordedWorld({'us1': [passing()], 'us2': [passing()]}, client=env.client)
    originals = {activity._Definition.must_from_callable(fn).name: fn for fn in world.activities()}
    homes, worktrees = {}, {}

    @activity.defn(name='prepare_worktree')
    async def prepare(request: agents.PrepareWorktreeInput):
        result = await originals['prepare_worktree'](request)
        worktree = target / request.node_id
        worktree.mkdir()
        worktrees[request.node_id] = worktree
        return replace(result, path=str(worktree))

    @activity.defn(name='issue_attempt_key')
    async def issue(request: usage.IssueKeyInput):
        world.key_requests.append(request)
        return await usage.issue_attempt_key(request)

    @activity.defn(name='teardown_attempt')
    async def teardown(request: usage.TeardownInput):
        world.teardowns.append(request)
        return await usage.teardown_attempt(request)

    @activity.defn(name='run_agent_attempt')
    async def run(context: AttemptContext):
        world.attempts.append(context)
        world._attempt = context.attempt
        homes[context.node_id] = Path(context.home_path)
        write_control(context.home_path, sleep_s=60 if cancel and context.node_id == 'us2' else 0)
        return await agents.run_agent_attempt(context)

    world.overrides = dict(prepare_worktree=prepare, issue_attempt_key=issue, teardown_attempt=teardown,
                           run_agent_attempt=run, resolve_allowance_owner=builder_allowance.resolve_allowance_owner,
                           admit_codex_owner=admit_codex_owner, release_codex_owner=release_codex_owner)
    before_owner = source.read_bytes()
    async with start_epic(env, world, graph=graph, halt_after_pass=True,
                          config=VerificationConfig(max_attempts=1, debugger_cycles=0),
                          heartbeat_throttle_s=.05) as handle:
        if cancel:
            await wait_for(lambda: 'us2' in worktrees and is_up(worktrees['us2']),
                           what='owned subscription child', timeout=10)
            launched = last_invocation(worktrees['us2'])
            await handle.signal(EpicWorkflow.kill_epic)
        status = await handle.result()
    assert status.nodes['us1'].state == (NodeState.KILLED if cancel else NodeState.PASSED)
    assert status.nodes['us1'].verified
    assert status.nodes['us2'].state == (NodeState.KILLED if cancel else NodeState.PASSED)
    assert len(world.attempts) == len(world.key_requests) == len(world.teardowns) == 2
    for context in world.attempts:
        child = last_invocation(worktrees[context.node_id])
        assert child['argv'][child['argv'].index('--model') + 1] == context.model_alias
        assert child['cwd'] == context.worktree_path
        assert not pid_file(root, graph.epic_id, context.node_id).exists()
        if context.route == 'subscription':
            assert context.virtual_key == '' and 'CODEX_GATEWAY_KEY' not in child['env']
            assert 'model_reasoning_effort="xhigh"' in child['argv']
            assert context.codex_owner.owner_directory == str(owner)
            assert context.launch_allowance == token and context.owner_admission == ('owned', 'admitted')
        else:
            assert child['env']['CODEX_GATEWAY_KEY'] == context.virtual_key != ''
            assert context.codex_owner is None and context.launch_allowance is None
    assert source.read_bytes() == before_owner
    assert not (owner / 'active-lease.json').exists()
    reservations = builder_allowance.read_allowance(root, token)['launches']
    assert len(reservations) == 1 and reservations[0]['invocation_id'] == world.attempts[1].invocation_id
    assert not litellm_env.keys
    launches = read_launches(journal)
    assert [(row.invocation_id, row.actual_rung.runner, row.actual_rung.route, list(row.actual_rung.model_aliases))
            for row in launches] == [(r.invocation_id, r.agent, r.route, r.models) for r in world.key_requests]
    if cancel:
        assert not Path(f"/proc/{launched['pid']}").exists()
        assert world.salvages and world.removals
    history = await world.handle.fetch_history()
    path.unlink()
    monkeypatch.setattr(EpicWorkflow, '_read_registry', lambda self: pytest.fail('registry read during replay'))
    await Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    assert len(world.attempts) == 2
    assert builder_allowance.read_allowance(root, token)['launches'] == reservations


@pytest.mark.parametrize('as_json', [False, True])
async def test_supported_status_reads_the_owned_closed_runs_genuine_result(
    env, tmp_path, monkeypatch, capsys, as_json,
):
    import factory.cli.nouns.build as build
    path, entries = registry_file(tmp_path, monkeypatch)
    world = RecordedWorld({'us1': [passing()]}, client=env.client)
    world.transform = lambda resolved: [replace(item, routing_snapshot=None) for item in resolved]
    world.overrides = {'resolve_persona': agents.resolve_persona}
    terminal = await run_epic(env, world, graph=one_node(), halt_after_pass=True,
                              worker_revision='original-worker')
    described = await world.handle.describe()
    entries['implementer'].update(agent='codex', route='subscription', model='later-sol', fallback=None)
    path.write_text(yaml.safe_dump(entries))
    looked_up = []
    class Client:
        def get_workflow_handle(self, identity, **kwargs):
            looked_up.append((identity, kwargs))
            real = env.client.get_workflow_handle(identity, **kwargs)
            class Handle:
                id = identity
                async def describe(self):
                    return await real.describe()
                async def result(self, *, follow_runs):
                    assert kwargs == {'run_id': described.run_id} and follow_runs is False
                    return await real.result(follow_runs=follow_runs)
                async def query(self, *args):
                    pytest.fail('closed execution required a replay-backed query')
            return Handle()
    async def connected():
        return Client()
    monkeypatch.setattr(build, '_connect', connected)
    assert await build._query_status(world.graphs[0].epic_id, as_json=as_json) == 0
    output = capsys.readouterr().out
    assert 'owned-glm' in output and 'later-sol' not in output
    assert looked_up[-1] == (described.id, {'run_id': described.run_id})
    if as_json:
        result = json.loads(output)
        assert result['nodes']['us1']['model_alias'] == terminal.nodes['us1'].model_alias
        assert result['worker_revision'] == terminal.worker_revision
        assert result['nodes']['us1']['base_ref'] == terminal.nodes['us1'].base_ref


@pytest.mark.usefixtures("without_collision_rerun")
async def test_recorded_landing_recovery_selects_its_own_limits_and_replays(env, tmp_path, monkeypatch):
    """FR-017 keeps this debugger route for histories without collision-rerun-v1."""
    path, entries = registry_file(tmp_path, monkeypatch)
    world = RecordedWorld({'us1': [passing(), passing()]}, client=env.client)
    world.script_landing('us1', conflict_snapshot(), merged_snapshot())
    world.script_sync('us1', clean=False, base_ref='c0ffee', conflicted_files=('src/calc.py',))
    status = await run_epic(env, world, graph=one_node())
    assert status.nodes['us1'].state == NodeState.MERGED
    assert [(context.model_alias, context.timeout_s, context.context_window)
            for context in world.attempts] == [
        (entries[name]['model'], entries[name]['timeout'], entries[name]['context_window'])
        for name in ('implementer', 'debugger')]
    history = await world.handle.fetch_history()
    path.unlink()
    monkeypatch.setattr(EpicWorkflow, '_read_registry', lambda self: pytest.fail('recovery read registry'))
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)
    assert len(world.attempts) == len(world.key_requests) == len(world.teardowns) == 2


@pytest.mark.usefixtures("without_collision_rerun")
async def test_declared_output_tokens_reach_every_attempt_and_the_judge(env, tmp_path, monkeypatch):
    """The recovery attempt is built at its own site, so it is asserted beside the ladder's."""
    path, entries = registry_file(tmp_path, monkeypatch)
    for name, tokens in (('implementer', 64000), ('debugger', 48000), ('judge', 32000)):
        entries[name]['max_output_tokens'] = tokens
    path.write_text(yaml.safe_dump(entries))
    world = RecordedWorld({'us1': [scored(judge_pass()), scored(judge_pass())]},
                          client=env.client, scenarios=True)
    world.script_landing('us1', conflict_snapshot(), merged_snapshot())
    world.script_sync('us1', clean=False, base_ref='c0ffee', conflicted_files=('src/calc.py',))
    status = await run_epic(env, world, graph=one_node())
    assert status.nodes['us1'].state == NodeState.MERGED
    assert [context.max_output_tokens for context in world.attempts] == [64000, 48000]
    assert [request.max_output_tokens for request in world.judge_requests] == [32000, 32000]
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await world.handle.fetch_history())


@pytest.mark.parametrize('declared,given', [(240, 240), (3600, 290), (47, 120), (None, 120)])
async def test_a_gateway_judge_waits_as_long_as_its_persona_declares(
    env, tmp_path, monkeypatch, declared, given,
):
    """Existing registries declare 3600, which no scoring activity could wait out."""
    path, entries = registry_file(tmp_path, monkeypatch)
    entries['judge']['timeout'] = declared
    path.write_text(yaml.safe_dump(entries))
    world = RecordedWorld({'us1': [scored(judge_pass())]}, client=env.client, scenarios=True)
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True)
    assert status.nodes['us1'].state == NodeState.PASSED
    assert [request.timeout_s for request in world.judge_requests] == [given]


def test_every_try_at_the_longest_judge_timeout_fits_its_activity():
    from factory.verify import judge
    from factory.workgraph.workflow import _JUDGE
    pauses = sum(judge.DEFAULT_RETRY_BACKOFF_S * 2 ** n for n in range(judge.MAX_HTTP_ATTEMPTS - 1))
    longest = judge.MAX_HTTP_ATTEMPTS * judge.gateway_timeout_s(10 ** 6) + pauses
    assert longest < _JUDGE['start_to_close_timeout'].total_seconds()


async def test_a_snapshot_recorded_before_output_tokens_is_still_accepted(tmp_path, monkeypatch):
    from dataclasses import asdict
    from temporalio.converter import value_to_type
    from factory.workgraph.models import RoutingSnapshot
    registry_file(tmp_path, monkeypatch)
    graph = one_node()
    resolved = await agents.resolve_graph(graph)
    recorded = asdict(resolved[0].routing_snapshot)
    for persona in recorded['personas'].values():
        del persona['max_output_tokens']
    snapshot = value_to_type(RoutingSnapshot, recorded)
    resolved[0] = replace(resolved[0], routing_snapshot=snapshot)
    engine = EpicWorkflow()
    engine._consume_routing_snapshot(graph, VerificationConfig(), resolved, [snapshot])
    assert engine._personas['implementer'].max_output_tokens is None


def test_terminal_status_validation_does_not_invent_legacy_routing():
    from factory.cli.nouns.build import _completion_document
    recorded = {'epic_state': 'COMPLETED', 'nodes': {
        'us1': {'state': 'KILLED', 'attempt': 1, 'branch': 'owned'}}}
    assert _completion_document(recorded, epic_id='owned', run_id='closed') is recorded
    assert 'persona' not in recorded['nodes']['us1'] and 'model_alias' not in recorded['nodes']['us1']


@pytest.mark.parametrize('missing', ['graph', 'personas', 'version'])
async def test_missing_snapshot_wire_fields_decode_as_unavailable_and_refuse(tmp_path, monkeypatch, missing):
    from dataclasses import asdict
    from temporalio.converter import value_to_type
    from temporalio.exceptions import ApplicationError
    from factory.workgraph.models import RoutingSnapshot
    registry_file(tmp_path, monkeypatch)
    graph = one_node()
    resolved = await agents.resolve_graph(graph)
    recorded = asdict(resolved[0].routing_snapshot)
    del recorded[missing]
    snapshot = value_to_type(RoutingSnapshot, recorded)
    assert getattr(snapshot, missing) == {'graph': None, 'personas': {}, 'version': 0}[missing]
    resolved[0] = replace(resolved[0], routing_snapshot=snapshot)
    engine = EpicWorkflow()
    monkeypatch.setattr(engine, '_read_registry', lambda: pytest.fail('incomplete snapshot fell back to live registry'))
    with pytest.raises(ApplicationError, match='recorded routing'):
        engine._consume_routing_snapshot(graph, VerificationConfig(), resolved, [snapshot])


@pytest.mark.parametrize('execution', ['RUNNING', 'FAILED'])
@pytest.mark.parametrize('as_json', [False, True])
def test_noncompleted_status_keeps_query_facts_without_reading_a_result(monkeypatch, execution, as_json):
    calls = []
    class Handle:
        async def describe(self):
            return SimpleNamespace(id='epic-owned', run_id='exact-run', status=SimpleNamespace(name=execution),
                                   raw_description=SimpleNamespace(pending_activities=[]))
        async def result(self, **kwargs):
            pytest.fail('noncompleted execution requested a completion result')
        async def query(self, *args):
            calls.append('query')
            return {'epic_state': 'RUNNING', 'nodes': {}, 'worker_revision': 'queried-source'}
    class Client:
        def get_workflow_handle(self, identity, **kwargs):
            assert identity == 'epic-owned' and kwargs == {}
            return Handle()
    async def connect():
        return Client()
    monkeypatch.setattr(nouns, '_open_client', connect)
    outcome = _invoke('build', 'status', 'owned', *(['--json'] if as_json else []))
    assert outcome.code == 0, outcome.stderr
    assert calls == ['query'] and execution in outcome.stdout
    if as_json:
        assert outcome.json['execution_status'] == execution
        assert outcome.json['epic_state'] == 'RUNNING'
        assert outcome.json['worker_revision'] == 'queried-source'


@pytest.mark.parametrize('status', [RPCStatusCode.NOT_FOUND, RPCStatusCode.UNAVAILABLE])
@pytest.mark.parametrize('as_json', [False, True])
def test_exact_completion_result_transport_and_missing_contracts(monkeypatch, status, as_json):
    calls = []
    class Handle:
        async def describe(self):
            return SimpleNamespace(id='epic-owned', run_id='exact-run', status=SimpleNamespace(name='COMPLETED'))
        async def result(self, *, follow_runs):
            assert follow_runs is False
            raise RPCError('exact result unavailable', status, b'')
        async def query(self, *args):
            calls.append('query')
            raise WorkflowQueryFailedError('legacy query refused')
    class Client:
        def get_workflow_handle(self, identity, **kwargs):
            assert identity == 'epic-owned'
            calls.append(kwargs)
            return Handle()
    async def connect():
        return Client()
    monkeypatch.setattr(nouns, '_open_client', connect)
    outcome = _invoke('build', 'status', 'owned', *(['--json'] if as_json else []))
    assert calls[:2] == [{}, {'run_id': 'exact-run'}]
    if status is RPCStatusCode.UNAVAILABLE:
        assert outcome.code == 3 and 'exact result unavailable' in outcome.stderr
        assert 'query' not in calls
    else:
        assert outcome.code == 0 and 'completion result unavailable' in outcome.stdout
        assert 'legacy query refused' in outcome.stdout and calls[-1] == 'query'
        if as_json:
            assert outcome.json['nodes'] == {} and outcome.json['execution_status'] == 'COMPLETED'

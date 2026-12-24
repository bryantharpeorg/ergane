"""Ordinary recorded dispatch leases and hands back the worker's Codex owner."""
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from temporalio import activity
from temporalio.client import WorkflowFailureError
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner
import yaml

from factory.activities import agent_activities as agents, usage_activities as usage
from factory.mergequeue.models import TargetRepoProfile
from factory.supervision import worker_readiness
from factory.usage.litellm_client import LiteLLMClient
from factory.verify.models import VerificationConfig
from factory.workgraph import builder_allowance, workflow as workflow_module
from factory.workgraph.adapter import CodexAdapter, HostAgentBackend
from factory.workgraph.codex_credential import (
    CredentialDeclaration, CredentialOwnerRoots, admit_codex_owner, release_codex_owner,
)
from factory.workgraph.models import AttemptContext, NodeState
from factory.workgraph.workflow import EpicWorkflow
from tests.stub_codex import install_as, last_invocation, write_control
from tests.test_155_us3_codex_subscription import _write_auth_json
from tests.test_239_recorded_persona_snapshot import RecordedWorld, registry_file
from tests.test_interpreter import (
    env, make_graph, make_node, one_node, passing, run_epic, scored, judge_pass,
    conflict_snapshot, merged_snapshot, without_collision_rerun,
)


def profile(repo='bryantharpeorg/ergane', visibility='private', organization=True):
    return TargetRepoProfile.from_readiness(
        repo=repo,
        reading=SimpleNamespace(default_branch='ergane-buildout', visibility=visibility,
                                is_in_organization=organization),
        policy=SimpleNamespace(gates_on_named_checks=True, required_checks=('test',)),
        declared_gates=('test',), findings=(), passed=True,
    )


def scheduled(history):
    return [event.activity_task_scheduled_event_attributes.activity_type.name
            for event in history.events if event.HasField('activity_task_scheduled_event_attributes')]


@pytest.fixture
def routing(tmp_path, monkeypatch):
    for name in ('ERGANE_CODEX_OWNER_PATH', 'ERGANE_CODEX_BOOTSTRAP_SOURCE', 'CODEX_HOME'):
        monkeypatch.delenv(name, raising=False)
    path, entries = registry_file(tmp_path, monkeypatch)
    entries['implementer'] = dict(entries['debugger'], model='owned-builder')
    path.write_text(yaml.safe_dump(entries))
    return path, entries


@pytest.fixture
async def declared(tmp_path, monkeypatch, routing):
    source = _write_auth_json(tmp_path / 'synthetic-login')
    roots = CredentialOwnerRoots(tmp_path / 'owners', 'owned-host', os.getuid())
    declaration = CredentialDeclaration('factory-owned', source, 1)
    owner = roots.owner_directory(declaration)
    initial = await roots.admit(owner, declaration)
    await roots.release(initial, owner_directory=owner)
    monkeypatch.setenv('ERGANE_CODEX_OWNER_PATH', str(owner))
    monkeypatch.setenv('ERGANE_CODEX_BOOTSTRAP_SOURCE', str(source))
    return owner, source


async def owned_world(env, tmp_path, monkeypatch, litellm_env, routing, *, allowance=False):
    path, entries = routing
    root, target = tmp_path / 'runtime', tmp_path / 'target'
    target.mkdir()
    (target / 'ergane.yaml').write_text('version: 2\nruntime: host\ngates: {}\n')
    graph = replace(make_graph([
        make_node('us1', 'US1'),
        make_node('us2', 'US2', persona='debugger', depends_on=['us1']),
    ]), target_repo=str(target))
    token = None
    if allowance:
        owner = Path(os.environ['ERGANE_CODEX_OWNER_PATH'])
        token = builder_allowance.initialize_allowance(root, dict(
            version=1, trial_id='mixed-owned-history', target_repo=str(target),
            model_alias=entries['debugger']['model'], reasoning_effort=entries['debugger']['reasoning_effort'],
            owner_directory=str(owner), owner_id=owner.name, host_id=owner.parent.name, limit=1))
        entries['debugger']['launch_allowance'] = token
        path.write_text(yaml.safe_dump(entries))
    monkeypatch.setattr(agents, 'factory_root', lambda: root)
    monkeypatch.setattr(workflow_module, 'DEFAULT_FACTORY_ROOT', root)
    monkeypatch.setenv('ERGANE_ATTESTATION_DB', str(root / 'attestation.db'))
    monkeypatch.setenv('ERGANE_LEDGER_PATH', str(root / 'usage.db'))
    monkeypatch.setattr(usage, 'open_client', lambda: LiteLLMClient.from_env(transport=litellm_env.transport))
    binary = install_as(tmp_path / 'bin')
    monkeypatch.setenv('PATH', str(binary.parent) + os.pathsep + os.environ['PATH'])
    adapter = CodexAdapter(executable='codex', grace_s=.2, backend=HostAgentBackend(executable='codex'))
    monkeypatch.setattr(agents, 'adapter_for', lambda name: adapter)
    world = RecordedWorld({'us1': [passing()], 'us2': [passing()]}, client=env.client)
    world.onboard_profile = profile()
    world.requirements = worker_readiness.freeze_builder_requirements(
        graph, registry=agents.load_personas())
    monkeypatch.setattr(worker_readiness, 'current_worker_boot_identity', lambda:
        worker_readiness.WorkerBootIdentity('fixture-host', 'fixture-boot', 'fixture-deployment'))
    originals = {activity._Definition.must_from_callable(fn).name: fn for fn in world.activities()}
    worktrees = {}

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
        write_control(context.home_path, refreshed_token='synthetic-rotated' if context.node_id == 'us1' else None)
        return await agents.run_agent_attempt(context)

    world.overrides = dict(
        prepare_worktree=prepare, issue_attempt_key=issue, teardown_attempt=teardown,
        run_agent_attempt=run, resolve_allowance_owner=builder_allowance.resolve_allowance_owner,
        resolve_worker_codex_owner=builder_allowance.resolve_worker_codex_owner,
        admit_codex_owner=admit_codex_owner, release_codex_owner=release_codex_owner,
    )
    world.token = token
    return world, graph, root, worktrees


@pytest.mark.parametrize('mixed', [False, True])
async def test_ordinary_launches_resolve_once_and_hand_back_rotated_credential(
    env, tmp_path, monkeypatch, litellm_env, routing, declared, mixed,
):
    owner, source = declared
    bootstrap = source.read_bytes()
    world, graph, root, worktrees = await owned_world(env, tmp_path, monkeypatch, litellm_env, routing, allowance=mixed)
    requirements = world.requirements
    status = await run_epic(env, world, graph=graph, halt_after_pass=True,
                           builder_requirements=requirements,
                           config=VerificationConfig(max_attempts=1, debugger_cycles=0))
    history = await world.handle.fetch_history()
    names = scheduled(history)
    print(f"worker_resolvers={names.count('resolve_worker_codex_owner')} "
          f"launch_owners={[context.codex_owner is not None for context in world.attempts]}")
    resolver = 'resolve_allowance_owner' if mixed else 'resolve_worker_codex_owner'
    assert names.count(resolver) == 1
    assert names.count('resolve_worker_codex_owner') == int(not mixed)
    assert names.count('resolve_allowance_owner') == int(mixed)
    assert names.index(resolver) < names.index('admit_codex_owner')
    assert names.count('admit_codex_owner') == names.count('release_codex_owner') == 2
    if not mixed:
        resolution = next(event.activity_task_scheduled_event_attributes
                          for event in history.events
                          if event.HasField('activity_task_scheduled_event_attributes')
                          and event.activity_task_scheduled_event_attributes.activity_type.name == resolver)
        assert json.loads(resolution.input.payloads[0].data) == {
            'policy_digests': [], 'target_repo': graph.target_repo}
        assert world.worker_owner_requests == []  # The real resolver replaced the shared stub.

    assert all(node.state == NodeState.PASSED for node in status.nodes.values())
    assert len(world.attempts) == 2
    for context in world.attempts:
        assert context.codex_owner.owner_directory == str(owner)
        assert context.codex_owner.lease is not None
        assert context.owner_admission == ('owned', 'admitted')
        assert context.invocation_id.endswith(
            f':{context.node_id}:{"implementer" if context.node_id == "us1" else "debugger"}:launch:1')
        assert context.launch_allowance == (world.token if context.node_id == 'us2' else None)
        assert context.readiness_requirements == requirements
        child = last_invocation(worktrees[context.node_id])
        assert child['cwd'] == context.worktree_path
        assert context.virtual_key == '' and 'CODEX_GATEWAY_KEY' not in child['env']
    assert not (owner / 'active-lease.json').exists()
    for generation in (1, 2):
        saved = json.loads((owner / f'generations/{generation}/auth.json').read_text())
        assert saved['tokens']['refresh_token'] == 'synthetic-rotated'
    assert source.read_bytes() == bootstrap
    assert not litellm_env.keys
    assert len(world.key_requests) == len(world.teardowns) == 2
    assert len({context.codex_owner.lease.lease_id for context in world.attempts}) == 2
    if mixed:
        reservations = builder_allowance.read_allowance(root, world.token)['launches']
        assert len(reservations) == 1
        assert reservations[0]['invocation_id'] == world.attempts[1].invocation_id
    await Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    assert len(world.attempts) == 2


def scripted_world(env, script=None, **kwargs):
    world = RecordedWorld(script or {'us1': [passing()]}, client=env.client, **kwargs)
    world.onboard_profile = profile()
    world.overrides = dict(
        resolve_worker_codex_owner=builder_allowance.resolve_worker_codex_owner,
        admit_codex_owner=admit_codex_owner, release_codex_owner=release_codex_owner,
    )
    return world


@pytest.mark.parametrize('missing', ['ERGANE_CODEX_OWNER_PATH', 'ERGANE_CODEX_BOOTSTRAP_SOURCE'])
async def test_half_declaration_fails_before_any_node_dispatch(
    env, tmp_path, monkeypatch, routing, declared, missing,
):
    monkeypatch.delenv(missing)
    world = scripted_world(env)
    with pytest.raises(WorkflowFailureError) as failure:
        await run_epic(env, world, graph=one_node(), halt_after_pass=True)
    refusal = failure.value.cause.cause
    assert refusal.type == 'GRAPH_INVALID' and refusal.non_retryable
    assert 'worker Codex owner resolution refused' in str(refusal)
    names = scheduled(await world.handle.fetch_history())
    assert names.count('resolve_worker_codex_owner') == 1
    assert not set(names) & {'admit_codex_owner', 'issue_attempt_key', 'run_agent_attempt'}
    assert not world.attempts and not world.prepare_requests
    assert not (declared[0] / 'active-lease.json').exists()


@pytest.mark.parametrize('kind', ['undeclared', 'claude-subscription', 'gateway'])
async def test_no_owner_variants_preserve_existing_launches(
    env, tmp_path, monkeypatch, routing, declared, kind,
):
    path, entries = routing
    if kind == 'undeclared':
        monkeypatch.delenv('ERGANE_CODEX_OWNER_PATH')
        monkeypatch.delenv('ERGANE_CODEX_BOOTSTRAP_SOURCE')
    else:
        for entry in entries.values():
            entry.update(agent='claude-code', route='gateway', reasoning_effort=None)
        if kind == 'claude-subscription':
            entries['implementer']['route'] = 'subscription'
        path.write_text(yaml.safe_dump(entries))
    world = scripted_world(env)
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True)
    assert status.nodes['us1'].state == NodeState.PASSED
    assert len(world.attempts) == 1
    context = world.attempts[0]
    assert context.codex_owner is None and context.owner_admission is None
    history = await world.handle.fetch_history()
    names = scheduled(history)
    assert names.count('resolve_worker_codex_owner') == int(kind == 'undeclared')
    assert 'admit_codex_owner' not in names and 'release_codex_owner' not in names
    if kind == 'gateway':
        assert not any('codex-owner-from-worker' in marker.marker_name or
                       any(b'codex-owner-from-worker' in payload.data
                           for values in marker.details.values() for payload in values.payloads)
                       for event in history.events if event.HasField('marker_recorded_event_attributes')
                       for marker in [event.marker_recorded_event_attributes])
    assert not (declared[0] / 'active-lease.json').exists()


@pytest.mark.parametrize('route', ['gateway', 'subscription'])
async def test_non_codex_persona_never_leases_or_carries_epics_codex_owner(
    env, tmp_path, monkeypatch, routing, declared, route,
):
    path, entries = routing
    entries['debugger'].update(agent='claude-code', route=route, reasoning_effort=None)
    path.write_text(yaml.safe_dump(entries))
    graph = make_graph([make_node('us1', 'US1'),
                        make_node('us2', 'US2', persona='debugger', depends_on=['us1'])])
    world = scripted_world(env, {'us1': [passing()], 'us2': [passing()]})
    status = await run_epic(env, world, graph=graph, halt_after_pass=True)
    assert all(node.state == NodeState.PASSED for node in status.nodes.values())
    assert len(world.attempts) == 2
    assert world.attempts[0].codex_owner is not None
    assert world.attempts[1].codex_owner is None and world.attempts[1].owner_admission is None
    names = scheduled(await world.handle.fetch_history())
    assert names.count('resolve_worker_codex_owner') == 1
    assert names.count('admit_codex_owner') == names.count('release_codex_owner') == 1
    assert not (declared[0] / 'active-lease.json').exists()


@pytest.mark.parametrize('recovery', [False, True])
async def test_retained_worker_owner_kills_without_further_verification(
    env, tmp_path, monkeypatch, routing, declared, recovery, request,
):
    """FR-017 keeps this debugger route for histories without collision-rerun-v1."""
    if recovery:
        request.getfixturevalue('without_collision_rerun')
    world = scripted_world(env, {'us1': [scored(judge_pass()), scored(judge_pass())]}, scenarios=True)
    original = {activity._Definition.must_from_callable(fn).name: fn for fn in world.activities()}

    @activity.defn(name='run_agent_attempt')
    async def retained(context: AttemptContext):
        result = await original['run_agent_attempt'](context)
        return replace(result, owner_retained=True) if context.attempt == (2 if recovery else 1) else result

    world.overrides['run_agent_attempt'] = retained
    if recovery:
        world.script_landing('us1', conflict_snapshot(), merged_snapshot())
        world.script_sync('us1', clean=False, base_ref='c0ffee', conflicted_files=('src/calc.py',))
    requirements = {'fixture': 'frozen recovery requirements'}
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=not recovery,
                           builder_requirements=requirements)
    assert status.nodes['us1'].state == NodeState.KILLED
    assert 'owner and worktree retained' in status.nodes['us1'].terminal_reason
    assert (declared[0] / 'active-lease.json').exists()
    assert not world.removals
    assert world.calls.count('run_gates') == int(recovery)
    assert world.calls.count('run_judge') == int(recovery)
    names = scheduled(await world.handle.fetch_history())
    assert names.count('release_codex_owner') == int(recovery)
    # The recovery's node had a pull request open, and it must not merge now.
    assert names.count('disable_auto_merge') == int(recovery)
    assert len(world.attempts) == (2 if recovery else 1)
    for context in world.attempts:
        assert context.codex_owner.owner_directory == str(declared[0])
        assert context.codex_owner.lease is not None
        assert context.owner_admission == ('owned', 'admitted')
        assert context.readiness_requirements == requirements
        assert context.invocation_id.endswith(f'launch:{context.attempt}')
        assert context.launch_allowance is None
    await Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(
        await world.handle.fetch_history())


@pytest.mark.parametrize('repo,visibility,organization,reason', [
    ('other/repository', 'private', True, 'not approved'),
    ('bryantharpeorg/ergane', 'public', True, 'not private'),
    ('bryantharpeorg/ergane', 'private', False, 'not organization-owned'),
    ('bryantharpeorg/plate-solver', 'public', False, 'not organization-owned'),
    ('bryantharpeorg/ergane', 'private', None, 'ownership is unavailable'),
    ('bryantharpeorg/plate-solver', 'public', None, 'ownership is unavailable'),
    ('bryantharpeorg/ergane', 'PrIvAtE', True, None),
    ('bryantharpeorg/plate-solver', 'public', True, None),
    ('bryantharpeorg/plate-solver', '', True, None),
])
async def test_owner_target_is_observed_and_refused_before_admission(
    env, tmp_path, monkeypatch, routing, declared, repo, visibility, organization, reason,
):
    world = scripted_world(env)
    world.onboard_profile = profile(repo, visibility, organization)
    status = await run_epic(env, world, graph=one_node(), halt_after_pass=True)
    node = status.nodes['us1']
    names = scheduled(await world.handle.fetch_history())
    assert names.count('resolve_worker_codex_owner') == 1
    if reason:
        assert node.state == NodeState.KILLED and node.attempt == 0
        assert repo in node.terminal_reason and reason in node.terminal_reason
        assert not set(names) & {'admit_codex_owner', 'issue_attempt_key', 'run_agent_attempt'}
        assert not world.attempts and not world.key_requests
    else:
        assert node.state == NodeState.PASSED and node.attempt == 1
        assert names.index('admit_codex_owner') < names.index('issue_attempt_key') < names.index('run_agent_attempt')
        assert world.attempts[0].codex_owner.owner_directory == str(declared[0])
    assert not (declared[0] / 'active-lease.json').exists()


async def test_history_without_owner_patch_replays_without_resolver_or_carriage(
    env, tmp_path, monkeypatch, litellm_env, routing, declared,
):
    world, graph, _, _ = await owned_world(env, tmp_path, monkeypatch, litellm_env, routing)
    patched = workflow_module.workflow.patched
    with monkeypatch.context() as control:
        control.setattr(workflow_module.workflow, 'patched', lambda name:
            False if name == 'codex-owner-from-worker' else patched(name))
        status = await run_epic(env, world, graph=graph, halt_after_pass=True,
                               config=VerificationConfig(max_attempts=1, debugger_cycles=0))
    assert all(node.state == NodeState.PASSED for node in status.nodes.values())
    assert len(world.attempts) == 2
    assert all(context.codex_owner is None and context.owner_admission is None for context in world.attempts)
    history = await world.handle.fetch_history()
    assert 'resolve_worker_codex_owner' not in scheduled(history)
    assert 'admit_codex_owner' not in scheduled(history)
    before = list(world.attempts)
    await Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(history)
    assert world.attempts == before
    assert not (declared[0] / 'active-lease.json').exists()

"""Real boundaries for the finite 237 review exception; transport replies are fixtures."""
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import subprocess
import time
from types import SimpleNamespace

import httpx
import pytest
from temporalio.converter import DataConverter
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from factory.verify import factory_yaml, diffcheck, judge
from factory.verify.models import CompleteInputGrant, CompleteInputRefused, ReviewBinding
from factory.activities import verify_activities as va, agent_activities as aa
from factory.workgraph import worktree
from factory.workgraph.workflow import EpicInput
from factory.workgraph.models import WorkGraph, WorkNode


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def digest(value):
    return hashlib.sha256(value).hexdigest()


@pytest.fixture
def cell(tmp_path, monkeypatch):
    root = tmp_path / 'target'
    root.mkdir()
    git(root, 'init', '-q')
    git(root, 'config', 'user.email', 'fixture@example.test')
    git(root, 'config', 'user.name', 'Fixture')
    feature = '237-one-pipeline-integration'
    trio = root / 'specs' / feature
    trio.mkdir(parents=True)
    source = Path('specs/238-complete-input-for-one-pipeline-integration/spec.md').read_text()
    for name in ('spec.md', 'plan.md', 'tasks.md'):
        (trio / name).write_text(source if name == 'spec.md' else name)
    (root / 'ergane.yaml').write_text('version: 1\nruntime: bwrap\ngates:\n  test: "true"\n')
    (root / 'code.py').write_text('before\n')
    git(root, 'add', '.')
    git(root, 'commit', '-qm', 'base')
    base = git(root, 'rev-parse', 'HEAD')
    graph = WorkGraph('237-fixture-run', feature, str(root / 'specs'), str(root),
        [WorkNode('us1', 'US1', 'implementer', f'{feature}:US1', ['US1'], [])])
    owner = tmp_path / 'operator'
    owner.mkdir(mode=0o700)
    grant = CompleteInputGrant(
        target_repo=str(root), feature=feature, story='US1', base_ref=base,
        trio_sha256=factory_yaml.complete_trio_fingerprint(trio),
        scope_sha256=digest(b'worktree'), workflow_id='epic-237-fixture-run',
        worker_revision='a' * 40, producing_allowance='b' * 64, producing_slot=1,
        expires_at=int(time.time()) + 3600, output_bytes=524288, review_bytes=786432,
        provider_input_bytes=900000, provider_receipt='c' * 64,
        model_alias='independent-fixture', proxy_sha256=digest(b'http://proxy.test'),
    )
    path = owner / 'grant.json'
    path.write_text(json.dumps(asdict(grant)))
    path.chmod(0o600)
    monkeypatch.setattr(factory_yaml, 'COMPLETE_INPUT_TARGET', str(root))
    return SimpleNamespace(root=root, graph=graph, grant=grant, path=path, base=base)


async def roundtrip(value, typ=None):
    converter = DataConverter.default
    return (await converter.decode(await converter.encode([value]), [typ or type(value)]))[0]


@pytest.mark.asyncio
async def test_old_payloads_keep_ordinary_defaults(cell):
    epic = await roundtrip({'graph': asdict(cell.graph), 'proxy_url': ''}, EpicInput)
    output = await roundtrip({'worktree_path': str(cell.root), 'write_scope': 'worktree'}, va.CheckOutputInput)
    read = await roundtrip({'worktree_path': str(cell.root), 'base_ref': cell.base}, aa.ReadWorktreeDiffInput)
    assert epic.diff_refusal_bytes == output.diff_size_limit == 98304
    assert epic.complete_input is output.complete_input is read.complete_input is None


@pytest.mark.asyncio
async def test_explicit_owned_grant_roundtrip(cell):
    frozen = factory_yaml.load_complete_input_grant(cell.path, cell.graph,
        workflow_id=cell.grant.workflow_id, worker_revision=cell.grant.worker_revision)
    assert frozen.grant == cell.grant
    assert frozen.digest == digest(factory_yaml.complete_input_bytes(asdict(cell.grant)))
    epic = EpicInput(cell.graph, '', complete_input=frozen)
    assert (await roundtrip(epic)).complete_input == frozen
    with pytest.raises(CompleteInputRefused, match='replay'):
        factory_yaml.load_complete_input_grant(cell.path, cell.graph,
            workflow_id=cell.grant.workflow_id, worker_revision=cell.grant.worker_revision)


@pytest.mark.parametrize('field,value', [
    ('output_bytes', True), ('output_bytes', None), ('output_bytes', -1),
    ('output_bytes', 524289), ('review_bytes', True), ('review_bytes', None),
    ('review_bytes', 786433), ('provider_input_bytes', None),
    ('producing_slot', True), ('expires_at', 1), ('worker_revision', ''),
    ('story', 'US2'), ('feature', '238-other'), ('base_ref', 'HEAD'),
])
def test_malformed_grants_refuse(cell, field, value):
    document = asdict(cell.grant) | {field: value}
    cell.path.write_text(json.dumps(document))
    with pytest.raises(CompleteInputRefused):
        factory_yaml.load_complete_input_grant(cell.path, cell.graph,
            workflow_id=cell.grant.workflow_id, worker_revision=cell.grant.worker_revision)


def test_unknown_worker_and_candidate_authority_refuse(cell):
    with pytest.raises(CompleteInputRefused, match='worker'):
        factory_yaml.load_complete_input_grant(cell.path, cell.graph,
            workflow_id=cell.grant.workflow_id, worker_revision=None)
    candidate = cell.root / 'grant.json'
    candidate.write_bytes(cell.path.read_bytes())
    candidate.chmod(0o600)
    with pytest.raises(CompleteInputRefused, match='outside'):
        factory_yaml.load_complete_input_grant(candidate, cell.graph,
            workflow_id=cell.grant.workflow_id, worker_revision=cell.grant.worker_revision)


@pytest.mark.asyncio
async def test_real_start_freezes_explicit_input(cell, monkeypatch):
    from factory.cli.nouns import build
    from unittest.mock import AsyncMock
    client = SimpleNamespace(start_workflow=AsyncMock())
    monkeypatch.setattr(build, '_connect', AsyncMock(return_value=client))
    monkeypatch.setattr(build, '_run_preflight', AsyncMock(return_value=[]))
    monkeypatch.setattr(build, '_preflight_exit_code', AsyncMock(return_value=0))
    monkeypatch.setattr(build, '_preflight_registry', lambda: {})
    monkeypatch.setattr(build, 'freeze_builder_requirements', lambda *a, **k: None)
    monkeypatch.setattr(build, '_cli_revision', lambda: cell.grant.worker_revision)
    monkeypatch.setattr(build, '_worker_advertisement', AsyncMock(return_value=cell.grant.worker_revision))
    # The fixture borrows the text of a spec marked landed, so the start says it means it.
    assert await build._start_epic(cell.graph, '', complete_input_path=str(cell.path),
                                   rebuild_landed=True) == 0
    sent = client.start_workflow.call_args.args[1]
    decoded = await roundtrip(sent)
    assert decoded.complete_input.grant == cell.grant
    assert decoded.diff_refusal_bytes == 98304
    assert decoded.verify_order == ('gates', 'diff_check', 'judge')


def admitted(cell, monkeypatch):
    from factory.workgraph import builder_allowance
    from factory.supervision import worker_readiness
    frozen = factory_yaml.load_complete_input_grant(cell.path, cell.graph,
        workflow_id=cell.grant.workflow_id, worker_revision=cell.grant.worker_revision)
    binding = ReviewBinding(str(cell.root), cell.graph.feature, 'US1', cell.base,
        'worktree', cell.grant.workflow_id, 'run-237', 'run-237:us1:implementer:launch:1', 'run-237:us1:judge:score:1')
    monkeypatch.setattr(worker_readiness, 'current_worker_boot_identity', lambda:
        worker_readiness.WorkerBootIdentity('fixture-host', cell.grant.worker_revision, 'fixture-deployment'))
    # Real private reservation reader, initialized with an already consumed
    # producing slot; no actual producing process or provider is claimed.
    runtime = cell.path.parent / 'runtime'
    allowance_dir = runtime / 'builder-allowances'
    allowance_dir.mkdir(parents=True, mode=0o700)
    policy = dict(version=1, trial_id='237-fixture', target_repo=str(cell.root),
        model_alias='builder-fixture', reasoning_effort='xhigh',
        owner_directory=str(cell.path.parent / 'credential'), owner_id='factory', host_id='host', limit=1)
    token = builder_allowance._digest(policy)
    cell.grant = replace(cell.grant, producing_allowance=token)
    cell.path.write_text(json.dumps(asdict(cell.grant)))
    cell.path.with_suffix('.use.json').unlink()
    frozen = factory_yaml.load_complete_input_grant(cell.path, cell.graph,
        workflow_id=cell.grant.workflow_id, worker_revision=cell.grant.worker_revision)
    builder_allowance._write(allowance_dir / f'{token}.json', {'policy': policy, 'launches': [
        dict(slot=1, invocation_id=binding.producing_invocation, session_id='producing-session', reserved_at='fixture')
    ]})
    # Exercise the real tuple-returning resolver in both activity paths.
    monkeypatch.setenv('ERGANE_ROOT', str(runtime))
    env = ActivityEnvironment()
    env.info = replace(env.info, workflow_id=binding.workflow_id, workflow_run_id=binding.run_id)
    return frozen, binding, env, runtime


@pytest.mark.asyncio
async def test_activity_refuses_unknown_actual_worker(cell, monkeypatch):
    from factory.supervision import worker_readiness
    frozen, binding, env, runtime = admitted(cell, monkeypatch)
    monkeypatch.setattr(worker_readiness, 'current_worker_boot_identity', lambda:
        worker_readiness.WorkerBootIdentity('fixture', None, None))
    request = va.CheckOutputInput(str(cell.root), 'worktree', cell.base,
        complete_input=frozen, review_binding=binding)
    with pytest.raises(ApplicationError, match='worker'):
        await env.run(va.check_output, await roundtrip(request))


def criteria_for(cell):
    from factory.verify.criteria import load_criteria
    return load_criteria(cell.root / 'specs' / cell.graph.feature / 'spec.md',
        feature=cell.graph.feature, spec_ref=f'{cell.graph.feature}:US1', requirement_keys=['US1'])


def large_patch(cell):
    # Each independent changed section has a sentinel in its middle, where
    # the ordinary per-file abridger drops it. Include multibyte UTF-8.
    for index in range(4):
        (cell.root / f'section{index}.txt').write_text(
            ('αβγ\n' * 7000) + f'SENTINEL-{index}\n' + ('δζη\n' * 7000))
    git(cell.root, 'add', '.')
    git(cell.root, 'commit', '-qm', 'candidate sections')
    return worktree.diff(cell.root, base_ref=cell.base)


@pytest.mark.asyncio
async def test_complete_prompt_and_actual_transport(cell):
    patch = large_patch(cell)
    criteria = criteria_for(cell)
    from factory.verify.models import GateResult, GateStatus
    gates = [GateResult('test', 'uv run pytest', GateStatus.PASS, 0, 1, '')]
    with pytest.raises(CompleteInputRefused, match="incomplete review input"):
        judge.build_prompt(criteria, patch, gate_results=gates)
    seen = []
    def transport(request):
        body = json.loads(request.content)
        seen.append(body)
        text = body['messages'][1]['content']
        for index in range(4):
            assert f'SENTINEL-{index}' in text
        assert 'αβγ' in text and 'uv run pytest' in text
        for scenario in judge.dispatched_scenario_ids(criteria):
            assert scenario in text
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({
            'verdict': 'pass', 'feedback': 'fixture only', 'scenarios': [
                {'scenario': key, 'pass': True, 'reasoning': 'fixture'}
                for key in judge.dispatched_scenario_ids(criteria)]})}}]})
    result = await judge.run_judge(criteria, patch, proxy_url='http://proxy.test',
        virtual_key='fixture', model_alias=cell.grant.model_alias, gate_results=gates,
        complete_input=cell.grant, transport=httpx.MockTransport(transport))
    assert result.outcome.value == 'PASS' and not result.truncated_input and len(seen) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize('bound', ['review_bytes', 'provider_input_bytes'])
async def test_capacity_refuses_before_transport(cell, bound):
    patch = large_patch(cell)
    calls = []
    grant = replace(cell.grant, **{bound: 98304})
    with pytest.raises(CompleteInputRefused, match='capacity'):
        await judge.run_judge(criteria_for(cell), patch, proxy_url='http://proxy.test',
            virtual_key='fixture', model_alias=grant.model_alias, complete_input=grant,
            transport=httpx.MockTransport(lambda r: calls.append(r)))
    assert calls == []


def test_utf8_exact_gate_envelope(cell):
    from factory.verify.diffbounds import assembled
    from factory.verify.models import GateResult, GateStatus
    patch = 'diff --git a/a b/a\n--- a/a\n+++ b/a\n@@ -1 +1 @@\n-é\n+雪\n'
    gates = [GateResult('test', 'é', GateStatus.FAIL, 1, 0, '雪' * 3000)]
    blocks = judge._gate_blocks(gates)
    measured = assembled(patch)[0] + sum(len(b.encode()) + 1 for b in blocks)
    grant = replace(cell.grant, review_bytes=measured)
    assert not judge.build_prompt(criteria_for(cell), patch,
        gate_results=gates, complete_input=grant).truncated_input
    with pytest.raises(CompleteInputRefused, match='capacity'):
        judge.build_prompt(criteria_for(cell), patch, gate_results=gates,
            complete_input=replace(grant, review_bytes=measured - 1))


def test_strict_reader_reports_real_clipping_and_accepts_source_marker(cell):
    marker = '[... 500 lines truncated ...]'
    (cell.root / 'code.py').write_text(marker + '\n')
    assert marker in diffcheck.judge_input(cell.root, cell.base, strict=True)
    (cell.root / 'code.py').write_text('x' * (worktree.DIFF_READ_LIMIT + 1))
    ordinary = worktree.diff(cell.root, base_ref=cell.base)
    assert len(ordinary.encode()) < worktree.DIFF_READ_LIMIT + 1000
    with pytest.raises(CompleteInputRefused, match='raw patch.*upstream'):
        diffcheck.judge_input(cell.root, cell.base, strict=True)


@pytest.mark.asyncio
async def test_real_output_read_and_judge_payload(cell, monkeypatch):
    from factory.verify.models import GateResult, GateStatus, JudgeOutcome
    frozen, binding, env, _ = admitted(cell, monkeypatch)
    patch = large_patch(cell)
    criteria = criteria_for(cell)
    gates = [GateResult('test', 'true', GateStatus.PASS, 0, 1, '')]
    output_request = va.CheckOutputInput(str(cell.root), 'worktree', cell.base,
        complete_input=frozen, review_binding=binding, criteria=criteria)
    preflight = await env.run(va.check_output, await roundtrip(output_request))
    assert preflight.passed and not preflight.abridgement.abridged
    final = await env.run(va.check_output, await roundtrip(replace(output_request, gate_results=gates)))
    assert final.complete_input.gate_bytes < preflight.complete_input.gate_bytes
    assert final.abridgement.limit_bytes == frozen.grant.review_bytes - final.complete_input.gate_bytes
    read_request = aa.ReadWorktreeDiffInput(str(cell.root), cell.base,
        complete_input=frozen, review_binding=binding, complete_evidence=final.complete_input)
    assert await env.run(aa.read_worktree_diff, await roundtrip(read_request)) == patch
    scored = va.RunJudgeInput(criteria, patch, 'fixture', 'http://proxy.test', cell.grant.model_alias,
        gate_results=gates, invocation_id='run-237:us1:judge:score:1',
        target=str(cell.root), candidate_fingerprint=digest(patch.encode()),
        tested_revision=final.complete_input.tested_revision, complete_input=frozen,
        review_binding=binding, complete_evidence=final.complete_input)
    seen = []
    def transport(request):
        body = json.loads(request.content)
        seen.append(body)
        for index in range(4):
            assert f'SENTINEL-{index}' in body['messages'][1]['content']
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({
            'verdict': 'pass', 'feedback': 'synthetic development response', 'scenarios': [
                {'scenario': key, 'pass': True, 'reasoning': 'fixture'}
                for key in judge.dispatched_scenario_ids(criteria)]})}}]})
    monkeypatch.setattr(va, 'judge_transport', lambda: httpx.MockTransport(transport))
    monkeypatch.setattr(va, 'record_scoring_evaluation', lambda *args: None)
    with pytest.raises(ApplicationError, match='invocation'):
        await env.run(va.run_judge, await roundtrip(replace(scored, invocation_id='run-237:us1:judge:score:99')))
    assert seen == []
    result = await env.run(va.run_judge, await roundtrip(scored))
    assert result.outcome == JudgeOutcome.PASS and not result.truncated_input
    assert len(seen) == 1
    with pytest.raises(ApplicationError, match='replay'):
        await env.run(va.run_judge, await roundtrip(scored))
    assert len(seen) == 1
    with pytest.raises(ApplicationError, match='candidate'):
        await env.run(va.run_judge, replace(scored, diff_text=patch[:100]))
    (cell.root / 'section0.txt').write_text('changed after full gates\n')
    with pytest.raises(ApplicationError, match='candidate'):
        await env.run(aa.read_worktree_diff, read_request)


@pytest.mark.asyncio
@pytest.mark.parametrize('field,value', [
    ('target_repo', '/foreign'), ('feature', '237-foreign'), ('story', 'US2'),
    ('base_ref', 'f' * 40), ('write_scope', 'read'), ('workflow_id', 'epic-foreign'),
    ('run_id', 'replayed-run'), ('scoring_invocation', 'foreign'), ('producing_invocation', 'run-237:us1:other:launch:1'),
])
async def test_actual_activity_checks_each_binding(cell, monkeypatch, field, value):
    frozen, binding, env, _ = admitted(cell, monkeypatch)
    request = va.CheckOutputInput(str(cell.root), 'worktree', cell.base,
        complete_input=frozen, review_binding=replace(binding, **{field: value}), criteria=criteria_for(cell))
    with pytest.raises(ApplicationError) as raised:
        await env.run(va.check_output, await roundtrip(request))
    assert raised.value.type == 'INVALID_COMPLETE_INPUT'


@pytest.mark.asyncio
@pytest.mark.parametrize('mutation', ['expiry', 'grant', 'trio', 'reservation', 'conflicting-limit', 'raw-size'])
async def test_production_output_negative_controls(cell, monkeypatch, mutation):
    from factory.workgraph.builder_allowance import _read, _write
    frozen, binding, env, runtime = admitted(cell, monkeypatch)
    request = va.CheckOutputInput(str(cell.root), 'worktree', cell.base,
        complete_input=frozen, review_binding=binding, criteria=criteria_for(cell))
    if mutation == 'expiry':
        monkeypatch.setattr(time, 'time', lambda: cell.grant.expires_at + 1)
    elif mutation == 'grant':
        cell.path.write_text(json.dumps(asdict(cell.grant) | {'output_bytes': 524287}))
    elif mutation == 'trio':
        (cell.root / 'specs' / cell.graph.feature / 'tasks.md').write_text('changed')
    elif mutation == 'reservation':
        path = runtime / 'builder-allowances' / f'{cell.grant.producing_allowance}.json'
        state = _read(path)
        state['launches'] = []
        _write(path, state)
    elif mutation == 'conflicting-limit':
        request = replace(request, diff_size_limit=None)
    else:
        (cell.root / 'code.py').write_text('x' * (worktree.DIFF_READ_LIMIT + 1))
    with pytest.raises(ApplicationError) as raised:
        await env.run(va.check_output, await roundtrip(request))
    assert raised.value.type == ('INCOMPLETE_OUTPUT' if mutation == 'raw-size' else 'INVALID_COMPLETE_INPUT')


@pytest.mark.asyncio
@pytest.mark.parametrize('capacity', [True, False])
async def test_workflow_serialized_boundaries_and_unavailable_cannot_pass(cell, monkeypatch, capacity):
    from unittest.mock import AsyncMock
    from factory.workgraph import workflow as wm
    from factory.workgraph.models import ResolvedNode, ResolvedPersona, NodeRecord
    from factory.usage.models import KeyLease
    from factory.verify.models import GateResult, GateStatus, JudgeOutcome, OverallVerdict
    from factory.verify.git_evidence import _tree_or_commit
    if not capacity:
        cell.grant = replace(cell.grant, provider_input_bytes=1)
        cell.path.write_text(json.dumps(asdict(cell.grant)))
    frozen, binding, env, _ = admitted(cell, monkeypatch)
    large_patch(cell)
    engine = wm.EpicWorkflow()
    engine._nodes['us1'] = NodeRecord('us1', 'fixture', launch_ordinal=1)
    engine._teardown = AsyncMock()
    monkeypatch.setattr(wm, '_now', lambda: '2026-10-05T00:00:00Z')
    monkeypatch.setattr(wm.workflow, 'info', lambda: SimpleNamespace(workflow_id=binding.workflow_id, run_id=binding.run_id))
    monkeypatch.setattr(wm.workflow, 'patched', lambda name: True)
    calls = []
    async def execute(fn, request, **kwargs):
        calls.append(fn.__name__)
        request = await roundtrip(request)
        if fn in (va.check_output, aa.read_worktree_diff):
            return await env.run(fn, request)
        if fn == wm.run_gates:
            return [GateResult('test', 'true', GateStatus.PASS, 0, 1, '')]
        if fn == wm.capture_attempt_evidence:
            return SimpleNamespace(attempted_commit=_tree_or_commit(cell.root, 'worktree'))
        if fn == wm.issue_attempt_key:
            return KeyLease('fixture', 'alias', 'us1', cell.graph.epic_id, 1, 'judge',
                cell.graph.nodes[0].spec_ref, 'now', invocation_id=request.invocation_id)
        if fn == wm.run_judge:
            assert request.complete_input == frozen
            assert request.complete_evidence.candidate_sha256 == digest(request.diff_text.encode())
            assert request.review_binding == binding
            # The real activity records UNAVAILABLE as an ApplicationError.
            from temporalio.exceptions import ActivityError
            error = ActivityError('outage', scheduled_event_id=1, started_event_id=2,
                identity='fixture', activity_type='run_judge', activity_id='score', retry_state=None)
            error.__cause__ = ApplicationError('provider unavailable', type=va.JUDGE_UNAVAILABLE)
            raise error
        if fn == wm.record_verification:
            assert request.result.output_check.complete_input is not None
            return request.result
        raise AssertionError(fn)
    monkeypatch.setattr(wm.workflow, 'execute_activity', execute)
    request = await roundtrip(EpicInput(cell.graph, 'http://proxy.test', complete_input=frozen))
    resolved = ResolvedNode(cell.graph.nodes[0], 'builder-fixture', [], 'worktree', 100)
    scorer = ResolvedPersona('judge', cell.grant.model_alias, [cell.grant.model_alias], route='gateway')
    builder = ResolvedPersona('implementer', 'builder-fixture', [], route='subscription')
    pending = engine._verify(request, resolved, criteria_for(cell),
        worktree.PreparedWorktree(str(cell.root), 'fixture', cell.base), 1, scorer, None, routing=builder)
    if not capacity:
        with pytest.raises(ApplicationError, match='capacity'):
            await pending
        assert calls == ['check_output']
    else:
        result, verdict = await pending
        assert verdict.outcome == JudgeOutcome.UNAVAILABLE
        assert result.verdict == OverallVerdict.FAIL
        saved = json.loads(result.provenance)
        assert saved['complete_input']['grant']['output_bytes'] == 524288
        assert saved['receipt']['binding']['scoring_invocation'] == binding.scoring_invocation
        assert saved['judge_outcome'] == 'UNAVAILABLE'
        assert calls[:3] == ['check_output', 'run_gates', 'check_output']
        assert calls.count('run_judge') == 1


def test_strict_utf8_preserves_crlf_and_refuses_invalid_encoding(cell):
    (cell.root / 'code.py').write_bytes(b'after\r\n')
    patch = diffcheck.judge_input(cell.root, cell.base, strict=True)
    assert '+after\r\n' in patch
    (cell.root / 'code.py').write_bytes(b'after\xff\n')
    with pytest.raises(CompleteInputRefused, match='UTF-8'):
        diffcheck.judge_input(cell.root, cell.base, strict=True)


async def dispatched_prompt(cell, monkeypatch, request, *, recovery, patches):
    """Run the production attempt path up to its serialized agent boundary."""
    from unittest.mock import AsyncMock
    from factory.workgraph import workflow as wm
    from factory.workgraph.models import NodeRecord, ResolvedNode, ResolvedPersona
    from factory.mergequeue.models import Landing, ObservedOutcome, QueueOutcome
    from factory.usage.models import KeyLease

    class AgentBoundaryReached(Exception):
        pass

    engine = wm.EpicWorkflow()
    prepared = worktree.PreparedWorktree(str(cell.root), 'fixture', cell.base)
    criteria = criteria_for(cell)
    record = NodeRecord('us1', 'fixture', prepared=prepared, criteria=criteria)
    record.landing = Landing('us1', 'fixture', outcomes=(
        ObservedOutcome('2026-10-06T00:00:00Z', QueueOutcome.CHECKS_FAILED),))
    engine._nodes['us1'] = record
    builder = ResolvedPersona('implementer', 'builder-fixture', ['builder-fixture'],
        agent='fixture', route='gateway')
    engine._personas['implementer'] = builder
    engine._teardown = AsyncMock()
    monkeypatch.setattr(wm, '_now', lambda: '2026-10-06T00:00:00Z')
    monkeypatch.setattr(wm.workflow, 'info', lambda: SimpleNamespace(
        workflow_id=cell.grant.workflow_id, run_id='run-237'))
    monkeypatch.setattr(wm.workflow, 'uuid4', lambda: 'fixture-session')
    patch_calls = []
    def patched(name):
        patch_calls.append(name)
        return name in patches
    monkeypatch.setattr(wm.workflow, 'patched', patched)

    async def execute(fn, value, **kwargs):
        value = await roundtrip(value)
        if fn == wm.snapshot_criteria:
            return criteria
        if fn == wm.prepare_worktree:
            return prepared
        if fn == wm.issue_attempt_key:
            return KeyLease('fixture', 'alias', 'us1', cell.graph.epic_id, 1,
                'implementer', cell.graph.nodes[0].spec_ref, 'now')
        raise AssertionError(fn)
    monkeypatch.setattr(wm.workflow, 'execute_activity', execute)
    contexts = []
    async def attempt(record, lease, context):
        contexts.append(await roundtrip(context))
        raise AgentBoundaryReached()
    engine._attempt = attempt
    sources = aa.PromptSources(
        (cell.root / 'specs' / cell.graph.feature / 'spec.md').read_text(),
        'fixture plan', '## Phase 1: User Story 1\n\n- [ ] T001 [US1] fixture task')
    resolved = ResolvedNode(cell.graph.nodes[0], 'builder-fixture', [], 'worktree', 100)
    request = await roundtrip(request)
    with pytest.raises(AgentBoundaryReached):
        if recovery:
            await engine._recovery_attempt(cell.graph, request, resolved, sources,
                builder, prepared, 'implementer', ())
        else:
            await engine._run_node(resolved, request, sources, builder)
    assert len(contexts) == 1
    engine._teardown.assert_awaited_once()
    assert request.diff_refusal_bytes == request.builder_requirements['diff_bound']
    return contexts[0].prompt, patch_calls


@pytest.mark.asyncio
@pytest.mark.parametrize('recovery', [False, True], ids=['node', 'recovery'])
@pytest.mark.parametrize('ordinary,granted,patches,expected', [
    (98304, None, {'attempt-output-preflight-v1'}, 98304),
    (32768, None, {'attempt-output-preflight-v1'}, 32768),
    (98304, 524288, {'attempt-output-preflight-v1', 'attempt-granted-output-preflight-v1'}, 524288),
    (98304, 262144, {'attempt-output-preflight-v1', 'attempt-granted-output-preflight-v1'}, 262144),
    # Histories without the new marker retain their original prompt bytes.
    (98304, 524288, {'attempt-output-preflight-v1'}, 98304),
    (98304, 524288, set(), None),
], ids=['ordinary', 'declared-ordinary', 'granted', 'finite-grant', 'legacy-grant', 'legacy-no-command'])
async def test_production_attempt_prompt_bound(cell, monkeypatch, recovery,
        ordinary, granted, patches, expected):
    frozen = None
    if granted is not None:
        cell.grant = replace(cell.grant, output_bytes=granted)
        cell.path.write_text(json.dumps(asdict(cell.grant)))
        frozen = factory_yaml.load_complete_input_grant(cell.path, cell.graph,
            workflow_id=cell.grant.workflow_id, worker_revision=cell.grant.worker_revision)
    request = EpicInput(cell.graph, '', complete_input=frozen, diff_refusal_bytes=ordinary,
        builder_requirements={'diff_bound': ordinary})
    prompt, patch_calls = await dispatched_prompt(cell, monkeypatch, request,
        recovery=recovery, patches=patches)
    prefix = f'ergane check output . --base-ref {cell.base} --write-scope worktree --diff-size-limit '
    if expected is None:
        assert 'ergane check output' not in prompt
        assert 'attempt-granted-output-preflight-v1' not in patch_calls
    else:
        assert prefix + str(expected) + '\n' in prompt
        assert prompt.count('--diff-size-limit') == 1
    if frozen is None:
        assert 'attempt-granted-output-preflight-v1' not in patch_calls
    if expected == granted:
        assert prefix + str(ordinary) + '\n' not in prompt
    assert ('## Landing rejection' in prompt) == recovery


@pytest.mark.asyncio
async def test_granted_prompt_and_serialized_native_limit_remain_separate(cell, monkeypatch):
    frozen, binding, env, runtime = admitted(cell, monkeypatch)
    # This is the genuine resolver tuple, not the old Path-returning stub.
    assert va.resolve_factory_root()[0] == runtime
    patch = large_patch(cell)
    assert 98304 < len(patch.encode()) < frozen.grant.output_bytes
    criteria = criteria_for(cell)
    request = await roundtrip(va.CheckOutputInput(str(cell.root), 'worktree', cell.base,
        complete_input=frozen, review_binding=binding, criteria=criteria))
    assert request.diff_size_limit == 98304
    positive = await env.run(va.check_output, request)
    assert positive.passed and positive.complete_input is not None
    assert not positive.abridgement.abridged
    prompt, _ = await dispatched_prompt(cell, monkeypatch,
        EpicInput(cell.graph, '', complete_input=frozen, builder_requirements={'diff_bound': 98304}),
        recovery=False,
        patches={'attempt-output-preflight-v1', 'attempt-granted-output-preflight-v1'})
    assert '--diff-size-limit 524288\n' in prompt
    # Reproduce the rejected operator payload only after a valid native baseline.
    with pytest.raises(ApplicationError, match='ordinary output declaration') as raised:
        await env.run(va.check_output, await roundtrip(replace(request, diff_size_limit=524288)))
    assert raised.value.type == 'INVALID_COMPLETE_INPUT'

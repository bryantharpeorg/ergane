"""Bounded controls for private disk /tmp at both production boundaries."""
from __future__ import annotations

import asyncio
import errno
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time

import pytest

BWRAP_PRESENT = shutil.which('bwrap') is not None


@pytest.fixture(autouse=True)
def disk_state(monkeypatch, _isolated_registry):
    # Owned disk fixture, independent of pytest's possibly tmpfs session base.
    base = Path(__file__).resolve().parents[1] / '.cache'
    base.mkdir(exist_ok=True)
    state = Path(tempfile.mkdtemp(prefix='235-state-', dir=base))
    monkeypatch.setenv('ERGANE_STATE_HOME', str(state))
    monkeypatch.setenv('FACTORY_STATE_HOME', str(state))
    try:
        yield state
    finally:
        shutil.rmtree(state)


def test_owned_unique_disk_leaves_and_dead_only_cleanup(disk_state):
    from factory.sandbox_scratch import ScratchLease
    first, second = ScratchLease.allocate('agent'), ScratchLease.allocate('gate')
    try:
        assert first.path != second.path
        assert first.path.stat().st_mode & 0o777 == 0o700
        assert list(first.path.iterdir()) == list(second.path.iterdir()) == []
        assert first.filesystem == second.filesystem
        (second.path / 'sentinel').write_bytes(b'sibling')
        (first.path / 'fixture').write_bytes(b'x' * 4096)
        assert 'removed' in first.release(process_dead=True)
        assert not first.path.exists()
        assert (second.path / 'sentinel').read_bytes() == b'sibling'
    finally:
        second.release(process_dead=True)


def test_mount_inspection_is_pure_and_uses_an_explicit_source(disk_state, tmp_path):
    from factory.workgraph.adapter import AgentInvocation, BwrapBackend
    from factory.verify.gates import BwrapGateExecutor, GateInvocation
    agent = AgentInvocation(['/usr/bin/true'], '', tmp_path, {'HOME': str(tmp_path)},
                            subprocess.DEVNULL, None, 'probe')
    gate = GateInvocation('probe', 'true', tmp_path, 2, {})
    before = set(disk_state.rglob('*'))
    for argv in (BwrapBackend(executable='true')._build_argv(agent),
                 BwrapGateExecutor()._build_argv(gate)):
        mounts = [(argv[i], argv[i+1:i+3]) for i in range(len(argv)-2)
                  if argv[i] == '--bind' and argv[i+2] == '/tmp']
        assert len(mounts) == 1
        assert not any(argv[i:i+2] == ['--tmpfs', '/tmp'] for i in range(len(argv)-1))
    assert set(disk_state.rglob('*')) == before


def _agent(tmp_path, command):
    from factory.workgraph.adapter import AgentInvocation, BwrapBackend
    from factory.verify.toolchain import resolve_toolchain
    worktree = tmp_path / 'workspace' / 'node'
    home = tmp_path / 'runtime' / 'homes' / 'node'
    worktree.mkdir(parents=True, exist_ok=True)
    home.mkdir(parents=True, exist_ok=True)
    backend = BwrapBackend(executable='sh', owner_path=tmp_path / 'owner')
    # Credential-free system tools; the actual argv builder/spawn are unchanged.
    backend._toolchain = lambda: resolve_toolchain(('sh', 'uv', 'git'), purpose='235 probe')
    invocation = AgentInvocation(['/bin/sh', '-c', command], '', worktree,
        {'HOME': str(home)}, subprocess.DEVNULL, None, 'probe')
    return backend, invocation


async def _end(process, invocation):
    from factory.sandbox_scratch import finish_scratch
    from factory.workgraph.adapter import ClaudeCodeAdapter, SharedAttemptPolicy
    policy = SharedAttemptPolicy(ClaudeCodeAdapter(grace_s=.2))
    await policy._reclaim(process)
    dead = await policy._prove_group_dead(process.pid)
    assert dead
    return finish_scratch(invocation.scratch.lease, process_dead=dead)


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
@pytest.mark.asyncio
async def test_actual_agent_live_mount_bytes_isolation_and_cleanup(disk_state, tmp_path):
    from factory.sandbox_scratch import ScratchLease
    backend, invocation = _agent(tmp_path, 'true')
    lease = ScratchLease.allocate('agent')
    other = ScratchLease.allocate('gate')
    invocation.scratch.lease = lease
    host = tmp_path / 'host-temp'; host.mkdir()
    (host / 'sentinel').write_bytes(b'host')
    owner = tmp_path / 'owner'; owner.mkdir()
    (owner / 'sentinel').write_bytes(b'credential-owner')
    (other.path / 'sentinel').write_bytes(b'sibling')
    probe = invocation.worktree / 'mounts'
    invocation.argv[:] = ['/bin/sh', '-c', f'''
        set -eu
        test ! -e /tmp/fixture
        printf disk-fixture > /tmp/fixture
        cat /proc/self/mountinfo > {probe}
        test ! -e {other.path}/sentinel
        test ! -e {host}/sentinel
        test ! -e {owner}/sentinel
        test ! -w {invocation.worktree.parent}
        printf ready > {invocation.worktree}/ready
        while test ! -e {invocation.worktree}/stop; do sleep 0.01; done
    ''']
    process = await backend.launch(invocation)
    try:
        for _ in range(200):
            if (invocation.worktree / 'ready').exists() or process.returncode is not None:
                break
            await asyncio.sleep(.01)
        assert (invocation.worktree / 'ready').exists(), process.returncode
        assert (lease.path / 'fixture').read_bytes() == b'disk-fixture'
        rows = [line for line in probe.read_text().splitlines() if line.split()[4] == '/tmp']
        assert len(rows) == 1
        assert rows[0].split(' - ')[1].split()[0] in {'ext4', 'ext3', 'ext2', 'xfs', 'btrfs', 'zfs', 'f2fs', 'jfs'}
        assert rows[0].split()[2] == f'{os.major(lease.path.stat().st_dev)}:{os.minor(lease.path.stat().st_dev)}'
        assert lease.facts()['device'] == lease.path.stat().st_dev
        (invocation.worktree / 'stop').touch()
        assert await process.wait() == 0
    finally:
        report = await _end(process, invocation)
        other.release(process_dead=True)
    assert 'removed' in report and not lease.path.exists()
    assert (host / 'sentinel').read_bytes() == b'host'
    assert (owner / 'sentinel').read_bytes() == b'credential-owner'
    assert probe.is_file()


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_actual_gate_live_mount_bytes_and_diagnostics(disk_state, tmp_path):
    from factory.verify.gates import BwrapGateExecutor, GateInvocation
    import concurrent.futures
    worktree = tmp_path / 'workspace' / 'gate'; worktree.mkdir(parents=True)
    command = f'''set -eu; test ! -e /tmp/fixture; printf gate-fixture > /tmp/fixture;
        cat /proc/self/mountinfo > {worktree}/mounts; echo gate-diagnostic;
        touch {worktree}/ready; while test ! -e {worktree}/stop; do sleep 0.01; done'''
    parent = disk_state / 'ergane' / 'sandbox-scratch'
    before = set(parent.iterdir()) if parent.exists() else set()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(BwrapGateExecutor(grace_s=.2).run,
                             GateInvocation('probe', command, worktree, 5, {}))
        for _ in range(200):
            if (worktree / 'ready').exists() or future.done(): break
            time.sleep(.01)
        try:
            assert (worktree / 'ready').exists(), future.result() if future.done() else 'not ready'
            created = set(parent.iterdir()) - before
            assert len(created) == 1
            leaf = created.pop()
            assert (leaf / 'fixture').read_bytes() == b'gate-fixture'
            rows = [row for row in (worktree / 'mounts').read_text().splitlines() if row.split()[4] == '/tmp']
            assert len(rows) == 1 and rows[0].split(' - ')[1].split()[0] in {'ext4', 'ext3', 'ext2', 'xfs', 'btrfs', 'zfs', 'f2fs', 'jfs'}
            assert rows[0].split()[2] == f'{os.major(leaf.stat().st_dev)}:{os.minor(leaf.stat().st_dev)}'
        finally:
            (worktree / 'stop').touch()
        outcome = future.result(timeout=5)
    assert outcome.exit_code == 0 and not outcome.timed_out
    assert 'gate-diagnostic' in outcome.output and '"status": "removed"' in outcome.scratch_diagnostic
    assert set(parent.iterdir()) == before


@pytest.mark.parametrize('failure', ['memory', 'unknown', 'inaccessible', 'full', 'unowned'])
def test_allocation_refuses_unsafe_storage_without_fallback(disk_state, monkeypatch, failure):
    from factory import sandbox_scratch as scratch
    parent = scratch.scratch_parent()
    if failure == 'unowned':
        parent.mkdir(parents=True)
        parent.chmod(0o755)
    elif failure in {'memory', 'unknown'}:
        def refuse(fd):
            raise scratch.ScratchError('SANDBOX_SCRATCH_STORAGE: ' + failure)
        monkeypatch.setattr(scratch, 'disk_filesystem', refuse)
    else:
        original = os.mkdir
        def fail(name, *args, **kwargs):
            if str(name).startswith('agent-'):
                raise OSError(errno.ENOSPC if failure == 'full' else errno.EACCES, 'synthetic storage refusal')
            return original(name, *args, **kwargs)
        monkeypatch.setattr(os, 'mkdir', fail)
    with pytest.raises(scratch.ScratchError, match='SANDBOX_SCRATCH_'):
        scratch.ScratchLease.allocate('agent')
    assert not list(parent.glob('agent-*'))


def test_actual_tmpfs_root_is_refused(disk_state, monkeypatch):
    from factory.sandbox_scratch import ScratchError, ScratchLease
    # This run owns only this unique shm directory; inspect no global residue.
    state = Path(tempfile.mkdtemp(prefix='235-memory-', dir='/dev/shm'))
    try:
        monkeypatch.setenv('ERGANE_STATE_HOME', str(state))
        monkeypatch.setenv('FACTORY_STATE_HOME', str(state))
        with pytest.raises(ScratchError, match='memory backing'):
            ScratchLease.allocate('gate')
    finally:
        shutil.rmtree(state)


@pytest.mark.parametrize('replacement', ['leaf-symlink', 'leaf-directory', 'root-symlink', 'root-directory'])
def test_replacement_refuses_launch_and_never_removes_foreign_bytes(disk_state, replacement):
    from factory.sandbox_scratch import ScratchError, ScratchLease
    lease = ScratchLease.allocate('agent')
    sibling = ScratchLease.allocate('gate')
    (sibling.path / 'sentinel').write_bytes(b'sibling')
    foreign = disk_state / 'foreign'; foreign.mkdir()
    (foreign / 'sentinel').write_bytes(b'foreign')
    replaced = lease.path if replacement.startswith('leaf') else lease.path.parent
    original = replaced.with_name(replaced.name + '-original')
    replaced.rename(original)
    if replacement.endswith('symlink'):
        replaced.symlink_to(foreign, target_is_directory=True)
    else:
        replaced.mkdir(mode=0o700)
        (replaced / 'sentinel').write_bytes(b'replacement')
    with pytest.raises(ScratchError, match='SANDBOX_SCRATCH_OWNER'):
        lease.validate()
    assert 'retained' in lease.release(process_dead=True)
    assert (foreign / 'sentinel').read_bytes() == b'foreign'
    sibling_actual = sibling.path if replacement.startswith('leaf') else original / sibling.path.name
    assert (sibling_actual / 'sentinel').read_bytes() == b'sibling'
    if replaced.is_symlink(): replaced.unlink()
    else: shutil.rmtree(replaced)
    original.rename(replaced)
    sibling.release(process_dead=True)


def test_symlinks_inside_owned_leaf_are_unlinked_without_following(disk_state):
    from factory.sandbox_scratch import ScratchLease
    foreign = disk_state / 'foreign'; foreign.mkdir()
    (foreign / 'sentinel').write_bytes(b'keep')
    lease = ScratchLease.allocate('gate')
    (lease.path / 'link').symlink_to(foreign, target_is_directory=True)
    assert lease.release(process_dead=True) == 'removed'
    assert (foreign / 'sentinel').read_bytes() == b'keep'


@pytest.mark.parametrize('uncertainty', ['process', 'cleanup'])
def test_cleanup_uncertainty_is_retained_and_reported(disk_state, monkeypatch, uncertainty):
    from factory.sandbox_scratch import ScratchLease, finish_scratch
    lease = ScratchLease.allocate('gate')
    (lease.path / 'fixture').write_bytes(b'keep')
    diagnostic = disk_state / 'diagnostic.json'
    if uncertainty == 'cleanup':
        original = os.unlink
        def refuse(*args, **kwargs):
            raise OSError(errno.EACCES, 'synthetic removal refusal')
        monkeypatch.setattr(os, 'unlink', refuse)
    report = finish_scratch(lease, process_dead=uncertainty != 'process', diagnostic=diagnostic)
    assert 'retained' in report and lease.path.exists()
    assert (lease.path / 'fixture').read_bytes() == b'keep'
    assert 'retained' in diagnostic.read_text()
    if uncertainty == 'cleanup': monkeypatch.setattr(os, 'unlink', original)


def test_exact_profile_detects_independent_scratch_mount_substitution(disk_state, tmp_path, monkeypatch):
    from factory.sandbox_scratch import ScratchLease
    from factory.workgraph.confinement import build_confinement_profile, preflight_confinement_profile
    from tests.test_190_us2_confinement import _layout, _invocation
    from factory.workgraph.adapter import BwrapBackend
    _, _, layout = _layout(tmp_path)
    backend = BwrapBackend(executable='codex', codex_layout=layout)
    invocation = _invocation(tmp_path, tmp_path / 'home', executable=layout.executable.found_at)
    lease = ScratchLease.allocate('agent'); invocation.scratch.lease = lease
    try:
        declared = build_confinement_profile(backend, invocation, layout, worker_revision='fixture')
        assert build_confinement_profile(backend, invocation, layout, worker_revision='fixture') == declared
        original = backend._build_argv
        def substituted(invocation):
            argv = original(invocation)
            for index in range(len(argv)-2):
                if argv[index] == '--bind' and argv[index+2] == '/tmp':
                    argv[index+1] = str(disk_state / 'independent-source')
            return argv
        monkeypatch.setattr(backend, '_build_argv', substituted)
        actual = build_confinement_profile(backend, invocation, layout, worker_revision='fixture')
        refusals = preflight_confinement_profile(actual, declared)
        assert [(r.code, r.fact) for r in refusals] == [('CONFINEMENT_MOUNT_MISMATCH', 'mounts')]
    finally:
        lease.release(process_dead=True)


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
@pytest.mark.parametrize(('command', 'timeout', 'code', 'timed_out'), [
    ('printf real-data > /tmp/fixture; echo before-exit; exit 0', 2, 0, False),
    ('printf real-data > /tmp/fixture; echo before-exit; exit 7', 2, 7, False),
    ('printf real-data > /tmp/fixture; echo before-exit; sleep 30', .05, None, True),
])
def test_gate_terminal_outcome_releases_owned_data_retains_diagnostics(
    disk_state, tmp_path, command, timeout, code, timed_out,
):
    from factory.verify.gates import BwrapGateExecutor, GateInvocation
    parent = disk_state / 'ergane' / 'sandbox-scratch'
    before = set(parent.iterdir()) if parent.exists() else set()
    result = BwrapGateExecutor(grace_s=.1).run(GateInvocation('probe', command, tmp_path, timeout, {}))
    assert (result.exit_code, result.timed_out) == (code, timed_out)
    assert 'before-exit' in result.output and '"status": "removed"' in result.scratch_diagnostic
    assert set(parent.iterdir()) == before


def test_spawn_refusals_keep_sibling_and_release_unlaunched_gate(disk_state, tmp_path, monkeypatch):
    from factory.sandbox_scratch import ScratchLease
    from factory.verify.gates import BwrapGateExecutor, GateInvocation
    sibling = ScratchLease.allocate('agent')
    (sibling.path / 'sentinel').write_bytes(b'live-sibling')
    # Availability is injected too: this control refuses Popen without executing it.
    monkeypatch.setattr('factory.verify.gates.BWRAP_BACKEND_BINARY', Path(__file__))
    def refuse(*args, **kwargs): raise OSError(errno.EAGAIN, 'synthetic spawn refusal')
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    result = BwrapGateExecutor().run(GateInvocation('probe', 'true', tmp_path, 2, {}))
    assert result.exit_code == 127 and not result.timed_out
    assert 'errno=11' in result.output and '"status": "removed"' in result.scratch_diagnostic
    assert (sibling.path / 'sentinel').read_bytes() == b'live-sibling'
    assert set(sibling.path.parent.iterdir()) == {sibling.path}
    sibling.release(process_dead=True)


@pytest.mark.parametrize('ending', [
    pytest.param(ending, marks=pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed"))
    if ending != 'spawn' else ending
    for ending in ['success', 'failure', 'timeout', 'cancelled', 'retained', 'spawn']
])
@pytest.mark.asyncio
async def test_shared_attempt_terminal_paths_preserve_evidence_and_outcome(
    disk_state, tmp_path, monkeypatch, ending,
):
    from factory.sandbox_scratch import ScratchLease
    from factory.workgraph.adapter import BwrapBackend, ClaudeCodeAdapter, SharedAttemptPolicy, AdapterError
    from factory.workgraph.models import AttemptContext
    from factory.verify.toolchain import resolve_toolchain
    from tests.stub_agent import STUB_AGENT_PATH, write_control, session_transcript_path
    root = tmp_path / 'runtime'
    home = root / 'homes' / '235' / 'node'; home.mkdir(parents=True)
    worktree = tmp_path / 'workspace' / 'node'; worktree.mkdir(parents=True)
    write_control(home, commands='printf attempt-data > /tmp/fixture',
        exit_code=7 if ending == 'failure' else 0,
        sleep_s=30 if ending in {'timeout', 'cancelled'} else 0)
    backend = BwrapBackend(executable=str(STUB_AGENT_PATH))
    backend._toolchain = lambda: resolve_toolchain(('sh', 'uv', 'git'), purpose='235 probe')
    policy = SharedAttemptPolicy(ClaudeCodeAdapter(executable=str(STUB_AGENT_PATH), backend=backend, grace_s=.1))
    if ending == 'retained':
        async def uncertain(*args): return False
        monkeypatch.setattr(policy, '_prove_group_dead', uncertain)
    if ending == 'spawn':
        monkeypatch.setattr(backend, '_binary', lambda: Path(__file__))
        async def refuse(*args, **kwargs): raise OSError(errno.EAGAIN, 'synthetic spawn refusal')
        monkeypatch.setattr(asyncio, 'create_subprocess_exec', refuse)
    context = AttemptContext(epic_id='235', node_id='node', attempt=1, prompt='',
        worktree_path=str(worktree), home_path=str(home), proxy_url='http://unused',
        virtual_key='synthetic-unused', model_alias='probe', session_id='probe',
        timeout_s=1 if ending == 'timeout' else 10)
    sibling = ScratchLease.allocate('gate'); (sibling.path / 'sentinel').write_bytes(b'keep')
    task = asyncio.create_task(policy.run_attempt(context, factory_root=root, heartbeat_interval_s=.01))
    try:
        if ending == 'cancelled':
            for _ in range(200):
                if session_transcript_path(home, worktree, 'probe').exists() or task.done(): break
                await asyncio.sleep(.01)
            assert not task.done()
            task.cancel()
            with pytest.raises(asyncio.CancelledError): await task
        elif ending == 'spawn':
            with pytest.raises(AdapterError, match='errno=11'): await task
        else:
            result = await task
            expected = {'success': 'completed', 'failure': 'agent_error', 'timeout': 'timeout', 'retained': 'completed'}
            assert result.termination.value == expected[ending]
            assert result.owner_retained == (ending == 'retained')
        archive = root / 'transcripts' / '235' / 'node' / 'attempt-1'
        facts = json.loads((archive / 'sandbox-scratch.json').read_text())
        assert facts['status'].startswith('retained') if ending == 'retained' else facts['status'] == 'removed'
        assert Path(facts['path']).exists() == (ending == 'retained')
        assert (archive / 'stdout.log').is_file()
        if ending not in {'spawn', 'retained'}:
            assert list(archive.glob('*.jsonl'))
        assert (sibling.path / 'sentinel').read_bytes() == b'keep'
        remaining = set(sibling.path.parent.iterdir())
        assert remaining == ({sibling.path, Path(facts['path'])} if ending == 'retained' else {sibling.path})
    finally:
        sibling.release(process_dead=True)


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
@pytest.mark.asyncio
async def test_two_live_production_boundaries_have_distinct_private_bytes(disk_state, tmp_path):
    import concurrent.futures
    from factory.verify.gates import BwrapGateExecutor, GateInvocation
    backend, agent = _agent(tmp_path, 'true')
    gate_work = tmp_path / 'gate-work'; gate_work.mkdir()
    agent_ready = agent.worktree / 'ready'
    gate_ready = gate_work / 'ready'
    agent.argv[:] = ['/bin/sh', '-c', f'''set -eu; test ! -e /tmp/fixture;
        printf agent-bytes > /tmp/fixture; touch {agent_ready};
        while test ! -e {agent.worktree}/stop; do sleep .01; done''']
    process = await backend.launch(agent)
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    gate = pool.submit(BwrapGateExecutor(grace_s=.1).run, GateInvocation('concurrent',
        f'''set -eu; test ! -e /tmp/fixture; printf gate-bytes > /tmp/fixture;
        touch {gate_ready}; while test ! -e {gate_work}/stop; do sleep .01; done''', gate_work, 5, {}))
    try:
        for _ in range(200):
            if agent_ready.exists() and gate_ready.exists(): break
            await asyncio.sleep(.01)
        assert agent_ready.exists() and gate_ready.exists()
        parent = agent.scratch.lease.path.parent
        leaves = set(parent.iterdir())
        assert len(leaves) == 2
        gate_leaf = (leaves - {agent.scratch.lease.path}).pop()
        assert (gate_leaf / 'fixture').read_bytes() == b'gate-bytes'
        assert (agent.scratch.lease.path / 'fixture').read_bytes() == b'agent-bytes'
        (agent.worktree / 'stop').touch()
        assert await process.wait() == 0
        await _end(process, agent)
        assert gate_leaf.exists() and not gate.done()
        assert (gate_leaf / 'fixture').read_bytes() == b'gate-bytes'
        (gate_work / 'stop').touch()
        outcome = await asyncio.wrap_future(gate)
        assert outcome.exit_code == 0 and 'removed' in outcome.scratch_diagnostic
        assert not gate_leaf.exists()
    finally:
        (gate_work / 'stop').touch()
        await _end(process, agent)
        pool.shutdown(wait=True)


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
@pytest.mark.asyncio
async def test_repeated_real_attempts_and_gates_release_owned_fixtures(disk_state, tmp_path):
    from factory.verify.gates import BwrapGateExecutor, GateInvocation
    from factory.sandbox_scratch import ScratchLease
    sibling = ScratchLease.allocate('gate')
    (sibling.path / 'sentinel').write_bytes(b'untouched')
    parent = sibling.path.parent
    before = set(parent.iterdir())
    identities, retained_diagnostics = [], []
    try:
        for index in range(3):
            backend, invocation = _agent(tmp_path / str(index), 'dd if=/dev/zero of=/tmp/data bs=4096 count=2 2>/dev/null')
            process = await backend.launch(invocation)
            assert await process.wait() == 0
            identities.append(invocation.scratch.lease.path)
            assert 'removed' in await _end(process, invocation)
            outcome = BwrapGateExecutor(grace_s=.1).run(GateInvocation('repeated',
                'dd if=/dev/zero of=/tmp/data bs=4096 count=2 2>/dev/null; echo fixture-made', invocation.worktree, 2, {}))
            assert outcome.exit_code == 0 and outcome.output == 'fixture-made\n'
            facts = json.loads(outcome.scratch_diagnostic.split(': ', 1)[1])
            identities.append(Path(facts['path']))
            diagnostics = parent.parent / 'sandbox-diagnostics'
            record = diagnostics / (Path(facts['path']).name + '.json')
            assert json.loads(record.read_text())['status'] == 'removed'
            retained_diagnostics.append(record)
            assert set(parent.iterdir()) == before
            assert (sibling.path / 'sentinel').read_bytes() == b'untouched'
        assert len(set(identities)) == 6
        assert all(not path.exists() for path in identities)
        assert all(path.is_file() for path in retained_diagnostics)
    finally:
        sibling.release(process_dead=True)


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
@pytest.mark.parametrize('uncertain', ['process', 'cleanup'])
def test_gate_cleanup_uncertainty_preserves_true_failure(disk_state, tmp_path, monkeypatch, uncertain):
    from factory.verify.gates import BwrapGateExecutor, GateInvocation
    executor = BwrapGateExecutor(grace_s=.02)
    if uncertain == 'process':
        monkeypatch.setattr(executor, '_group_dead', lambda pgid: False)
    else:
        original = os.unlink
        def refuse(name, *args, **kwargs):
            if name == 'fixture': raise OSError(errno.EACCES, 'synthetic cleanup failure')
            return original(name, *args, **kwargs)
        monkeypatch.setattr(os, 'unlink', refuse)
    result = executor.run(GateInvocation('negative', 'echo original-failure; printf bytes > /tmp/fixture; exit 9', tmp_path, 2, {}))
    assert (result.exit_code, result.timed_out) == (9, False)
    assert 'original-failure' in result.output and 'retained' in result.output
    facts = json.loads(result.scratch_diagnostic.split(': ', 1)[1])
    assert Path(facts['path']).is_dir()
    assert (Path(facts['path']) / 'fixture').read_bytes() == b'bytes'
    if uncertain == 'cleanup': monkeypatch.setattr(os, 'unlink', original)


@pytest.mark.asyncio
async def test_actual_launch_revalidates_replaced_root_before_spawn(disk_state, tmp_path, monkeypatch):
    from factory.sandbox_scratch import ScratchLease
    from factory.workgraph.adapter import AdapterError
    backend, invocation = _agent(tmp_path, 'true')
    # Root validation must refuse before the injected forbidden spawn on any host.
    monkeypatch.setattr(backend, '_binary', lambda: Path(__file__))
    lease = ScratchLease.allocate('agent'); invocation.scratch.lease = lease
    original = lease.path.parent.with_name('original-parent')
    lease.path.parent.rename(original)
    lease.path.parent.mkdir(mode=0o700)
    foreign = lease.path.parent / 'sentinel'; foreign.write_bytes(b'foreign')
    spawned = []
    async def forbidden(*args, **kwargs): spawned.append(args); raise AssertionError('unsafe spawn')
    monkeypatch.setattr(asyncio, 'create_subprocess_exec', forbidden)
    with pytest.raises(AdapterError, match='root replaced'):
        await backend.launch(invocation)
    assert spawned == [] and foreign.read_bytes() == b'foreign'
    assert 'retained' in lease.status


@pytest.mark.skipif(not BWRAP_PRESENT, reason="bwrap not installed")
def test_gate_interruption_reaps_before_scratch_cleanup(disk_state, tmp_path, monkeypatch):
    from factory.verify.gates import BwrapGateExecutor, GateInvocation
    original = subprocess.Popen
    class InterruptedProcess:
        def __init__(self, *args, **kwargs):
            self.process = original(*args, **kwargs)
            self.first = True
        def __getattr__(self, name): return getattr(self.process, name)
        def wait(self, *args, **kwargs):
            result = self.process.wait(*args, **kwargs)
            if self.first:
                self.first = False
                raise KeyboardInterrupt('synthetic cancellation')
            return result
    monkeypatch.setattr(subprocess, 'Popen', InterruptedProcess)
    with pytest.raises(KeyboardInterrupt, match='synthetic cancellation'):
        BwrapGateExecutor(grace_s=.1).run(GateInvocation('cancel',
            'echo before-interruption; printf data > /tmp/fixture', tmp_path, 2, {}))
    parent = disk_state / 'ergane' / 'sandbox-scratch'
    assert list(parent.iterdir()) == []
    records = list((parent.parent / 'sandbox-diagnostics').iterdir())
    assert len(records) == 1 and json.loads(records[0].read_text())['status'] == 'removed'

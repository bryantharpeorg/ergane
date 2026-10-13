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
        assert 'retained' in first.release(process_dead=False)
        assert first.path.exists()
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
    gate = GateInvocation('probe', 'true', tmp_path, {}, 2)
    before = set(disk_state.rglob('*'))
    for argv in (BwrapBackend(executable='true')._build_argv(agent),
                 BwrapGateExecutor()._build_argv(gate)):
        mounts = [(argv[i], argv[i+1:i+3]) for i in range(len(argv)-2)
                  if argv[i] == '--bind' and argv[i+2] == '/tmp']
        assert len(mounts) == 1
        assert '--tmpfs /tmp' not in ' '.join(argv)
    assert set(disk_state.rglob('*')) == before

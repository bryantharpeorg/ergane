"""The real bounded child returns its fenced credential to the durable owner."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path

import pytest

from factory.usage.models import Termination
from factory.workgraph.adapter import _group_alive, pid_file
from factory.workgraph.codex_credential import CredentialOwnerRoots
from tests.test_builder_launch_allowance import (
    bounded, scrub_credentials, adapter, attempt, codex_bin, factory_root,
    node_home, operator_home, worktree, worker_env,
)
from tests.stub_codex import write_control, last_invocation


def journal(owner):
    return [json.loads(line) for line in (owner / "journal.jsonl").read_text().splitlines()]


async def wait_for_child(worktree):
    for _ in range(200):
        try:
            return last_invocation(worktree)
        except (FileNotFoundError, LookupError, json.JSONDecodeError):
            await asyncio.sleep(.01)
    pytest.fail("fixture child did not launch")


@pytest.mark.parametrize("ending", ["completed", "timeout", "cancelled", "agent_error"])
async def test_actual_child_refresh_is_committed_after_every_fenced_ending(
    bounded, adapter, factory_root, node_home, worktree, ending,
):
    context, _, owner = bounded
    write_control(node_home, refreshed_token="synthetic-rotated", sleep_s=10 if ending in {"timeout", "cancelled"} else 0,
                  exit_code=1 if ending == "agent_error" else 0)
    if ending == "timeout":
        context = replace(context, timeout_s=1)
    task = asyncio.create_task(adapter.run_attempt(context, factory_root=factory_root, heartbeat_interval_s=.01))
    if ending == "cancelled":
        await wait_for_child(worktree)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        result = await task
        assert result.termination == Termination(ending)
        assert result.owner_retained is False
    assert [row["kind"] for row in journal(owner)] == ["intent", "committed"]
    committed = owner / "generations" / "1" / "auth.json"
    assert json.loads(committed.read_text())["tokens"]["refresh_token"] == "synthetic-rotated"
    # The workflow bracket, not the adapter, owns release. Otherwise a second
    # epic could acquire before the first epic's stale teardown runs.
    assert (owner / "active-lease.json").exists()
    assert not pid_file(factory_root, context.epic_id, context.node_id).exists()


async def test_redelivery_uses_last_committed_refresh_not_bootstrap(
    bounded, adapter, factory_root, node_home,
):
    context, _, owner = bounded
    write_control(node_home, refreshed_token="synthetic-newest")
    await adapter.run_attempt(context, factory_root=factory_root)
    write_control(node_home)
    await adapter.run_attempt(replace(context, session_id="second-delivery"), factory_root=factory_root)
    assert json.loads((owner / "generations/2/auth.json").read_text())["tokens"]["refresh_token"] == "synthetic-newest"
    assert [row["generation"] for row in journal(owner) if row["kind"] == "committed"] == [1, 2]


async def test_unproved_current_group_preserves_owner_without_committing(
    bounded, adapter, factory_root, node_home, monkeypatch,
):
    from factory.workgraph.adapter import SharedAttemptPolicy
    context, _, owner = bounded
    write_control(node_home, refreshed_token="synthetic-unfenced")
    async def unproved(self, pgid):
        return False
    monkeypatch.setattr(SharedAttemptPolicy, "_prove_group_dead", unproved)
    result = await adapter.run_attempt(context, factory_root=factory_root)
    assert result.owner_retained is True
    assert not (owner / "journal.jsonl").exists()
    assert (owner / "active-lease.json").exists()


async def test_interrupted_delivery_is_fenced_and_committed_before_reseeding(
    bounded, adapter, factory_root, node_home, worktree, monkeypatch,
):
    """Simulate a worker losing finalization, then redeliver with the same lease."""
    from factory.workgraph.builder_credentials import BoundedCredentialLifecycle
    from factory.workgraph.codex_credential import CredentialFinalization
    context, _, owner = bounded
    original = BoundedCredentialLifecycle.finish
    async def lost(self, candidate, **kwargs):
        return CredentialFinalization(candidate, retained_ownership=True, fence_error="fixture worker lost reply")
    monkeypatch.setattr(BoundedCredentialLifecycle, "finish", lost)
    write_control(node_home, refreshed_token="synthetic-interrupted")
    first = await adapter.run_attempt(context, factory_root=factory_root)
    assert first.owner_retained and (owner / "builder-current.json").exists()
    assert not (owner / "journal.jsonl").exists()
    monkeypatch.setattr(BoundedCredentialLifecycle, "finish", original)
    write_control(node_home)
    second = await adapter.run_attempt(replace(context, session_id="redelivered"), factory_root=factory_root)
    assert second.termination == Termination.COMPLETED and not second.owner_retained
    assert [row["generation"] for row in journal(owner) if row["kind"] == "committed"] == [1, 2]
    assert json.loads((owner / "generations/2/auth.json").read_text())["tokens"]["refresh_token"] == "synthetic-interrupted"
    assert not (owner / "builder-current.json").exists()


async def test_unknown_spawn_cannot_release_owner_or_start_a_retry(
    bounded, adapter, factory_root, node_home, monkeypatch,
):
    from factory.workgraph.codex_credential import release_codex_owner
    from temporalio.exceptions import ApplicationError
    context, _, owner = bounded
    write_control(node_home)
    calls = []
    async def unknown(invocation):
        calls.append(invocation)
        raise OSError("unknown spawn outcome")
    monkeypatch.setattr(adapter._backend, "launch", unknown)
    first = await adapter.run_attempt(context, factory_root=factory_root)
    assert first.owner_retained
    with pytest.raises(ApplicationError, match="unsettled"):
        await release_codex_owner(context.codex_owner)
    roots = CredentialOwnerRoots(owner.parent.parent, context.codex_owner.lease.host_id,
                                 context.codex_owner.operator_uid)
    with pytest.raises(ValueError, match="unsettled"):
        await roots.release(context.codex_owner.lease, owner_directory=owner)
    second = await adapter.run_attempt(replace(context, session_id="retry"), factory_root=factory_root)
    assert second.owner_retained and len(calls) == 1
    assert (owner / "active-lease.json").exists()


async def test_finalization_io_failure_retains_candidate_and_lease(
    bounded, adapter, factory_root, node_home, monkeypatch,
):
    from factory.workgraph.codex_credential import CodexCredentialOwner
    context, _, owner = bounded
    async def fail(*args, **kwargs):
        raise OSError("fixture full disk")
    monkeypatch.setattr(CodexCredentialOwner, "finalize_intent", fail)
    write_control(node_home, refreshed_token="synthetic-retained")
    result = await adapter.run_attempt(context, factory_root=factory_root)
    assert result.owner_retained
    assert (owner / "builder-current.json").exists() and (owner / "active-lease.json").exists()
    assert json.loads((node_home / ".codex/auth.json").read_text())["tokens"]["refresh_token"] == "synthetic-retained"


def test_old_delivery_does_not_clear_a_new_delivery_pid(tmp_path):
    from factory.workgraph.adapter import _clear_pid_file
    path = tmp_path / "node.pid"
    path.write_text("12345")
    _clear_pid_file(path, expected_pgid=12344)
    assert path.read_text() == "12345"
    _clear_pid_file(path, expected_pgid=12345)
    assert not path.exists()


async def test_typed_provider_rejection_quarantines_without_new_generation(
    bounded, adapter, factory_root, node_home,
):
    from tests.stub_codex import REFUSAL_MARKER
    context, _, owner = bounded
    events = [{"type": "thread.started", "thread_id": "fixture-thread"},
              {"type": "turn.started"}, {"type": "error", "message": REFUSAL_MARKER},
              {"type": "turn.failed", "error": {"message": REFUSAL_MARKER}}]
    write_control(node_home, exit_code=1, refreshed_token="synthetic-rejected",
                  stdout="\n".join(json.dumps(event) for event in events))
    result = await adapter.run_attempt(context, factory_root=factory_root)
    assert result.owner_retained
    assert [row["kind"] for row in journal(owner)] == ["intent", "quarantined"]
    assert not (owner / "generations").exists()
    assert (owner / "active-lease.json").exists()


async def test_replaying_commit_before_launch_record_cleanup_does_not_double_commit(
    bounded, adapter, factory_root, node_home, monkeypatch,
):
    from factory.workgraph.builder_credentials import BoundedCredentialLifecycle
    context, _, owner = bounded
    original = Path.unlink
    def crash_before_cleanup(path, *args, **kwargs):
        if path == owner / "builder-current.json":
            raise OSError("fixture interrupted after journal commit")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "unlink", crash_before_cleanup)
    write_control(node_home, refreshed_token="synthetic-committed")
    assert (await adapter.run_attempt(context, factory_root=factory_root)).owner_retained
    assert [row["kind"] for row in journal(owner)] == ["intent", "committed"]
    monkeypatch.setattr(Path, "unlink", original)
    write_control(node_home)
    result = await adapter.run_attempt(replace(context, session_id="after-crash"), factory_root=factory_root)
    assert not result.owner_retained
    assert [row["kind"] for row in journal(owner)] == ["intent", "committed", "intent", "committed"]


async def test_live_prior_writer_dies_before_recovery_reads_its_candidate(
    bounded, adapter, factory_root, node_home, monkeypatch,
):
    import sys
    from factory.workgraph.builder_credentials import BoundedCredentialLifecycle
    from factory.workgraph.builder_allowance import reserve_launch
    from factory.workgraph.codex_credential import CodexCredentialOwner
    from tests.test_155_us3_codex_subscription import FAKE_AUTH_JSON
    context, _, owner = bounded
    candidate = node_home / ".codex/auth.json"
    candidate.parent.mkdir(parents=True)
    payload = json.loads(json.dumps(FAKE_AUTH_JSON))
    payload["tokens"]["refresh_token"] = "synthetic-prior-writer"
    candidate.write_text(json.dumps(payload))
    lifecycle = BoundedCredentialLifecycle(factory_root, context, candidate)
    reserve_launch(factory_root, context)
    lifecycle.arm()
    process = await asyncio.create_subprocess_exec(sys.executable, "-c", "import time; time.sleep(30)",
                                                   start_new_session=True)
    pids = pid_file(factory_root, context.epic_id, context.node_id)
    lifecycle.spawned(process.pid, pids)
    original = CodexCredentialOwner.finalize_intent
    async def fenced(self, *args, **kwargs):
        assert not _group_alive(process.pid), "candidate read while prior writer lives"
        return await original(self, *args, **kwargs)
    monkeypatch.setattr(CodexCredentialOwner, "finalize_intent", fenced)
    try:
        write_control(node_home)
        result = await adapter.run_attempt(replace(context, session_id="retry-after-worker-death"), factory_root=factory_root)
        assert result.termination == Termination.COMPLETED and not result.owner_retained
        assert json.loads((owner / "generations/2/auth.json").read_text())["tokens"]["refresh_token"] == "synthetic-prior-writer"
    finally:
        if process.returncode is None:
            process.kill()
        await process.wait()


@pytest.mark.parametrize("interleave", [False, True])
async def test_late_finalizer_preserves_a_new_delivery_marker(
    bounded, factory_root, node_home, monkeypatch, interleave,
):
    """Interleave two workers at the real journal/launch-cleanup boundary."""
    from factory.workgraph.builder_credentials import BoundedCredentialLifecycle
    from factory.workgraph.builder_allowance import reserve_launch, read_allowance
    from factory.workgraph.codex_credential import CodexCredentialOwner, CredentialCandidate
    from tests.test_155_us3_codex_subscription import FAKE_AUTH_JSON
    context, _, owner = bounded
    candidate = node_home / ".codex/auth.json"
    candidate.parent.mkdir(parents=True)
    candidate.write_text(json.dumps(FAKE_AUTH_JSON))
    first = BoundedCredentialLifecycle(factory_root, context, candidate)
    reserve_launch(factory_root, context)
    first.arm()
    previous = first._current()
    second_context = replace(context, session_id="concurrent-redelivery")
    second = BoundedCredentialLifecycle(factory_root, second_context, candidate)
    original = CodexCredentialOwner.finalize_intent
    interleaved = False

    async def committed_then_new_delivery(self, *args, **kwargs):
        nonlocal interleaved
        result = await original(self, *args, **kwargs)
        if interleave and not interleaved:
            interleaved = True
            # Another worker replays the committed old journal intent before
            # the first worker resumes cleanup, then arms its own new launch.
            await second._finish(previous, termination="interrupted")
            reserve_launch(factory_root, second_context)
            second.arm()
            assert second._current()["intent"] != previous["intent"]
            assert second._current()["generation"] == 2
        return result

    monkeypatch.setattr(CodexCredentialOwner, "finalize_intent", committed_then_new_delivery)
    result = await first.finish(CredentialCandidate(candidate, 1), termination="completed")
    if interleave:
        assert (owner / "builder-current.json").exists(), "late completion erased the new delivery marker"
        assert second._current()["intent"] == second.intent
        assert result.retained_ownership
        assert len(read_allowance(factory_root, context.launch_allowance)["launches"]) == 2
    else:
        assert not (owner / "builder-current.json").exists()
        assert not result.retained_ownership
    assert [row["kind"] for row in journal(owner)] == ["intent", "committed"]
    assert (owner / "active-lease.json").exists()

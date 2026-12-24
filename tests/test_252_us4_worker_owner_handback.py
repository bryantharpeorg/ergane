"""The worker-declared owner gets every fenced Codex delivery back."""
import asyncio
from dataclasses import asdict, replace
import json
import os
from pathlib import Path

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from factory.usage.models import Termination
from factory.workgraph.adapter import pid_file
from factory.workgraph import builder_allowance as allowance
from tests.test_builder_launch_allowance import (
    bounded, scrub_credentials, adapter, attempt, codex_bin, factory_root,
    node_home, operator_home, worktree, worker_env,
)
from tests.test_builder_credential_lifecycle import journal, wait_for_child
from tests.stub_codex import RECORD_DIRNAME, write_control


@pytest.fixture
def declared(bounded):
    context, _, owner = bounded
    return replace(context, launch_allowance=None), context.launch_allowance, owner


@pytest.mark.parametrize("ending", ["completed", "timeout", "cancelled", "agent_error"])
async def test_rotated_credential_returns_after_every_fenced_ending(
    declared, adapter, factory_root, node_home, worktree, ending,
):
    context, token, owner = declared
    write_control(node_home, refreshed_token="synthetic-rotated",
                  sleep_s=10 if ending in {"timeout", "cancelled"} else 0,
                  exit_code=1 if ending == "agent_error" else 0)
    if ending == "timeout":
        context = replace(context, timeout_s=1)
    task = asyncio.create_task(adapter.run_attempt(context, factory_root=factory_root,
                                                 heartbeat_interval_s=.01))
    if ending == "cancelled":
        await wait_for_child(worktree)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        result = await task
        assert result.termination == Termination(ending)
        assert result.owner_retained is False
    generations = sorted(path.name for path in (owner / "generations").glob("*"))
    print(f"handback: journal_exists={(owner / 'journal.jsonl').exists()} generations={generations}")
    assert (owner / "journal.jsonl").exists(), "no journal.jsonl: owner handback did not run"
    assert [row["kind"] for row in journal(owner)] == ["intent", "committed"]
    assert json.loads((owner / "generations/1/auth.json").read_text())["tokens"]["refresh_token"] == "synthetic-rotated"
    assert json.loads((owner / "active-lease.json").read_text()) == asdict(context.codex_owner.lease)
    assert not pid_file(factory_root, context.epic_id, context.node_id).exists()
    assert allowance.read_allowance(factory_root, token)["launches"] == []


async def test_owner_intent_is_durable_before_child_spawn(
    declared, adapter, factory_root, node_home, monkeypatch,
):
    context, token, owner = declared
    launch = adapter._backend.launch
    calls = []

    async def observed(invocation):
        intent = json.loads((owner / "builder-current.json").read_text())
        assert intent["lease"] == asdict(context.codex_owner.lease)
        assert intent["generation"] == 1 and intent["pgid"] is None
        assert allowance.read_allowance(factory_root, token)["launches"] == []
        calls.append(intent["intent"])
        return await launch(invocation)

    monkeypatch.setattr(adapter._backend, "launch", observed)
    write_control(node_home)
    result = await adapter.run_attempt(context, factory_root=factory_root)
    assert result.termination == Termination.COMPLETED and not result.owner_retained
    assert calls == [journal(owner)[0]["intent_id"]]


async def test_redelivery_seeds_from_committed_refresh_and_preserves_bootstrap(
    declared, adapter, factory_root, node_home,
):
    context, token, owner = declared
    source = Path(os.environ["ERGANE_CODEX_BOOTSTRAP_SOURCE"])
    bootstrap = source.read_bytes()
    write_control(node_home, refreshed_token="synthetic-newest")
    await adapter.run_attempt(context, factory_root=factory_root)
    write_control(node_home)
    result = await adapter.run_attempt(replace(context, session_id="second-delivery"),
                                       factory_root=factory_root)
    assert result.termination == Termination.COMPLETED and not result.owner_retained
    assert [row["generation"] for row in journal(owner) if row["kind"] == "committed"] == [1, 2]
    assert json.loads((owner / "generations/2/auth.json").read_text())["tokens"]["refresh_token"] == "synthetic-newest"
    assert source.read_bytes() == bootstrap
    assert json.loads((owner / "active-lease.json").read_text()) == asdict(context.codex_owner.lease)
    assert allowance.read_allowance(factory_root, token)["launches"] == []


@pytest.mark.parametrize("uncertainty", ["provider-rejection", "unproved-fence"])
async def test_uncertain_delivery_retains_owner_without_committing(
    declared, adapter, factory_root, node_home, monkeypatch, uncertainty,
):
    from factory.workgraph.adapter import SharedAttemptPolicy
    from tests.stub_codex import REFUSAL_MARKER
    context, token, owner = declared
    if uncertainty == "provider-rejection":
        events = [{"type": "thread.started", "thread_id": "fixture-thread"},
                  {"type": "turn.started"}, {"type": "error", "message": REFUSAL_MARKER},
                  {"type": "turn.failed", "error": {"message": REFUSAL_MARKER}}]
        write_control(node_home, exit_code=1, refreshed_token="synthetic-rejected",
                      stdout="\n".join(json.dumps(event) for event in events))
    else:
        async def unproved(self, pgid):
            return False
        monkeypatch.setattr(SharedAttemptPolicy, "_prove_group_dead", unproved)
        write_control(node_home, refreshed_token="synthetic-unfenced")
    result = await adapter.run_attempt(context, factory_root=factory_root)
    assert result.owner_retained is True
    assert not (owner / "generations").exists()
    assert json.loads((owner / "active-lease.json").read_text()) == asdict(context.codex_owner.lease)
    if uncertainty == "provider-rejection":
        assert [row["kind"] for row in journal(owner)] == ["intent", "quarantined"]
    else:
        assert not (owner / "journal.jsonl").exists()
    assert allowance.read_allowance(factory_root, token)["launches"] == []


@pytest.mark.parametrize("fault", [
    "stale-lease", "absent-declaration", "half-declaration", "missing-manifest",
    "gateway", "claude-subscription",
])
async def test_binding_refuses_before_readiness_discovery_or_child(
    declared, adapter, factory_root, monkeypatch, fault,
):
    from factory.activities import agent_activities
    from factory.workgraph.adapter import AdapterError
    context, token, owner = declared
    context = replace(context, readiness_requirements={})
    if fault == "stale-lease":
        context = replace(context, codex_owner=replace(context.codex_owner,
                          lease=replace(context.codex_owner.lease, lease_id="other")))
    elif fault == "absent-declaration":
        monkeypatch.delenv("ERGANE_CODEX_OWNER_PATH")
        monkeypatch.delenv("ERGANE_CODEX_BOOTSTRAP_SOURCE")
    elif fault == "half-declaration":
        monkeypatch.delenv("ERGANE_CODEX_BOOTSTRAP_SOURCE")
    elif fault == "missing-manifest":
        (owner / "owner-manifest.json").unlink()
    elif fault == "gateway":
        context = replace(context, route="gateway")
    else:
        context = replace(context, agent="claude", route="subscription")

    def never(*args, **kwargs):
        pytest.fail("invalid ownership reached readiness, credential discovery or child")
    monkeypatch.setattr(agent_activities, "factory_root", lambda: factory_root)
    monkeypatch.setattr(agent_activities.worker_readiness, "check_builder_requirements", never)
    monkeypatch.setattr(agent_activities, "adapter_for", never)
    monkeypatch.setattr(adapter, "_credential", never)
    monkeypatch.setattr(adapter._backend, "launch", never)
    with pytest.raises(ApplicationError, match="owner changed before readiness") as error:
        await ActivityEnvironment().run(agent_activities.run_agent_attempt, context)
    assert error.value.non_retryable
    assert error.value.type == agent_activities.BUILDER_READINESS_REFUSAL
    with pytest.raises(AdapterError, match="does not own its declared credential"):
        await adapter.run_attempt(context, factory_root=factory_root)
    assert not (owner / "journal.jsonl").exists()
    assert (owner / "active-lease.json").exists()
    assert allowance.read_allowance(factory_root, token)["launches"] == []


async def test_no_owner_declared_refuses_the_launch(
    declared, adapter, factory_root, node_home, operator_home, worktree, monkeypatch,
):
    """252 kept a launch on the operator's own login here, as a known gap. D-137
    closed it: with no declaration there is no credential, and nothing starts."""
    from factory.workgraph.adapter import AdapterError
    context, token, owner = declared
    assert (operator_home / ".codex" / "auth.json").is_file()
    monkeypatch.delenv("ERGANE_CODEX_OWNER_PATH")
    monkeypatch.delenv("ERGANE_CODEX_BOOTSTRAP_SOURCE")
    write_control(node_home, refreshed_token="synthetic-unowned")
    with pytest.raises(AdapterError, match="ERGANE_CODEX_OWNER_PATH.*ERGANE_CODEX_BOOTSTRAP_SOURCE"):
        await adapter.run_attempt(replace(context, codex_owner=None, owner_admission=None),
                                  factory_root=factory_root)
    assert not (worktree / RECORD_DIRNAME).exists()
    assert not (node_home / ".codex" / "auth.json").exists()
    assert not (owner / "journal.jsonl").exists()
    assert not (owner / "generations").exists()
    assert allowance.read_allowance(factory_root, token)["launches"] == []


@pytest.mark.parametrize("declaration", [
    "admitted", "fresh", "absent", "owner-only", "source-only", "mismatch",
    "nonempty-policy", "relative-owner", "relative-source", "aliased-owner",
])
async def test_worker_resolver_is_read_only(declared, monkeypatch, declaration):
    from factory.workgraph.codex_credential import CodexOwnerDeclaration
    from factory.worker import ACTIVITIES
    context, token, owner = declared
    source = os.environ["ERGANE_CODEX_BOOTSTRAP_SOURCE"]
    manifest_path = owner / "owner-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["generation"] = 7
    manifest_path.write_text(json.dumps(manifest))
    expected = CodexOwnerDeclaration(owner.name, source, owner.parent.name,
                                    str(owner.parent.parent), os.getuid(), 7)
    request = allowance.AllowanceOwnerRequest(target_repo=context.target_repo)
    if declaration == "fresh":
        fresh = owner.parent.parent / "new-host" / "new-owner"
        monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(fresh))
        expected = replace(expected, owner_id="new-owner", host_id="new-host", generation=1)
    elif declaration in {"absent", "owner-only", "source-only"}:
        if declaration != "owner-only":
            monkeypatch.delenv("ERGANE_CODEX_OWNER_PATH")
        if declaration != "source-only":
            monkeypatch.delenv("ERGANE_CODEX_BOOTSTRAP_SOURCE")
        expected = None
    elif declaration == "mismatch":
        manifest["owner_id"] = "another-owner"
        manifest_path.write_text(json.dumps(manifest))
    elif declaration == "nonempty-policy":
        request = replace(request, policy_digests=(token,))
    elif declaration == "relative-owner":
        monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", "relative/owner")
    elif declaration == "relative-source":
        monkeypatch.setenv("ERGANE_CODEX_BOOTSTRAP_SOURCE", "relative/auth.json")
    elif declaration == "aliased-owner":
        alias = owner.parent / "alias"
        alias.symlink_to(owner, target_is_directory=True)
        monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(alias))

    def files():
        return {str(path.relative_to(owner.parent.parent)): path.read_bytes()
                for path in owner.parent.parent.rglob("*") if path.is_file()}
    before = files()
    assert allowance.resolve_worker_codex_owner in ACTIVITIES
    if declaration in {"admitted", "fresh", "absent"}:
        assert await ActivityEnvironment().run(allowance.resolve_worker_codex_owner, request) == expected
        if declaration == "fresh":
            assert not fresh.exists()
    else:
        with pytest.raises(ApplicationError) as error:
            await ActivityEnvironment().run(allowance.resolve_worker_codex_owner, request)
        assert error.value.type == "GRAPH_INVALID"
        assert error.value.non_retryable
        if declaration in {"owner-only", "source-only"}:
            assert "ERGANE_CODEX_OWNER_PATH" in str(error.value.__cause__)
            assert "ERGANE_CODEX_BOOTSTRAP_SOURCE" in str(error.value.__cause__)
    assert files() == before

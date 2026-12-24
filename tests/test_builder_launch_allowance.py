"""A host-persistent allowance limits actual launches, not ladder ordinals."""

from concurrent.futures import ProcessPoolExecutor
import asyncio
from dataclasses import asdict, replace
import json
import os
from pathlib import Path

import pytest
from temporalio.converter import DataConverter
from temporalio.testing import ActivityEnvironment

from factory.config import ConfigError, _build_persona
from factory.workgraph import builder_allowance as allowance
from factory.workgraph.adapter import AdapterError
from factory.workgraph.models import AttemptContext
from factory.workgraph.codex_credential import (
    CredentialDeclaration, CredentialLease, CredentialOwnerAdmissionResult, CredentialOwnerRoots,
)
from tests.test_builder_reasoning_effort import declaration
from tests.test_155_us3_codex_subscription import (
    adapter, attempt, codex_bin, factory_root, node_home, operator_home,
    worktree, worker_env, _write_auth_json,
)
from tests.stub_codex import last_invocation, write_control
from factory.usage.models import Termination


@pytest.fixture(autouse=True)
def scrub_credentials(monkeypatch):
    for key in ("CODEX_HOME", "ERGANE_CODEX_BOOTSTRAP_SOURCE", "ERGANE_CODEX_OWNER_PATH"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def bounded(tmp_path, attempt, factory_root, monkeypatch, worktree, operator_home):
    source = _write_auth_json(operator_home)
    declaration = CredentialDeclaration("factory-test", source, 1)
    roots = CredentialOwnerRoots(tmp_path / "owner-state", "test-host", os.getuid())
    owner = roots.owner_directory(declaration)
    lease = asyncio.run(roots.admit(owner, declaration))
    monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(owner))
    monkeypatch.setenv("ERGANE_CODEX_BOOTSTRAP_SOURCE", str(source))
    context = attempt(model_alias="builder-model", reasoning_effort="xhigh", target_repo=str(worktree),
                      invocation_id="run:us1:implementer:launch:1", virtual_key="",
                      codex_owner=CredentialOwnerAdmissionResult(
                          lease=lease, owner_directory=str(owner), operator_uid=os.getuid()))
    policy = dict(version=1, trial_id="approved-test", target_repo=context.target_repo,
                  model_alias=context.model_alias, reasoning_effort="xhigh",
                  owner_directory=str(owner), owner_id="factory-test", host_id="test-host",
                  limit=3)
    token = allowance.initialize_allowance(factory_root, policy)
    return replace(context, launch_allowance=token), policy, owner


def _claim(root, payload):
    if payload.get("codex_owner") is not None:
        owner = payload["codex_owner"]
        payload = {**payload, "codex_owner": CredentialOwnerAdmissionResult(
            **{**owner, "lease": CredentialLease(**owner["lease"])})}
    try:
        return allowance.reserve_launch(Path(root), AttemptContext(**payload))
    except allowance.AllowanceRefused:
        return None


def test_exact_three_across_processes_nodes_and_deployments(bounded, factory_root):
    context, policy, _ = bounded
    payloads = [asdict(replace(context, node_id=f"us{i}", session_id=f"session-{i}",
                              invocation_id=f"run-{i}:launch:1")) for i in range(8)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_claim, [str(factory_root)] * len(payloads), payloads))
    assert sorted(result for result in results if result is not None) == [1, 2, 3]
    state = allowance.read_allowance(factory_root, context.launch_allowance)
    assert len(state["launches"]) == 3
    # Re-running initialization or loading from another process does not reset.
    assert allowance.initialize_allowance(factory_root, policy) == context.launch_allowance
    assert _claim(str(factory_root), asdict(replace(context, session_id="new-worker"))) is None


def test_delivery_retries_questions_and_recovery_spend_the_same_cap(bounded, factory_root):
    context, _, _ = bounded
    assert allowance.reserve_launch(factory_root, context) == 1
    with pytest.raises(allowance.AllowanceRefused, match="already reserved"):
        allowance.reserve_launch(factory_root, context)
    # The actual activity derives a new session for each redelivery.
    assert allowance.reserve_launch(factory_root, replace(context, session_id="redelivery")) == 2
    assert allowance.reserve_launch(factory_root, replace(
        context, invocation_id="run:us1:debugger:launch:2", session_id="recovery")) == 3
    with pytest.raises(allowance.AllowanceRefused, match="exhausted"):
        allowance.reserve_launch(factory_root, replace(context, session_id="question-restart"))


@pytest.mark.parametrize("change", [
    {"model_alias": "different"}, {"reasoning_effort": "high"}, {"route": "gateway"},
    {"agent": "claude-code"}, {"target_repo": "/not-the-approved-target"},
    {"invocation_id": ""}, {"session_id": ""},
])
def test_route_target_and_launch_identity_refuse_without_spending(bounded, factory_root, change):
    context, _, _ = bounded
    with pytest.raises(allowance.AllowanceRefused):
        allowance.reserve_launch(factory_root, replace(context, **change))
    assert allowance.read_allowance(factory_root, context.launch_allowance)["launches"] == []


@pytest.mark.parametrize("fault", ["missing", "corrupt", "symlink", "changed-policy", "duplicate-claims"])
def test_damaged_allowance_never_resets_or_authorizes(bounded, factory_root, tmp_path, fault):
    context, _, _ = bounded
    path = allowance.allowance_path(factory_root, context.launch_allowance)
    if fault == "missing":
        path.unlink()
    elif fault == "corrupt":
        path.write_text("{")
    elif fault == "symlink":
        original = path.read_bytes()
        path.unlink()
        elsewhere = tmp_path / "outside"
        elsewhere.write_bytes(original)
        path.symlink_to(elsewhere)
    else:
        value = json.loads(path.read_text())
        if fault == "changed-policy":
            value["policy"]["limit"] = 2
        else:
            allowance.reserve_launch(factory_root, context)
            value = json.loads(path.read_text())
            value["launches"] *= 2
        path.write_text(json.dumps(value))
    with pytest.raises(allowance.AllowanceRefused):
        allowance.reserve_launch(factory_root, context)


@pytest.mark.parametrize("fault", ["missing-env", "different-owner", "missing-lease", "wrong-lease"])
def test_dedicated_active_owner_is_required(bounded, factory_root, tmp_path, monkeypatch, fault):
    context, _, owner = bounded
    if fault == "missing-env":
        monkeypatch.delenv("ERGANE_CODEX_OWNER_PATH")
    elif fault == "different-owner":
        monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(tmp_path / "other"))
    elif fault == "missing-lease":
        (owner / "active-lease.json").unlink()
    else:
        (owner / "active-lease.json").write_text('{"owner_id":"other","host_id":"test-host","lease_id":"x"}')
    with pytest.raises(allowance.AllowanceRefused):
        allowance.reserve_launch(factory_root, context)
    assert allowance.read_allowance(factory_root, context.launch_allowance)["launches"] == []


@pytest.mark.parametrize("fault", ["other-lease", "missing-context", "other-path", "other-uid"])
def test_another_active_holder_does_not_authorize_this_attempt(bounded, factory_root, fault):
    context, _, _ = bounded
    owner = context.codex_owner
    if fault == "other-lease":
        owner = replace(owner, lease=replace(owner.lease, lease_id="another-holder"))
    elif fault == "missing-context":
        owner = None
    elif fault == "other-path":
        owner = replace(owner, owner_directory="/unrelated-owner")
    else:
        owner = replace(owner, operator_uid=owner.operator_uid + 1)
    with pytest.raises(allowance.AllowanceRefused, match="active credential lease"):
        allowance.reserve_launch(factory_root, replace(context, codex_owner=owner))
    assert allowance.read_allowance(factory_root, context.launch_allowance)["launches"] == []


@pytest.mark.parametrize("fault", ["source", "manifest", "root", "multiple-allowances", "target"])
def test_resolution_refuses_declaration_drift_without_new_owner(bounded, factory_root, monkeypatch, fault):
    context, _, owner = bounded
    request = allowance.AllowanceOwnerRequest((context.launch_allowance,), context.target_repo)
    if fault == "source":
        monkeypatch.setenv("ERGANE_CODEX_BOOTSTRAP_SOURCE", "/another-source.json")
    elif fault in {"manifest", "root"}:
        path = owner / "owner-manifest.json"
        value = json.loads(path.read_text())
        value["owner_id" if fault == "manifest" else "root_inode"] = "changed"
        path.write_text(json.dumps(value))
    elif fault == "multiple-allowances":
        request = replace(request, policy_digests=(context.launch_allowance, "b" * 64))
    else:
        request = replace(request, target_repo="/another-target")
    with pytest.raises(allowance.AllowanceRefused):
        allowance.resolve_owner(factory_root, request)
    assert allowance.read_allowance(factory_root, context.launch_allowance)["launches"] == []


@pytest.fixture
def fresh_host(bounded, tmp_path, factory_root, monkeypatch):
    """An allowance on a host where no attempt has run, so its owner has no directory."""
    from factory.activities import agent_activities
    context, policy, _ = bounded
    owner = tmp_path / "fresh-state" / "fresh-host" / "fresh-owner"
    policy = {**policy, "owner_directory": str(owner), "owner_id": "fresh-owner", "host_id": "fresh-host"}
    monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(owner))
    monkeypatch.setattr(agent_activities, "factory_root", lambda: factory_root)

    def request(**change):
        token = allowance.initialize_allowance(factory_root, {**policy, **change})
        return allowance.AllowanceOwnerRequest((token,), context.target_repo)
    return replace(context, codex_owner=None), owner, request


async def test_the_first_bounded_epic_on_a_fresh_host_starts(fresh_host, factory_root):
    """Only an admission writes the manifest, and none happens before the epic starts."""
    from factory.workgraph.codex_credential import CodexOwnerDeclaration
    context, owner, request = fresh_host
    asked = request()
    resolved = await ActivityEnvironment().run(allowance.resolve_allowance_owner, asked)
    source = os.environ["ERGANE_CODEX_BOOTSTRAP_SOURCE"]
    assert resolved == CodexOwnerDeclaration(
        "fresh-owner", source, "fresh-host", str(owner.parent.parent), os.getuid(), 1)
    assert not owner.parent.parent.exists(), "resolution only reads"

    # The launch check still wants the manifest, and the admission writes the one
    # that was promised above.
    context = replace(context, launch_allowance=asked.policy_digests[0])
    with pytest.raises((OSError, allowance.AllowanceRefused)):
        allowance.validate_owner_binding(factory_root, context)
    roots = CredentialOwnerRoots(Path(resolved.operator_state_root), resolved.host_id, resolved.operator_uid)
    lease = await roots.admit(owner, CredentialDeclaration(
        resolved.owner_id, Path(resolved.source_path), resolved.generation))
    context = replace(context, codex_owner=CredentialOwnerAdmissionResult(
        lease=lease, owner_directory=str(owner), operator_uid=os.getuid()))
    assert allowance.validate_owner_binding(factory_root, context) == resolved
    assert await ActivityEnvironment().run(allowance.resolve_allowance_owner, asked) == resolved


@pytest.mark.parametrize("change", [{"owner_id": "someone-else"}, {"host_id": "another-host"}])
async def test_a_fresh_host_still_refuses_an_owner_its_directory_does_not_name(fresh_host, change):
    """With no manifest to disagree, the directory is the only thing left to check."""
    from temporalio.exceptions import ApplicationError
    _, owner, request = fresh_host
    with pytest.raises(ApplicationError, match="owner resolution refused") as refused:
        await ActivityEnvironment().run(allowance.resolve_allowance_owner, request(**change))
    assert refused.value.type == "GRAPH_INVALID"
    assert not owner.parent.parent.exists()


@pytest.mark.parametrize("fault", ["manifest", "root"])
async def test_a_manifest_that_disagrees_refuses_at_dispatch(bounded, factory_root, monkeypatch, fault):
    from factory.activities import agent_activities
    from temporalio.exceptions import ApplicationError
    context, _, owner = bounded
    monkeypatch.setattr(agent_activities, "factory_root", lambda: factory_root)
    path = owner / "owner-manifest.json"
    value = json.loads(path.read_text())
    value["owner_id" if fault == "manifest" else "root_inode"] = "changed"
    path.write_text(json.dumps(value))
    request = allowance.AllowanceOwnerRequest((context.launch_allowance,), context.target_repo)
    with pytest.raises(ApplicationError, match="owner resolution refused"):
        await ActivityEnvironment().run(allowance.resolve_allowance_owner, request)


@pytest.mark.parametrize("missing", ["policy_digests", "target_repo", "both"])
async def test_partial_owner_payload_decodes_but_never_authorizes(
    bounded, factory_root, monkeypatch, missing,
):
    """Wire defaults preserve decoding, not permission to infer absent identity."""
    context, _, owner = bounded
    payload = {"policy_digests": [context.launch_allowance], "target_repo": context.target_repo}
    if missing == "both":
        payload.clear()
    else:
        payload.pop(missing)
    converter = DataConverter.default
    encoded = await converter.encode([payload])
    request = (await converter.decode(encoded, [allowance.AllowanceOwnerRequest]))[0]
    # Even if the worker happens to run inside the intended repository, an
    # absent target must not become Path("").resolve() and silently authorize.
    monkeypatch.chdir(context.target_repo)
    before = {path.name: path.read_bytes() for path in owner.iterdir() if path.is_file()}
    with pytest.raises(allowance.AllowanceRefused):
        allowance.resolve_owner(factory_root, request)
    assert {path.name: path.read_bytes() for path in owner.iterdir() if path.is_file()} == before
    assert allowance.read_allowance(factory_root, context.launch_allowance)["launches"] == []


async def test_real_activity_refuses_stale_lease_before_readiness_or_child(
    bounded, factory_root, monkeypatch,
):
    from factory.activities import agent_activities
    from temporalio.exceptions import ApplicationError
    context, _, _ = bounded
    context = replace(context, codex_owner=replace(context.codex_owner,
                      lease=replace(context.codex_owner.lease, lease_id="other")))
    monkeypatch.setattr(agent_activities, "factory_root", lambda: factory_root)
    def never(*args, **kwargs):
        pytest.fail("stale credential ownership reached readiness/adapter")
    monkeypatch.setattr(agent_activities.worker_readiness, "check_builder_requirements", never)
    monkeypatch.setattr(agent_activities, "adapter_for", never)
    with pytest.raises(ApplicationError, match="owner changed before readiness"):
        await ActivityEnvironment().run(agent_activities.run_agent_attempt, context)


async def test_direct_adapter_refuses_stale_lease_before_credential_discovery(
    bounded, factory_root, adapter, monkeypatch,
):
    context, _, _ = bounded
    def never(*args, **kwargs):
        pytest.fail("a stale owner was permitted to discover/copy credentials")
    monkeypatch.setattr(adapter, "_credential", never)
    with pytest.raises(AdapterError, match="does not own its declared credential"):
        await adapter.run_attempt(replace(context, codex_owner=None), factory_root=factory_root)


@pytest.mark.parametrize("value", ["", "../escape", True, 3, "a" * 63, "G" * 64])
def test_registry_refuses_invalid_allowance_ids(tmp_path, value):
    with pytest.raises(ConfigError, match="launch_allowance"):
        _build_persona(tmp_path / "personas.yaml", "implementer",
                       declaration(reasoning_effort="xhigh", launch_allowance=value))


@pytest.mark.parametrize("change", [{"route": "gateway"}, {"reasoning_effort": None},
                                    {"fallback": "another-model"}])
def test_allowance_cannot_be_attached_to_an_unbound_route(tmp_path, change):
    value = declaration(reasoning_effort="xhigh", launch_allowance="a" * 64)
    value.update(change)
    with pytest.raises(ConfigError):
        _build_persona(tmp_path / "personas.yaml", "implementer", value)


async def test_actual_child_fourth_launch_refused_after_transport(
    bounded, adapter, factory_root, node_home, operator_home, worktree, monkeypatch,
):
    context, _, owner = bounded
    _write_auth_json(operator_home)
    source = operator_home / ".codex" / "auth.json"
    monkeypatch.setenv("ERGANE_CODEX_BOOTSTRAP_SOURCE", str(source))
    write_control(node_home)
    converter = DataConverter.default
    for index in range(1, 5):
        current = replace(context, attempt=index, session_id=f"child-{index}",
                          invocation_id=f"run:us1:implementer:launch:{index}")
        [current] = await converter.decode(await converter.encode([current]), [AttemptContext])
        if index <= 3:
            assert (await adapter.run_attempt(current, factory_root=factory_root)).termination == Termination.COMPLETED
        else:
            before = last_invocation(worktree)
            with pytest.raises(AdapterError, match="allowance.*exhausted"):
                await adapter.run_attempt(current, factory_root=factory_root)
            assert last_invocation(worktree) == before
    assert len(allowance.read_allowance(factory_root, context.launch_allowance)["launches"]) == 3


def test_reserved_launch_is_not_refunded_on_downstream_failure(bounded, factory_root):
    context, _, _ = bounded
    allowance.reserve_launch(factory_root, context)
    # No release/refund path exists: failure or crash after reservation costs a
    # slot conservatively, so retrying cannot turn uncertainty into a fourth call.
    assert len(allowance.read_allowance(factory_root, context.launch_allowance)["launches"]) == 1


async def test_legacy_payload_does_not_invent_allowance(attempt):
    payload = asdict(attempt())
    payload.pop("launch_allowance", None)
    converter = DataConverter.default
    [context] = await converter.decode(await converter.encode([payload]), [AttemptContext])
    assert context.launch_allowance is None


async def test_real_activity_redelivery_uses_new_session_but_same_allowance(
    bounded, adapter, factory_root, node_home, operator_home, monkeypatch,
):
    from factory.activities import agent_activities
    from temporalio.exceptions import ApplicationError

    context, _, _ = bounded
    source = _write_auth_json(operator_home)
    monkeypatch.setenv("ERGANE_CODEX_BOOTSTRAP_SOURCE", str(source))
    write_control(node_home)
    monkeypatch.setattr(agent_activities, "adapter_for", lambda name: adapter)
    monkeypatch.setattr(agent_activities, "factory_root", lambda: factory_root)
    environment = ActivityEnvironment()
    for delivery in range(1, 5):
        environment.info = replace(environment.info, attempt=delivery)
        if delivery <= 3:
            assert (await environment.run(agent_activities.run_agent_attempt, context)).termination == Termination.COMPLETED
        else:
            with pytest.raises(ApplicationError, match="allowance exhausted"):
                await environment.run(agent_activities.run_agent_attempt, context)
    rows = allowance.read_allowance(factory_root, context.launch_allowance)["launches"]
    assert len({row["session_id"] for row in rows}) == 3
    assert {row["invocation_id"] for row in rows} == {context.invocation_id}


async def test_actual_backend_failure_keeps_reservation(
    bounded, adapter, factory_root, node_home, operator_home, monkeypatch,
):
    context, _, _ = bounded
    source = _write_auth_json(operator_home)
    monkeypatch.setenv("ERGANE_CODEX_BOOTSTRAP_SOURCE", str(source))
    write_control(node_home)
    async def fail_launch(invocation):
        raise OSError("reserved-but-no-process")
    monkeypatch.setattr(adapter._backend, "launch", fail_launch)
    result = await adapter.run_attempt(context, factory_root=factory_root)
    assert result.termination == Termination.PRE_AGENT_FAILURE
    assert result.owner_retained is True
    assert "spawn outcome uncertain" in result.detail
    assert len(allowance.read_allowance(factory_root, context.launch_allowance)["launches"]) == 1


@pytest.mark.parametrize("field,value", [("limit", True), ("limit", 0), ("limit", 4),
    ("target_repo", "relative"), ("reasoning_effort", "guess"), ("owner_id", ""),
    ("version", True), ("extra", "ignored")])
def test_policy_requires_closed_bounded_identity(bounded, factory_root, field, value):
    context, policy, _ = bounded
    with pytest.raises(allowance.AllowanceRefused):
        allowance.initialize_allowance(factory_root, {**policy, field: value})
    assert allowance.read_allowance(factory_root, context.launch_allowance)["launches"] == []

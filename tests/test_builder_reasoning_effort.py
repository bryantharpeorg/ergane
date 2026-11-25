"""An explicit builder effort survives resolution, transport and real launch."""

from dataclasses import asdict, replace
from types import SimpleNamespace
import os

import pytest
from temporalio import activity
from temporalio.converter import DataConverter
from temporalio.worker import Replayer, UnsandboxedWorkflowRunner

from factory.activities.agent_activities import _resolve_node
from factory.config import ConfigError, Persona, WriteScope, _build_persona
from factory.supervision import worker_readiness
from factory.verify.models import VerificationConfig
from factory.workgraph.adapter import AdapterError, CodexAdapter
from factory.workgraph.models import AttemptContext, ResolvedNode, WorkGraph, NodeState
from factory.workgraph.workflow import EpicWorkflow
from factory.workgraph import builder_allowance
from factory.workgraph.codex_credential import (
    CredentialDeclaration, CredentialOwnerRoots, admit_codex_owner, release_codex_owner,
)
from tests.test_interpreter import (
    ScriptedWorld, env, make_graph, make_node, one_node, passing, run_epic,
    conflict_snapshot, merged_snapshot, without_collision_rerun,
)
from tests.test_155_us3_codex_subscription import (
    adapter, attempt, codex_bin, factory_root, node_home, operator_home,
    worktree, worker_env, _write_auth_json,
)
from tests.stub_codex import last_invocation, write_control
from factory.usage.models import Termination


@pytest.fixture(autouse=True)
def isolated_credentials(monkeypatch):
    for name in ("CODEX_HOME", "ERGANE_CODEX_BOOTSTRAP_SOURCE", "ERGANE_CODEX_OWNER_PATH"):
        monkeypatch.delenv(name, raising=False)


def declaration(**changes):
    return dict(agent="codex", route="subscription", model="builder-model",
                fallback=None, timeout=3600, write_scope="worktree",
                needs_worktree=True, **changes)


@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "max"])
def test_explicit_codex_subscription_builder_effort_is_valid(effort, tmp_path):
    persona = _build_persona(tmp_path / "personas.yaml", "implementer",
                             declaration(reasoning_effort=effort))
    assert persona.reasoning_effort == effort


@pytest.mark.parametrize("effort", [True, 1, "", "extra high", "unknown", [], {}])
def test_invalid_effort_refuses_at_registry_boundary(effort, tmp_path):
    with pytest.raises(ConfigError, match="reasoning_effort"):
        _build_persona(tmp_path / "personas.yaml", "implementer",
                       declaration(reasoning_effort=effort))


# claude-code/subscription left this list under D-085: it now accepts Claude
# Code's own levels, pinned in tests/test_claude_builder_reasoning_effort.py.
@pytest.mark.parametrize("agent,route", [("codex", "gateway"),
                                        ("claude-code", "gateway")])
def test_effort_does_not_silently_change_an_unqualified_route(agent, route, tmp_path):
    entry = declaration(reasoning_effort="xhigh")
    entry.update(agent=agent, route=route)
    with pytest.raises(ConfigError, match="reasoning_effort"):
        _build_persona(tmp_path / "personas.yaml", "implementer", entry)


def persona(name="implementer", effort="xhigh"):
    return Persona(name=name, agent="codex", route="subscription",
                   model=f"{name}-model", fallback=None, timeout_s=3600,
                   write_scope=WriteScope.WORKTREE, needs_worktree=True,
                   reasoning_effort=effort, skills=())


async def test_frozen_node_and_rung_snapshots_keep_their_own_effort(monkeypatch):
    selected = replace(persona(), launch_allowance="a" * 64)
    node = make_node("us1", "US1")
    resolved = _resolve_node(node, selected)
    assert resolved.reasoning_effort == "xhigh"
    assert resolved.launch_allowance == "a" * 64
    # Node effort must come from the authoritative activity resolution, not a
    # later read of even the same persona. Rungs use their own frozen entry.
    registry = {"implementer": replace(selected, reasoning_effort="low", launch_allowance="b" * 64),
                "debugger": persona("debugger", "high"),
                "closer": persona("closer", "medium")}

    async def resolved_activity(*args, **kwargs):
        return [resolved]

    monkeypatch.setattr("factory.workgraph.workflow.workflow.execute_activity", resolved_activity)
    monkeypatch.setattr(EpicWorkflow, "_read_registry", lambda self: registry)
    flow = EpicWorkflow()
    await flow._resolve(make_graph([node]), VerificationConfig(promotion_persona="closer"))
    registry["debugger"] = replace(registry["debugger"], reasoning_effort="low")
    assert {name: item.reasoning_effort for name, item in flow._personas.items()} == {
        "implementer": "xhigh", "debugger": "high", "closer": "medium"}
    assert flow._personas["implementer"].launch_allowance == "a" * 64


async def test_actual_subscription_child_receives_exact_effort(
    adapter, attempt, worktree, factory_root, node_home, operator_home,
):
    _write_auth_json(operator_home)
    write_control(node_home)
    context = attempt(reasoning_effort="xhigh", virtual_key="")
    converter = DataConverter.default
    [transported] = await converter.decode(await converter.encode([context]), [AttemptContext])
    result = await adapter.run_attempt(transported, factory_root=factory_root)
    assert result.termination == Termination.COMPLETED
    argv = last_invocation(worktree)["argv"]
    assert argv.count("-c") == 1
    assert argv[argv.index("-c") + 1] == 'model_reasoning_effort="xhigh"'
    assert argv[argv.index("--model") + 1] == context.model_alias
    assert argv[-1] == "-"


async def test_legacy_payload_has_no_invented_effort(attempt):
    payload = asdict(attempt())
    payload.pop("reasoning_effort", None)
    converter = DataConverter.default
    [context] = await converter.decode(await converter.encode([payload]), [AttemptContext])
    assert context.reasoning_effort is None
    assert not any("reasoning_effort" in arg for arg in CodexAdapter()._argv(context))


async def test_old_resolution_payload_preserves_absent_effort():
    resolved = _resolve_node(make_node("us1", "US1"), persona())
    payload = asdict(resolved)
    del payload["reasoning_effort"]
    converter = DataConverter.default
    [legacy] = await converter.decode(await converter.encode([payload]), [ResolvedNode])
    assert legacy.reasoning_effort is None
    assert legacy.node == resolved.node
    assert legacy.model_alias == resolved.model_alias


@pytest.mark.parametrize("change", [{"route": "gateway"}, {"reasoning_effort": "guess"},
                                    {"reasoning_effort": True}])
def test_invalid_direct_attempt_cannot_bypass_registry_validation(attempt, change):
    context = attempt(reasoning_effort="xhigh")
    with pytest.raises(AdapterError, match="reasoning effort"):
        CodexAdapter()._argv(replace(context, **change))


def test_builder_readiness_names_the_dispatched_effort(attempt):
    context = attempt(reasoning_effort="xhigh", invocation_id="test-invocation",
                      owner_admission=("owned", "admitted"))
    requirements = {
        "schema_version": 1, "policy_version": "builder-readiness-v1",
        "config_fingerprint": "a" * 64, "standards_fingerprint": "b" * 64,
        "standards": "", "required_tools": ("codex",),
        "runners": {context.node_id: "codex"}, "diff_bound": 100,
    }
    receipt = worker_readiness.check_builder_requirements(
        requirements, context,
        boot=SimpleNamespace(observed_host_id="test-host", boot_identity="test-boot",
                             deployment_identity="test-deployment"),
        observed=worker_readiness.ObservedBuilderHost(
            config_fingerprint="a" * 64, executable_identities={"codex": "present"}),
        owner_state=("owned", "admitted"), delivery_id="test-delivery",
    )
    assert receipt.runner.reasoning_effort == "xhigh"
    assert receipt.runner.model == context.model_alias
    assert receipt.runner.route == "subscription"
    assert next(item for item in receipt.checks if item.check_id == "owner-admission").status == "satisfied"


@pytest.mark.parametrize("recovery", [False, True])
@pytest.mark.parametrize("bounded_allowance", [False, True])
async def test_real_workflow_dispatch_and_conflict_recovery_keep_selected_effort(
    env, monkeypatch, recovery, bounded_allowance, tmp_path, request, owner_fault=False,
):
    """FR-017 keeps this debugger route for histories without collision-rerun-v1."""
    if recovery:
        request.getfixturevalue("without_collision_rerun")
    registry = {"implementer": persona(), "debugger": persona("debugger", "high")}
    graph = one_node()
    owner = None
    if bounded_allowance:
        root = tmp_path / "factory"
        target = tmp_path / "target"
        target.mkdir()
        graph = replace(graph, target_repo=str(target))
        declaration = CredentialDeclaration("factory-test", tmp_path / "synthetic-auth.json", 1)
        roots = CredentialOwnerRoots(tmp_path / "owner-state", "test-host", os.getuid())
        owner = roots.owner_directory(declaration)
        initial = await roots.admit(owner, declaration)
        await roots.release(initial, owner_directory=owner)
        monkeypatch.setenv("ERGANE_CODEX_OWNER_PATH", str(owner))
        monkeypatch.setenv("ERGANE_CODEX_BOOTSTRAP_SOURCE", str(declaration.source_path))
        monkeypatch.setattr("factory.activities.agent_activities.factory_root", lambda: root)
        token = builder_allowance.initialize_allowance(root, dict(
            version=1, trial_id="workflow-test", target_repo=str(target), model_alias="implementer-model",
            reasoning_effort="xhigh", owner_directory=str(owner), owner_id="factory-test",
            host_id="test-host", limit=3))
        registry = {name: replace(value, launch_allowance=token)
                    for name, value in registry.items()}
    monkeypatch.setattr(EpicWorkflow, "_read_registry", lambda self: registry)
    script = ScriptedWorld({"us1": [passing(), passing()] if recovery else [passing()]},
                           client=env.client)

    @activity.defn(name="resolve_graph")
    async def resolve_with_effort(graph: WorkGraph) -> list[ResolvedNode]:
        script._log("resolve_graph")
        script.graphs.append(graph)
        return [_resolve_node(node, registry[node.persona]) for node in graph.nodes]

    activities = [fn for fn in script.activities() if fn.__name__ != "resolve_graph"]
    if bounded_allowance:
        activities.extend([builder_allowance.resolve_allowance_owner, admit_codex_owner, release_codex_owner])
    if owner_fault:
        original_attempt = next(fn for fn in activities if fn.__name__ == "run_agent_attempt")
        @activity.defn(name="run_agent_attempt")
        async def retained_attempt(context: AttemptContext):
            result = await original_attempt(context)
            return replace(result, owner_retained=True) if context.attempt == (2 if recovery else 1) else result
        activities = [fn for fn in activities if fn.__name__ != "run_agent_attempt"] + [retained_attempt]
    monkeypatch.setattr(script, "activities", lambda: [*activities, resolve_with_effort])
    if recovery:
        script.script_landing("us1", conflict_snapshot(), merged_snapshot())
        script.script_sync("us1", clean=False, base_ref="c0ffee",
                           conflicted_files=("src/calc.py",))

    status = await run_epic(env, script, graph=graph)
    assert status.nodes["us1"].state == (NodeState.KILLED if owner_fault else NodeState.MERGED)
    if owner_fault:
        assert "owner and worktree retained" in status.nodes["us1"].terminal_reason
        assert not script.removals
        assert script.calls.count("run_gates") == (1 if recovery else 0)
    expected = [("implementer-model", "xhigh")]
    if recovery:
        expected.append(("debugger-model", "high"))
    assert [(ctx.model_alias, ctx.reasoning_effort) for ctx in script.attempts] == expected
    for context in script.attempts:
        argv = CodexAdapter()._argv(context)
        assert f'model_reasoning_effort="{context.reasoning_effort}"' in argv
        assert context.launch_allowance == (token if bounded_allowance else None)
        if bounded_allowance:
            assert context.invocation_id.endswith(f"launch:{context.attempt}")
            assert context.codex_owner.lease is not None
            assert context.codex_owner.owner_directory == str(owner)
            assert context.owner_admission == ("owned", "admitted")
    if owner is not None:
        assert (owner / "active-lease.json").exists() is owner_fault
    before = len(script.attempts)
    await Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner()).replay_workflow(
        await script.handle.fetch_history())
    assert len(script.attempts) == before


@pytest.mark.parametrize("recovery", [False, True])
async def test_unsettled_bounded_owner_stops_before_further_verification(env, monkeypatch, tmp_path, recovery, request):
    """FR-017 keeps this debugger route for histories without collision-rerun-v1."""
    await test_real_workflow_dispatch_and_conflict_recovery_keep_selected_effort(
        env, monkeypatch, recovery, True, tmp_path, request, owner_fault=True)

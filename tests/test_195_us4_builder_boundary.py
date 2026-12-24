from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from temporalio import activity
from temporalio.exceptions import ApplicationError
from temporalio.worker import Replayer

import factory.cli.nouns.build as build_module
from factory.activities import roadmap_activities
from factory.activities.agent_activities import (
    BUILDER_READINESS_REFUSAL,
    run_agent_attempt,
)
from factory.verify.models import EscalationChoice
from factory.workgraph import workflow as workflow_module
from factory.workgraph.workflow import READINESS_REFUSAL_PAGES, EpicWorkflow
from factory.workgraph.models import EpicState, NodeState
from tests.test_interpreter import (
    AttemptContext,
    ScriptedWorld,
    env,
    make_graph,
    make_node,
    passing,
    run_epic,
    start_epic,
    wait_for_status,
)
from factory.usage.models import Termination
from factory.workgraph.models import AdapterResult
from factory.supervision import worker_readiness
from factory.workgraph.preflight import prompt_assembly_preflight
from tests.test_198_us2_refinement_record import (
    _checked,
    _FakeProxyClient,
    _pair,
    _write_record,
)


def _empty_aliases(*_args: Any, **_kwargs: Any):
    async def run(*_args: Any, **_kwargs: Any):
        return []
    return run()


def _patch_build(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(build_module, "engine_skew_findings", lambda: [])
    monkeypatch.setattr(build_module, "_preflight_factory_root", lambda: tmp_path)
    monkeypatch.setattr(build_module, "landing_readiness_preflight", lambda graph, root: [])
    monkeypatch.setattr(build_module, "check_aliases", _empty_aliases)
    monkeypatch.setattr(build_module, "_open_preflight_client", _FakeProxyClient)


def _patch_roadmap(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(roadmap_activities, "_preflight_factory_root", lambda: tmp_path)
    monkeypatch.setattr(roadmap_activities, "_preflight_registry", lambda: {})
    monkeypatch.setattr(roadmap_activities, "_preflight_client", lambda url: _FakeProxyClient())
    monkeypatch.setattr(roadmap_activities, "landing_readiness_preflight", lambda graph, root: [])
    monkeypatch.setattr(roadmap_activities, "check_aliases", _empty_aliases)


def _qualify_target(target: Path) -> None:
    manifest = target / "ergane.yaml"
    manifest.write_text(
        "version: 1\n"
        "runtime: bwrap\n"
        "standards: docs/decisions.md\n"
        "gates:\n  test: 'uv run pytest'\n",
        encoding="utf-8",
    )


def test_both_paths_preflight_the_same_198_records(tmp_path, monkeypatch) -> None:
    target, specs_root, spec_dir, graph, _ = _checked(tmp_path)
    _write_record(spec_dir, _pair())
    request = SimpleNamespace(
        graph=graph,
        specs_root=str(specs_root),
        spec_dir=spec_dir.name,
        proxy_url="",
    )

    _patch_build(monkeypatch, tmp_path)
    _patch_roadmap(monkeypatch, tmp_path)

    assert asyncio.run(build_module._run_preflight(graph)) == []
    assert asyncio.run(roadmap_activities.preflight_spec(request)) == []

    _write_record(
        spec_dir,
        _pair(),
    )
    record = (spec_dir / "plan.md").read_text(encoding="utf-8")
    (spec_dir / "plan.md").write_text(record.replace("reviewed_revision: HEAD", "reviewed_revision: CHANGED"), encoding="utf-8")
    direct = asyncio.run(build_module._run_preflight(graph))
    roadmap = asyncio.run(roadmap_activities.preflight_spec(request))

    assert [finding.check for finding in direct] == ["refinement-record"]
    assert [finding.check for finding in roadmap] == ["refinement-record"]
    assert [finding.detail for finding in direct] == [finding.detail for finding in roadmap]


def test_new_execution_freezes_the_same_requirements_from_target_state(tmp_path) -> None:
    target, _specs_root, _spec_dir, graph, _ = _checked(tmp_path)
    _qualify_target(target)

    direct = worker_readiness.freeze_builder_requirements(graph, diff_refusal_bytes=100)
    roadmap = worker_readiness.freeze_builder_requirements(graph, diff_refusal_bytes=100)

    assert direct == roadmap
    assert direct["schema_version"] == worker_readiness.BUILDER_REQUIREMENTS_VERSION
    assert direct["diff_bound"] == 100
    assert direct["config_fingerprint"]
    assert direct["standards_fingerprint"]
    assert direct["runners"] == {"us1": "codex", "us2": "codex"}


MANIFEST = """\
version: 2
runtime: bwrap
standards: docs/decisions.md
readiness: {required_tools: [codex]}
gates:
  test: 'uv run pytest'
"""


def _configuration(tmp_path: Path, edited: str, *, drop: str | None = None):
    """Freeze a dispatch, edit the target's manifest, and read the launch's check."""
    target, _specs_root, _spec_dir, graph, _ = _checked(tmp_path)
    manifest = target / "ergane.yaml"
    manifest.write_text(MANIFEST, encoding="utf-8")
    requirements = worker_readiness.freeze_builder_requirements(graph, diff_refusal_bytes=100)
    if drop is not None:
        del requirements[drop]
    manifest.write_text(edited, encoding="utf-8")
    context = _context(requirements)
    context.target_repo = str(target)
    receipt = worker_readiness.check_builder_requirements(
        requirements, context, boot=_boot(), owner_state=("free", "admitted"),
        delivery_id="delivery-1",
    )
    check, = [item for item in receipt.checks if item.check_id == "configuration"]
    return check


@pytest.mark.parametrize("edited", [
    pytest.param(MANIFEST.replace("uv run pytest", "uv run pytest -q"), id="a-gate-command"),
    pytest.param("# a comment\n" + MANIFEST, id="a-comment"),
    pytest.param(MANIFEST + "ladder: {max_attempts: 5}\n", id="a-dial"),
])
def test_a_manifest_edit_no_launch_reads_leaves_the_epic_running(tmp_path, edited) -> None:
    """The checkout an operator keeps current moves while its epics run. On
    2026-11-03 a linker flag for one gate killed a story that had not started."""
    check = _configuration(tmp_path, edited)

    assert check.status == "satisfied"
    assert check.reason == "manifest changed; launch settings unchanged"


@pytest.mark.parametrize("edited", [
    pytest.param(MANIFEST.replace("docs/decisions.md", "docs/architecture.md"), id="standards"),
    pytest.param(MANIFEST.replace("[codex]", "[codex, cargo]"), id="a-required-tool"),
    pytest.param(MANIFEST.replace("bwrap", "none"), id="a-runtime-nobody-can-start"),
    pytest.param(MANIFEST + "unheard_of: 1\n", id="a-key-this-worker-cannot-read"),
    pytest.param("gates: [", id="not-yaml"),
    pytest.param("", id="empty"),
])
def test_an_edit_a_launch_does_read_still_refuses_it(tmp_path, edited) -> None:
    check = _configuration(tmp_path, edited)

    assert (check.status, check.reason) == ("mismatch", "target manifest changed after dispatch")


def test_a_launch_whose_manifest_did_not_move_says_so(tmp_path) -> None:
    check = _configuration(tmp_path, MANIFEST)

    assert (check.status, check.reason) == ("satisfied", "target manifest matched dispatch")


def test_an_epic_dispatched_before_the_field_keeps_the_whole_file_comparison(tmp_path) -> None:
    edited = MANIFEST.replace("uv run pytest", "uv run pytest -q")

    check = _configuration(tmp_path, edited, drop="launch_fingerprint")

    assert check.status == "mismatch"


class _FakeAdapter:
    def __init__(self) -> None:
        self.calls = 0

    async def run_attempt(self, context, **_kwargs):
        self.calls += 1
        return AdapterResult(
            termination=Termination.COMPLETED,
            transcript_path=str(context.worktree_path),
        )


def _context(requirements: dict[str, Any] | None) -> SimpleNamespace:
    values = {
        "epic_id": "epic",
        "node_id": "us1",
        "attempt": 1,
        "prompt": "",
        "worktree_path": "/tmp/worktree",
        "home_path": "/tmp/home",
        "proxy_url": "http://proxy",
        "virtual_key": "sk-virtual",
        "model_alias": "model",
        "session_id": "session",
        "timeout_s": 1,
        "target_repo": "",
        "agent": "codex",
        "route": "gateway",
        "invocation_id": "invocation",
        "readiness_requirements": None,
        "owner_admission": None,
    }
    if requirements is not None:
        values["readiness_requirements"] = requirements
        values["owner_admission"] = ("free", "admitted")
    return SimpleNamespace(**values)


def _boot(host: str = "host-a", boot: str | None = "boot-a") -> SimpleNamespace:
    return SimpleNamespace(
        observed_host_id=host,
        boot_identity=boot,
        deployment_identity=f"deploy-{host}",
    )


def test_builder_activity_refuses_known_drift_before_adapter(tmp_path, monkeypatch) -> None:
    target, _specs_root, _spec_dir, graph, _ = _checked(tmp_path)
    _qualify_target(target)
    requirements = worker_readiness.freeze_builder_requirements(
        graph, diff_refusal_bytes=100
    )
    adapter = _FakeAdapter()
    receipts = tmp_path / "receipts"
    monkeypatch.setattr(worker_readiness, "worker_boot_provider", lambda: _boot())
    monkeypatch.setattr(
        worker_readiness,
        "persist_builder_receipt",
        lambda *_args: receipts.mkdir(parents=True, exist_ok=True) or receipts,
    )
    monkeypatch.setattr(
        "factory.activities.agent_activities.adapter_for", lambda _agent: adapter
    )
    monkeypatch.setattr(
        worker_readiness,
        "observed_builder_host",
            lambda _requirements, **_kwargs: SimpleNamespace(
            config_fingerprint="changed",
            executable_identities={},
        ),
    )

    context = _context(requirements)
    context.target_repo = str(target)
    with pytest.raises(Exception, match="builder readiness mismatch") as raised:
        asyncio.run(run_agent_attempt(context))

    assert getattr(raised.value, "type", "") == BUILDER_READINESS_REFUSAL
    assert "readiness mismatch" in str(raised.value)
    assert adapter.calls == 0
    assert receipts.exists()


def test_valid_host_reaches_the_selected_adapter_once(tmp_path, monkeypatch) -> None:
    target, _specs_root, _spec_dir, graph, _ = _checked(tmp_path)
    _qualify_target(target)
    requirements = worker_readiness.freeze_builder_requirements(
        graph, diff_refusal_bytes=100
    )
    adapter = _FakeAdapter()
    receipts = tmp_path / "receipts"
    monkeypatch.setattr(worker_readiness, "worker_boot_provider", lambda: _boot())
    monkeypatch.setattr(
        worker_readiness,
        "persist_builder_receipt",
        lambda _root, _receipt: receipts.mkdir(parents=True, exist_ok=True)
        or (receipts / f"{_receipt.receipt_id}.json").write_text("{}"),
    )
    monkeypatch.setattr(
        "factory.activities.agent_activities.adapter_for", lambda _agent: adapter
    )
    monkeypatch.setattr(
        worker_readiness,
        "observed_builder_host",
            lambda _requirements, **_kwargs: SimpleNamespace(
            config_fingerprint=requirements["config_fingerprint"],
            executable_identities={"codex": "present"},
        ),
    )

    context = _context(requirements)
    context.target_repo = str(target)
    result = asyncio.run(run_agent_attempt(context))

    assert adapter.calls == 1
    assert result.termination is Termination.COMPLETED
    assert list(receipts.glob("*.json"))


def test_legacy_attempt_keeps_today_adapter_behavior(tmp_path, monkeypatch) -> None:
    adapter = _FakeAdapter()
    monkeypatch.setattr(
        "factory.activities.agent_activities.adapter_for", lambda _agent: adapter
    )

    result = asyncio.run(run_agent_attempt(_context(None)))

    assert adapter.calls == 1
    assert result.termination is Termination.COMPLETED


def test_owner_drift_refuses_after_admission_snapshot(tmp_path, monkeypatch) -> None:
    adapter = _FakeAdapter()
    monkeypatch.setattr(worker_readiness, "worker_boot_provider", lambda: _boot())
    monkeypatch.setattr(worker_readiness, "persist_builder_receipt", lambda *_args: None)
    monkeypatch.setattr(
        "factory.activities.agent_activities.adapter_for", lambda _agent: adapter
    )
    monkeypatch.setattr(
        worker_readiness,
        "builder_owner_provider",
        lambda: ("owned", "admitted"),
    )
    monkeypatch.setattr(
        worker_readiness,
        "observed_builder_host",
        lambda _requirements, **_kwargs: SimpleNamespace(
            config_fingerprint="a" * 64,
            executable_identities={"codex": "present"},
        ),
    )

    requirements = {
        "schema_version": 1,
        "policy_version": "builder-readiness-v1",
        "config_fingerprint": "a" * 64,
        "standards_fingerprint": "b" * 64,
        "standards": "",
        "required_tools": ("codex",),
        "runners": {"us1": "codex"},
        "diff_bound": 100,
    }
    context = _context(requirements)
    context.owner_admission = None

    with pytest.raises(Exception, match="builder readiness mismatch"):
        asyncio.run(run_agent_attempt(context))

    assert adapter.calls == 0


def test_different_deliveries_each_observe_their_own_host(tmp_path) -> None:
    target, _specs_root, _spec_dir, graph, _ = _checked(tmp_path)
    _qualify_target(target)
    requirements = worker_readiness.freeze_builder_requirements(
        graph, diff_refusal_bytes=100
    )
    first = worker_readiness.check_builder_requirements(
        requirements,
        _context(requirements),
        boot=_boot("host-a"),
        observed=worker_readiness.ObservedBuilderHost(
            config_fingerprint=requirements["config_fingerprint"],
            executable_identities={"codex": "identity-a"},
        ),
        owner_state=("free", "admitted"),
        delivery_id="delivery-1",
    )
    second = worker_readiness.check_builder_requirements(
        requirements,
        _context(requirements),
        boot=_boot("host-b"),
        observed=worker_readiness.ObservedBuilderHost(
            config_fingerprint=requirements["config_fingerprint"],
            executable_identities={"codex": "identity-b"},
        ),
        owner_state=("free", "admitted"),
        delivery_id="delivery-2",
    )

    assert first.host.observed_host_id == "host-a"
    assert second.host.observed_host_id == "host-b"
    assert first.receipt_id != second.receipt_id
    assert all(check.status == "satisfied" for check in first.checks)
    assert all(check.status == "satisfied" for check in second.checks)


def test_missing_boot_evidence_refuses_without_adapter(tmp_path) -> None:
    requirements = {
        "schema_version": 1,
        "policy_version": "builder-readiness-v1",
        "config_fingerprint": "a" * 64,
        "standards_fingerprint": "b" * 64,
        "standards": "",
        "required_tools": ("codex",),
        "runners": {"us1": "codex"},
        "diff_bound": 100,
    }

    receipt = worker_readiness.check_builder_requirements(
        requirements,
        _context(requirements),
        boot=_boot(boot=None),
        observed=worker_readiness.ObservedBuilderHost(
            config_fingerprint=requirements["config_fingerprint"],
            executable_identities={"codex": "present"},
        ),
        owner_state=("free", "admitted"),
        delivery_id="delivery-1",
    )

    refusal = worker_readiness.builder_readiness_refusal(receipt)
    assert refusal is not None
    assert "boot identity is unavailable" in refusal


class ReadinessRefusingWorld(ScriptedWorld):
    """A real workflow caller whose builder boundary raises readiness refusal."""

    def activities(self) -> list[Any]:
        activities = [
            definition
            for definition in super().activities()
            if getattr(definition, "__name__", "") != "run_agent_attempt"
        ]
        script = self

        @activity.defn(name="run_agent_attempt")
        async def readiness_refuses(context: AttemptContext) -> None:
            script._log("run_agent_attempt", context.node_id)
            script.attempts.append(context)
            script._attempt = context.attempt
            assert context.readiness_requirements is not None
            raise ApplicationError(
                "builder readiness mismatch: configuration=changed",
                type=BUILDER_READINESS_REFUSAL,
                non_retryable=True,
            )

        activities.append(readiness_refuses)
        return activities


REQUIREMENTS = {
    "schema_version": 1,
    "policy_version": "builder-readiness-v1",
    "config_fingerprint": "a" * 64,
    "standards_fingerprint": "b" * 64,
    "standards": "",
    "required_tools": ("codex",),
    "runners": {"us1": "codex"},
    "diff_bound": 100,
}


async def _refused_epic(env, *, press="KILL", **kwargs):  # noqa: F811
    script = ReadinessRefusingWorld(
        {"us1": [passing()]}, client=env.client, delivered=True, press=press, **kwargs)
    status = await run_epic(
        env, script, graph=make_graph([make_node("us1", "US2")]),
        builder_requirements=REQUIREMENTS)
    return script, status


async def test_workflow_readiness_refusal_closes_brackets_without_attempt(
    env,  # noqa: F811  pytest fixture from the interpreter harness
) -> None:
    script, status = await _refused_epic(env)

    assert status.nodes["us1"].state == NodeState.KILLED
    assert "builder readiness refused" in status.nodes["us1"].terminal_reason
    assert len(script.attempts) == 1
    assert len(script.key_requests) == 1
    assert len(script.teardowns) == 1
    assert script.sequence("us1")[-3:] == [
        "salvage_worktree",
        "remove_worktree",
        "archive_and_clear_remote_branch",
    ]
    assert not [record for record in script.records if record.node_id == "us1"]


async def test_a_refused_launch_asks_once_what_to_do_with_the_story(env) -> None:  # noqa: F811
    """It ended KILLED with nobody told, and the epic then read COMPLETED."""
    script, status = await _refused_epic(env)

    page, = script.escalation_requests
    assert page.node_id == "us1"
    assert "configuration=changed" in page.history_summary
    assert "No agent was started" in page.history_summary
    # The launch would meet the same refusal, so no button promises another.
    assert EscalationChoice.RETRY not in page.choices
    assert status.nodes["us1"].state == NodeState.KILLED
    assert len(script.attempts) == 1
    # Nobody is using the key while the page waits, so it is closed first, once.
    order = script.sequence("us1")
    assert [step.split(":")[0] for step in order].count("teardown_attempt") == 1
    assert order.index("teardown_attempt:implementer") < order.index("send_escalation")
    await Replayer(workflows=[EpicWorkflow]).replay_workflow(await script.handle.fetch_history())


async def test_ending_the_epic_from_that_page_ends_it(env) -> None:  # noqa: F811
    _script, status = await _refused_epic(env, press="KILL_EPIC")

    assert status.epic_state == EpicState.KILLED


async def test_pausing_from_that_page_parks_the_story_and_the_epic(env) -> None:  # noqa: F811
    script = ReadinessRefusingWorld(
        {"us1": [passing()]}, client=env.client, delivered=True, press="PAUSE_EPIC")

    async with start_epic(env, script, graph=make_graph([make_node("us1", "US2")]),
                          builder_requirements=REQUIREMENTS) as handle:
        status = await wait_for_status(
            handle, lambda s: s.epic_state == EpicState.PAUSED, what="the pause")
        assert status.nodes["us1"].state not in (NodeState.KILLED, NodeState.FAILED)
        await handle.signal(EpicWorkflow.kill_epic)
        await handle.result()


async def test_a_history_from_before_the_page_still_replays(env, monkeypatch) -> None:  # noqa: F811
    with monkeypatch.context() as older:
        original = workflow_module.workflow.patched
        older.setattr(workflow_module.workflow, "patched",
                      lambda name: name != READINESS_REFUSAL_PAGES and original(name))
        script, status = await _refused_epic(env)
    assert status.nodes["us1"].state == NodeState.KILLED
    assert not script.escalation_requests
    history = await script.handle.fetch_history()

    await Replayer(workflows=[EpicWorkflow]).replay_workflow(history)

"""A ladder rung on another runner passes builder readiness.

Builder readiness freezes, at dispatch, the runner each node's persona names,
and refuses an attempt whose runner differs (195-US4). A rung does not run as
the node's persona: the debugger rung runs as `debugger`, and the promotion rung
as the operator's promotion persona. Where those name another runner, every
attempt on the rung was refused as "selected runner changed after dispatch".

plate-solver hit it on 2026-11-28. Its 057 us5 was a `haiku-implementer` node
(claude-code), conflicted in the merge queue, and moved to the debugger rung,
which plate-solver routes to Sol on Codex. The attempt was refused before it
started, so us5 was killed and us6 with it. Every Haiku or GLM story there had
no conflict or debugger recovery at all.

The fix freezes the rung personas' runners beside the nodes' own, from the same
list the epic's persona snapshot reads, and the check accepts either. These
tests pin the rung case, the refusal for a runner no rung selects, the
requirements frozen before the field (which keep the node-only check), and both
dispatch paths passing the configured rungs.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from factory.activities import roadmap_activities
from factory.cli.nouns import build as build_module
from factory.supervision import worker_readiness
from factory.verify.ladder import DEBUGGER_PERSONA, PROMOTION_PERSONA, rung_personas
from factory.verify.models import PacketPolicy, VerificationConfig
from factory.workgraph.workflow import EpicWorkflow
from tests.test_interpreter import make_graph


REGISTRY = {
    "haiku-implementer": SimpleNamespace(agent="claude-code"),
    DEBUGGER_PERSONA: SimpleNamespace(agent="codex"),
    "closer": SimpleNamespace(agent="opencode"),
}


def _target(tmp_path) -> str:
    target = tmp_path / "target"
    target.mkdir()
    (target / "ergane.yaml").write_text("version: 1\nruntime: bwrap\n", encoding="utf-8")
    return str(target)


def _graph(target: str) -> SimpleNamespace:
    return SimpleNamespace(
        target_repo=target,
        nodes=[SimpleNamespace(id="us1", persona="haiku-implementer")],
    )


def _requirements(**overrides: Any) -> dict[str, Any]:
    requirements = {
        "schema_version": 1,
        "policy_version": "builder-readiness-v1",
        "config_fingerprint": "a" * 64,
        "standards_fingerprint": "b" * 64,
        "standards": "",
        "required_tools": ("claude-code",),
        "runners": {"us1": "claude-code"},
        "rung_runners": ["codex"],
        "diff_bound": 100,
    }
    requirements.update(overrides)
    return requirements


def _runner_check(agent: str, requirements: dict[str, Any]):
    context = SimpleNamespace(
        epic_id="epic",
        node_id="us1",
        session_id="session",
        target_repo="",
        agent=agent,
        route="gateway",
        model_alias="model",
        invocation_id="invocation",
    )
    receipt = worker_readiness.check_builder_requirements(
        requirements,
        context,
        boot=SimpleNamespace(
            observed_host_id="host-a",
            boot_identity="boot-a",
            deployment_identity="deploy-host-a",
        ),
        observed=worker_readiness.ObservedBuilderHost(
            config_fingerprint=requirements["config_fingerprint"],
            executable_identities={"claude-code": "present"},
        ),
        owner_state=None,
        delivery_id="delivery-1",
    )
    [check] = [c for c in receipt.checks if c.check_id == "runner"]
    return check, worker_readiness.builder_readiness_refusal(receipt)


def test_dispatch_freezes_the_runner_of_every_rung_the_ladder_may_select(tmp_path) -> None:
    graph = _graph(_target(tmp_path))

    frozen = worker_readiness.freeze_builder_requirements(
        graph,
        registry=REGISTRY,
        rung_personas=rung_personas(VerificationConfig(promotion_persona="closer")),
    )

    assert frozen["runners"] == {"us1": "claude-code"}
    assert frozen["rung_runners"] == ["codex", "opencode"]


def test_the_debugger_rung_alone_is_frozen_by_default_and_an_absent_rung_is_skipped(
    tmp_path,
) -> None:
    graph = _graph(_target(tmp_path))

    by_default = worker_readiness.freeze_builder_requirements(graph, registry=REGISTRY)
    absent = worker_readiness.freeze_builder_requirements(
        graph, registry=REGISTRY, rung_personas=(DEBUGGER_PERSONA, "not-in-registry")
    )

    assert by_default["rung_runners"] == ["codex"]
    assert absent["rung_runners"] == ["codex"]


def test_a_debugger_attempt_on_the_rungs_runner_passes() -> None:
    check, refusal = _runner_check("codex", _requirements())

    assert check.status == "satisfied", check
    assert refusal is None


def test_the_nodes_own_runner_still_passes() -> None:
    check, refusal = _runner_check("claude-code", _requirements())

    assert check.status == "satisfied", check
    assert refusal is None


def test_a_runner_no_rung_selects_still_refuses() -> None:
    check, refusal = _runner_check("opencode", _requirements())

    assert check.status == "mismatch", check
    assert check.reason == "selected runner changed after dispatch"
    assert refusal is not None


def test_requirements_frozen_before_the_field_keep_the_node_only_check() -> None:
    legacy = _requirements()
    del legacy["rung_runners"]

    check, refusal = _runner_check("codex", legacy)

    assert check.status == "mismatch", check
    assert refusal is not None


def test_the_workflow_snapshot_and_readiness_read_one_rung_list() -> None:
    for config in (
        VerificationConfig(),
        VerificationConfig(promotion_persona="closer"),
        VerificationConfig(promotion_persona=PROMOTION_PERSONA),
    ):
        assert EpicWorkflow._rung_personas(config) == rung_personas(config)
    assert rung_personas(VerificationConfig(promotion_persona=PROMOTION_PERSONA)) == [
        DEBUGGER_PERSONA
    ]
    assert rung_personas(None) == [DEBUGGER_PERSONA]


def test_roadmap_dispatch_freezes_the_configured_rungs(tmp_path, monkeypatch) -> None:
    target = _target(tmp_path)
    config = VerificationConfig(promotion_persona="closer")
    # A prior test's restore can delete this seam outright (see
    # tests/test_163_declared_gate_deadline.py), and the activity reads the
    # module global, so absent would NameError. None is "read for real".
    monkeypatch.setattr(roadmap_activities, "_read_loop_config_runner", None, raising=False)
    monkeypatch.setattr(
        roadmap_activities, "load_loop_config", lambda repo: (config, ("gates",), 100)
    )
    monkeypatch.setattr(roadmap_activities, "load_packet_policy", lambda repo: PacketPolicy())
    monkeypatch.setattr(roadmap_activities, "load_landing_dials", lambda repo: {})
    monkeypatch.setattr(roadmap_activities, "load_personas", lambda: REGISTRY)
    monkeypatch.setattr(roadmap_activities, "with_target_personas", lambda registry, repo: registry)

    result = asyncio.run(
        roadmap_activities.read_loop_config(
            SimpleNamespace(target_repo=target, graph=_graph(target))
        )
    )

    assert result.builder_requirements["rung_runners"] == ["codex", "opencode"]


def test_direct_dispatch_freezes_the_configured_rungs(monkeypatch) -> None:
    seen: dict[str, Any] = {}

    def spy(graph, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("stop after the freeze")

    monkeypatch.setattr(build_module, "_connect", AsyncMock(return_value=SimpleNamespace()))
    monkeypatch.setattr(build_module, "_run_preflight", AsyncMock(return_value=[]))
    monkeypatch.setattr(build_module, "_preflight_exit_code", AsyncMock(return_value=0))
    monkeypatch.setattr(build_module, "_preflight_registry", lambda: REGISTRY)
    monkeypatch.setattr(build_module, "with_target_personas", lambda registry, repo: registry)
    monkeypatch.setattr(build_module, "freeze_builder_requirements", spy)

    with pytest.raises(RuntimeError, match="stop after the freeze"):
        asyncio.run(
            build_module._start_epic(
                make_graph(), "", config=VerificationConfig(promotion_persona="closer")
            )
        )

    assert seen["rung_personas"] == [DEBUGGER_PERSONA, "closer"]

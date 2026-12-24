from __future__ import annotations

import argparse
from pathlib import Path

import pytest
import yaml
from unittest.mock import AsyncMock, Mock

from factory.verify.factory_yaml import parse_factory_config
from factory.verify.models import PacketPolicy
from factory.attestation.journal import read_packet
from tests.test_attestation_lifecycle import seed_evidence, seed_launch

POLICY = {"enabled": True, "max_evidence_bytes": 4096}


def manifest(**extra: object) -> str:
    return yaml.safe_dump({"version": 2, "runtime": "bwrap", "gates": {"test": "uv run pytest -q"}, **extra}, sort_keys=False)


def test_packet_policy_defaults_are_explicit_and_enabled_values_are_typed() -> None:
    assert parse_factory_config(manifest()).packet_policy == PacketPolicy(enabled=False)
    assert parse_factory_config(manifest(packet={**POLICY, "max_attempts": 2})).packet_policy == PacketPolicy(True, 4096, 2)


def bad(field: str, value: object) -> dict[str, object]:
    return {"enabled": True, field: value}


def test_invalid_packet_policy_is_refused_with_a_rule() -> None:
    cases = [
    ({"enabled": "yes"}, "packet_enabled_type"), (bad("max_evidence_bytes", 0), "packet_max_evidence_bytes_min"),
    ({"enabled":True,"unknown":1},"packet"),
    (bad("max_evidence_bytes", True), "packet_max_evidence_bytes_type"),
    (bad("max_evidence_bytes", 10**30), "packet_max_evidence_bytes_max"),
    (bad("max_attempts", 0), "packet_max_attempts_min"),
    ]
    for value, rule in cases:
        with pytest.raises(Exception) as raised: parse_factory_config(manifest(packet=value))
        assert rule in str(raised.value)


def test_manual_build_freezes_the_manifest_policy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from factory.cli.nouns import build

    target = tmp_path / "target"; target.mkdir()
    (target / "ergane.yaml").write_text(manifest(packet=POLICY))
    started: list[object] = []; mocks = {"_connect": AsyncMock(return_value=Mock(start_workflow=AsyncMock(return_value=Mock()))),
        "_run_preflight": AsyncMock(return_value=[]), "landed_story_findings": lambda graph: [], "_worker_advertisement": AsyncMock(return_value=None), "skew_refusal": lambda *args: None,
        "_resolved_proxy_url": lambda: "http://proxy.invalid", "_cli_revision": lambda: "feedc0d", "workflow_id": lambda _: "epic-test",
        "load_workgraph": lambda _: Mock(epic_id="167", target_repo=str(target), nodes=[object()]), "validate_workgraph": lambda graph, registry: None,
        "_persona_registry": lambda graph: {}}
    for name, value in mocks.items(): monkeypatch.setattr(build, name, value)
    build._connect.return_value.start_workflow = AsyncMock(side_effect=lambda workflow, request, **kwargs: started.append(request))
    arguments = argparse.Namespace(graph="graph.json", max_concurrent_nodes=1, promotion_persona=None, halt_after_pass=False)
    build.start_command(arguments)

    assert started and started[0].packet_policy.enabled is True


async def test_roadmap_dispatch_freezes_the_manifest_policy(tmp_path: Path) -> None:
    from factory.activities.roadmap_activities import ReadLoopConfigResult
    from factory.verify.models import VerificationConfig
    from factory.roadmap.models import SpecState
    from temporalio.testing import WorkflowEnvironment
    from tests.test_roadmap_scheduler import RoadmapWorld, build_corpus, run_to_completion

    class PolicyRoadmapWorld(RoadmapWorld):
        def _read_loop_config(self, target_repo: str) -> Any:
            return ReadLoopConfigResult(VerificationConfig(), ("gates", "diff_check", "judge"), packet_policy=PacketPolicy(True, 4096))

    starts: list[Any] = []; specs_root = build_corpus(tmp_path, {"001-alpha": dict(state=SpecState.READY)})
    async with await WorkflowEnvironment.start_time_skipping() as env:
        await run_to_completion(env, PolicyRoadmapWorld(), str(specs_root), child_starts=starts)

    assert starts and starts[0].args[0].packet_policy.enabled is True


def test_attestation_cli_exposes_readonly_status_and_retry(tmp_path: Path) -> None:
    from factory.cli.nouns.attestation import add_attestation_parser
    from factory.attestation.journal import read_packet, record_packet_intent
    from factory.attestation.models import PacketRecord

    root = tmp_path / "evidence"; root.mkdir()
    journal = root / "attestation.db"
    seed_launch(journal, "example", "167", "US1", "inv")
    seed_evidence(journal, "retry-me")
    record_packet_intent(journal, PacketRecord("retry-me", "example", "167", "US1", "example:167/US1", "failed", "pending", "retry-me", "retained"))
    parser = argparse.ArgumentParser()
    add_attestation_parser(parser.add_subparsers())
    status = parser.parse_args(["attestation", "status", "--root", str(root), "--target", "example", "--epic", "167"])
    assert status.run(status) == 0
    finalize = parser.parse_args(["attestation", "finalize", "--root", str(root), "--packet-id", "retry-me"])
    assert finalize.run(finalize) == 0
    assert read_packet(journal, "retry-me").status == "completed"

from __future__ import annotations

import argparse
import dataclasses
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from temporalio.converter import DataConverter
from temporalio.testing import WorkflowEnvironment

import factory.cli.nouns.build as build_module
from factory.cli.nouns.build import load_workgraph as load_shipped_workgraph
from factory.cli.errors import OperatorError
from factory.config import Persona, WriteScope
from factory.spec.refinement import check_refinement_record
from factory.workgraph.cli import load_workgraph as load_legacy_workgraph
from factory.workgraph.delta import derive_delta, fingerprint_for
from factory.workgraph.derive import derive_workgraph
from factory.workgraph.models import WorkGraph, WorkGraphError, validate_workgraph
from factory.workgraph.preflight import prompt_assembly_preflight

from tests.test_roadmap_scheduler import (
    ChildStartRecord,
    RoadmapWorld,
    _RecordingInterceptor,
    run_roadmap,
)


SPEC = (Path(__file__).parent / "fixtures/workgraph/valid_epic/spec.md").read_text(
    encoding="utf-8"
)
TWO_STORY_SPEC = (
    SPEC.split("### User Story 3", 1)[0] + SPEC.split("### Edge Cases", 1)[1]
).replace(
    "- **FR-004**: The system MUST list a reader's own links newest first, "
    "and MUST NOT include links saved by another reader.\n",
    "",
).replace(
    "US3:\n  depends_on: []\n  implements: [FR-004]\n",
    "",
)
REVISION = "a" * 40
REGISTRY = {
    "implementer": Persona(
        name="implementer",
        agent="claude-code",
        model="fake-provider/CHANGEME",
        fallback=None,
        skills=(),
        write_scope=WriteScope.WORKTREE,
        needs_worktree=True,
        timeout_s=3600,
    )
}


def _target(root: Path) -> Path:
    target = root / "target"
    (target / "tests").mkdir(parents=True, exist_ok=True)
    (target / "factory").mkdir(parents=True, exist_ok=True)
    (target / "tests/example.py").write_text("def test_example(): pass\n")
    (target / "factory/one.py").write_text("ONE = 1\n")
    (target / "factory/two.py").write_text("TWO = 2\n")
    (target / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\ngates:\n  test: uv run pytest -q\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "init", "-q", str(target)], check=True)
    subprocess.run(["git", "-C", str(target), "add", "."], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(target),
            "-c",
            "user.email=t@example",
            "-c",
            "user.name=t",
            "commit",
            "-qm",
            "fixture",
        ],
        check=True,
    )
    return target


def _head_revision(target: Path) -> str:
    return subprocess.check_output(
        ["git", "-C", str(target), "rev-parse", "HEAD"], text=True
    ).strip()


def _spec_dir(root: Path) -> Path:
    spec_dir = root / "specs" / "223-short-links"
    spec_dir.mkdir(parents=True, exist_ok=True)
    (spec_dir / "spec.md").write_text(
        "---\nstate: ready\n---\n\n" + TWO_STORY_SPEC, encoding="utf-8"
    )
    (spec_dir / "tasks.md").write_text(
        "## Phase 1: User Story 1 - Save a link\n\n"
        "- [ ] T001 [US1-S1] Implement the save path.\n\n"
        "## Phase 2: User Story 2 - Follow a short link\n\n"
        "- [ ] T002 [US2-S1] Implement the follow path.\n",
        encoding="utf-8",
    )
    return spec_dir


def _identity(root: Path) -> dict[str, str]:
    return {
        "epic_id": "223-short-links",
        "feature": "223-short-links",
        "specs_root": str(root / "specs"),
        "target_repo": str(root / "target"),
    }


def _story_record(write_path: str) -> dict[str, Any]:
    return {
        "tests": [
            {
                "path": "tests/example.py",
                "status": "existing",
                "disposition": "preserve",
                "assertion": "the example test exists and runs",
                "decision": "tests/example.py",
            }
        ],
        "preserved_behavior": ["the declared behavior is preserved"],
        "checks": {
            "development": ["uv run pytest -q tests/example.py"],
            "handoff": "declared_gates",
            "independent": "declared_pipeline",
            "release": ["release owner: docs/decisions.md"],
        },
        "writes": [write_path],
        "shared_writes": [],
        "open_questions": [],
    }


def _record(
    stories: dict[str, dict[str, Any]], revision: str = REVISION
) -> dict[str, Any]:
    return {"version": 1, "reviewed_revision": revision, "stories": stories}


def _write_record(spec_dir: Path, record: dict[str, Any]) -> None:
    rendered = yaml.safe_dump(record, sort_keys=False)
    (spec_dir / "plan.md").write_text(
        "# Plan\n\n## Refinement Record\n\n```yaml\n" + rendered + "```\n",
        encoding="utf-8",
    )


def finding_detail(findings: list[Any]) -> str:
    return findings[0].detail.removesuffix(". Nothing was dispatched.")


def _delta(root: Path, *, revision: str = REVISION) -> WorkGraph:
    baseline = {
        "US1": {
            "commit": revision,
            "fingerprint": fingerprint_for(SPEC, "US1"),
        }
    }
    return derive_delta(TWO_STORY_SPEC, baseline=baseline, **_identity(root)).graph


def _write_graph(graph: WorkGraph, root: Path) -> Path:
    location = root / "workgraph.json"
    location.write_text(json.dumps(dataclasses.asdict(graph)), encoding="utf-8")
    return location


def _round_trip(graph: WorkGraph, root: Path) -> tuple[WorkGraph, WorkGraph, WorkGraph]:
    location = _write_graph(graph, root)
    payload = DataConverter.default.payload_converter.to_payload(graph)
    transported = DataConverter.default.payload_converter.from_payload(
        payload, type_hint=WorkGraph
    )
    return load_legacy_workgraph(location), load_shipped_workgraph(location), transported


class _RecordingClient:
    def __init__(self) -> None:
        self.started = []

    async def start_workflow(self, *args: Any, **kwargs: Any) -> Any:
        self.started.append((args, kwargs))
        return SimpleNamespace(id="started")

    def list_workflows(self, _query: str):
        class _Empty:
            def __aiter__(self):
                return self

            async def __anext__(self):
                raise StopAsyncIteration

        return _Empty()


async def _empty_aliases(*args: Any, **kwargs: Any) -> list[Any]:
    return []


def _patch_build_boundaries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> _RecordingClient:
    recorder = _RecordingClient()
    monkeypatch.setattr(build_module, "engine_skew_findings", lambda: [])
    monkeypatch.setattr(build_module, "_preflight_factory_root", lambda: tmp_path)
    monkeypatch.setattr(build_module, "landing_readiness_preflight", lambda graph, root: [])
    monkeypatch.setattr(build_module, "check_aliases", _empty_aliases)
    monkeypatch.setattr(build_module, "_open_preflight_client", lambda: None)
    async def _connect() -> Any:
        return recorder

    monkeypatch.setattr(build_module, "_connect", _connect)
    monkeypatch.setattr(build_module, "_resolved_proxy_url", lambda: "http://proxy.invalid")
    monkeypatch.setattr(build_module, "_cli_revision", lambda: None)
    return recorder


def _start_args(graph_path: Path) -> argparse.Namespace:
    return argparse.Namespace(
        graph=str(graph_path),
        max_concurrent_nodes=1,
        promotion_persona=None,
        merge_method=None,
        landing_poll_interval_s=None,
        stall_after_s=None,
        max_recovery_cycles=None,
        max_free_rebases=None,
        halt_after_pass=None,
    )


def test_delta_preflight_accepts_complete_record_and_only_us2_runs(tmp_path):
    root = tmp_path
    target = _target(root)
    revision = _head_revision(target)
    spec_dir = _spec_dir(root)
    _write_record(
        spec_dir,
        _record(
            {
                "US1": _story_record("factory/one.py"),
                "US2": _story_record("factory/two.py"),
            },
            revision,
        ),
    )
    graph = _delta(root, revision=revision)
    validate_workgraph(graph, REGISTRY)
    legacy, shipped, transported = _round_trip(graph, root)
    assert [
        graph.satisfied_stories,
        legacy.satisfied_stories,
        shipped.satisfied_stories,
        transported.satisfied_stories,
    ] == [{"US1": revision}] * 4
    assert {node.story_key for node in shipped.nodes} == {"US2"}
    assert "US1" not in {node.story_key for node in shipped.nodes}
    assert check_refinement_record(
        spec_dir,
        graph=legacy,
        target_repo=target,
        specs_root=root / "specs",
    ).refusals == ()
    assert prompt_assembly_preflight(shipped, spec_dir) == []


def test_validation_refuses_overlap_and_malformed_provenance(tmp_path):
    graph = _delta(tmp_path)
    cases = [
        dataclasses.replace(graph, satisfied_stories={"US2": REVISION}),
        dataclasses.replace(graph, satisfied_stories={"US1": "abc123"}),
        dataclasses.replace(graph, satisfied_stories={"US1": {}}),
        dataclasses.replace(graph, satisfied_stories={"US1 ": REVISION}),
        dataclasses.replace(graph, satisfied_stories={"": REVISION}),
    ]
    for graph in cases:
        with pytest.raises(WorkGraphError, match="satisfied stor"):
            validate_workgraph(graph, REGISTRY)


def test_refinement_missing_and_invented_stories_refuse_identically(tmp_path):
    root = tmp_path
    target = _target(root)
    revision = _head_revision(target)
    spec_dir = _spec_dir(root)
    graph = _delta(root)
    _write_record(spec_dir, _record({"US2": _story_record("factory/two.py")}, revision))
    direct = check_refinement_record(
        spec_dir, graph=graph, target_repo=target, specs_root=root / "specs"
    )
    roadmap = prompt_assembly_preflight(graph, spec_dir)
    assert direct.refusals == (
        "refinement_record: record.stories: keys must be exactly the declared "
        "stories; missing US1",
    )
    assert [finding.check for finding in roadmap] == ["refinement-record"]
    assert finding_detail(roadmap) == direct.refusals[0]

    _write_record(
        spec_dir,
        _record(
            {
                "US1": _story_record("factory/one.py"),
                "US2": _story_record("factory/two.py"),
                "US4": _story_record("factory/one.py"),
            },
            revision,
        ),
    )
    direct_extra = check_refinement_record(
        spec_dir, graph=graph, target_repo=target, specs_root=root / "specs"
    )
    roadmap_extra = prompt_assembly_preflight(graph, spec_dir)
    assert direct_extra.refusals == (
        "refinement_record: record.stories: keys must be exactly the declared "
        "stories; extra US4",
    )
    assert [finding.check for finding in roadmap_extra] == ["refinement-record"]
    assert finding_detail(roadmap_extra) == direct_extra.refusals[0]


def test_legacy_full_graph_passes_and_unexplained_remainder_refuses(tmp_path):
    root = tmp_path
    target = _target(root)
    revision = _head_revision(target)
    spec_dir = _spec_dir(root)
    full = derive_workgraph(SPEC, **_identity(root))
    legacy, shipped, _transported = _round_trip(full, root)
    assert legacy.satisfied_stories == shipped.satisfied_stories == {}
    record = _record(
        {
            "US1": _story_record("factory/one.py"),
            "US2": _story_record("factory/two.py"),
            "US3": _story_record("factory/one.py"),
        },
        revision,
    )
    _write_record(spec_dir, record)
    assert check_refinement_record(
        spec_dir, graph=shipped, target_repo=target, specs_root=root / "specs"
    ).refusals == ()

    remainder = dataclasses.replace(full, nodes=full.nodes[1:])
    report = check_refinement_record(
        spec_dir, graph=remainder, target_repo=target, specs_root=root / "specs"
    )
    assert any("extra US1" in refusal for refusal in report.refusals)


def test_build_start_and_preflight_refuse_without_workflow_start(tmp_path, monkeypatch):
    root = tmp_path
    target = _target(root)
    revision = _head_revision(target)
    spec_dir = _spec_dir(root)
    _write_record(
        spec_dir,
        _record(
            {
                "US1": _story_record("factory/one.py"),
                "US2": _story_record("factory/two.py"),
            },
            revision,
        ),
    )
    recorder = _patch_build_boundaries(monkeypatch, root)
    valid_graph_path = _write_graph(_delta(root, revision=revision), root)
    assert build_module.start_command(_start_args(valid_graph_path)) == 0
    assert len(recorder.started) == 1
    assert recorder.started[0][0][1].graph.satisfied_stories == {"US1": revision}

    for graph in (
        dataclasses.replace(_delta(root), satisfied_stories={"US1": "abc123"}),
        dataclasses.replace(_delta(root), satisfied_stories={"US2": REVISION}),
        dataclasses.replace(
            derive_workgraph(TWO_STORY_SPEC, **_identity(root)),
            nodes=derive_workgraph(TWO_STORY_SPEC, **_identity(root)).nodes[1:],
        ),
    ):
        graph_path = _write_graph(graph, root)
        recorder.started.clear()
        with pytest.raises(OperatorError, match=".+"):
            build_module.start_command(_start_args(graph_path))
        assert recorder.started == []


async def test_roadmap_starts_valid_delta_only(tmp_path, monkeypatch):
    root = tmp_path
    target = _target(root)
    revision = _head_revision(target)
    complete = _record(
        {
            "US1": _story_record("factory/one.py"),
            "US2": _story_record("factory/two.py"),
        },
        revision,
    )
    unexplained = derive_workgraph(TWO_STORY_SPEC, **_identity(root))
    unexplained = dataclasses.replace(
        unexplained, nodes=derive_workgraph(TWO_STORY_SPEC, **_identity(root)).nodes[1:]
    )
    cases = {
        "valid": _delta(root, revision=revision),
        "malformed": dataclasses.replace(_delta(root), satisfied_stories={"US1": "abc123"}),
        "overlap": dataclasses.replace(_delta(root), satisfied_stories={"US2": REVISION}),
        "omitted": unexplained,
    }
    env = await WorkflowEnvironment.start_time_skipping()
    try:
        for name, graph in cases.items():
            starts: list[ChildStartRecord] = []
            specs_root = root / "roadmap-specs" / name
            spec_dir = _spec_dir(specs_root)
            corpus = spec_dir.parent
            _write_record(spec_dir, complete)
            world = RoadmapWorld(derive_runner=lambda _request, graph=graph: graph)
            monkeypatch.setattr(
                "factory.activities.roadmap_activities.landing_readiness_preflight",
                lambda _graph, _root: [],
            )
            from factory.roadmap.workflow import RoadmapStatus
            async with run_roadmap(
                env, world, str(corpus), child_starts=starts
            ) as handle:
                status = await handle.result()
            if name == "valid":
                assert len(starts) == 1, (status.parked, status.specs)
                assert starts[0].args[0].graph.satisfied_stories == {"US1": revision}
            else:
                assert starts == []
                assert status.parked
    finally:
        await env.shutdown()

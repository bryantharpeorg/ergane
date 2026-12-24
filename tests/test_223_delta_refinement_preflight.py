from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import io
import json
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from temporalio.converter import DataConverter
from temporalio.testing import WorkflowEnvironment

import factory.cli.nouns.build as build_module
import factory.activities.roadmap_activities as roadmap_activities
from factory.cli.errors import run_cli
from factory.spec.refinement import check_refinement_record
from factory.workgraph.delta import derive_delta, fingerprint_for
from factory.workgraph.models import WorkGraph, validate_satisfied_stories
from factory.workgraph.cli import load_workgraph as legacy_load_workgraph


TEST_PATH = "tests/test_223_delta_refinement_preflight.py"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _spec_body() -> str:
    requirements = (
        "- **FR-001**: US1 MUST land its bounded work.\n"
        "- **FR-002**: US2 MUST land its bounded work.\n"
    )
    body = ""
    graph = ""
    for number in (1, 2):
        body += (
            f"\n### User Story {number} - Story {number} works (Priority: P1)\n\n"
            f"As the operator, I want story {number}.\n\n"
            "**Acceptance Scenarios**:\n\n"
            f"1. **Given** story {number}, **When** it runs, **Then** it succeeds.\n"
        )
        graph += (
            f"US{number}:\n  depends_on: []\n  implements: [FR-{number:03d}]\n"
        )
    return (
        "---\nstate: ready\n---\n\n# Feature Specification: Delta remainder\n\n"
        f"## Requirements *(mandatory)*\n\n{requirements}\n\n{body}"
        f"\n## Work Graph\n\n```yaml\n{graph}```\n"
    )


def _tasks() -> str:
    return (
        "# Tasks\n\n## Phase 1: User Story 1\n\n"
        f"- [ ] T001 [US1-S1] edit `factory/one.py`\n\n"
        "## Phase 1: User Story 2\n\n"
        f"- [ ] T002 [US2-S1] edit `factory/two.py`\n"
    )


def _story_record(write_path: str) -> dict[str, Any]:
    return {
        "tests": [{
            "path": TEST_PATH,
            "status": "new",
            "disposition": "add",
            "assertion": "the real delta remainder behavior is asserted",
            "decision": "spec.md:FR-001",
        }],
        "preserved_behavior": ["the bounded behavior stays deterministic"],
        "checks": {
            "development": ["uv run pytest -q"],
            "handoff": "declared_gates",
            "independent": "declared_pipeline",
            "release": ["Sole Operator: docs/decisions.md"],
        },
        "writes": [write_path],
        "shared_writes": [],
        "open_questions": [],
    }


def _record(keys: list[str]) -> dict[str, Any]:
    stories = {
        "US1": _story_record("factory/one.py"),
        "US2": _story_record("factory/two.py"),
    }
    if "US3" in keys:
        stories["US3"] = _story_record("factory/three.py")
    return {
        "version": 1,
        "reviewed_revision": "HEAD",
        "stories": {key: stories[key] for key in keys},
    }


def _fixture(root: Path, record: dict[str, Any] | None = None, *, name: str = "223-remainder"):
    target = root / "target"
    (target / "docs").mkdir(parents=True, exist_ok=True)
    (target / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\n"
        "standards: docs/decisions.md\n"
        "gates:\n  test: uv run pytest -q\n",
        encoding="utf-8",
    )
    _write(target / "docs" / "decisions.md", "# Decisions\n")
    _write(target / "factory" / "one.py", "ONE = 1\n")
    _write(target / "factory" / "two.py", "TWO = 2\n")
    _write(target / "tests" / "example.py", "def test_example(): pass\n")
    import subprocess

    subprocess.run(["git", "init", "-q", str(target)], check=True)
    subprocess.run(["git", "-C", str(target), "add", "."], check=True)
    subprocess.run(
        [
            "git", "-C", str(target), "-c", "user.email=t@example",
            "-c", "user.name=T", "commit", "-qm", "fixture",
        ],
        check=False,
    )
    specs_root = root / "specs"
    spec_dir = specs_root / name
    _write(spec_dir / "spec.md", _spec_body())
    _write(spec_dir / "tasks.md", _tasks())
    rendered = yaml.safe_dump(record or _record(["US1", "US2"]), sort_keys=False)
    _write(spec_dir / "plan.md", f"# Plan\n\n## Refinement Record\n\n```yaml\n{rendered}```\n")
    return target, specs_root, spec_dir


def _delta(spec_dir: Path, target: Path, specs_root: Path) -> WorkGraph:
    spec_text = (spec_dir / "spec.md").read_text(encoding="utf-8")
    fingerprint = fingerprint_for(spec_text, "US1")
    result = derive_delta(
        spec_text,
        baseline={"US1": {"commit": "abc1234", "fingerprint": fingerprint}},
        epic_id=spec_dir.name,
        feature=spec_dir.name,
        specs_root=str(specs_root),
        target_repo=str(target),
        tasks_text=(spec_dir / "tasks.md").read_text(encoding="utf-8"),
    )
    return result.graph


def _full(spec_dir: Path, target: Path, specs_root: Path) -> WorkGraph:
    from factory.workgraph.derive import derive_workgraph

    return derive_workgraph(
        (spec_dir / "spec.md").read_text(encoding="utf-8"),
        epic_id=spec_dir.name,
        feature=spec_dir.name,
        specs_root=str(specs_root),
        target_repo=str(target),
        tasks_text=(spec_dir / "tasks.md").read_text(encoding="utf-8"),
    )


def _persist(graph: WorkGraph, path: Path) -> Path:
    path.write_text(json.dumps(asdict(graph), indent=2) + "\n", encoding="utf-8")
    return path


def _record_findings(graph: WorkGraph, spec_dir: Path, target: Path, specs_root: Path):
    return check_refinement_record(
        spec_dir,
        graph=graph,
        target_repo=target,
        specs_root=specs_root,
    )


def _patch_preflight_callers(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    class _Client:
        async def list_model_ids(self):
            return set()

        async def list_key_aliases(self):
            return set()

        async def aclose(self):
            pass

    async def _aliases(*_args: Any, **_kwargs: Any):
        return []

    monkeypatch.setattr(build_module, "engine_skew_findings", lambda: [])
    monkeypatch.setattr(build_module, "_preflight_factory_root", lambda: tmp_path)
    monkeypatch.setattr(
        build_module, "landing_readiness_preflight", lambda graph, root: []
    )
    monkeypatch.setattr(build_module, "check_aliases", _aliases)
    monkeypatch.setattr(build_module, "_open_preflight_client", _Client)
    monkeypatch.setattr(roadmap_activities, "_preflight_factory_root", lambda: tmp_path)
    monkeypatch.setattr(roadmap_activities, "_preflight_registry", lambda: {})
    monkeypatch.setattr(roadmap_activities, "_preflight_client", lambda url: _Client())
    monkeypatch.setattr(
        roadmap_activities, "landing_readiness_preflight", lambda graph, root: []
    )
    monkeypatch.setattr(roadmap_activities, "check_aliases", _aliases)


class _RecordingTemporalClient:
    def __init__(self) -> None:
        self.started: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    async def start_workflow(self, *args: Any, **kwargs: Any) -> Any:
        self.started.append((args, kwargs))
        return object()


def _start_arguments(graph: Path) -> SimpleNamespace:
    return SimpleNamespace(
        graph=str(graph),
        max_concurrent_nodes=1,
        promotion_persona=None,
    )


@pytest.fixture
async def env():
    environment = await WorkflowEnvironment.start_time_skipping()
    try:
        yield environment
    finally:
        await environment.shutdown()


async def test_valid_delta_round_trips_loaders_and_starts_the_real_callers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target, specs_root, spec_dir = _fixture(tmp_path, _record(["US1", "US2"]))
    _patch_preflight_callers(monkeypatch, tmp_path)
    derived = _delta(spec_dir, target, specs_root)
    assert derived.satisfied_stories == {"US1": "abc1234"}
    assert {node.story_key for node in derived.nodes} == {"US2"}

    artifact = _persist(derived, tmp_path / "workgraph.json")
    legacy = legacy_load_workgraph(artifact)
    shipped = build_module.load_workgraph(artifact)
    converter = DataConverter.default.payload_converter
    payload = converter.to_payload(derived)
    temporal = converter.from_payload(payload, WorkGraph)
    for loaded in (legacy, shipped, temporal):
        assert loaded.satisfied_stories == {"US1": "abc1234"}
        assert loaded == derived

    findings = build_module._run_preflight(derived)
    roadmap_request = SimpleNamespace(
        graph=derived,
        specs_root=str(specs_root),
        spec_dir=spec_dir.name,
        proxy_url="",
    )
    roadmap = roadmap_activities.preflight_spec(roadmap_request)
    assert await findings == []
    assert await roadmap == []


async def test_malformed_remainder_shapes_refuse_before_any_child_start(
    env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.test_roadmap_scheduler import RoadmapWorld, run_roadmap

    cases: dict[str, WorkGraph] = {}
    for case in ("unexplained", "malformed", "overlap"):
        target, specs_root, spec_dir = _fixture(
            tmp_path, _record(["US1", "US2"]), name=case
        )
        if case == "unexplained":
            graph = dataclasses.replace(
                _delta(spec_dir, target, specs_root), satisfied_stories={}
            )
        elif case == "malformed":
            graph = dataclasses.replace(
                _delta(spec_dir, target, specs_root),
                satisfied_stories={"US1": "not-a-commit"},
            )
        else:
            graph = dataclasses.replace(
                _full(spec_dir, target, specs_root),
                satisfied_stories={"US1": "abc1234"},
            )
        cases[case] = graph

    world = RoadmapWorld(derive_runner=lambda request: cases[request.epic_id])
    child_starts: list[Any] = []
    async with run_roadmap(
        env,
        world,
        str(tmp_path / "specs"),
        child_starts=child_starts,
    ) as _handle:
        await asyncio.sleep(0.05)

    assert len(child_starts) == 0


async def test_valid_roadmap_starts_once_and_invalid_shapes_start_zero(
    env: WorkflowEnvironment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.test_roadmap_scheduler import RoadmapWorld

    target, specs_root, spec_dir = _fixture(tmp_path, _record(["US1", "US2"]))
    valid = _delta(spec_dir, target, specs_root)
    world = RoadmapWorld(derive_runner=lambda request: valid)
    from tests.test_roadmap_scheduler import run_roadmap
    from tests.test_roadmap_scheduler import run_to_completion

    child_starts: list[Any] = []

    await run_to_completion(
        env,
        world,
        str(specs_root),
        child_starts=child_starts,
    )

    assert len(child_starts) == 1


def test_dispatch_caller_refuses_all_invalid_remainder_shapes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target, specs_root, spec_dir = _fixture(tmp_path, _record(["US1", "US2"]))
    valid = _delta(spec_dir, target, specs_root)
    shapes = {
        "unexplained": dataclasses.replace(valid, satisfied_stories={}),
        "malformed": dataclasses.replace(
            valid, satisfied_stories={"US1": "not-a-commit"}
        ),
        "overlap": dataclasses.replace(
            _full(spec_dir, target, specs_root),
            satisfied_stories={"US1": "abc1234"},
        ),
    }
    _patch_preflight_callers(monkeypatch, tmp_path)
    recorder = _RecordingTemporalClient()

    async def _connect(*_args: Any, **_kwargs: Any):
        return recorder

    monkeypatch.setattr(build_module, "_connect", _connect)
    monkeypatch.setattr(
        build_module, "_resolved_proxy_url", lambda: "http://proxy.test/v1"
    )
    monkeypatch.setattr(build_module, "_cli_revision", lambda: None)
    for case, graph in shapes.items():
        artifact = _persist(graph, tmp_path / f"{case}-start.json")
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            assert run_cli(
                lambda: build_module.start_command(_start_arguments(artifact))
            ) != 0
        assert recorder.started == []
        if case == "unexplained":
            assert "extra US1" in stderr.getvalue()
        else:
            assert "satisfied story" in stderr.getvalue()
            if case == "malformed":
                assert "landing revision 'not-a-commit' is malformed" in stderr.getvalue()
            else:
                assert "is also runnable" in stderr.getvalue()

    artifact = _persist(valid, tmp_path / "valid-start.json")
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        assert run_cli(
            lambda: build_module.start_command(_start_arguments(artifact))
        ) == 0
    assert len(recorder.started) == 1
    assert recorder.started[0][0][1].graph.satisfied_stories == {"US1": "abc1234"}
    assert [node.story_key for node in recorder.started[0][0][1].graph.nodes] == ["US2"]


def test_coverage_matrix_matches_both_callers_and_shipped_start(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target, specs_root, spec_dir = _fixture(tmp_path, _record(["US1", "US2"]))
    valid = _delta(spec_dir, target, specs_root)
    _patch_preflight_callers(monkeypatch, tmp_path)

    cases = {
        "valid": ["US1", "US2"],
        "missing-runnable": ["US1"],
        "missing-satisfied": ["US2"],
        "invented-record": ["US1", "US2", "US3"],
    }
    expected_causes = {
        "valid": None,
        "missing-runnable": "missing US2",
        "missing-satisfied": "missing US1",
        "invented-record": "extra US3",
    }
    for case, keys in cases.items():
        _fixture(tmp_path, _record(keys))
        direct = asyncio.run(build_module._run_preflight(valid))
        roadmap = asyncio.run(
            roadmap_activities.preflight_spec(
                SimpleNamespace(
                    graph=valid,
                    specs_root=str(specs_root),
                    spec_dir=spec_dir.name,
                    proxy_url="",
                )
            )
        )
        direct_findings = [
            finding.detail for finding in direct if finding.check == "refinement-record"
        ]
        roadmap_findings = [
            finding.detail for finding in roadmap if finding.check == "refinement-record"
        ]
        assert direct_findings == roadmap_findings
        if expected_causes[case] is None:
            assert direct_findings == []
        else:
            assert expected_causes[case] in direct_findings[0]

        recorder = _RecordingTemporalClient()
        artifact = _persist(valid, tmp_path / f"{case}-workgraph.json")

        async def _connect(*_args: Any, **_kwargs: Any):
            return recorder

        monkeypatch.setattr(build_module, "_connect", _connect)
        monkeypatch.setattr(
            build_module, "_resolved_proxy_url", lambda: "http://proxy.test/v1"
        )
        monkeypatch.setattr(build_module, "_cli_revision", lambda: None)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = build_module.start_command(_start_arguments(artifact))
        if case == "valid":
            assert code == 0
            assert len(recorder.started) == 1
            started_graph = recorder.started[0][0][1].graph
            assert started_graph.satisfied_stories == {"US1": "abc1234"}
            assert [node.story_key for node in started_graph.nodes] == ["US2"]
        else:
            assert code != 0
            assert recorder.started == []
            assert (
                "record.stories: keys must be exactly the declared stories"
                in stderr.getvalue()
            )



def test_full_graph_compatible_and_unexplained_remainder_refuses(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from factory.workgraph.derive import derive_workgraph

    target, specs_root, spec_dir = _fixture(tmp_path, _record(["US1", "US2"]))
    full = derive_workgraph(
        (spec_dir / "spec.md").read_text(encoding="utf-8"),
        epic_id=spec_dir.name,
        feature=spec_dir.name,
        specs_root=str(specs_root),
        target_repo=str(target),
        tasks_text=(spec_dir / "tasks.md").read_text(encoding="utf-8"),
    )
    assert full.satisfied_stories == {}
    validate_satisfied_stories(full)
    assert build_module.load_workgraph(_persist(full, tmp_path / "full.json")) == full

    remainder = dataclasses.replace(_delta(spec_dir, target, specs_root), satisfied_stories={})
    report = _record_findings(remainder, spec_dir, target, specs_root)
    assert "extra US1" in report.refusals[0]
    _patch_preflight_callers(monkeypatch, tmp_path)
    direct = asyncio.run(build_module._run_preflight(remainder))
    assert [finding.check for finding in direct] == ["refinement-record"]


# --- a shared write with a story that has already landed (bug bash 2026-12-23) --
#
# A delta graph holds only the stories still to build, and names the landed ones
# in `satisfied_stories`. Coverage counted those; the shared-write check did not,
# so a record that was right for the whole spec refused every partial relaunch.


def _shared(path: str, other: str, disposition: str) -> dict[str, str]:
    return {
        "path": path, "other_spec": "223-remainder", "other_story": other,
        "disposition": disposition, "reason": "both stories touch this file",
    }


def _shared_write_reports(root: Path, *, on: str, entry: dict[str, str], us2: str):
    """The record's verdict on the whole graph, then on the graph without US1."""
    record = _record(["US1", "US2"])
    record["stories"][on]["shared_writes"] = [entry]
    target, specs_root, spec_dir = _fixture(root, record)
    spec_path = spec_dir / "spec.md"
    spec_text = spec_path.read_text(encoding="utf-8")
    if us2 == "concurrent":
        spec_text = spec_text.replace(
            "US1:\n  depends_on: []\n", "US1:\n  depends_on: []\n  concurrent_with: [US2]\n"
        ).replace(
            "US2:\n  depends_on: []\n", "US2:\n  depends_on: []\n  concurrent_with: [US1]\n"
        )
    elif us2 == "after US1":
        spec_text = spec_text.replace(
            "US2:\n  depends_on: []\n", "US2:\n  depends_on: []\n  depends_on_merged: [US1]\n"
        )
    spec_path.write_text(spec_text, encoding="utf-8")

    full = _full(spec_dir, target, specs_root)
    delta = _delta(spec_dir, target, specs_root)
    assert list(delta.satisfied_stories) == ["US1"]
    assert [node.id for node in delta.nodes] == ["us2"]
    return (
        _record_findings(full, spec_dir, target, specs_root).refusals,
        _record_findings(delta, spec_dir, target, specs_root).refusals,
    )


@pytest.mark.parametrize("on,entry,us2", [
    ("US1", _shared("factory/one.py", "US2", "merge_order"), "after US1"),
    ("US1", _shared("factory/one.py", "US2", "integration_owner"), "independent"),
    ("US2", _shared("factory/two.py", "US1", "integration_owner"), "independent"),
    ("US2", _shared("factory/two.py", "US1", "concurrent"), "concurrent"),
], ids=["landed-merge-order", "landed-owner", "unbuilt-owner", "unbuilt-concurrent"])
def test_a_shared_write_settled_by_a_landing_does_not_refuse_the_remainder(
    tmp_path: Path, on: str, entry: dict[str, str], us2: str
) -> None:
    """Whichever side carries the entry: one of the pair is in git already."""
    whole, remainder = _shared_write_reports(tmp_path, on=on, entry=entry, us2=us2)
    assert whole == ()
    assert remainder == ()


def test_an_unbuilt_storys_merge_order_with_a_landed_one_is_settled(tmp_path: Path) -> None:
    """Refused on the whole graph, where nothing orders the pair; moot once US1 lands."""
    whole, remainder = _shared_write_reports(
        tmp_path, on="US2", entry=_shared("factory/two.py", "US1", "merge_order"),
        us2="independent",
    )
    assert any("no corresponding merge edge" in refusal for refusal in whole)
    assert remainder == ()


@pytest.mark.parametrize("on,path", [("US1", "factory/one.py"), ("US2", "factory/two.py")])
def test_a_shared_write_with_an_undeclared_story_is_still_refused(
    tmp_path: Path, on: str, path: str
) -> None:
    """A landing settles a pair of stories; it does not invent one of them."""
    for refusals in _shared_write_reports(
        tmp_path, on=on, entry=_shared(path, "US9", "merge_order"), us2="independent"
    ):
        assert any("US9 is not declared in this spec" in refusal for refusal in refusals)


def test_a_landed_storys_unowned_shared_write_is_still_refused(tmp_path: Path) -> None:
    whole, remainder = _shared_write_reports(
        tmp_path, on="US1", entry=_shared("factory/two.py", "US2", "merge_order"),
        us2="after US1",
    )
    for refusals in (whole, remainder):
        assert any("not declared in US1.writes" in refusal for refusal in refusals)


def test_two_unbuilt_stories_still_need_their_merge_edge(tmp_path: Path) -> None:
    """The control: a landed bystander settles nothing between the other two."""
    record = _record(["US1", "US2", "US3"])
    record["stories"]["US2"]["shared_writes"] = [_shared("factory/two.py", "US3", "merge_order")]
    target, specs_root, spec_dir = _fixture(tmp_path, record)
    spec_path = spec_dir / "spec.md"
    spec_path.write_text(
        spec_path.read_text(encoding="utf-8")
        .replace("\n\n\n### User Story 1", "\n- **FR-003**: US3 MUST land its bounded work.\n\n### User Story 1")
        .replace(
            "\n## Work Graph\n",
            "\n### User Story 3 - Story 3 works (Priority: P1)\n\nAs the operator, I want story 3.\n\n"
            "**Acceptance Scenarios**:\n\n"
            "1. **Given** story 3, **When** it runs, **Then** it succeeds.\n\n## Work Graph\n",
        )
        .replace("implements: [FR-002]\n", "implements: [FR-002]\nUS3:\n  depends_on: []\n  implements: [FR-003]\n"),
        encoding="utf-8",
    )
    _write(spec_dir / "tasks.md", _tasks() + "\n## Phase 3: User Story 3\n\n- [ ] T003 [US3-S1] edit `factory/three.py`\n")

    delta = _delta(spec_dir, target, specs_root)
    assert [node.id for node in delta.nodes] == ["us2", "us3"]
    refusals = _record_findings(delta, spec_dir, target, specs_root).refusals
    assert any("no corresponding merge edge" in refusal for refusal in refusals), refusals

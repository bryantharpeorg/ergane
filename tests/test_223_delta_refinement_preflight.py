from __future__ import annotations

import dataclasses
import json
import subprocess
from pathlib import Path
from typing import Any

import yaml

from factory.cli.nouns.build import load_workgraph as load_shipped_workgraph
from factory.config import Persona, WriteScope
from factory.spec.refinement import check_refinement_record
from factory.workgraph.cli import load_workgraph as load_legacy_workgraph
from factory.workgraph.delta import derive_delta, fingerprint_for
from factory.workgraph.derive import derive_workgraph
from factory.workgraph.models import WorkGraph, WorkGraphError, validate_workgraph
from factory.workgraph.preflight import prompt_assembly_preflight


SPEC = (Path(__file__).parent / "fixtures/workgraph/valid_epic/spec.md").read_text(
    encoding="utf-8"
)
TWO_STORY_SPEC = (
    SPEC.split("### User Story 3", 1)[0]
    + SPEC.split("### Edge Cases", 1)[1]
).replace(
    "- **FR-004**: The system MUST list a reader's own links newest first, and MUST NOT include links saved by another reader.\n",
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
    (spec_dir / "spec.md").write_text(TWO_STORY_SPEC, encoding="utf-8")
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


def _delta(root: Path, *, revision: str = REVISION) -> WorkGraph:
    baseline = {
        "US1": {
            "commit": revision,
            "fingerprint": fingerprint_for(SPEC, "US1"),
        }
    }
    return derive_delta(TWO_STORY_SPEC, baseline=baseline, **_identity(root)).graph


def _round_trip(graph: WorkGraph, root: Path) -> tuple[WorkGraph, WorkGraph]:
    location = root / "workgraph.json"
    location.write_text(json.dumps(dataclasses.asdict(graph)), encoding="utf-8")
    return load_legacy_workgraph(location), load_shipped_workgraph(location)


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
    legacy, shipped = _round_trip(graph, root)
    assert legacy.satisfied_stories == shipped.satisfied_stories == {"US1": revision}
    assert {node.story_key for node in shipped.nodes} == {"US2"}
    report = check_refinement_record(
        spec_dir,
        graph=legacy,
        target_repo=target,
        specs_root=root / "specs",
    )
    assert report.refusals == ()
    assert prompt_assembly_preflight(shipped, spec_dir) == []


def test_validation_refuses_overlap_and_malformed_provenance():
    base = _delta(Path("/tmp/test-223-account"))
    cases = [
        dataclasses.replace(base, satisfied_stories={"US2": REVISION}),
        dataclasses.replace(base, satisfied_stories={"US1": "abc123"}),
        dataclasses.replace(base, satisfied_stories={"US1": {}}),
    ]
    for graph in cases:
        try:
            validate_workgraph(graph, REGISTRY)
        except WorkGraphError as error:
            assert "satisfied stor" in str(error)
        else:
            raise AssertionError("invalid satisfied account was accepted")


def test_refinement_missing_and_invented_stories_refuse_identically(tmp_path):
    root = tmp_path
    target = _target(root)
    revision = _head_revision(target)
    spec_dir = _spec_dir(root)
    graph = _delta(root)
    _write_record(
        spec_dir,
        _record({"US2": _story_record("factory/two.py")}, revision),
    )
    direct = check_refinement_record(
        spec_dir,
        graph=graph,
        target_repo=target,
        specs_root=root / "specs",
    )
    roadmap = prompt_assembly_preflight(graph, spec_dir)
    assert any("missing US1" in refusal for refusal in direct.refusals)
    assert any("missing US1" in finding.detail for finding in roadmap)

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
        spec_dir,
        graph=graph,
        target_repo=target,
        specs_root=root / "specs",
    )
    roadmap_extra = prompt_assembly_preflight(graph, spec_dir)
    assert any("extra US4" in refusal for refusal in direct_extra.refusals)
    assert any("extra US4" in finding.detail for finding in roadmap_extra)


def test_legacy_full_graph_passes_and_unexplained_remainder_refuses(tmp_path):
    root = tmp_path
    target = _target(root)
    revision = _head_revision(target)
    spec_dir = _spec_dir(root)
    full = derive_workgraph(SPEC, **_identity(root))
    assert full.satisfied_stories == {}
    legacy, shipped = _round_trip(full, root)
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
        spec_dir,
        graph=shipped,
        target_repo=target,
        specs_root=root / "specs",
    ).refusals == ()

    remainder = dataclasses.replace(full, nodes=full.nodes[1:])
    _write_record(spec_dir, record)
    report = check_refinement_record(
        spec_dir,
        graph=remainder,
        target_repo=target,
        specs_root=root / "specs",
    )
    assert any("extra US1" in refusal for refusal in report.refusals)

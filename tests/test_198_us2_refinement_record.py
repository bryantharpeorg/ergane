"""198-US2: refinement records are checked at validation and dispatch boundaries.

The fixtures are synthetic trios created under `tmp_path`; tests assert only the
report those runs return and the hash difference their own runs made. Nothing in
this module contacts a provider, runs a declared gate, or touches a real operator
home.
"""

from __future__ import annotations

import hashlib
import asyncio
import json
import socket
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any, Iterable

import pytest
import yaml

from factory.workgraph.derive import derive_workgraph
from factory.workgraph.models import WorkGraph
from factory.workgraph.preflight import prompt_assembly_preflight
from factory.spec import validate_spec
from factory.spec.refinement import check_refinement_record

RECORD_SECTION = "## Refinement Record\n\n```yaml\n{record}\n```\n"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _spec_body(stories: Iterable[int] = (1, 2)) -> str:
    requirements = "\n".join(
        f"- **FR-{number:03d}**: Story {number} MUST do its bounded work."
        for number in stories
    )
    sections = []
    graph = []
    for number in stories:
        sections.append(
            f"\n### User Story {number} - Story {number} works (Priority: P{n})"
            if False
            else f"\n### User Story {number} - Story {number} works (Priority: P1)\n\n"
            f"As the operator, I want story {number}.\n\n"
            "**Acceptance Scenarios**:\n\n"
            f"1. **Given** story {number}, **When** it runs, **Then** it reports success.\n"
        )
        graph.append(
            f"US{number}:\n  depends_on: []\n  implements: [FR-{number:03d}]\n"
        )
    return (
        "---\nstate: draft\n---\n\n"
        "# Feature Specification: Refinement record fixture\n\n"
        "## Requirements *(mandatory)*\n\n"
        f"{requirements}\n\n"
        + "".join(sections)
        + "\n## Work Graph\n\n```yaml\n"
        + "".join(graph)
        + "```\n"
    )


def _tasks(paths: dict[str, str]) -> str:
    by_story: dict[str, list[str]] = {}
    for story, path in paths.items():
        by_story.setdefault(story, []).append(
            f"- [ ] T{len(by_story[story]) + 1:03d} [US{story[2:]}-S1] edit `{path}`\n"
        )
    phases = []
    for story in sorted(by_story):
        phases.append(f"## Phase 1: User Story {story[2:]}\n\n" + "".join(by_story[story]))
    return "# Tasks\n\n" + "".join(phases)


def _story_record(*, story: str = "US1", test_path: str, write_path: str) -> dict[str, Any]:
    return {
        "tests": [
            {
                "path": test_path,
                "status": "new",
                "disposition": "add",
                "assertion": "the bounded behavior is asserted",
                "decision": "spec.md:FR-001",
            }
        ],
        "preserved_behavior": ["the bounded behavior remains deterministic"],
        "checks": {
            "development": ["uv run pytest tests/example.py"],
            "handoff": "declared_gates",
            "independent": "declared_pipeline",
            "release": ["release owner: docs/decisions.md"],
        },
        "writes": [write_path],
        "no_write_reason": "",
        "shared_writes": [],
        "open_questions": [],
    }


def _record(stories: dict[str, dict[str, Any]], *, revision: str = "HEAD") -> dict[str, Any]:
    return {
        "version": 1,
        "reviewed_revision": revision,
        "stories": stories,
    }


def _trio(
    root: Path,
    name: str = "001-refinement",
    *,
    paths: dict[str, str] | None = None,
    record: dict[str, Any] | None = None,
) -> Path:
    spec_dir = root / name
    paths = paths or {"US1": "factory/one.py", "US2": "factory/two.py"}
    _write(spec_dir / "spec.md", _spec_body())
    _write(spec_dir / "tasks.md", _tasks(paths))
    plan = "# Plan\n\nBounded work.\n"
    if record is not None:
        plan += "\n" + RECORD_SECTION.format(record=yaml.safe_dump(record, sort_keys=False))
    _write(spec_dir / "plan.md", plan)
    return spec_dir


def _target(root: Path, name: str = "target") -> Path:
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "ergane.yaml").write_text(
        "version: 1\ngates:\n  test: 'uv run pytest'\n",
        encoding="utf-8",
    )
    _write(repo / "docs" / "decisions.md", "# Decisions\n")
    _write(repo / "factory" / "one.py", "ONE = 1\n")
    _write(repo / "factory" / "two.py", "TWO = 2\n")
    _write(repo / "tests" / "example.py", "def test_example(): pass\n")
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=t@example", "-c", "user.name=T", "commit", "-qm", "fixture"],
        check=True,
    )
    return repo


def _derive(spec_dir: Path, target: Path, specs_root: Path) -> WorkGraph:
    return derive_workgraph(
        (spec_dir / "spec.md").read_text(encoding="utf-8"),
        epic_id=spec_dir.name,
        feature=spec_dir.name,
        specs_root=str(specs_root),
        target_repo=str(target),
        tasks_text=(spec_dir / "tasks.md").read_text(encoding="utf-8"),
    )


def _tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _block_commands(monkeypatch: pytest.MonkeyPatch, marker: str) -> None:
    for name in ("run", "check_call", "check_output", "Popen"):
        original = getattr(subprocess, name)

        def wrapper(*args: Any, _name=name, _original=original, **kwargs: Any):
            command = kwargs.get("args", args[0] if args else None)
            if command is not None and marker in str(command):
                raise AssertionError(f"declared command was executed in {_name}")
            return _original(*args, **kwargs)

        monkeypatch.setattr(subprocess, name, wrapper)


def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any):
        raise AssertionError("validation performed network access")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def test_valid_record_reports_same_checked_layers_from_library_and_cli(tmp_path, monkeypatch):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    spec_dir = _trio(specs_root, record=record)
    monkeypatch.chdir(tmp_path)
    _block_commands(monkeypatch, "uv run pytest")
    _block_network(monkeypatch)
    before = (_tree_hash(spec_dir), _tree_hash(target))
    library = validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root))
    assert "refinement_record" in library.checked
    assert library.refusals == []
    after = (_tree_hash(spec_dir), _tree_hash(target))
    assert before == after

    from factory.cli.main import main
    import contextlib, io
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        code = main(["spec", "validate", str(spec_dir), "--target-repo", str(target), "--specs-root", str(specs_root), "--json"])
    assert code == 0
    cli = json.loads(stdout.getvalue())
    normalized = asdict(library)
    normalized.pop("judge_evidence")
    for key in ("checked", "skipped", "findings", "information"):
        assert cli[key] == normalized[key]


def test_valid_record_is_checked_with_graph_semantics(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()
    assert report.checked == ("coverage", "references", "contention")


def test_missing_record_is_legacy_skipped(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    spec_dir = _trio(specs_root)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()
    assert report.checked == ()
    assert report.skipped == ("legacy absence: refinement record not checked",)


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (_record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py")}), "coverage"),
        (_record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US3": _story_record(test_path="tests/example.py", write_path="factory/two.py")}), "coverage"),
        ({**_record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")}), "version": 2}, "version"),
        ({**_record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")}), "extra": True}, "unsupported"),
        ({**_record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")}), "reviewed_revision": ""}, "revision"),
    ],
)
def test_structural_and_coverage_refusals_name_owner(tmp_path, record, expected):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert len(report.refusals) == 1
    if expected == "coverage":
        assert "record.stories" in report.refusals[0]
    elif expected == "version":
        assert "record.version" in report.refusals[0]
    elif expected == "unsupported":
        assert "unsupported keys" in report.refusals[0]
    else:
        assert "reviewed_revision" in report.refusals[0]


@pytest.mark.parametrize(
    "yaml_text,expected",
    [
        ("", "empty"),
        ("version: 1\n&anchor\n", "anchor"),
        ("version: !!str 1\n", "tag"),
        ("version: 1\nstories: &a {}\nreviewed_revision: *a\n", "alias"),
        ("version: 1\nstories: {}\nreviewed_revision: HEAD\nreviewed_revision: HEAD\n", "duplicate"),
    ],
)
def test_parser_refuses_unsupported_yaml_shapes(tmp_path, yaml_text, expected):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    spec_dir = _trio(specs_root)
    (spec_dir / "plan.md").write_text("# Plan\n\n" + RECORD_SECTION.format(record=yaml_text), encoding="utf-8")
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert len(report.refusals) == 1
    assert expected in report.refusals[0]
    assert "US1" not in report.refusals[0]


@pytest.mark.parametrize(
    "mutation,expected",
    [
        ("missing-test", "US1.tests"),
        ("existing-missing", "US1.tests[0].path"),
        ("unsafe-path", "US1.tests[0].path"),
        ("replacement-no-assertion", "US1.tests[0].assertion"),
        ("open-question", "US1.open_questions"),
    ],
)
def test_reference_and_decision_refusals_accumulate(tmp_path, mutation, expected):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    story = record["stories"]["US1"]
    if mutation == "missing-test":
        story["tests"] = []
        story["no_test_change_reason"] = ""
    elif mutation == "existing-missing":
        story["tests"][0]["status"] = "existing"
        story["tests"][0]["disposition"] = "preserve"
        story["tests"][0]["path"] = "tests/missing.py"
    elif mutation == "unsafe-path":
        story["tests"][0]["path"] = "../outside.py"
    elif mutation == "replacement-no-assertion":
        story["tests"][0]["status"] = "existing"
        story["tests"][0]["disposition"] = "replace"
        story["tests"][0]["assertion"] = ""
    elif mutation == "open-question":
        story["open_questions"] = ["Which product behavior wins?"]
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals
    assert expected in report.refusals[0]


def test_handoff_cannot_be_development_subset(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    record["stories"]["US1"]["checks"]["handoff"] = "development-only"
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert "US1.checks.handoff" in report.refusals[0]
    assert "declared_gates" in report.refusals[0]


def test_shared_writes_use_graph_order(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    paths = {"US1": "factory/shared.py", "US2": "factory/shared.py"}
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/shared.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/shared.py")})
    record["stories"]["US1"]["shared_writes"] = [{
        "path": "factory/shared.py", "other_spec": "001-refinement", "other_story": "US2",
        "disposition": "merge_order", "reason": "US2 waits for the US1 merge",
    }]
    spec_dir = _trio(specs_root, record=record, paths=paths)
    graph = _derive(spec_dir, target, specs_root)
    assert graph.inferred_edges
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()


def test_unowned_shared_write_is_refused(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    record["stories"]["US1"]["shared_writes"] = [{
        "path": "factory/shared.py", "other_spec": "001-refinement", "other_story": "US2",
        "disposition": "merge_order", "reason": "ordered",
    }]
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert "US1.shared_writes[0]" in report.refusals[0]
    assert any("not declared in US1.writes" in refusal for refusal in report.refusals)


def test_missing_corpus_is_skipped_not_success(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    record["stories"]["US1"]["shared_writes"] = [{
        "path": "factory/one.py", "other_spec": "999-missing", "other_story": "US1",
        "disposition": "merge_order", "reason": "other spec should be available",
    }]
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()
    assert report.skipped
    assert "cross-spec" in report.skipped[0]


def test_missing_target_remains_unavailable(tmp_path):
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, tmp_path / "absent-target", specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=tmp_path / "absent-target", specs_root=specs_root)
    assert report.refusals == ()
    assert report.checked == ("coverage", "contention")
    assert "target unavailable" in report.skipped[0]


def test_dispatch_preflight_refuses_invalid_record(tmp_path, monkeypatch):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root))
    assert report.verdict == "pass"
    record["stories"]["US1"]["open_questions"] = ["Changed after validation"]
    (spec_dir / "plan.md").write_text(
        "# Plan\n\n" + RECORD_SECTION.format(record=yaml.safe_dump(record, sort_keys=False)),
        encoding="utf-8",
    )
    findings = prompt_assembly_preflight(graph, spec_dir)
    assert [finding.check for finding in findings] == ["refinement-record"]
    assert findings[0].transport is False


def test_direct_build_preflight_refuses_after_changed_record(tmp_path, monkeypatch):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    assert validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root)).verdict == "pass"
    record["stories"]["US1"]["open_questions"] = ["changed after validation"]
    (spec_dir / "plan.md").write_text(
        "# Plan\n\n" + RECORD_SECTION.format(record=yaml.safe_dump(record, sort_keys=False)),
        encoding="utf-8",
    )

    async def reject_attempt(*args: Any, **kwargs: Any):
        raise AssertionError("attempt start was reached")

    import factory.cli.nouns.build as build_module

    monkeypatch.setattr(build_module, "engine_skew_findings", lambda: [])
    monkeypatch.setattr(build_module, "landing_readiness_preflight", lambda graph, root: [])
    async def fake_aliases(*args: Any, **kwargs: Any):
        return []
    monkeypatch.setattr(build_module, "check_aliases", fake_aliases)
    class _FakeClient:
        async def aclose(self) -> None:
            pass

    monkeypatch.setattr(build_module, "_open_preflight_client", lambda: _FakeClient())
    monkeypatch.setattr(build_module, "_connect", reject_attempt)
    findings = asyncio.run(build_module._run_preflight(graph))
    assert [finding.check for finding in findings] == ["refinement-record"]


def test_roadmap_preflight_refuses_after_changed_record(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    assert validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root)).verdict == "pass"
    record["stories"]["US1"]["tests"][0]["path"] = "tests/changed-after-validation.py"
    record["stories"]["US1"]["tests"][0]["status"] = "existing"
    record["stories"]["US1"]["tests"][0]["disposition"] = "preserve"
    (spec_dir / "plan.md").write_text(
        "# Plan\n\n" + RECORD_SECTION.format(record=yaml.safe_dump(record, sort_keys=False)),
        encoding="utf-8",
    )

    from types import SimpleNamespace
    from factory.activities import roadmap_activities

    request = SimpleNamespace(graph=graph, specs_root=str(specs_root), spec_dir=spec_dir.name, proxy_url="")
    monkeypatch = pytest.MonkeyPatch()
    with monkeypatch.context() as patch:
        class _FakeClient:
            async def list_model_ids(self):
                return set()
            async def list_key_aliases(self):
                return set()
            async def aclose(self):
                pass
        patch.setattr(roadmap_activities, "_preflight_factory_root", lambda: tmp_path)
        patch.setattr(roadmap_activities, "_preflight_registry", lambda: {})
        patch.setattr(roadmap_activities, "_preflight_client", lambda url: _FakeClient())
        async def fake_aliases(*args: Any, **kwargs: Any):
            return []
        patch.setattr(roadmap_activities, "landing_readiness_preflight", lambda graph, root: [])
        patch.setattr(roadmap_activities, "check_aliases", fake_aliases)
        findings = asyncio.run(roadmap_activities.preflight_spec(request))
    assert [finding.check for finding in findings] == ["refinement-record"]


def test_pass_edge_is_not_merge_order(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    paths = {"US1": "factory/shared.py", "US2": "factory/shared.py"}
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/shared.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/shared.py")})
    record["stories"]["US1"]["shared_writes"] = [{
        "path": "factory/shared.py", "other_spec": "001-refinement", "other_story": "US2",
        "disposition": "merge_order", "reason": "must land before US2",
    }]
    spec_dir = _trio(specs_root, record=record, paths=paths)
    spec_text = (spec_dir / "spec.md").read_text(encoding="utf-8").replace(
        "US2:\n  depends_on: []", "US2:\n  depends_on: [US1]"
    )
    (spec_dir / "spec.md").write_text(spec_text, encoding="utf-8")
    graph = _derive(spec_dir, target, specs_root)
    assert graph.inferred_edges == []
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert "pass-edge" in "\n".join(report.refusals).lower() or "no corresponding merge edge" in "\n".join(report.refusals)


def test_single_integration_writer_is_accepted(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    paths = {"US1": "factory/shared.py", "US2": "factory/integration-input.py"}
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/shared.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/integration-input.py")})
    record["stories"]["US1"]["shared_writes"] = [{
        "path": "factory/shared.py", "other_spec": "001-refinement", "other_story": "US2",
        "disposition": "integration_owner", "reason": "US2 supplies an integration input",
    }]
    spec_dir = _trio(specs_root, record=record, paths=paths)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()


def test_justified_concurrency_requires_matching_declarations(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    paths = {"US1": "factory/shared.py", "US2": "factory/shared.py"}
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/shared.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/shared.py")})
    record["stories"]["US1"]["shared_writes"] = [{
        "path": "factory/shared.py", "other_spec": "001-refinement", "other_story": "US2",
        "disposition": "concurrent", "reason": "writes are disjoint sections",
    }]
    spec_dir = _trio(specs_root, record=record, paths=paths)
    spec_text = (spec_dir / "spec.md").read_text(encoding="utf-8")
    spec_text = spec_text.replace(
        "US1:\n  depends_on: []", "US1:\n  depends_on: []\n  concurrent_with: [US2]"
    ).replace(
        "US2:\n  depends_on: []", "US2:\n  depends_on: []\n  concurrent_with: [US1]"
    )
    (spec_dir / "spec.md").write_text(spec_text, encoding="utf-8")
    graph = _derive(spec_dir, target, specs_root)
    assert graph.inferred_edges == []
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()


def test_cross_spec_merge_order_checks_available_corpus(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    record["stories"]["US1"]["shared_writes"] = [{
        "path": "factory/one.py", "other_spec": "002-other", "other_story": "US1",
        "disposition": "merge_order", "reason": "the other spec lands first",
    }]
    spec_dir = _trio(specs_root, record=record)
    other = specs_root / "002-other"
    other.mkdir()
    (other / "spec.md").write_text(_spec_body(stories=(1,)), encoding="utf-8")
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()


def test_structurally_complete_contradiction_is_not_semantic_approval(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    record["stories"]["US1"]["tests"][0]["status"] = "existing"
    record["stories"]["US1"]["tests"][0]["disposition"] = "replace"
    record["stories"]["US1"]["tests"][0]["assertion"] = "the old behavior remains exactly as before"
    record["stories"]["US1"]["preserved_behavior"] = ["the old behavior remains exactly as before"]
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()
    assert report.checked == ("coverage", "references", "contention")
    assert "semantic correctness not reviewed" in report.skipped[0]
    assert "record completeness is not semantic approval" in report.skipped[0]

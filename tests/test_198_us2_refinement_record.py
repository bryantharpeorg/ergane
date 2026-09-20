"""198-US2: refinement records are checked at validation and dispatch boundaries.

The fixtures are synthetic trios created under `tmp_path`; tests assert only the
report those runs return and the hash difference their own runs made. Nothing in
this module contacts a provider, runs a declared gate, or touches a real operator
home.
"""

from __future__ import annotations

import hashlib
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
    def refuse(name: str, *args: Any, **kwargs: Any):
        command = kwargs.get("args", args[0] if args else None)
        if command is not None and marker in str(command):
            raise AssertionError(f"declared command was executed in {name}")
        original = getattr(subprocess, name)
        return original(*args, **kwargs)

    for name in ("run", "check_call", "check_output", "Popen"):
        monkeypatch.setattr(subprocess, name, lambda value, name=name: refuse(name, value))
    monkeypatch.setattr(subprocess, "call", lambda *args, **kwargs: refuse("run", *args, **kwargs))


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
    assert report.refusals == []
    assert report.checked == ("coverage", "references", "contention")


def test_missing_record_is_legacy_skipped(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    spec_dir = _trio(specs_root)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == []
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
    assert "US1" in report.refusals[0] or "US2" in report.refusals[0] or "stories" in report.refusals[0]
    assert expected in report.refusals[0]


@pytest.mark.parametrize(
    "yaml_text,expected",
    [
        ("", "empty"),
        ("version: 1\n&anchor\n", "anchor"),
        ("version: !!str 1\n", "tag"),
        ("version: 1\nstories: &a {}\nreviewed_revision: *a\n", "alias"),
        ("version: 1\nstories: {}\nreviewed_revision: HEAD\nreviewed_revision: HEAD\n", "mapping"),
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
    record["stories"]["US1"]["checks"]["handoff"] = record["stories"]["US1"]["checks"]["development"]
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
    assert report.refusals == []


def test_unowned_shared_write_is_refused(tmp_path):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    record["stories"]["US1"]["shared_writes"] = [{
        "path": "factory/one.py", "other_spec": "001-refinement", "other_story": "US2",
        "disposition": "merge_order", "reason": "ordered",
    }]
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert "US1.shared_writes[0]" in report.refusals[0]
    assert "not declared in US1.writes" in report.refusals[0]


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
    assert report.refusals == []
    assert report.skipped
    assert "cross-spec" in report.skipped[0]


def test_missing_target_remains_unavailable(tmp_path):
    specs_root = tmp_path / "specs"
    record = _record({"US1": _story_record(test_path="tests/example.py", write_path="factory/one.py"), "US2": _story_record(test_path="tests/example.py", write_path="factory/two.py")})
    spec_dir = _trio(specs_root, record=record)
    graph = _derive(spec_dir, tmp_path / "absent-target", specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=tmp_path / "absent-target", specs_root=specs_root)
    assert report.refusals == []
    assert report.checked == ("coverage",)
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

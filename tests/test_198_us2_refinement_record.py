from __future__ import annotations

import asyncio
import contextlib
import hashlib
import io
import json
import socket
import subprocess
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable

import pytest
import yaml

import factory.cli.nouns.build as build_module
from factory.activities import roadmap_activities
from factory.cli.main import main
from factory.spec import validate_spec
from factory.spec.refinement import check_refinement_record
from factory.workgraph.derive import derive_workgraph
from factory.workgraph.models import WorkGraph
from factory.workgraph.preflight import prompt_assembly_preflight

SECTION = "## Refinement Record\n\n```yaml\n{record}\n```\n"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _spec_body(stories: Iterable[int] = (1, 2)) -> str:
    requirements = "\n".join(
        f"- **FR-{number:03d}**: Story {number} MUST do its bounded work."
        for number in stories
    )
    body = ""
    graph = ""
    for number in stories:
        body += (
            f"\n### User Story {number} - Story {number} works (Priority: P1)\n\n"
            f"As the operator, I want story {number}.\n\n**Acceptance Scenarios**:\n\n"
            f"1. **Given** story {number}, **When** it runs, **Then** it reports success.\n"
        )
        graph += f"US{number}:\n  depends_on: []\n  implements: [FR-{number:03d}]\n"
    return (
        "---\nstate: draft\n---\n\n# Feature Specification: Refinement record fixture\n\n"
        f"## Requirements *(mandatory)*\n\n{requirements}\n\n{body}"
        f"\n## Work Graph\n\n```yaml\n{graph}```\n"
    )


def _tasks(paths: dict[str, str]) -> str:
    by_story: dict[str, list[str]] = {}
    for story, path in paths.items():
        number = len(by_story.setdefault(story, []))
        by_story[story].append(f"- [ ] T{number + 1:03d} [US{story[2:]}-S1] edit `{path}`\n")
    return "# Tasks\n\n" + "".join(
        f"## Phase 1: User Story {story[2:]}\n\n" + "".join(lines)
        for story, lines in sorted(by_story.items())
    )


def _story_record(test_path: str, write_path: str) -> dict[str, Any]:
    return {
        "tests": [{
            "path": test_path,
            "status": "new",
            "disposition": "add",
            "assertion": "the bounded behavior is asserted",
            "decision": "spec.md:FR-001",
        }],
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
    return {"version": 1, "reviewed_revision": revision, "stories": stories}


def _pair(one: str = "factory/one.py", two: str = "factory/two.py") -> dict[str, Any]:
    return _record({
        "US1": _story_record("tests/example.py", one),
        "US2": _story_record("tests/example.py", two),
    })


def _shared_write(
    path: str,
    story: str = "US2",
    disposition: str = "merge_order",
    other_spec: str = "001-refinement",
) -> dict[str, Any]:
    return {
        "path": path,
        "other_spec": other_spec,
        "other_story": story,
        "disposition": disposition,
        "reason": "the graph records this ordering",
    }


def _trio(root: Path, name: str = "001-refinement", *, paths: dict[str, str] | None = None) -> Path:
    spec_dir = root / name
    paths = paths or {"US1": "factory/one.py", "US2": "factory/two.py"}
    _write(spec_dir / "spec.md", _spec_body())
    _write(spec_dir / "tasks.md", _tasks(paths))
    _write(spec_dir / "plan.md", "# Plan\n\nBounded work.\n")
    return spec_dir


def _write_record(spec_dir: Path, record: Any, sections: int = 1) -> None:
    rendered = record if isinstance(record, str) else yaml.safe_dump(record, sort_keys=False)
    (spec_dir / "plan.md").write_text(
        "# Plan\n\n" + SECTION.format(record=rendered) * sections, encoding="utf-8"
    )


def _target(root: Path, name: str = "target") -> Path:
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "ergane.yaml").write_text("version: 1\ngates:\n  test: 'uv run pytest'\n", encoding="utf-8")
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


def _checked(root: Path, record: Any = None, *, paths: dict[str, str] | None = None, sections: int = 1):
    target = _target(root)
    specs_root = root / "specs"
    spec_dir = _trio(specs_root, paths=paths)
    if record is not None:
        _write_record(spec_dir, record, sections)
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    return target, specs_root, spec_dir, graph, report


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


class _FakeProxyClient:
    async def list_model_ids(self):
        return set()

    async def list_key_aliases(self):
        return set()

    async def aclose(self):
        pass

    async def start_workflow(self, *args: Any, **kwargs: Any):
        raise AssertionError("attempt start was reached")


async def _fake_connect(*args: Any, **kwargs: Any):
    return _FakeProxyClient()


async def _empty_aliases(*args: Any, **kwargs: Any):
    return []


def test_valid_record_reports_same_checked_layers_from_library_and_cli(tmp_path, monkeypatch):
    target = _target(tmp_path)
    specs_root = tmp_path / "specs"
    spec_dir = _trio(specs_root)
    _write_record(spec_dir, _pair())
    monkeypatch.chdir(tmp_path)
    _block_commands(monkeypatch, "uv run pytest")
    _block_network(monkeypatch)
    before = (_tree_hash(spec_dir), _tree_hash(target))
    library = validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root))
    assert "refinement_record" in library.checked
    assert library.refusals == []
    assert before == (_tree_hash(spec_dir), _tree_hash(target))

    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout):
        command = ["spec", "validate", str(spec_dir), "--target-repo", str(target), "--specs-root", str(specs_root), "--json"]
        code = main(command)
    assert code == 0
    cli = json.loads(stdout.getvalue())
    normalized = asdict(library)
    normalized.pop("judge_evidence")
    for key in ("checked", "skipped", "findings", "information"):
        assert cli[key] == normalized[key]


def test_valid_record_is_checked_with_graph_semantics(tmp_path):
    report = _checked(tmp_path, _pair())[4]
    assert report.refusals == ()
    assert report.checked == ("coverage", "references", "contention")


def test_missing_record_is_legacy_skipped(tmp_path):
    report = _checked(tmp_path)[4]
    assert report.refusals == ()
    assert report.checked == ()
    assert report.skipped == ("legacy absence: refinement record not checked",)


def _story() -> dict[str, Any]:
    return _story_record("tests/example.py", "factory/one.py")


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (_record({"US1": _story()}), "coverage"),
        (_record({f"US{number}": _story() for number in range(1, 4)}), "coverage"),
        ({**_pair(), "version": 2}, "version"),
        ({**_pair(), "extra": True}, "unsupported"),
        ({**_pair(), "reviewed_revision": ""}, "revision"),
    ],
)
def test_structural_and_coverage_refusals_name_owner(tmp_path, record, expected):
    report = _checked(tmp_path, record)[4]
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
    report = _checked(tmp_path, yaml_text)[4]
    assert len(report.refusals) == 1
    assert expected in report.refusals[0]
    assert "US1" not in report.refusals[0]


def test_duplicate_record_sections_are_refused(tmp_path):
    report = _checked(tmp_path, _pair(), sections=2)[4]
    assert "more than one '## Refinement Record' section" in report.refusals[0]


@pytest.mark.parametrize(
    "yaml_text,expected",
    [
        ("x: " + "a" * 100_000, "over the 98304 byte limit"),
        ("stories:\n" + "- x\n" * 257, "more than 256 stories"),
    ],
)
def test_parser_refuses_bounds(tmp_path, yaml_text, expected):
    report = _checked(tmp_path, yaml_text)[4]
    assert len(report.refusals) == 1
    assert expected in report.refusals[0]


def test_record_past_the_former_64_kib_bound_is_accepted(tmp_path):
    record = _pair()
    record["stories"]["US1"]["tests"][0]["assertion"] += " " + "a" * 80_000
    assert 64 * 1024 < len(yaml.safe_dump(record, sort_keys=False).encode()) < 96 * 1024
    report = _checked(tmp_path, record)[4]
    assert report.refusals == ()


def _mutate(record: dict[str, Any], mutation: str) -> None:
    story = record["stories"]["US1"]
    test = story["tests"][0]
    if mutation == "missing-test":
        story["tests"] = []
    elif mutation == "existing-missing":
        test.update(status="existing", disposition="preserve", path="tests/missing.py")
    elif mutation == "unsafe-path":
        test["path"] = "../outside.py"
    elif mutation == "replacement-no-assertion":
        test.update(status="existing", disposition="replace", assertion="")
    elif mutation == "open-question":
        story["open_questions"] = ["Which product behavior wins?"]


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
    record = _pair()
    _mutate(record, mutation)
    report = _checked(tmp_path, record)[4]
    assert report.refusals
    assert expected in report.refusals[0]


def test_independent_refusals_accumulate_by_owner(tmp_path):
    record = _pair()
    story = record["stories"]["US1"]
    story["tests"][0]["path"] = "../outside.py"
    story["open_questions"] = ["Which product behavior wins?"]
    report = _checked(tmp_path, record)[4]
    assert len(report.refusals) >= 2
    assert "US1.tests[0].path" in report.refusals[0]
    assert "US1.open_questions" in report.refusals[1]


@pytest.mark.parametrize("field", ["handoff", "independent"])
def test_verification_boundaries_cannot_be_development_subsets(tmp_path, field):
    record = _pair()
    record["stories"]["US1"]["checks"][field] = "development-only"
    report = _checked(tmp_path, record)[4]
    assert f"US1.checks.{field}" in report.refusals[0]
    assert "declared_" in report.refusals[0]


def test_unsafe_write_reference_is_refused(tmp_path):
    record = _pair()
    record["stories"]["US1"]["writes"].append("../outside.py")
    report = _checked(tmp_path, record)[4]
    assert "US1.writes[1]: path must be target-relative and concrete" in report.refusals[0]


def test_shared_writes_use_graph_order(tmp_path):
    paths = {"US1": "factory/shared.py", "US2": "factory/shared.py"}
    record = _pair("factory/shared.py", "factory/shared.py")
    record["stories"]["US1"]["shared_writes"] = [_shared_write("factory/shared.py")]
    _, _, _, graph, report = _checked(tmp_path, record, paths=paths)
    assert graph.inferred_edges
    assert report.refusals == ()


def test_unowned_shared_write_is_refused(tmp_path):
    record = _pair()
    record["stories"]["US1"]["shared_writes"] = [_shared_write("factory/shared.py")]
    report = _checked(tmp_path, record)[4]
    assert "US1.shared_writes[0]" in report.refusals[0]
    assert any("not declared in US1.writes" in refusal for refusal in report.refusals)


def test_missing_corpus_is_skipped_not_success(tmp_path):
    record = _pair()
    record["stories"]["US1"]["shared_writes"] = [_shared_write("factory/one.py", other_spec="999-missing")]
    report = _checked(tmp_path, record)[4]
    assert report.refusals == ()
    assert report.skipped
    assert "cross-spec" in report.skipped[0]


def test_missing_target_remains_unavailable(tmp_path):
    specs_root = tmp_path / "specs"
    spec_dir = _trio(specs_root)
    _write_record(spec_dir, _pair())
    target = tmp_path / "absent-target"
    graph = _derive(spec_dir, target, specs_root)
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()
    assert report.checked == ("coverage", "contention")
    assert "target unavailable" in report.skipped[0]


def test_dispatch_preflight_refuses_invalid_record(tmp_path):
    record = _pair()
    target, specs_root, spec_dir, graph, _ = _checked(tmp_path, record)
    assert validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root)).verdict == "pass"
    record["stories"]["US1"]["open_questions"] = ["Changed after validation"]
    _write_record(spec_dir, record)
    findings = prompt_assembly_preflight(graph, spec_dir)
    assert [finding.check for finding in findings] == ["refinement-record"]
    assert findings[0].transport is False


def test_dispatch_preflight_refuses_unavailable_target(tmp_path):
    specs_root = tmp_path / "specs"
    spec_dir = _trio(specs_root)
    _write_record(spec_dir, _pair())
    target = tmp_path / "absent-target"
    graph = _derive(spec_dir, target, specs_root)
    findings = prompt_assembly_preflight(graph, spec_dir)
    assert [finding.check for finding in findings] == ["refinement-record"]
    assert "target unavailable" in findings[0].detail
    assert findings[0].transport is False


def _patch_build(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(build_module, "engine_skew_findings", lambda: [])
    monkeypatch.setattr(build_module, "_preflight_factory_root", lambda: tmp_path)
    monkeypatch.setattr(build_module, "landing_readiness_preflight", lambda graph, root: [])
    monkeypatch.setattr(build_module, "check_aliases", _empty_aliases)
    monkeypatch.setattr(build_module, "_open_preflight_client", lambda: _FakeProxyClient())
    monkeypatch.setattr(build_module, "_connect", _fake_connect)
    monkeypatch.setattr(build_module, "_cli_revision", lambda: None)


def _patch_roadmap(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(roadmap_activities, "_preflight_factory_root", lambda: tmp_path)
    monkeypatch.setattr(roadmap_activities, "_preflight_registry", lambda: {})
    monkeypatch.setattr(roadmap_activities, "_preflight_client", lambda url: _FakeProxyClient())
    monkeypatch.setattr(roadmap_activities, "landing_readiness_preflight", lambda graph, root: [])
    monkeypatch.setattr(roadmap_activities, "check_aliases", _empty_aliases)


def test_direct_build_preflight_refuses_after_changed_record(tmp_path, monkeypatch):
    record = _pair()
    target, specs_root, spec_dir, graph, _ = _checked(tmp_path, record)
    assert validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root)).verdict == "pass"
    record["stories"]["US1"]["open_questions"] = ["changed after validation"]
    _write_record(spec_dir, record)
    _patch_build(monkeypatch, tmp_path)
    findings = asyncio.run(build_module._run_preflight(graph))
    assert [finding.check for finding in findings] == ["refinement-record"]
    assert asyncio.run(build_module._start_epic(graph, "")) == 1


def test_roadmap_preflight_refuses_after_changed_record(tmp_path, monkeypatch):
    record = _pair()
    target, specs_root, spec_dir, graph, _ = _checked(tmp_path, record)
    assert validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root)).verdict == "pass"
    test = record["stories"]["US1"]["tests"][0]
    test.update(path="tests/changed-after-validation.py", status="existing", disposition="preserve")
    _write_record(spec_dir, record)
    request = SimpleNamespace(graph=graph, specs_root=str(specs_root), spec_dir=spec_dir.name, proxy_url="")
    _patch_roadmap(monkeypatch, tmp_path)
    findings = asyncio.run(roadmap_activities.preflight_spec(request))
    assert [finding.check for finding in findings] == ["refinement-record"]


def test_legacy_absence_still_proceeds_at_preflight_boundaries(tmp_path, monkeypatch):
    target, specs_root, spec_dir, graph, _ = _checked(tmp_path)
    assert validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root)).verdict == "pass"
    _patch_build(monkeypatch, tmp_path)
    with pytest.raises(AssertionError, match="attempt start"):
        asyncio.run(build_module._start_epic(graph, ""))

    request = SimpleNamespace(graph=graph, specs_root=str(specs_root), spec_dir=spec_dir.name, proxy_url="")
    _patch_roadmap(monkeypatch, tmp_path)
    assert asyncio.run(roadmap_activities.preflight_spec(request)) == []


def _replace(spec_dir: Path, old: str, new: str) -> None:
    spec_path = spec_dir / "spec.md"
    spec_path.write_text(spec_path.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")


def test_pass_edge_is_not_merge_order(tmp_path):
    paths = {"US1": "factory/shared.py", "US2": "factory/shared.py"}
    record = _pair("factory/shared.py", "factory/shared.py")
    record["stories"]["US2"]["shared_writes"] = [_shared_write("factory/shared.py", story="US1")]
    target, specs_root, spec_dir, _, _ = _checked(tmp_path, record, paths=paths)
    _replace(spec_dir, "US2:\n  depends_on: []", "US2:\n  depends_on: [US1]")
    graph = _derive(spec_dir, target, specs_root)
    assert graph.inferred_edges == []
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert any("no corresponding merge edge" in refusal for refusal in report.refusals)


def test_single_integration_writer_is_accepted(tmp_path):
    paths = {"US1": "factory/shared.py", "US2": "factory/integration-input.py"}
    record = _pair("factory/shared.py", "factory/integration-input.py")
    record["stories"]["US1"]["shared_writes"] = [_shared_write("factory/shared.py", disposition="integration_owner")]
    assert _checked(tmp_path, record, paths=paths)[4].refusals == ()


def test_justified_concurrency_requires_matching_declarations(tmp_path):
    paths = {"US1": "factory/shared.py", "US2": "factory/shared.py"}
    record = _pair("factory/shared.py", "factory/shared.py")
    record["stories"]["US1"]["shared_writes"] = [_shared_write("factory/shared.py", disposition="concurrent")]
    target, specs_root, spec_dir, _, report = _checked(tmp_path, record, paths=paths)
    assert "matching concurrent_with declarations" in report.refusals[0]
    _replace(spec_dir, "US1:\n  depends_on: []", "US1:\n  depends_on: []\n  concurrent_with: [US2]")
    _replace(spec_dir, "US2:\n  depends_on: []", "US2:\n  depends_on: []\n  concurrent_with: [US1]")
    graph = _derive(spec_dir, target, specs_root)
    assert graph.inferred_edges == []
    checked = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert checked.refusals == ()


def test_cross_spec_merge_order_requires_declared_prerequisite(tmp_path):
    record = _pair()
    record["stories"]["US1"]["shared_writes"] = [
        _shared_write("factory/one.py", story="US1", other_spec="002-other")
    ]
    target, specs_root, spec_dir, graph, _ = _checked(tmp_path, record)
    (specs_root / "002-other").mkdir()
    _write(specs_root / "002-other" / "spec.md", _spec_body(stories=(1,)))
    report = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert "001-refinement does not declare 002-other in depends_on_landed" in report.refusals[0]
    _replace(spec_dir, "state: draft", "state: draft\ndepends_on_landed: [002-other]")
    graph = _derive(spec_dir, target, specs_root)
    checked = check_refinement_record(spec_dir, graph=graph, target_repo=target, specs_root=specs_root)
    assert checked.refusals == ()


def test_unsafe_cross_spec_writer_is_refused(tmp_path):
    record = _pair()
    record["stories"]["US1"]["shared_writes"] = [
        _shared_write("factory/one.py", story="US1", other_spec="../target")
    ]
    report = _checked(tmp_path, record)[4]
    assert "other_spec: path must be target-relative and concrete" in report.refusals[0]


def test_cross_spec_concurrency_is_advisory_not_refusal(tmp_path):
    record = _pair()
    record["stories"]["US1"]["shared_writes"] = [
        _shared_write("factory/one.py", story="US1", disposition="concurrent", other_spec="002-other")
    ]
    specs_root = tmp_path / "specs"
    spec_dir = _trio(specs_root)
    _write_record(spec_dir, record)
    _write(specs_root / "002-other" / "spec.md", _spec_body(stories=(1,)))
    target = _target(tmp_path)
    graph = _derive(spec_dir, target, specs_root)
    report = validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root))
    assert report.refusals == []
    assert [finding.message for finding in report.advisories][-1:] == [
        "US1.shared_writes[0]: cross-spec concurrency is advisory only and must be resolved by final release ownership"
    ]


def test_structurally_complete_contradiction_is_not_semantic_approval(tmp_path):
    record = _pair()
    story = record["stories"]["US1"]
    story["tests"][0].update(
        status="existing", disposition="replace", assertion="the old behavior remains exactly as before"
    )
    story["preserved_behavior"] = ["the old behavior remains exactly as before"]
    report = _checked(tmp_path, record)[4]
    assert report.refusals == ()
    assert report.checked == ("coverage", "references", "contention")
    assert "semantic correctness not reviewed" in report.skipped[0]
    assert "record completeness is not semantic approval" in report.skipped[0]


def test_graph_failure_marks_graph_dependent_checks_unavailable(tmp_path):
    record = _pair()
    target, specs_root, spec_dir, _, _ = _checked(tmp_path, record)
    _replace(spec_dir, "US1:\n  depends_on: []", "US1:\n  depends_on: [US1]")
    report = check_refinement_record(spec_dir, graph=None, target_repo=target, specs_root=specs_root)
    assert report.refusals == ()
    assert report.checked == ("references",)
    assert "coverage: derived graph unavailable" in report.skipped[0]
    assert "contention: derived graph unavailable" in report.skipped[1]

"""272-US3: the declaration decides whether shared slices order or advise."""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

import pytest

from factory.cli.main import main
from factory.roadmap.models import RoadmapError, _cacheable_frontmatter, read_roadmap
from factory.spec import validate_spec
from factory.verify.factory_yaml import FactoryConfigError, parse_factory_config
from factory.workgraph import contention
from factory.workgraph.delta import derive_delta
from factory.workgraph.derive import DerivationError, derive_workgraph
from tests.test_colliding_slices_are_ordered import (
    CHAINED, DISJOINT, SHARED, node, respecified, tasks, work_graph,
)

ROOT = Path(__file__).resolve().parents[1]
OVERLAP = {**DISJOINT, "US3": [SHARED]}
MANIFEST = "version: 2\nruntime: bwrap\ngates:\n  test: 'uv run pytest -q'\n"


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def trio(tmp_path: Path, *, manifest: str = "", front: str | None = None,
         block: str | None = None, overlap: bool = True) -> tuple[Path, Path]:
    repo = tmp_path / "target"
    epic = repo / "specs" / "001-links"
    epic.mkdir(parents=True)
    (repo / "ergane.yaml").write_text(MANIFEST + manifest)
    text = respecified(block or work_graph())
    if front is not None:
        text = f"---\nstate: draft\nslice_contention: {front}\n---\n\n" + text
    (epic / "spec.md").write_text(text)
    (epic / "plan.md").write_text("# Plan\n\nImplement the three slices.\n")
    (epic / "tasks.md").write_text(tasks(OVERLAP if overlap else DISJOINT))
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.test",
        "commit", "-qm", "fixture")
    return repo, epic


def identity(repo: Path, epic: Path) -> dict[str, str]:
    return dict(epic_id=epic.name, feature=epic.name,
                specs_root=str(epic.parent), target_repo=str(repo))


def cli(repo: Path, epic: Path, *extra: str) -> int:
    return main(["spec", "derive", str(epic), "--target-repo", str(repo), *extra])


def validate(repo: Path, epic: Path):
    return validate_spec(epic, target_repo=str(repo), specs_root=str(epic.parent))


def findings(report):
    return [f for f in report.findings if f.layer == "slice_contention"]


def pair(message: str) -> None:
    assert all(value in message for value in ("US1", "US3", SHARED)), message


def roadmap(repo: Path, epic: Path):
    from factory.activities.roadmap_activities import DeriveInput, _derive_from_git
    return _derive_from_git(DeriveInput(
        spec_text=(epic / "spec.md").read_text(), **identity(repo, epic)))


@pytest.mark.parametrize(("declaration", "expected"), [
    ("", "advise"), ("order", "order"), ("advise", "advise"),
])
def test_s1_manifest_modes(declaration, expected):
    text = MANIFEST + (f"slice_contention: {declaration}\n" if declaration else "")
    assert parse_factory_config(text).slice_contention == expected


@pytest.mark.parametrize("value", ["sometimes", "null", "[]", "{}", "true", "3"])
def test_s1_manifest_refuses_other_values(value):
    with pytest.raises(FactoryConfigError) as caught:
        parse_factory_config(MANIFEST + f"slice_contention: {value}\n")
    assert caught.value.rule == "slice_contention"
    assert all(s in str(caught.value) for s in ("slice_contention", "order", "advise"))


def test_s1_v1_refuses_the_key():
    with pytest.raises(FactoryConfigError) as caught:
        parse_factory_config(MANIFEST.replace("version: 2", "version: 1") +
                             "slice_contention: order\n")
    assert "slice_contention" in str(caught.value)
    assert "unknown" in str(caught.value)


def test_s2_s3_default_advice_has_no_edge_and_reports_the_pair(tmp_path, capsys):
    repo, epic = trio(tmp_path)
    assert cli(repo, epic) == 0
    stderr = capsys.readouterr().err
    pair(stderr)
    assert "not ordered" in stderr and "advice is the default" in stderr
    graph = json.loads((epic / "workgraph.json").read_text())
    assert graph["inferred_edges"] == []
    assert graph["nodes"][2]["depends_on_merged"] == []
    report = validate(repo, epic)
    (finding,) = findings(report)
    assert finding.severity == "advisory"
    pair(finding.message)
    assert "not ordered" in finding.message and "advice is the default" in finding.message
    assert "slice_contention" in report.checked
    assert cli(repo, epic, "--json") == 0
    captured = capsys.readouterr()
    assert "not ordered" not in captured.err
    assert json.loads(captured.out)["graph"]["inferred_edges"] == []


def test_s4_advice_reports_the_would_be_cycle(tmp_path, capsys):
    repo, epic = trio(tmp_path, block=CHAINED)
    assert cli(repo, epic) == 0
    pair(capsys.readouterr().err)
    (finding,) = findings(validate(repo, epic))
    assert finding.severity == "advisory"
    pair(finding.message)
    assert "not ordered, because slice contention is advice here" in finding.message
    assert "would close a cycle" in finding.message


@pytest.mark.parametrize("block", [work_graph(), CHAINED])
def test_s5_order_preserves_069_edges_messages_and_refusals(tmp_path, capsys, block):
    repo, epic = trio(tmp_path, manifest="slice_contention: order\n", block=block)
    text = (epic / "spec.md").read_text()
    task_text = (epic / "tasks.md").read_text()
    if block == CHAINED:
        with pytest.raises(DerivationError) as caught:
            derive_workgraph(text, tasks_text=task_text, **identity(repo, epic))
        assert cli(repo, epic) == 1
        assert str(caught.value) in capsys.readouterr().err
        assert not findings(validate(repo, epic))
    else:
        expected = derive_workgraph(text, tasks_text=task_text, **identity(repo, epic))
        assert cli(repo, epic) == 0
        assert "inferred edge" in capsys.readouterr().err
        assert json.loads((epic / "workgraph.json").read_text()) == asdict(expected)
        assert [f.message for f in findings(validate(repo, epic))] == [
            edge.reason for edge in expected.inferred_edges]


def test_s6_waiver_silences_its_pair(tmp_path, capsys):
    repo, epic = trio(tmp_path, block=work_graph(US3="depends_on: []\n  concurrent_with: [US1]"))
    assert cli(repo, epic) == 0
    assert "not ordered" not in capsys.readouterr().err
    assert findings(validate(repo, epic)) == []


@pytest.mark.parametrize("mode", ["order", "advise"])
def test_s7_delta_and_real_roadmap_compile_the_declared_mode(tmp_path, capsys, mode):
    repo, epic = trio(tmp_path, manifest=f"slice_contention: {mode}\n")
    text = (epic / "spec.md").read_text()
    task_text = (epic / "tasks.md").read_text()
    direct = derive_delta(text, baseline={}, tasks_text=task_text,
                          slice_contention=mode, **identity(repo, epic)).graph
    assert bool(direct.inferred_edges) == (mode == "order")
    assert cli(repo, epic, "--delta") == 0
    capsys.readouterr()
    assert json.loads((epic / "workgraph.json").read_text())["inferred_edges"] == [
        asdict(edge) for edge in direct.inferred_edges]
    assert asdict(roadmap(repo, epic)) == asdict(direct)
    # Subtract a landed, disjoint sibling: the remainder keeps the same mode.
    from factory.workgraph.delta import fingerprint_for
    remainder = derive_delta(
        text, baseline={"US2": {"commit": "landed", "fingerprint": fingerprint_for(text, "US2")}},
        tasks_text=task_text, slice_contention=mode, **identity(repo, epic),
    ).graph
    assert [n.id for n in remainder.nodes] == ["us1", "us3"]
    assert node(remainder, "us3").depends_on_merged == (["us1"] if mode == "order" else [])


@pytest.mark.parametrize("delta", [False, True])
@pytest.mark.parametrize("overlap", [False, True])
def test_s8_unreadable_manifest_refuses_only_when_the_mode_decides(
        tmp_path, capsys, overlap, delta):
    repo, epic = trio(tmp_path, overlap=overlap)
    path = repo / "ergane.yaml"
    path.write_text("version: [broken\n")
    code = cli(repo, epic, *(["--delta"] if delta else []))
    stderr = capsys.readouterr().err
    report = validate(repo, epic)
    if overlap:
        assert code == 1
        pair(stderr)
        assert str(path) in stderr
        (finding,) = findings(report)
        assert finding.severity == "refusal"
        pair(finding.message)
        assert str(path) in finding.message
        assert "slice_contention" in report.checked
        with pytest.raises(DerivationError) as caught:
            roadmap(repo, epic)
        assert [(r.rule, r.story) for r in caught.value.rejections] == [
            ("slice_contention", "US3")]
        pair(str(caught.value))
        assert str(path) in str(caught.value)
    else:
        assert code == 0
        assert "slice contention" not in stderr and str(path) not in stderr
        assert findings(report) == []
        assert roadmap(repo, epic).inferred_edges == []


def test_s9_library_default_is_still_order_and_invalid_modes_refuse(tmp_path):
    repo, epic = trio(tmp_path)
    text = (epic / "spec.md").read_text()
    task_text = (epic / "tasks.md").read_text()
    graph = derive_workgraph(text, tasks_text=task_text, **identity(repo, epic))
    assert node(graph, "us3").depends_on_merged == ["us1"]
    assert len(graph.inferred_edges) == 1
    assert derive_delta(text, baseline={}, tasks_text=task_text,
                        **identity(repo, epic)).graph == graph
    for derive, extra in ((derive_workgraph, {}), (derive_delta, {"baseline": {}})):
        with pytest.raises(ValueError, match="slice_contention"):
            derive(text, slice_contention="sometimes", **extra, **identity(repo, epic))


def test_s10_packaged_fixture_uses_a_declared_merge_edge(tmp_path):
    from tests.test_198_us3_refinement_delivery import (
        _copy_spec, _fixture, _target,
    )
    repo = _target(tmp_path, {
        "docs/decisions.md": "# Decisions\n- landed entry\n",
        "factory/decision.py": "DECISION = 'D-001'\n",
        "factory/integration-input.py": "INPUT = 'ready'\n",
        "tests/test_decisions.py": "def test_decision(): assert True\n",
    })
    (repo / "ergane.yaml").write_text(MANIFEST)
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.test",
        "commit", "-qm", "v2 target")
    epic = _copy_spec(_fixture("shared-decision-write"), tmp_path / "specs")
    text = (epic / "spec.md").read_text()
    graph = derive_workgraph(text, tasks_text=(epic / "tasks.md").read_text(),
                            slice_contention="advise", **identity(repo, epic))
    assert node(graph, "us2").depends_on_merged == ["us1"]
    assert graph.inferred_edges == []
    assert validate(repo, epic).refusals == []
    skill = ROOT / ".agents/skills/refine-spec"
    for path in (skill / "SKILL.md", skill / "references/review-record.md"):
        text = path.read_text()
        assert "slice_contention: order" in text
        assert "declared `depends_on_merged`" in text
    assert "Do not add an edge for caution." in (skill / "SKILL.md").read_text()
    assert "Two stories that only share a file stay" in (skill / "SKILL.md").read_text()


@pytest.mark.parametrize("mode", ["order", "advise"])
@pytest.mark.parametrize("delta", [False, True])
def test_s11_frontmatter_wins_both_ways(tmp_path, capsys, mode, delta):
    manifest = "slice_contention: order\n" if mode == "advise" else ""
    repo, epic = trio(tmp_path, front=mode, manifest=manifest)
    assert cli(repo, epic, *(["--delta"] if delta else [])) == 0
    stderr = capsys.readouterr().err
    assert "spec.md's frontmatter" in stderr
    graph = json.loads((epic / "workgraph.json").read_text())
    assert bool(graph["inferred_edges"]) == (mode == "order")
    (finding,) = findings(validate(repo, epic))
    assert finding.severity == "advisory"
    pair(finding.message)
    assert "spec.md's frontmatter" in finding.message
    assert ("not ordered" in finding.message) == (mode == "advise")
    assert bool(roadmap(repo, epic).inferred_edges) == (mode == "order")


@pytest.mark.parametrize("mode", ["order", "advise"])
def test_s12_frontmatter_decides_without_readable_manifest(tmp_path, capsys, mode):
    repo, epic = trio(tmp_path, front=mode)
    (repo / "ergane.yaml").write_text("not: [yaml\n")
    assert cli(repo, epic) == 0
    assert "could not be read" not in capsys.readouterr().err
    report = validate(repo, epic)
    assert not [f for f in report.refusals if f.layer in ("slice_contention", "workgraph")]
    assert bool(roadmap(repo, epic).inferred_edges) == (mode == "order")
    # The resolver itself must not even try to open the manifest.
    (repo / "ergane.yaml").unlink()
    declaration = contention.declared_contention(repo, spec_text=(epic / "spec.md").read_text())
    assert declaration.mode == mode


def test_resolver_names_explicit_manifest_advice_and_legacy_path(tmp_path, monkeypatch):
    from factory.verify import factory_yaml
    monkeypatch.setattr(factory_yaml, "_DEPRECATED_LEGACY_NAME", None)
    repo, _ = trio(tmp_path, manifest="slice_contention: advise\n")
    declaration = contention.declared_contention(repo)
    assert declaration.mode == "advise"
    assert declaration.detail == "declared in ergane.yaml"
    (repo / "ergane.yaml").rename(repo / "factory.yaml")
    with pytest.warns(DeprecationWarning):
        declaration = contention.declared_contention(repo)
    assert declaration.mode == "advise"
    assert declaration.detail == "declared in factory.yaml"
    (repo / "factory.yaml").unlink()
    declaration = contention.declared_contention(repo)
    assert declaration.mode is None
    assert str(repo / "ergane.yaml") in declaration.detail


def test_s13_frontmatter_grammar_and_invalid_values_are_not_cached(tmp_path):
    repo, epic = trio(tmp_path, front="sometimes")
    with pytest.raises(RoadmapError) as caught:
        read_roadmap(epic.parent)
    (finding,) = caught.value.findings
    assert finding.rule == "unknown_key"
    assert all(s in finding.problem for s in ("slice_contention", "sometimes", "order", "advise"))
    assert _cacheable_frontmatter({"state": "draft", "slice_contention": "sometimes"}) is None
    (epic / "spec.md").write_text("---\nstate: draft\nmisspelled: []\n---\n")
    with pytest.raises(RoadmapError) as caught:
        read_roadmap(epic.parent)
    assert "'state', 'depends_on_landed', 'fixes', 'slice_contention'" in str(caught.value)
    for value in ("order", "advise"):
        (epic / "spec.md").write_text(f"---\nstate: draft\nslice_contention: {value}\n---\n")
        assert [entry.spec_dir for entry in read_roadmap(epic.parent).entries] == [epic.name]
        assert _cacheable_frontmatter({"state": "draft", "slice_contention": value}) is not None


@pytest.mark.parametrize("front", ["[]", "slice_contention: sometimes", "slice_contention: [", "null"])
def test_bad_frontmatter_cannot_supply_a_mode(tmp_path, front):
    repo, _ = trio(tmp_path, manifest="slice_contention: order\n")
    declaration = contention.declared_contention(
        repo, spec_text=f"---\n{front}\n---\n", spec_name="chosen.md")
    assert declaration.mode is None
    assert "chosen.md's frontmatter" in declaration.detail


@pytest.mark.parametrize("module", [
    "factory.workgraph.contention", "factory.workgraph.derive",
    "factory.workgraph.shape", "factory.spec",
])
def test_fresh_interpreter_imports(module):
    subprocess.run([sys.executable, "-c", f"import {module}"], check=True, cwd=ROOT)

"""US3: the spec HTML view consumes one typed validation report."""

from __future__ import annotations

import importlib.util
import re
import shutil
import sys
import pytest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_PATH = REPO_ROOT / ".agents" / "skills" / "spec-html" / "render.py"
FIXTURE_ROOT = REPO_ROOT / "tests" / "fixtures" / "spec_validate"
FIXTURE_REPO = FIXTURE_ROOT / "target-repo"
DEFECTIVE_TRIO = FIXTURE_ROOT / "defective-specs" / "002-defective-trio"


def load_renderer():
    spec = importlib.util.spec_from_file_location("ergane_spec_html_render", SKILL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_page_renders_the_typed_refusal_advisory_and_skip() -> None:
    """One `validate_spec` run supplies refusal, advisory, and skipped states."""
    from factory.spec import validate_spec

    report = validate_spec(
        DEFECTIVE_TRIO,
        target_repo=str(FIXTURE_REPO),
        specs_root=str(FIXTURE_ROOT / "defective-specs"),
    )
    renderer = load_renderer()
    spec = renderer.load(
        DEFECTIVE_TRIO,
        FIXTURE_REPO,
        None,
        specs_root=FIXTURE_ROOT / "defective-specs",
    )
    assert spec.validation == report
    page = renderer.build(spec, str(FIXTURE_REPO))

    assert f'Validation: {report.verdict}' in page
    for finding in report.findings:
        assert finding.severity in page
        assert finding.layer in page
        assert finding.message in page
    for skipped in report.skipped:
        assert skipped["layer"] in page
        assert skipped["reason"] in page


def test_no_landing_branch_is_unavailable_not_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """A lookup that was not requested cannot masquerade as zero landings."""
    renderer = load_renderer()
    monkeypatch.setattr(renderer, "landed_facts", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("lookup attempted")))
    spec = renderer.load(
        DEFECTIVE_TRIO,
        FIXTURE_REPO,
        None,
        specs_root=FIXTURE_ROOT / "defective-specs",
    )
    assert spec.landed == {}
    assert spec.landing_state == "unavailable"
    assert "--landed-branch" in spec.landing_detail
    page = renderer.build(spec, str(FIXTURE_REPO))
    assert "Landing: unavailable" in page
    assert "--landed-branch" in page
    assert "0/1 stories" not in page


def test_empty_landing_result_is_empty_not_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty successful lookup remains its own state."""
    renderer = load_renderer()
    monkeypatch.setattr(renderer, "landed_facts", lambda *args, **kwargs: {})
    spec = renderer.load(
        DEFECTIVE_TRIO,
        FIXTURE_REPO,
        "main",
        specs_root=FIXTURE_ROOT / "defective-specs",
    )
    assert spec.landed == {}
    assert spec.landing_state == "empty"
    page = renderer.build(spec, str(FIXTURE_REPO))
    assert "Landing: empty" in page
    assert "No landing facts returned." in page


def test_landing_error_keeps_the_original_safe_detail(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed lookup is visible with its original safe detail."""
    from factory.workgraph.worktree import WorktreeError

    renderer = load_renderer()

    def fail(*args, **kwargs):
        raise WorktreeError("git log refused: scratch failure")

    monkeypatch.setattr(renderer, "landed_facts", fail)
    spec = renderer.load(
        DEFECTIVE_TRIO,
        FIXTURE_REPO,
        "main",
        specs_root=FIXTURE_ROOT / "defective-specs",
    )
    assert spec.landed == {}
    assert spec.landing_state == "error"
    assert spec.landing_detail == "git log refused: scratch failure"
    page = renderer.build(spec, str(FIXTURE_REPO))
    assert "Landing: error" in page
    assert "git log refused: scratch failure" in page
    assert "0/1 stories" not in page


def test_requested_local_output_writes_only_that_path(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rendering without publication intent changes one local filesystem path."""
    renderer = load_renderer()
    spec_dir = tmp_path / "001-local-only"
    spec_dir.mkdir()
    for name in ("spec.md", "plan.md", "tasks.md"):
        shutil.copyfile(DEFECTIVE_TRIO / name, spec_dir / name)
    output = tmp_path / "chosen.html"
    before = set(tmp_path.rglob("*"))
    monkeypatch.setattr(
        renderer,
        "landed_facts",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("network or git action")),
    )
    returned = renderer.render_local(
        spec_dir,
        FIXTURE_REPO,
        None,
        specs_root=tmp_path / "specs",
        output=output,
    )
    assert returned == output
    after = set(tmp_path.rglob("*"))
    assert after - before == {output}


def test_default_render_writes_one_unique_scratch_path(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No requested output makes one local scratch path, never a remote publication."""
    renderer = load_renderer()
    spec_dir = tmp_path / "001-local-only"
    spec_dir.mkdir()
    for name in ("spec.md", "plan.md", "tasks.md"):
        shutil.copyfile(DEFECTIVE_TRIO / name, spec_dir / name)
    before = {path.name for path in tmp_path.iterdir()}
    monkeypatch.setattr(
        renderer,
        "landed_facts",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("network or git action")),
    )
    returned = renderer.render_local(
        spec_dir,
        FIXTURE_REPO,
        None,
        specs_root=tmp_path / "specs",
        scratch_dir=tmp_path,
    )
    after = {path.name for path in tmp_path.iterdir()}
    assert returned == tmp_path / returned.name
    assert returned.name.startswith("001-local-only-")
    assert returned.suffix == ".html"
    assert after - before == {returned.name}


_NOTHING_CLAIMED = "implements: []"
_CITES_NOTHING = "- [ ] T001 draw the page\n"


def _requirements_chip(tmp_path: Path, *, graph: str, tasks: str, prose: str = "") -> str:
    """The page's one requirements chip, for a spec declaring FR-001 and FR-002."""
    renderer = load_renderer()
    spec_dir = tmp_path / "001-coverage"
    spec_dir.mkdir()
    (spec_dir / "spec.md").write_text(
        "---\nstate: draft\n---\n\n# Feature Specification: Coverage\n\n"
        "- **FR-001**: The system MUST draw the page.\n"
        "- **FR-002**: The system MUST label the page.\n\n"
        "### User Story 1 - The page is drawn (Priority: P1)\n\n"
        f"## Work Graph\n\n{prose}```yaml\nUS1:\n  depends_on: []\n  {graph}\n```\n",
        encoding="utf-8",
    )
    (spec_dir / "tasks.md").write_text(tasks, encoding="utf-8")
    spec = renderer.load(spec_dir, FIXTURE_REPO, None, specs_root=tmp_path)
    page = renderer.build(spec, str(FIXTURE_REPO))
    chip = re.search(r'<span>requirements</span><span class="chip \w+">([^<]+)</span>', page)
    assert chip is not None
    return chip.group(1)


@pytest.mark.parametrize(
    "graph,tasks",
    [
        (
            _NOTHING_CLAIMED,
            "# Tasks\n\n- [ ] T001 draw the page and\n      label it (FR-001,\n      FR-002)\n",
        ),
        (_NOTHING_CLAIMED, "- [x] T001 draw the page\n\n  - FR-001\n  - FR-002\n- [ ] T002 next\n"),
        ("implements: [FR-001, FR-002]", _CITES_NOTHING),
        ("implements:\n    - FR-001\n    - FR-002", _CITES_NOTHING),
        ("implements: [FR-001]", "- [ ] T001 draw the page\n      and label it (FR-002)\n"),
    ],
    ids=["wrapped-line", "nested-bullet", "inline-implements", "block-implements", "one-each"],
)
def test_a_requirement_a_task_or_story_names_is_covered(
    tmp_path: Path, graph: str, tasks: str
) -> None:
    assert _requirements_chip(tmp_path, graph=graph, tasks=tasks) == "2/2 FR"


def test_a_graph_under_a_paragraph_of_prose_is_still_read(tmp_path: Path) -> None:
    chip = _requirements_chip(
        tmp_path,
        graph="implements: [FR-001, FR-002]",
        tasks=_CITES_NOTHING,
        prose="One story, no edges.\n\n",
    )
    assert chip == "2/2 FR"


@pytest.mark.parametrize(
    "tasks",
    [
        _CITES_NOTHING,
        "# FR-002 is in this heading only\n\nAnd FR-002 in this prose.\n\n" + _CITES_NOTHING,
        _CITES_NOTHING + "\n**Checkpoint**: FR-002 is done here.\n",
    ],
    ids=["nowhere", "prose-before", "prose-after"],
)
def test_a_requirement_nobody_claims_is_still_reported(tmp_path: Path, tasks: str) -> None:
    """The gap count must survive the wider reading: prose is not a task."""
    assert (
        _requirements_chip(tmp_path, graph="implements: [FR-001]", tasks=tasks)
        == "1 FR uncovered"
    )


@pytest.mark.parametrize("block", ["US1: [unclosed", "- just\n- a list"])
def test_a_graph_block_that_is_not_a_mapping_reads_as_no_graph(block: str) -> None:
    renderer = load_renderer()
    assert renderer.parse_graph(f"## Work Graph\n\n```yaml\n{block}\n```\n") == {}


def test_renderer_uses_the_library_report_instead_of_anchor_validation() -> None:
    """The view owns no anchor parser, and its source binds the public validator."""
    renderer = load_renderer()
    source = SKILL_PATH.read_text(encoding="utf-8")
    assert "from factory.spec import SpecValidation, validate_spec" in source
    assert "resolve_anchors" not in source
    assert "ANCHOR_RE" not in source
    assert not hasattr(renderer, "Anchor")


def test_skill_contract_names_local_path_and_separate_publication() -> None:
    """The skill tells the operator what rendering returns and what it never does."""
    contract = (REPO_ROOT / ".agents" / "skills" / "spec-html" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "returns that local path" in contract
    assert "publication is a separate authorized action" in contract
    assert ".agents/skills/spec-html/render.py" in contract

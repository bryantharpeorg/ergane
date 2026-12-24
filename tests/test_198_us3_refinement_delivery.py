"""US3: the packaged refinement contract travels through every client route."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from factory.spec import validate_spec
from factory.cli.skills import CANONICAL_SKILLS_ROOT, DECLARED_SKILLS, source_inventory, wheel_inventory
from factory.workgraph.derive import derive_workgraph

from tests.test_release_skill_payload import (
    REPO_ROOT,
    _build,
    _build_sdist,
    _build_wheel,
    _copy_worktree,
    _sdist_source_records,
)

SKILL = "refine-spec"
UV = shutil.which("uv")
pytestmark = pytest.mark.skipif(UV is None, reason="uv must be on PATH to build")


def _fixture(name: str) -> Path:
    return REPO_ROOT / ".agents" / "skills" / SKILL / "fixtures" / name


def _skill_text() -> str:
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in (
            REPO_ROOT / ".agents" / "skills" / SKILL / "SKILL.md",
            REPO_ROOT / ".agents" / "skills" / SKILL / "references" / "review-record.md",
            REPO_ROOT / ".agents" / "skills" / SKILL / "references" / "capability-evidence.md",
        )
    )


def _copy_spec(source: Path, root: Path, name: str = "001-refinement") -> Path:
    destination = root / name
    shutil.copytree(source, destination)
    return destination


def _target(root: Path, files: dict[str, str]) -> Path:
    target = root / "target"
    for relative, content in files.items():
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (target / "ergane.yaml").write_text(
        "version: 1\ngates:\n  test: 'uv run pytest -q'\n", encoding="utf-8"
    )
    subprocess.run(["git", "init", "-q", str(target)], check=True)
    subprocess.run(["git", "-C", str(target), "add", "."], check=True)
    subprocess.run(
        [
            "git", "-C", str(target), "-c", "user.email=t@example",
            "-c", "user.name=T", "commit", "-qm", "fixture",
        ],
        check=True,
    )
    return target


def _validated_fixture(root: Path, name: str, files: dict[str, str]):
    source = _fixture(name)
    target = _target(root, files)
    specs_root = root / "specs"
    spec_dir = _copy_spec(source, specs_root)
    return validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root))


def test_packaged_accepted_replacement_passes_real_validator(tmp_path: Path) -> None:
    report = _validated_fixture(
        tmp_path,
        "accepted-replacement",
        {
            "docs/decisions.md": "# Decisions\n",
            "factory/behavior.py": "BEHAVIOR = 'accepted'\n",
            "tests/test_example.py": "def test_behavior(): assert BEHAVIOR == 'accepted'\n",
        },
    )
    assert not report.refusals
    assert "refinement_record" in report.checked


def test_packaged_unresolved_intent_blocks_validator(tmp_path: Path) -> None:
    report = _validated_fixture(
        tmp_path,
        "unresolved-intent",
        {
            "docs/decisions.md": "# Decisions\n",
            "factory/behavior.py": "BEHAVIOR = 'current'\n",
            "tests/test_example.py": "def test_behavior(): assert BEHAVIOR == 'current'\n",
        },
    )
    assert report.refusals
    assert any("US1.open_questions" in refusal.message for refusal in report.refusals)


def test_packaged_stale_reference_refuses(tmp_path: Path) -> None:
    report = _validated_fixture(
        tmp_path,
        "stale-reference",
        {
            "docs/decisions.md": "# Decisions\n",
            "factory/behavior.py": "BEHAVIOR = 'current'\n",
        },
    )
    assert report.refusals
    assert any("US1.tests[0].path" in refusal.message for refusal in report.refusals)


def test_packaged_shared_decision_write_uses_a_declared_merge_order(tmp_path: Path) -> None:
    source = _fixture("shared-decision-write")
    target = _target(
        tmp_path,
        {
            "docs/decisions.md": "# Decisions\n- landed entry\n",
            "factory/decision.py": "DECISION = 'D-001'\n",
            "factory/integration-input.py": "INPUT = 'ready'\n",
            "tests/test_decisions.py": "def test_decision(): assert True\n",
        },
    )
    (target / "ergane.yaml").write_text(
        "version: 2\nruntime: bwrap\ngates:\n  test: 'uv run pytest -q'\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(target), "add", "ergane.yaml"], check=True)
    subprocess.run(
        ["git", "-C", str(target), "-c", "user.email=t@example",
         "-c", "user.name=T", "commit", "-qm", "v2 target"], check=True,
    )
    specs_root = tmp_path / "specs"
    spec_dir = _copy_spec(source, specs_root, name="001-refinement")
    graph = derive_workgraph(
        (spec_dir / "spec.md").read_text(encoding="utf-8"),
        epic_id=spec_dir.name,
        feature=spec_dir.name,
        specs_root=str(specs_root),
        target_repo=str(target),
        tasks_text=(spec_dir / "tasks.md").read_text(encoding="utf-8"),
    )
    assert next(node for node in graph.nodes if node.id == "us2").depends_on_merged == ["us1"]
    assert graph.inferred_edges == []
    assert "docs/decisions.md" in (spec_dir / "tasks.md").read_text(encoding="utf-8")
    report = validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root))
    assert not report.refusals
    assert "landed entries" in (spec_dir / "plan.md").read_text(encoding="utf-8")


def test_packaged_integration_ownership_preserves_immutable_log(tmp_path: Path) -> None:
    report = _validated_fixture(
        tmp_path,
        "integration-owner",
        {
            "docs/decisions.md": "# Decisions\n- landed entry\n",
            "factory/decision.py": "DECISION = 'D-001'\n",
            "factory/integration-input.py": "INPUT = 'ready'\n",
            "tests/test_decisions.py": "def test_decision(): assert True\n",
        },
    )
    assert report.refusals == []


def test_packaged_independent_writers_keep_parallelism(tmp_path: Path) -> None:
    source = _fixture("independent-files")
    target = _target(
        tmp_path,
        {
            "docs/decisions.md": "# Decisions\n",
            "factory/first.py": "FIRST = 1\n",
            "factory/second.py": "SECOND = 2\n",
            "tests/test_first.py": "def test_first(): assert True\n",
            "tests/test_second.py": "def test_second(): assert True\n",
        },
    )
    specs_root = tmp_path / "specs"
    spec_dir = _copy_spec(source, specs_root, name="001-refinement")
    graph = derive_workgraph(
        (spec_dir / "spec.md").read_text(encoding="utf-8"),
        epic_id=spec_dir.name,
        feature=spec_dir.name,
        specs_root=str(specs_root),
        target_repo=str(target),
        tasks_text=(spec_dir / "tasks.md").read_text(encoding="utf-8"),
    )
    assert not graph.inferred_edges
    report = validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root))
    assert report.refusals == []


def test_declared_workflow_names_complete_evidence_and_boundaries() -> None:
    guidance = _skill_text()
    for required in (
        "Read all three",
        "current behavior",
        "current tests",
        "domain vocabulary",
        "accepted decisions",
        "cross-session memory",
        "plan trap",
        "factual answer",
        "unresolved product choice",
        "open_questions",
        "declared",
        "available",
        "executed",
        "development",
        "declared_gates",
        "declared_pipeline",
        "release",
        "selector",
        "renderer",
        "lifecycle",
        "actual task text",
        "release DAG",
        "one unchanged version",
        "skill changes",
        "loses that context",
        "review record",
        "validator report",
        "does not implement",
        "does not grant",
        "does not dispatch",
    ):
        assert required in guidance


def _canonical(skill: str) -> str:
    """One canonical SKILL.md with its line wrapping removed."""
    path = REPO_ROOT / ".agents" / "skills" / skill / "SKILL.md"
    return " ".join(path.read_text(encoding="utf-8").split())


def test_a_plan_never_names_a_decision_number_that_does_not_exist_yet() -> None:
    """A number written at refinement is taken by the time a builder reads it."""
    guidance = _canonical(SKILL)
    assert "the next free id, read from the decision log at build time" in guidance
    assert "constitution version" in guidance


def test_stories_that_share_an_output_each_read_only_their_own_part() -> None:
    """Two stories green alone can merge into an assertion that cannot fail."""
    guidance = _canonical(SKILL)
    assert "each assertion reads only its own section or marker" in guidance
    # The worked example the rule cites is really there.
    path, _, symbol = "tests/test_ergane_init_wiring.py:wiring_report".partition(":")
    assert f"`{path}:{symbol}`" in guidance
    assert f"def {symbol}(" in (REPO_ROOT / path).read_text(encoding="utf-8")


@pytest.mark.parametrize("skill", ["away-mode", SKILL])
def test_a_mutation_only_counts_when_the_named_test_ran_and_failed(skill: str) -> None:
    """`no tests ran` also exits nonzero, and is not a test catching a break."""
    guidance = _canonical(skill)
    for condition in (
        "Run the exact test ids on the unbroken code first",
        "Only exit status 1, with the named test reported FAILED",
        "PYTHONDONTWRITEBYTECODE=1",
        "including files git does not track",
    ):
        assert condition in guidance, f"{skill} does not say: {condition}"
    # The numbers the text gives a reader are pytest's own.
    for code, meaning in (
        (pytest.ExitCode.INTERRUPTED, "2 (a collection error"),
        (pytest.ExitCode.USAGE_ERROR, "4 (test id not found)"),
        (pytest.ExitCode.NO_TESTS_COLLECTED, "5 (nothing collected)"),
    ):
        assert meaning.startswith(f"{int(code)} ")
        assert meaning in guidance


def test_criteria_may_not_need_what_the_builders_sandbox_lacks() -> None:
    """A paste-the-output criterion the sandbox cannot produce is met by copying."""
    skill = " ".join(
        (REPO_ROOT / ".agents" / "skills" / SKILL / "SKILL.md").read_text(encoding="utf-8").split()
    )
    section = skill.split("## Write criteria the builder can produce", 1)[1].split(" ## ", 1)[0]
    for required in (
        "an authenticated `gh`",
        "a committed fixture",
        "say who recorded it",
        "a test that parses it",
    ):
        assert required in section


def test_capability_evidence_keeps_declared_available_executed_distinct() -> None:
    table = (
        REPO_ROOT / ".agents" / "skills" / SKILL / "references" / "capability-evidence.md"
    ).read_text(encoding="utf-8")
    assert "| Capability | Declared | Available | Executed | Evidence |" in table
    assert "| Skill instruction | Yes | Yes | Not observed | SKILL.md |" in table
    assert "| Skill fixture replay | No | Yes | Yes | deterministic validator report |" in table
    assert "| Client follow-through | No | Unknown | No | authorized release trial |" in table


def test_declared_validation_command_resolves_with_explicit_roots(tmp_path: Path) -> None:
    target = _target(
        tmp_path,
        {
            "docs/decisions.md": "# Decisions\n",
            "factory/behavior.py": "BEHAVIOR = 'accepted'\n",
            "tests/test_example.py": "def test_behavior(): assert BEHAVIOR == 'accepted'\n",
        },
    )
    specs_root = tmp_path / "specs"
    spec_dir = _copy_spec(_fixture("accepted-replacement"), specs_root)
    report = validate_spec(spec_dir, target_repo=str(target), specs_root=str(specs_root))
    assert not report.refusals
    assert "refinement_record" in report.checked


def test_local_templates_reconcile_with_canonical_guidance() -> None:
    plan_template = (REPO_ROOT / ".specify" / "templates" / "plan-template.md").read_text(
        encoding="utf-8"
    )
    tasks_template = (REPO_ROOT / ".specify" / "templates" / "tasks-template.md").read_text(
        encoding="utf-8"
    )
    assert "canonical refine-spec skill" in plan_template
    assert "Target standards govern" in plan_template
    assert "declared_gates" in plan_template
    assert "declared_pipeline" in plan_template
    assert "Tests are OPTIONAL" not in tasks_template
    assert "test-first default" in tasks_template
    assert "no commit-count rule" in tasks_template


def test_source_wheels_sdist_rebuild_and_installer_preserve_refine_spec(tmp_path: Path) -> None:
    """Compare the canonical source to every archive and preserve a live collision."""
    repo = _copy_worktree(tmp_path / "repo")
    source = source_inventory(repo)
    canonical_paths = {record.path for record in source}
    assert any(path.startswith(f"{SKILL}/") for path in canonical_paths)

    wheel = _build_wheel(repo)
    assert wheel_inventory(wheel, source) == wheel_inventory(wheel)
    sdist = _build_sdist(repo)
    assert _sdist_source_records(sdist) == {
        record.path: record.digest for record in source
    }

    extraction = tmp_path / "sdist-unpacked"
    extraction.mkdir()
    subprocess.run(["tar", "-xf", str(sdist), "-C", str(extraction)], check=True)
    rebuilt_root = next(extraction.iterdir())
    _build(rebuilt_root, "--wheel")
    rebuilt_wheel = next((rebuilt_root / "dist").glob("*.whl"))
    assert wheel_inventory(rebuilt_wheel) == wheel_inventory(wheel)

    install_root = tmp_path / "operator"
    home = install_root / "home"
    state = install_root / "state"
    home.mkdir(parents=True)
    state.mkdir(parents=True)
    collision = home / CANONICAL_SKILLS_ROOT / SKILL / "SKILL.md"
    collision.parent.mkdir(parents=True)
    collision.write_text("operator-owned review procedure\n", encoding="utf-8")

    venv = install_root / "venv"
    subprocess.run([UV, "venv", "--python", sys.executable, "--no-python-downloads", str(venv)],
                   check=True, capture_output=True)
    venv_bin = venv / "bin"
    subprocess.run([UV, "pip", "install", "--python", str(venv / "bin" / "python"), str(wheel)],
                   check=True, capture_output=True, text=True)
    environment = os.environ.copy()
    environment.update({
        "HOME": str(home),
        "XDG_STATE_HOME": str(state),
        "ERGANE_STATE_HOME": str(state),
        "PATH": f"{venv_bin}:/usr/bin:/bin",
        "PYTHONPATH": "",
    })
    environment.pop("VIRTUAL_ENV", None)

    status = subprocess.run(
        [str(venv_bin / "ergane"), "skills", "status"],
        cwd=install_root,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    assert f"codex {SKILL} .agents/skills/{SKILL}: collided" in status.stdout
    assert all(
        f"codex {skill} .agents/skills/{skill}: absent" in status.stdout
        for skill in DECLARED_SKILLS
        if skill != SKILL
    )

    install = subprocess.run(
        [str(venv_bin / "ergane"), "skills", "install"],
        cwd=install_root,
        env=environment,
        capture_output=True,
        text=True,
    )
    assert install.returncode == 1
    assert collision.read_text(encoding="utf-8") == "operator-owned review procedure\n"
    assert f".agents/skills/{SKILL}/SKILL.md" in install.stdout
    for skill in DECLARED_SKILLS:
        if skill == SKILL:
            continue
        assert (home / CANONICAL_SKILLS_ROOT / skill / "SKILL.md").is_file()
        assert (home / ".claude" / "skills" / skill).is_symlink()

    status = subprocess.run(
        [str(venv_bin / "ergane"), "skills", "status"],
        cwd=install_root,
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    )
    assert f"codex {SKILL} .agents/skills/{SKILL}: collided" in status.stdout
    assert all(
        f"codex {skill} .agents/skills/{skill}: current-filesystem" in status.stdout
        for skill in DECLARED_SKILLS
        if skill != SKILL
    )

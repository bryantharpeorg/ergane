"""Release identity for the 0.9.0 candidate.

Current-version expectations read installed distribution metadata; the only
target literal in this module is the release boundary itself.
"""

from __future__ import annotations

import importlib.metadata
import os
import shutil
import subprocess
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

from factory.cli import skills
from factory.cli import main
from factory.supervision.engine_identity import cli_version


REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
UV = shutil.which("uv")

# Target-release fixture: the exact version boundary for this story.
RELEASE_VERSION = "0.9.0"

pytestmark = pytest.mark.skipif(UV is None, reason="uv must be on PATH to build")


def _declared_version() -> str:
    with PYPROJECT.open("rb") as project:
        return tomllib.load(project)["project"]["version"]


def _build_artifacts(tmp_path: Path) -> tuple[Path, Path]:
    build_root = tmp_path / "candidate"
    build_root.mkdir()
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
    ).stdout
    for raw_path in listed.split(b"\0"):
        if not raw_path:
            continue
        source = REPO_ROOT / os.fsdecode(raw_path)
        target = build_root / os.fsdecode(raw_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            os.symlink(os.readlink(source), target)
        elif source.is_file():
            shutil.copy2(source, target, follow_symlinks=False)
    environment = os.environ.copy()
    environment["PYTHONPATH"] = ""
    environment.pop("VIRTUAL_ENV", None)
    subprocess.run(
        [UV, "build", "--wheel", "--sdist", "--out-dir", "dist"],
        cwd=build_root,
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    )
    artifacts = sorted((build_root / "dist").iterdir())
    wheels = [path for path in artifacts if path.suffix == ".whl"]
    sdists = [path for path in artifacts if path.name.endswith(".tar.gz")]
    assert len(wheels) == 1 and len(sdists) == 1
    return wheels[0], sdists[0]


def test_portable_artifacts_carry_one_release_identity_and_skills(
    tmp_path: Path,
) -> None:
    wheel, sdist = _build_artifacts(tmp_path)
    with zipfile.ZipFile(wheel) as archive:
        metadata_name = next(
            name for name in archive.namelist() if name.endswith(".dist-info/METADATA")
        )
        metadata = archive.read(metadata_name).decode("utf-8")
        wheel_names = set(archive.namelist())
    assert wheel.name == f"ergane_cli-{RELEASE_VERSION}-py3-none-any.whl"
    assert "Name: ergane-cli" in metadata and f"Version: {RELEASE_VERSION}" in metadata
    assert all(
        f"factory/skills/{skill}/SKILL.md" in wheel_names for skill in skills.DECLARED_SKILLS
    )
    assert all(
        f".claude/skills/{skill}/SKILL.md" in wheel_names for skill in skills.DECLARED_SKILLS
    )
    assert {
        "factory/personas.yaml",
        "factory/default_floor.md",
        "factory/container/seccomp-ergane.json",
        "factory/container/ergane-engine.profile",
        "factory/mergequeue/merge_queue_ruleset.json",
    } <= wheel_names

    with tarfile.open(sdist, "r:*") as archive:
        raw_names = [member.name for member in archive.getmembers()]
        members = {member.name: member for member in archive.getmembers()}
        package_info = archive.extractfile(
            next(name for name in raw_names if name.endswith("PKG-INFO"))
        )
        assert package_info is not None
        package_info_text = package_info.read().decode("utf-8")
        assert "Name: ergane-cli" in package_info_text
        assert f"Version: {RELEASE_VERSION}" in package_info_text
        assert all(
            any(
                name.endswith(f".agents/skills/{skill}/SKILL.md")
                for name in raw_names
            )
            for skill in skills.DECLARED_SKILLS
        )
        for skill in skills.DECLARED_SKILLS:
            assert any(
                name.endswith(f".claude/skills/{skill}/SKILL.md")
                for name in raw_names
            )


def test_wheel_builds_without_docker_context_exclusions(tmp_path: Path) -> None:
    """The wheel build must not require paths a clean Docker build excludes.

    The 0.9.0 story does not build or endorse a Docker image, but the existing
    committed image test does.  This reproduces only that build's context rule:
    a clean repository with the ``.claude`` compatibility symlinks removed must
    still be able to generate package metadata.
    """
    context = tmp_path / "docker-context"
    context.mkdir()
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "-z"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
    ).stdout
    for raw_path in listed.split(b"\0"):
        if not raw_path:
            continue
        relative = os.fsdecode(raw_path)
        if relative == ".dockerignore" or relative.startswith(".claude/"):
            continue
        source = REPO_ROOT / relative
        target = context / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            os.symlink(os.readlink(source), target)
        elif source.is_file():
            shutil.copy2(source, target, follow_symlinks=False)
    environment = os.environ.copy()
    environment["PYTHONPATH"] = ""
    environment.pop("VIRTUAL_ENV", None)
    subprocess.run(
        [UV, "build", "--wheel", "--out-dir", "dist"],
        cwd=context,
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    )


def test_project_declares_the_release_exactly() -> None:
    assert _declared_version() == RELEASE_VERSION
    with (REPO_ROOT / "uv.lock").open("rb") as lock:
        packages = tomllib.load(lock)["package"]
    package = next(package for package in packages if package["name"] == "ergane-cli")
    assert package["version"] == RELEASE_VERSION


def test_current_version_surfaces_read_installed_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed = importlib.metadata.version("ergane-cli")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))

    status = skills.skills_status()
    banner = main._version_text()

    assert installed == RELEASE_VERSION
    assert cli_version() == installed
    assert skills._source_version() == installed
    assert status.package_version == installed
    assert banner.startswith(f"ergane {installed} ")


def test_retained_version_literals_are_named_semantic_fixtures() -> None:
    fixtures = {
        Path("tests/test_engine_upgrade.py"): "historical",
        Path("tests/test_engine_identity.py"): "transition",
        Path("tests/test_087_us2_skills_install.py"): "invalid-manifest fixture",
    }
    for path, label in fixtures.items():
        lines = (REPO_ROOT / path).read_text(encoding="utf-8").splitlines()
        matches = [
            (number, line)
            for number, line in enumerate(lines, start=1)
            if "0.5.0" in line or "0.6.0" in line
        ]
        assert matches, f"expected labelled version fixtures in {path}"
        for number, _ in matches:
            context = "\n".join(lines[max(0, number - 10) : number])
            assert label in context.lower(), f"unlabelled fixture in {path}:{number}"


def test_release_skill_inventory_ignores_generated_bytecode(tmp_path: Path) -> None:
    """A local gate must not turn generated __pycache__ into release residue."""
    canonical_root = tmp_path / ".agents" / "skills"
    compatibility_root = tmp_path / ".claude" / "skills"
    for skill in skills.DECLARED_SKILLS:
        skill_root = canonical_root / skill
        skill_root.mkdir(parents=True)
        (skill_root / "SKILL.md").write_text("# skill\n", encoding="utf-8")
        compatibility_root.mkdir(parents=True, exist_ok=True)
        (compatibility_root / skill).symlink_to(skill_root, target_is_directory=True)

    before = skills.source_inventory(tmp_path)
    pycache = canonical_root / "floor-status" / "__pycache__"
    pycache.mkdir()
    (pycache / "test.cpython-312.pyc").write_bytes(b"generated bytecode\n")

    assert skills.source_inventory(tmp_path) == before

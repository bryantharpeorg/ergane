"""Release identity for the 0.6.0 candidate.

Current-version expectations read installed distribution metadata; the only
target literal in this module is the release boundary itself.
"""

from __future__ import annotations

import importlib.metadata
import tomllib
from pathlib import Path

import pytest

from factory.cli import skills
from factory.cli import main
from factory.supervision.engine_identity import cli_version


REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"

# Target-release fixture: the exact version boundary for this story.
RELEASE_VERSION = "0.6.0"


def _declared_version() -> str:
    with PYPROJECT.open("rb") as project:
        return tomllib.load(project)["project"]["version"]


def test_project_declares_the_release_exactly() -> None:
    assert _declared_version() == RELEASE_VERSION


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
        Path("tests/test_087_us3_skills_status.py"): "mismatch",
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
            context = "\n".join(lines[max(0, number - 3) : number])
            assert label in context.lower(), f"unlabelled fixture in {path}:{number}"

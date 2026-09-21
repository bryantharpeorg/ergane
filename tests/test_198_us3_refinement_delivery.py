"""US3: the packaged refinement contract travels through every client route."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from factory.cli.skills import CANONICAL_SKILLS_ROOT, DECLARED_SKILLS, source_inventory, wheel_inventory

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
    home.mkdir()
    state.mkdir()
    collision = home / CANONICAL_SKILLS_ROOT / SKILL / "SKILL.md"
    collision.parent.mkdir(parents=True)
    collision.write_text("operator-owned review procedure\n", encoding="utf-8")

    venv = install_root / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True)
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
    assert f"codex {SKILL} .agents/skills/{SKILL}: absent" in status.stdout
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

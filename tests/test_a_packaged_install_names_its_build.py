"""A packaged install is a known build, so the skew check has two sides to compare.

Both sides of the check came from `git rev-parse` alone. A wheel has no commit, so
every `build status` warned, `build start` was refused while any epic was open, and
a roadmap parked every spec. A wheel in a project's `.venv` was worse off still: git
answered with that project's commit, so each landing there looked like skew.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Awaitable, Callable

import pytest

import factory
import factory.cli.nouns as nouns_package
from factory.cli.nouns import build as build_module
from factory.roadmap.workflow import _skew_park_detail
from tests.test_156_us1_build_start_refuses_skewed_worker import (
    CLI_REVISION,
    RecordingClient,
    Run,
    _write_graph,
    fake_lite_llm_and_preflight,
    run_async,
    start_env,
)

#: What the installed package says it is, which is not what this suite runs from.
VERSION = "9.8.7"

#: Every reading the check compares, taken the way each side takes its own: the
#: stamp `build_worker` hands the interceptor, the roadmap's tree read, the CLI's.
READINGS = """
import json
from factory import worker
from factory.activities.roadmap_activities import _tree_revision_from_git
from factory.cli.nouns.build import _cli_revision

worker.Worker = lambda client, **registration: registration
stamp = worker.build_worker(None)["interceptors"][0]._revision
print(json.dumps({
    "worker": stamp,
    "tree": _tree_revision_from_git("/unused"),
    "cli": _cli_revision(),
    "deployable": worker._WORKER_REVISION,
}))
"""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def _readings(site_packages: Path) -> dict[str, str | None]:
    completed = subprocess.run(
        [sys.executable, "-c", READINGS],
        cwd=site_packages,
        env={**os.environ, "PYTHONPATH": str(site_packages)},
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


@pytest.fixture(scope="module")
def project_with_a_wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Somebody else's repository with Ergane installed in its `.venv`."""
    project = tmp_path_factory.mktemp("project")
    _git(project, "init", "-q")
    _git(project, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-q", "--allow-empty", "-m", "their work, not Ergane's")
    site_packages = project / ".venv" / "lib" / "site-packages"
    shutil.copytree(
        Path(factory.__file__).parent,
        site_packages / "factory",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    metadata = site_packages / f"ergane_cli-{VERSION}.dist-info" / "METADATA"
    metadata.parent.mkdir()
    metadata.write_text(
        f"Metadata-Version: 2.1\nName: ergane-cli\nVersion: {VERSION}\n", encoding="utf-8"
    )
    return project


def test_every_side_of_a_wheel_install_names_the_packaged_version(
    project_with_a_wheel: Path,
) -> None:
    site_packages = project_with_a_wheel / ".venv" / "lib" / "site-packages"

    readings = _readings(site_packages)

    packaged = f"wheel-{VERSION}"
    assert {side: readings[side] for side in ("worker", "tree", "cli")} == {
        "worker": packaged,
        "tree": packaged,
        "cli": packaged,
    }
    # What a deployment registers must still map back to a commit, so the packaged
    # version may never reach it.
    assert readings["deployable"] != packaged


def test_a_checkout_still_names_its_commit(tmp_path: Path) -> None:
    from factory.build_identity import code_identity

    package = tmp_path / "factory"
    package.mkdir()
    (package / "__init__.py").touch()
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-q", "-m", "ergane")

    assert code_identity(package) == _git(tmp_path, "rev-parse", "--short", "HEAD")


def test_a_checkout_git_cannot_read_is_unknown_and_not_a_wheel(tmp_path: Path) -> None:
    """Falling back to the version there would report skew against a worker that
    read the same checkout a moment earlier."""
    from factory.build_identity import code_identity

    package = tmp_path / "factory"
    package.mkdir()
    (tmp_path / ".git").write_text("gitdir: /nowhere\n", encoding="utf-8")

    assert code_identity(package) is None


# --- the comparisons ----------------------------------------------------------


@pytest.mark.parametrize(
    ("worker", "cli"),
    [
        ("wheel-0.9.0", "wheel-0.9.0"),
        (None, None),
        # A packaged CLI cannot name a commit, which is its own blindness and
        # refuses nothing, exactly as a CLI with no revision at all does.
        (CLI_REVISION, "wheel-0.9.0"),
    ],
)
def test_nothing_is_said_when_there_is_no_skew_to_name(worker, cli) -> None:
    assert build_module._skew_notice(worker, cli) is None
    assert build_module.skew_refusal(worker, cli) is None


@pytest.mark.parametrize("compare", ["_skew_notice", "skew_refusal"])
def test_two_packaged_versions_that_differ_are_both_named(compare) -> None:
    said = getattr(build_module, compare)("wheel-0.9.1", "wheel-0.9.10")

    assert "different code" in said
    assert "wheel-0.9.1," in said and "wheel-0.9.10" in said


@pytest.mark.parametrize("compare", ["_skew_notice", "skew_refusal"])
def test_a_packaged_worker_and_a_checkout_cannot_be_compared(compare) -> None:
    said = getattr(build_module, compare)("wheel-0.9.0", CLI_REVISION)

    assert "cannot be compared" in said
    assert "wheel-0.9.0" in said and CLI_REVISION in said


def test_an_unknown_worker_is_still_refused_by_a_cli_that_knows_itself() -> None:
    for cli in (CLI_REVISION, "wheel-0.9.0"):
        assert "worker revision is unknown" in build_module._skew_notice(None, cli)
        assert "worker revision is unknown" in build_module.skew_refusal(None, cli)


def test_a_roadmap_on_a_wheel_dispatches_until_the_wheel_changes() -> None:
    assert _skew_park_detail("wheel-0.9.0", "wheel-0.9.0") is None
    parked = _skew_park_detail("wheel-0.9.0", "wheel-0.9.1")
    assert "wheel-0.9.0" in parked and "wheel-0.9.1" in parked


async def test_build_start_dispatches_when_neither_side_can_name_itself(
    run_async: Callable[..., Awaitable[Run]],
    start_env: Callable[..., RecordingClient],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = start_env(worker_revision_seam=None)
    monkeypatch.setattr(nouns_package, "_cli_revision_for_tests", lambda: None)
    monkeypatch.setattr("factory.build_identity.code_identity", lambda _package: None)

    result = await run_async("build", "start", str(_write_graph(tmp_path)))

    assert result.code == 0, result.stderr
    assert len(client.started) == 1

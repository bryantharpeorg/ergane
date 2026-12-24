"""A packaged install is a known build, so the skew check has two sides to compare.

Both sides of the check came from `git rev-parse` alone. A wheel has no commit, so
every `build status` warned, `build start` was refused while any epic was open, and
a roadmap parked every spec. A wheel in a project's `.venv` was worse off still: git
answered with that project's commit, so each landing there looked like skew.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Awaitable, Callable

import pytest

import factory
import factory.cli.nouns as nouns_package
from factory.cli.nouns import build as build_module
from factory.roadmap.workflow import _skew_park_detail
from factory.supervision.engine_identity import EngineIdentity, cli_version
from tests.test_156_us1_build_start_refuses_skewed_worker import (
    CLI_REVISION,
    RecordingClient,
    Run,
    _write_graph,
    fake_lite_llm_and_preflight,
    run_async,
    start_env,
)

REPO_ROOT = Path(factory.__file__).resolve().parents[1]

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


# --- what `ergane --version` says ---------------------------------------------


def _installed(root: Path, files: dict[str, str]) -> Path:
    """An installed wheel holding the real package plus `files`; its site-packages."""
    site_packages = root / "lib" / "site-packages"
    shutil.copytree(
        Path(factory.__file__).parent,
        site_packages / "factory",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for name, text in files.items():
        (site_packages / "factory" / name).write_text(text, encoding="utf-8")
    dist_info = site_packages / f"ergane_cli-{VERSION}.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: ergane-cli\nVersion: {VERSION}\n", encoding="utf-8"
    )
    lines = []
    for path in sorted((site_packages / "factory").rglob("*")):
        if path.is_file():
            digest = base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest())
            lines.append(
                f"{path.relative_to(site_packages).as_posix()},"
                f"sha256={digest.rstrip(b'=').decode()},{path.stat().st_size}"
            )
    lines += [f"{dist_info.name}/METADATA,,", f"{dist_info.name}/RECORD,,"]
    (dist_info / "RECORD").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return site_packages


def _version_lines(site_packages: Path) -> list[str]:
    completed = subprocess.run(
        [sys.executable, "-m", "factory.cli.main", "--version"],
        cwd=site_packages,
        env={**os.environ, "PYTHONPATH": str(site_packages)},
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    return completed.stdout.splitlines()


def test_two_builds_of_one_version_do_not_print_the_same_thing(tmp_path: Path) -> None:
    first = _version_lines(_installed(tmp_path / "a", {"_probe.py": "WEEK = 1\n"}))
    same = _version_lines(_installed(tmp_path / "b", {"_probe.py": "WEEK = 1\n"}))
    later = _version_lines(_installed(tmp_path / "c", {"_probe.py": "WEEK = 2\n"}))

    assert re.fullmatch(rf"ergane {re.escape(VERSION)} \(build [0-9a-f]{{12}}\)", first[0])
    assert same[0] == first[0]
    assert later[0] != first[0]


def test_an_edited_install_names_the_files_a_reinstall_would_put_back(
    tmp_path: Path,
) -> None:
    site_packages = _installed(tmp_path, {"_probe.py": "A = 1\n", "_gone.py": ""})
    untouched = _version_lines(site_packages)
    assert not [line for line in untouched if "modified" in line]

    with (site_packages / "factory" / "_probe.py").open("a", encoding="utf-8") as probe:
        probe.write("A = 2\n")
    (site_packages / "factory" / "_gone.py").unlink()
    patched = _version_lines(site_packages)

    assert patched[0] == untouched[0]
    [named] = [line for line in patched if "modified" in line]
    assert "2 installed files" in named
    assert "factory/_probe.py" in named and "factory/_gone.py" in named


def test_a_wheel_in_somebody_elses_repository_does_not_name_their_commit(
    project_with_a_wheel: Path,
) -> None:
    """`git rev-parse` in that project's `.venv` answers with that project."""
    [first, *_] = _version_lines(project_with_a_wheel / ".venv" / "lib" / "site-packages")

    assert _git(project_with_a_wheel, "rev-parse", "--short", "HEAD") not in first
    # No RECORD here, as in the engine image: the files on disk are the identity.
    assert re.fullmatch(rf"ergane {re.escape(VERSION)} \(build [0-9a-f]{{12}}\)", first)


def test_a_wheel_names_the_commit_it_was_built_from(tmp_path: Path) -> None:
    """Built from the checkout, and from an sdist that has no `.git` to ask."""
    checkout = tmp_path / "checkout"
    subprocess.run(
        ["git", "checkout-index", "-a", "--prefix", f"{checkout}/"], cwd=REPO_ROOT, check=True
    )
    for name in ("factory", "pyproject.toml", "hatch_build.py"):
        source = REPO_ROOT / name
        if source.is_dir():
            shutil.copytree(
                source,
                checkout / name,
                ignore=shutil.ignore_patterns("__pycache__"),
                dirs_exist_ok=True,
            )
        elif source.exists():
            shutil.copy2(source, checkout / name)
    _git(checkout, "init", "-q")
    _git(checkout, "add", "-A")
    _git(checkout, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "commit", "-q", "-m", "ergane")
    commit = _git(checkout, "rev-parse", "--short", "HEAD")
    uv = shutil.which("uv")
    assert uv, "uv must be on PATH to build the wheel"

    # Without `--wheel`, the wheel is built from the sdist.
    for route in (["--wheel"], []):
        out = tmp_path / f"dist{len(route)}"
        built = subprocess.run(
            [uv, "build", *route, "--out-dir", str(out)],
            cwd=checkout,
            env={k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")},
            capture_output=True,
            text=True,
        )
        assert built.returncode == 0, built.stderr
        [wheel] = out.glob("*.whl")
        unpacked = tmp_path / f"unpacked{len(route)}"
        with zipfile.ZipFile(wheel) as archive:
            archive.extractall(unpacked)

        [first, *rest] = _version_lines(unpacked)

        assert f"({commit}, build " in first
        assert not [line for line in rest if "modified" in line]
    # The commit is written into what was built, and never into the checkout.
    assert _git(checkout, "status", "--porcelain", "--", "factory") == ""


def test_a_checkout_still_prints_its_commit_alone(tmp_path: Path) -> None:
    from factory.cli.main import _version_text

    commit = _git(REPO_ROOT, "rev-parse", "--short", "HEAD")
    assert _version_text().splitlines()[0] == f"ergane {cli_version()} ({commit})"


# --- the engine's code beside this CLI's --------------------------------------


def _engine_note(tmp_path: Path, build: str | None, *, version: str | None = None) -> str | None:
    from factory.build_identity import engine_code_note

    return engine_code_note(
        EngineIdentity(
            version=version or cli_version(),
            started_at="2026-12-23T00:00:00+00:00",
            image_reference=None,
            image_digest=None,
            build=build,
        )
    )


def test_an_engine_built_from_older_source_of_the_same_version_is_named(
    tmp_path: Path,
) -> None:
    from factory.build_identity import modules_digest

    ours = modules_digest(Path(factory.__file__).parent)

    note = _engine_note(tmp_path, "0123456789ab")
    assert "0123456789ab" in note and ours in note and "different code" in note
    # The same code, and an engine too old to say, are both nothing to report.
    assert _engine_note(tmp_path, ours) is None
    assert _engine_note(tmp_path, None) is None
    # A different version already has its own, louder, sentence.
    assert _engine_note(tmp_path, "0123456789ab", version="0.0.1") is None


def test_the_modules_of_a_wheel_and_of_its_checkout_are_the_same_code(
    tmp_path: Path,
) -> None:
    """A wheel also carries data files and scripts that a checkout keeps elsewhere."""
    from factory.build_identity import modules_digest

    installed = _installed(tmp_path, {"personas.yaml": "from: the wheel\n"}) / "factory"
    script = installed / "operator-scripts" / "rows.py"
    script.parent.mkdir()
    script.write_text("nothing imports this\n", encoding="utf-8")
    ours = modules_digest(Path(factory.__file__).parent)
    assert modules_digest(installed) == ours

    (installed / "__init__.py").write_text("patched = True\n", encoding="utf-8")
    assert modules_digest(installed) != ours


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

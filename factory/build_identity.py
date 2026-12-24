"""Which build of Ergane this code is, wherever it was installed.

The skew check compares three readings: the worker's at boot, the worker's tree
now, and the CLI's own. All three ask here, so they can only disagree about the
code. A checkout is named by its commit and a packaged install by its version.

`factory/versioning.py` does not ask here. It registers a build an operator can
redeploy, which only a commit is.

A version is not the code either: every commit between two releases carries the
same one. `installed_build` says which package this is and what was changed in it
since, and `modules_digest` lets a CLI and an engine compare what they run.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import importlib.metadata
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from factory.supervision.engine_identity import EngineIdentity, cli_version

#: What a packaged build's identity starts with, so it never reads as a commit.
PACKAGED_PREFIX = "wheel-"


def code_identity(package_dir: Path) -> str | None:
    """The short commit of a checkout, `wheel-<version>` for a package, or `None`.

    `package_dir` is the `factory/` directory the asking code was imported from.
    A checkout is one with `.git` beside that directory: a wheel in the `.venv` of
    some other repository sits inside a work tree too, and asking git from there
    names that project's commit.

    `None` is a checkout git will not read. It does not become the version, or a
    read that failed once would look like different code from the read before it.
    """
    if not (package_dir.parent / ".git").exists():
        version = cli_version()
        return None if version == "unknown" else f"{PACKAGED_PREFIX}{version}"
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=package_dir,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip() or None
    except Exception:
        return None


def is_packaged(identity: str) -> bool:
    """Whether an identity names a packaged version rather than a commit."""
    return identity.startswith(PACKAGED_PREFIX)


#: The commit the package was built from, written into it by `hatch_build.py`.
_REVISION_STAMP = "_build_revision"


@dataclass(frozen=True)
class InstalledBuild:
    """Which package is installed, and what has been changed in it since."""

    #: A hash of the files the package was installed with, or, where no installer
    #: recorded them, of the files there now.
    build: str
    #: The commit it was built from, or `None` where nobody recorded one.
    revision: str | None
    #: Installed files that no longer hold what was installed.
    modified: tuple[str, ...]


def installed_build(package_dir: Path) -> InstalledBuild | None:
    """What a packaged `factory/` is, or `None` for a checkout, which has a commit."""
    if (package_dir.parent / ".git").exists():
        return None
    recorded = _recorded_hashes(package_dir)
    try:
        revision = (package_dir / _REVISION_STAMP).read_text(encoding="utf-8").strip()
    except OSError:
        revision = ""
    return InstalledBuild(
        build=_digest(recorded or _hashes(package_dir, package_dir.rglob("*"))),
        revision=revision or None,
        modified=tuple(
            name
            for name, recorded_hash in sorted(recorded.items())
            if _file_hash(package_dir.parent / name) != recorded_hash
        ),
    )


def modules_digest(package_dir: Path) -> str:
    """A hash of the modules Python can import from `factory/`.

    The same for a checkout, a wheel and an image of one commit. A wheel also
    carries scripts and data that a checkout keeps elsewhere, so those are left
    out: a folder whose name is no identifier holds nothing importable.
    """
    return _digest(
        _hashes(
            package_dir,
            (
                path
                for path in package_dir.rglob("*.py")
                if all(
                    part.isidentifier()
                    for part in path.relative_to(package_dir).with_suffix("").parts
                )
            ),
        )
    )


def engine_code_note(identity: EngineIdentity | None) -> str | None:
    """That the engine runs other code than this CLI under one version, or `None`.

    A note and not a refusal: a CLI ahead of its engine is the normal state
    between a `git pull` and the next quiet moment. Two versions that differ are
    `engine_skew`'s to refuse.
    """
    if identity is None or not identity.build or identity.version != cli_version():
        return None
    ours = modules_digest(Path(__file__).resolve().parent)
    if identity.build == ours:
        return None
    return (
        f"the engine runs different code from this CLI, though both are ergane "
        f"{identity.version}: its modules hash to {identity.build} and this CLI's to "
        f"{ours}. To give the engine this code, rebuild its image once no build is "
        f"in flight; `Upgrading the engine` in docs/container.md says how."
    )


def _recorded_hashes(package_dir: Path) -> dict[str, str]:
    """What the installer recorded for each file under `factory/`, by path.

    From the record beside the package that lists it. Empty where there is none:
    an editable install records a pointer elsewhere, and none of the files.
    """
    beside = str(package_dir.parent)
    for distribution in importlib.metadata.distributions(path=[beside]):
        record = distribution.read_text("RECORD") or ""
        if f"{package_dir.name}/__init__.py," in record:
            return {
                row[0]: row[1]
                for row in csv.reader(record.splitlines())
                if len(row) > 1
                and row[0].startswith(f"{package_dir.name}/")
                and row[1].startswith("sha256=")
                and "__pycache__" not in row[0]
            }
    return {}


def _hashes(package_dir: Path, paths: Iterable[Path]) -> dict[str, str]:
    """The same table, taken from the files themselves."""
    return {
        path.relative_to(package_dir.parent).as_posix(): _file_hash(path) or ""
        for path in paths
        if path.is_file() and "__pycache__" not in path.parts
    }


def _file_hash(path: Path) -> str | None:
    """A file's hash in the form a wheel's RECORD uses, or `None` if unreadable."""
    try:
        digest = hashlib.sha256(path.read_bytes()).digest()
    except OSError:
        return None
    return f"sha256={base64.urlsafe_b64encode(digest).rstrip(b'=').decode()}"


def _digest(hashes: dict[str, str]) -> str:
    table = "".join(f"{name},{value}\n" for name, value in sorted(hashes.items()))
    return hashlib.sha256(table.encode()).hexdigest()[:12]

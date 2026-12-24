"""Which build of Ergane this code is, wherever it was installed.

The skew check compares three readings: the worker's at boot, the worker's tree
now, and the CLI's own. All three ask here, so they can only disagree about the
code. A checkout is named by its commit and a packaged install by its version.

`factory/versioning.py` does not ask here. It registers a build an operator can
redeploy, which only a commit is.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from factory.supervision.engine_identity import cli_version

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

"""Writes the commit a package is built from into the package.

A wheel has no `.git` to ask, so without this an installed Ergane can name its
version and nothing nearer. The file goes into what is built and never into the
checkout. An sdist carries it, so a wheel built from one names the same commit.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

#: Where `factory/build_identity.py` reads it back.
STAMP = "factory/_build_revision"


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        root = Path(self.root)
        # An editable install reads the checkout itself, and a tree without
        # `.git` beside it must not be given the commit of a repository around it.
        if version == "editable" or not (root / ".git").exists():
            return
        try:
            revision = subprocess.run(
                ["git", "describe", "--always", "--dirty", "--exclude", "*"],
                cwd=root,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return
        self._scratch = tempfile.TemporaryDirectory(prefix="ergane-build-")
        stamp = Path(self._scratch.name) / "revision"
        stamp.write_text(f"{revision}\n", encoding="utf-8")
        build_data["force_include"][str(stamp)] = STAMP

    def finalize(self, version: str, build_data: dict[str, Any], artifact_path: str) -> None:
        scratch = getattr(self, "_scratch", None)
        if scratch is not None:
            scratch.cleanup()

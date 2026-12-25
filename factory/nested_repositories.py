"""Open nested repositories as files under the outer repository's rules.

Git is supplied by the reader, keeping its environment, timeout and errors.
Paths stay bytes until a caller needs to display them.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol
from uuid import uuid4


class GitBytes(Protocol):
    def __call__(
        self, cwd: Path, *args: str, env_extra: dict[str, str] | None = None,
        stdin: bytes | None = None, allow_refusal: bool = False,
    ) -> bytes | None: ...


@contextmanager
def open_repositories(
    path: Path, git: GitBytes, env_extra: dict[str, str] | None = None,
) -> Iterator[set[bytes]]:
    """Temporarily seed files beneath repositories that must be read as folders.

    The supplied index is writable; the worktree's own index alone decides
    whether a repository already holds files. Remove every seed on all exits.
    """
    env = dict(env_extra or {})
    own = {key: value for key, value in env.items() if key != "GIT_INDEX_FILE"}
    root = os.fsencode(path)
    opened: set[bytes] = set()
    seeds: list[bytes] = []
    try:
        while True:
            untracked = git(path, "ls-files", "--others", "--exclude-standard", "-z", env_extra=env)
            indexed = git(path, "ls-files", "--stage", "-z", env_extra=env)
            candidates = {name[:-1] for name in untracked.split(b"\0") if name.endswith(b"/")}
            candidates.update(
                name for entry in indexed.split(b"\0") if entry
                for head, _, name in [entry.partition(b"\t")] if head.endswith(b" 0")
            )
            found = False
            for name in sorted(candidates - opened):
                folder = os.path.join(root, name)
                parts = name.split(b"/")
                if (not os.path.isdir(folder) or not os.path.lexists(os.path.join(folder, b".git"))
                    or any(os.path.islink(os.path.join(root, *parts[:i])) for i in range(1, len(parts) + 1))):
                    continue
                beneath = git(path, "ls-files", "-z", "--", f":(literal){os.fsdecode(name)}/", env_extra=own)
                holds_files = any(entry.startswith(name + b"/") for entry in beneath.split(b"\0"))
                nested = Path(os.fsdecode(folder)).resolve()
                if not holds_files and git(
                    nested, "rev-parse", "--verify", "--quiet", "HEAD",
                    env_extra={"GIT_CEILING_DIRECTORIES": str(nested.parent)}, allow_refusal=True,
                ) is not None:
                    continue
                seed = name + b"/.ergane-open-" + uuid4().hex.encode()
                blob = git(path, "hash-object", "-w", "--stdin", stdin=b"", env_extra=env).strip()
                seeds.append(seed)
                git(path, "update-index", "-z", "--add", "--replace", "--index-info",
                    stdin=b"100644 " + blob + b"\t" + seed + b"\0", env_extra=env)
                opened.add(name)
                found = True
            if not found:
                yield opened
                break
    finally:
        failed = sys.exc_info()[0] is not None
        if seeds:
            try:
                git(path, "update-index", "--force-remove", "-z", "--stdin",
                    stdin=b"\0".join(seeds) + b"\0", env_extra=env)
            except Exception:
                if not failed:
                    raise


def expand_repositories(path: Path, git: GitBytes) -> dict[bytes, list[bytes]]:
    """New paths inside each opened folder, queried on a copy of the own index."""
    index_path = os.fsdecode(git(path, "rev-parse", "--git-path", "index").rstrip(b"\n"))
    source = path / index_path
    with tempfile.TemporaryDirectory(prefix="ergane-nested-") as scratch:
        index = Path(scratch) / "index"
        if source.is_file():
            shutil.copyfile(source, index)
        env = {"GIT_INDEX_FILE": str(index)}
        with open_repositories(path, git, env) as opened:
            if not opened:
                return {}
            listing = git(path, "ls-files", "--others", "--exclude-standard", "-z", env_extra=env)
            return {folder: [name for name in listing.split(b"\0") if name.startswith(folder + b"/")]
                    for folder in opened}

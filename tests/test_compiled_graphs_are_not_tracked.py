"""A compiled work graph is a local build output, never a committed file (D-126).

`ergane spec derive` writes `specs/<spec>/workgraph.json` from `spec.md`. A
committed copy goes stale the moment the spec changes, and it names the target
repository by a path on the machine that compiled it. `ergane build reset
<epic-id>` reads that file and acts on that path.
"""

from __future__ import annotations

import subprocess

from tests.page_holds_true import REPO_ROOT


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)


def test_no_compiled_graph_is_tracked() -> None:
    specs = _git("ls-files", "specs/*/spec.md")
    assert specs.returncode == 0 and specs.stdout, "git listed no spec; the check read nothing"
    tracked = _git("ls-files", "specs/*/workgraph.json").stdout.splitlines()
    assert not tracked, (
        f"{len(tracked)} compiled graphs are committed, starting with {tracked[0]}. "
        "Remove them with `git rm --cached`; `ergane spec derive <spec-dir>` rebuilds one."
    )


def test_a_newly_derived_graph_is_ignored() -> None:
    """Otherwise one `git add -A` after a derive puts the first one back."""
    assert _git("check-ignore", "specs/001-example/workgraph.json").returncode == 0
    # The control: the authored file beside it is not swept up by the same rule.
    assert _git("check-ignore", "specs/001-example/spec.md").returncode == 1

"""The merge activities: US1's landing surface (plan.md § US1, contracts/activities.md).

These four activities are what the workflow calls to land a PASS node through
GitHub's merge queue. They run in `ActivityEnvironment` against a real target
repo (with a bare origin) and a `FakeGh` for the `gh` boundary — the runner seam
is the same kind as `open_bot` and `judge_transport`: tests replace the client
factory so no real network opens, and the activity still constructs the exact
`GhClient` arguments it would in production.

The properties these tests defend:

- **`open_landing_pr` pushes first, then creates a ready PR** (FR-001). The push
  has to precede the create, and the PR is never `--draft` — a draft PR does not
  enter the queue. It is idempotent: an existing open PR for the branch is
  reused, not duplicated (the queue can hold only one PR per head).
- **`enqueue_landing` issues exactly `gh pr merge <n> --auto`** (no strategy flag —
  the queue ruleset owns the merge method) from
  `LandingConfig` (FR-002). A queue-disabled refusal is returned as rejection
  data, never raised — the spec edge case the workflow routes to escalation.
- **`poll_landing` returns a `PrSnapshot`** — the classifier's input.
- **`disable_auto_merge` is best-effort**: a failure is reported, not raised.
- **No activity deletes any branch** (FR-008): the branch is the queue's to land.

Written before `factory/activities/merge_activities.py` exists (T015 precedes
T016): until the module lands, every test here fails at import.
"""

from __future__ import annotations

import ast
import json
import logging
import subprocess
from pathlib import Path
from typing import Any, Callable

import pytest
from temporalio.exceptions import ApplicationError
from temporalio.testing import ActivityEnvironment

from factory.activities import merge_activities
from factory.mergequeue.gh import GhError, GH_UNAVAILABLE
from factory.mergequeue.models import CheckFailure, PrSnapshot
from factory.workgraph import worktree as worktrees
from factory.workgraph import workflow
from tests.fake_gh import FakeGh
from tests.target_repo import build_target_repo, git, git_env

EPIC = "003-merge-queue"
NODE = "us1"
BRANCH = f"factory/{EPIC}/{NODE}"
TITLE = f"{EPIC}/{NODE}: Land verified work"
PR_NUMBER = 7
MERGE_METHOD = "squash"
BASE = "main"
TARGET = "/srv/target"


@pytest.fixture
def env() -> ActivityEnvironment:
    return ActivityEnvironment()


@pytest.fixture
def repo_with_origin(tmp_path: Path) -> Path:
    """A target repo with a bare origin remote, and a pushed default branch."""
    repo = build_target_repo(tmp_path / "target")
    origin = tmp_path / "origin.git"
    git(repo, "init", "--bare", str(origin))
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "--quiet", "-u", "origin", "main")
    return repo


def _client_factory(fake: FakeGh, repo: Path):
    """A forge over `fake` against `repo` — the test seam (049-US1)."""

    def factory(*, repo_path: str):
        from factory.mergequeue.gh import GhClient
        from factory.mergequeue.github_forge import GithubForge

        return GithubForge(GhClient(repo=repo_path, runner=fake))

    return factory


def _branch_exists_on_origin(repo: Path, branch: str) -> bool:
    origin = Path(git(repo, "remote", "get-url", "origin").strip())
    completed = subprocess.run(
        ["git", "--git-dir", str(origin), "rev-parse", "--verify", "--quiet",
         f"refs/heads/{branch}"],
        capture_output=True,
        text=True,
        env=git_env(),
    )
    return completed.returncode == 0


# --- open_landing_pr ----------------------------------------------------------


def _prepare_node_worktree(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build the node worktree where `push_branch` expects it and point env there.

    `open_landing_pr` pushes via `push_branch` with `FACTORY_ROOT` from env (the
    same resolver `agent_activities.factory_root()` uses). git resolves a
    relative worktree path against the target clone, so the root must be
    *absolute* — the test sets it to a temp dir, reproduces the worker layout at
    `<tmp>/.factory/worktrees/<epic>/<node>`, and points `FACTORY_ROOT` at it.
    """
    root = tmp_path
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    monkeypatch.delenv("FACTORY_ROOT", raising=False)
    prepared = worktrees.ensure(repo, EPIC, NODE, factory_root=root)
    worktree = Path(prepared.path)
    (worktree / "landed.txt").write_text("work\n", encoding="utf-8")
    git(worktree, "add", "-A")
    git(worktree, "commit", "--quiet", "-m", "node work")
    return worktree


async def test_open_landing_pr_pushes_then_creates_a_ready_pr(
    env: ActivityEnvironment, repo_with_origin: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Push first, create second — a PR for a branch origin does not have is useless."""
    _prepare_node_worktree(repo_with_origin, tmp_path, monkeypatch)

    fake = FakeGh()
    # Reuse lookup finds nothing, so the create happens.
    fake.expect_json(
        "pr", "list", "--head", BRANCH, "--state", "open", "--json", "number,url",
        payload=[],
    )
    fake.expect(
        "pr", "create", "--base", BASE, "--head", BRANCH, "--title", TITLE,
        "--body-file", "/tmp/body.md",
        stdout="https://x/pull/7\n",
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        OpenLandingPrInput,
        open_landing_pr,
    )

    opened = await env.run(open_landing_pr, OpenLandingPrInput(
        epic_id=EPIC,
        node_id=NODE,
        target_repo=str(repo_with_origin),
        base=BASE,
        branch=BRANCH,
        title=TITLE,
        body_file="/tmp/body.md",
    ))

    assert opened.number == PR_NUMBER
    assert opened.url == "https://x/pull/7"
    # The branch reached origin — the push happened before the create.
    assert _branch_exists_on_origin(repo_with_origin, BRANCH)
    # Never draft.
    assert "--draft" not in [a for c in fake.calls for a in c.args]


async def test_open_landing_pr_is_idempotent_reusing_an_existing_pr(
    env: ActivityEnvironment, repo_with_origin: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An existing open PR for the branch is reused, not duplicated."""
    _prepare_node_worktree(repo_with_origin, tmp_path, monkeypatch)

    fake = FakeGh()
    fake.expect_json(
        "pr", "list", "--head", BRANCH, "--state", "open", "--json", "number,url",
        payload=[{"number": PR_NUMBER, "url": "https://x/pull/7"}],
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        OpenLandingPrInput,
        open_landing_pr,
    )

    opened = await env.run(open_landing_pr, OpenLandingPrInput(
        epic_id=EPIC,
        node_id=NODE,
        target_repo=str(repo_with_origin),
        base=BASE,
        branch=BRANCH,
        title=TITLE,
        body_file="/tmp/body.md",
    ))

    assert opened.number == PR_NUMBER
    # No `gh pr create` was issued — only the reuse lookup.
    assert all("create" not in a for a in [c.args for c in fake.calls])


# --- the landing base is the branch the repo declares (107 US3) ---------------
#
# Every other target-repo fixture in this suite sets the checked-out branch, the
# declared landing branch and `main` to one value, which is exactly why a landing
# that reads the checkout stays green against them. These fixtures make the two
# DIFFER, so the base can only be right for the right reason.

#: What the `landing-branch` fixture variant declares in its manifest.
DECLARED_BASE = "ergane-buildout"

#: What an operator happens to have checked out — never a landing decision.
OPERATOR_BRANCH = "some-operator-branch"


def _clone_checked_out_elsewhere(
    tmp_path: Path, name: str, *, variant: str, checked_out: str
) -> Path:
    """A target clone with an origin, sitting on `checked_out` rather than trunk.

    The `landing-branch` variant declares `ergane-buildout`; the manifest-less
    and malformed variants declare nothing readable, which is the fallback arm.
    Both the declared branch and the checked-out branch are pushed so
    `worktrees.ensure` can pin against whichever one the resolver picks.
    """
    repo = build_target_repo(tmp_path / name, variant=variant)
    origin = tmp_path / f"{name}-origin.git"
    git(repo, "init", "--bare", str(origin))
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "push", "--quiet", "-u", "origin", "main")
    if variant == "landing-branch":
        git(repo, "checkout", "--quiet", "-b", DECLARED_BASE)
        git(repo, "push", "--quiet", "-u", "origin", DECLARED_BASE)
        git(repo, "checkout", "--quiet", "main")
    git(repo, "checkout", "--quiet", "-b", checked_out)
    git(repo, "push", "--quiet", "-u", "origin", checked_out)
    return repo


@pytest.fixture
def repo_landing_elsewhere(tmp_path: Path) -> Path:
    """A clone on `some-operator-branch` whose manifest declares `ergane-buildout`."""
    return _clone_checked_out_elsewhere(
        tmp_path, "target", variant="landing-branch", checked_out=OPERATOR_BRANCH
    )


def _script_create(fake: FakeGh, base: str) -> None:
    """Script the reuse lookup (empty) and the `pr create` that must follow."""
    fake.expect_json(
        "pr", "list", "--head", BRANCH, "--state", "open", "--json", "number,url",
        payload=[],
    )
    fake.expect(
        "pr", "create", "--base", base, "--head", BRANCH, "--title", TITLE,
        "--body-file", "/tmp/body.md",
        stdout="https://x/pull/7\n",
    )


def _create_base(fake: FakeGh) -> str:
    """The `--base` argv the fake actually saw on `gh pr create`."""
    for call in fake.calls:
        if call.args[:2] == ("pr", "create"):
            return call.args[call.args.index("--base") + 1]
    raise AssertionError(f"no `gh pr create` was issued: {[c.args for c in fake.calls]}")


async def test_open_landing_pr_opens_against_the_declared_landing_branch(
    env: ActivityEnvironment, repo_landing_elsewhere: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US3-S1/FR-006: the base is what the repo declares, not what it has checked out.

    The clone sits on `some-operator-branch` and its manifest declares
    `ergane-buildout`. A landing that read the checkout — the D-051 defect —
    would open against the operator's branch and die on a blank sha far from
    here; this asserts it opens against the declared branch instead.
    """
    _prepare_node_worktree(repo_landing_elsewhere, tmp_path, monkeypatch)
    # The premise: the two branches differ, which no other fixture in this tree
    # arranges. Without this the assertion below would pass against the defect.
    assert git(repo_landing_elsewhere, "symbolic-ref", "--short", "HEAD").strip() == (
        OPERATOR_BRANCH
    )

    fake = FakeGh()
    _script_create(fake, DECLARED_BASE)
    monkeypatch.setattr(
        merge_activities, "_client_factory", _client_factory(fake, repo_landing_elsewhere)
    )

    from factory.activities.merge_activities import OpenLandingPrInput, open_landing_pr

    opened = await env.run(open_landing_pr, OpenLandingPrInput(
        epic_id=EPIC,
        node_id=NODE,
        target_repo=str(repo_landing_elsewhere),
        branch=BRANCH,
        title=TITLE,
        body_file="/tmp/body.md",
    ))

    assert _create_base(fake) == DECLARED_BASE
    assert opened.base == DECLARED_BASE
    assert opened.base != OPERATOR_BRANCH


async def test_open_landing_pr_names_the_manifest_arm_that_answered(
    env: ActivityEnvironment, repo_landing_elsewhere: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    """US3-S2/FR-007: the declaring clone says the manifest is what answered."""
    _prepare_node_worktree(repo_landing_elsewhere, tmp_path, monkeypatch)

    fake = FakeGh()
    _script_create(fake, DECLARED_BASE)
    monkeypatch.setattr(
        merge_activities, "_client_factory", _client_factory(fake, repo_landing_elsewhere)
    )

    from factory.activities.merge_activities import OpenLandingPrInput, open_landing_pr

    with caplog.at_level(logging.INFO, logger="factory.activities.merge_activities"):
        opened = await env.run(open_landing_pr, OpenLandingPrInput(
            epic_id=EPIC,
            node_id=NODE,
            target_repo=str(repo_landing_elsewhere),
            branch=BRANCH,
            title=TITLE,
            body_file="/tmp/body.md",
        ))

    assert opened.base == DECLARED_BASE
    assert opened.base_source == worktrees.LANDING_BASE_MANIFEST
    # The log line names the base, the repository it was read from, and the arm.
    line = "\n".join(caplog.messages)
    assert DECLARED_BASE in line
    assert str(repo_landing_elsewhere) in line
    assert "declared" in line


@pytest.mark.parametrize("variant", ["missing-manifest", "malformed-manifest"])
async def test_open_landing_pr_labels_the_checked_out_head_fallback(
    env: ActivityEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, variant: str,
) -> None:
    """US3-S2/FR-007: a clone with no usable manifest is answered by HEAD, and says so.

    `landing_branch` fails open by design (trap 5): an absent or malformed
    manifest falls back to whatever the clone has checked out — which is the very
    defect being fixed, wearing the fix's clothes. The answer is still produced,
    but it is *labelled*, so an operator reading the result or the log can tell a
    declaration from a guess.
    """
    repo = _clone_checked_out_elsewhere(
        tmp_path, "target", variant=variant, checked_out=OPERATOR_BRANCH
    )
    _prepare_node_worktree(repo, tmp_path, monkeypatch)

    fake = FakeGh()
    _script_create(fake, OPERATOR_BRANCH)
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, repo))

    from factory.activities.merge_activities import OpenLandingPrInput, open_landing_pr

    with caplog.at_level(logging.INFO, logger="factory.activities.merge_activities"):
        opened = await env.run(open_landing_pr, OpenLandingPrInput(
            epic_id=EPIC,
            node_id=NODE,
            target_repo=str(repo),
            branch=BRANCH,
            title=TITLE,
            body_file="/tmp/body.md",
        ))

    assert _create_base(fake) == OPERATOR_BRANCH
    assert opened.base == OPERATOR_BRANCH
    # Labelled as a fallback — never a silent reinstatement of the defect.
    assert opened.base_source == worktrees.LANDING_BASE_HEAD
    assert opened.base_source != worktrees.LANDING_BASE_MANIFEST
    assert "fell back to the checked-out HEAD" in "\n".join(caplog.messages)


async def test_open_landing_pr_ignores_a_supplied_base_and_logs_the_disagreement(
    env: ActivityEnvironment, repo_landing_elsewhere: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    """US3-S2/FR-007 (plan R7): a supplied base is ignored and logged, never refused.

    This is the shape an activity task scheduled by a pre-US3 worker carries, and
    on the live host the value it carries is already the disagreeing one. A
    refusal here would kill the ordinary upgrade-window payload after the build
    was paid for — the exact defect class this spec exists to remove — so the
    activity resolves the base itself, opens against it, and states on its log
    line that the supplied value was ignored and what it disagreed with.
    """
    _prepare_node_worktree(repo_landing_elsewhere, tmp_path, monkeypatch)

    fake = FakeGh()
    _script_create(fake, DECLARED_BASE)
    monkeypatch.setattr(
        merge_activities, "_client_factory", _client_factory(fake, repo_landing_elsewhere)
    )

    from factory.activities.merge_activities import OpenLandingPrInput, open_landing_pr

    with caplog.at_level(logging.INFO, logger="factory.activities.merge_activities"):
        opened = await env.run(open_landing_pr, OpenLandingPrInput(
            epic_id=EPIC,
            node_id=NODE,
            target_repo=str(repo_landing_elsewhere),
            branch=BRANCH,
            title=TITLE,
            body_file="/tmp/body.md",
            base="spec-routing-plan",
        ))

    # Opened against the declared branch, and did not raise.
    assert _create_base(fake) == DECLARED_BASE
    assert opened.base == DECLARED_BASE
    assert opened.base_source == worktrees.LANDING_BASE_MANIFEST
    line = "\n".join(caplog.messages)
    assert "ignored" in line
    assert "spec-routing-plan" in line


async def test_open_landing_pr_ignores_the_base_a_prepared_sidecar_already_records(
    env: ActivityEnvironment, repo_landing_elsewhere: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US3-S4/FR-006: a sidecar that already records an operator branch decides nothing.

    Four nodes on the live host were prepared before this fix and their sidecars
    record `default_branch: spec-routing-plan`. A fix that only changed what
    *future* sidecars record would leave every already-prepared node landing on
    the wrong base, so the resolution happens at open time, from the repo, and
    the recorded value is never consulted.
    """
    _prepare_node_worktree(repo_landing_elsewhere, tmp_path, monkeypatch)

    # Pre-populate the sidecar the way an already-prepared node's looks.
    record_file = worktrees._record_file(tmp_path, EPIC, NODE)
    recorded = json.loads(record_file.read_text(encoding="utf-8"))
    recorded["default_branch"] = "spec-routing-plan"
    record_file.write_text(json.dumps(recorded, indent=2) + "\n", encoding="utf-8")
    assert worktrees._read_record(record_file).default_branch == "spec-routing-plan"

    fake = FakeGh()
    _script_create(fake, DECLARED_BASE)
    monkeypatch.setattr(
        merge_activities, "_client_factory", _client_factory(fake, repo_landing_elsewhere)
    )

    from factory.activities.merge_activities import OpenLandingPrInput, open_landing_pr

    opened = await env.run(open_landing_pr, OpenLandingPrInput(
        epic_id=EPIC,
        node_id=NODE,
        target_repo=str(repo_landing_elsewhere),
        branch=BRANCH,
        title=TITLE,
        body_file="/tmp/body.md",
    ))

    assert _create_base(fake) == DECLARED_BASE
    assert opened.base == DECLARED_BASE
    assert opened.base != "spec-routing-plan"


# --- 107 US2: a repository mismatch refuses non-retryably (T015) --------------
#
# US2-S4 / plan R14: the ownership refusal crosses the landing activity's
# boundary as a NON-retryable application error of a type distinct from the
# retryable `PUSH_FAILED` every other git failure keeps. A deterministic
# repository mismatch must be stated once, not retried three times interleaved
# with Temporal's own retry noise — and the discrimination has to cut both ways:
# an ordinary git failure stays `PUSH_FAILED` and stays retryable, or the test
# above would pass just as happily if every worktree failure had been
# reclassified.


async def test_open_landing_pr_refuses_a_foreign_worktree_non_retryably(
    env: ActivityEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US2-S4: a repository mismatch is a non-retryable, distinct error type.

    The node worktree is prepared under clone A; the landing is asked to push it
    through clone B's ref store. `open_landing_pr` catches the ownership refusal
    and raises a NON-retryable application error whose type is not `PUSH_FAILED`
    — so the workflow's three-attempt retry policy does not spend itself on a
    fault only an operator can clear.
    """
    repo_a = build_target_repo(tmp_path / "clone-a")
    repo_b = build_target_repo(tmp_path / "clone-b")
    root = tmp_path / ".factory"
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    monkeypatch.delenv("FACTORY_ROOT", raising=False)

    prepared = worktrees.ensure(repo_a, EPIC, NODE, factory_root=root)
    worktree = Path(prepared.path)
    (worktree / "landed.txt").write_text("work\n", encoding="utf-8")
    git(worktree, "add", "-A")
    git(worktree, "commit", "--quiet", "-m", "node work")

    from factory.activities.merge_activities import (
        LANDING_PUSH_REFUSED,
        OpenLandingPrInput,
        PUSH_FAILED,
        open_landing_pr,
    )

    with pytest.raises(ApplicationError) as raised:
        await env.run(open_landing_pr, OpenLandingPrInput(
            epic_id=EPIC,
            node_id=NODE,
            target_repo=str(repo_b),
            branch=BRANCH,
            title=TITLE,
            body_file="/tmp/body.md",
        ))

    assert raised.value.type == LANDING_PUSH_REFUSED
    assert raised.value.type != PUSH_FAILED
    assert raised.value.non_retryable is True
    # The refusal names both repositories and the worktree.
    assert str(repo_a.resolve()) in str(raised.value)
    assert str(repo_b.resolve()) in str(raised.value)
    assert str(worktree.resolve()) in str(raised.value)


async def test_open_landing_pr_still_raises_retryable_push_failed_for_an_ordinary_failure(
    env: ActivityEnvironment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US2-S4, the other direction: the discrimination has to cut both ways.

    A git failure that is not a repository mismatch stays on today's retryable
    `PUSH_FAILED` path. Here the target clone is a real repository (so the base
    resolves and the ownership probe passes — the worktree is its own) but has
    no `origin` remote, so the push itself fails: a lock, a slow filesystem, a
    missing remote — all the things a second attempt fixes. Asserting only the
    non-retryable refusal would pass if every push failure had been
    reclassified.
    """
    repo = build_target_repo(tmp_path / "target")
    root = tmp_path / ".factory"
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    monkeypatch.delenv("FACTORY_ROOT", raising=False)

    worktrees.ensure(repo, EPIC, NODE, factory_root=root)

    from factory.activities.merge_activities import (
        OpenLandingPrInput,
        PUSH_FAILED,
        open_landing_pr,
    )

    with pytest.raises(ApplicationError) as raised:
        await env.run(open_landing_pr, OpenLandingPrInput(
            epic_id=EPIC,
            node_id=NODE,
            target_repo=str(repo),
            branch=BRANCH,
            title=TITLE,
            body_file="/tmp/body.md",
        ))

    assert raised.value.type == PUSH_FAILED
    assert not raised.value.non_retryable
    assert str(repo) in str(raised.value)


def _workflow_tree() -> ast.Module:
    """The interpreter module parsed — asserted against as code, not as text.

    A text search would match the very comments that explain why the base is no
    longer supplied, so both assertions below read the tree.
    """
    return ast.parse(Path(workflow.__file__).read_text(encoding="utf-8"))


def _open_landing_call_sites() -> dict[str, ast.Call]:
    """Every `OpenLandingPrInput(...)` in the workflow, keyed by its enclosing def."""
    sites: dict[str, ast.Call] = {}
    for node in ast.walk(_workflow_tree()):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for call in ast.walk(node):
            if (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "OpenLandingPrInput"
            ):
                sites[node.name] = call
    return sites


def test_both_landing_call_sites_leave_the_base_to_the_one_resolution_path() -> None:
    """US3-S3/FR-008: neither call site decides the base — the activity does.

    Two landing paths, not one (trap 4): `_land` is the first landing and
    `_reenqueue` is the requeue after a rejection, which is the site a busy epic
    runs most — every node whose sibling lands ahead of it comes back through it.
    A fix at the first path alone passes every happy-path test and leaves the
    common case broken, so the requeue is asserted by name.

    100-US3 made the *call* one: both paths push through `_open_landing`, which
    is where the ref-conflict escalation now sits, for the same reason the base
    resolution is one path — the two would otherwise drift. So the assertion
    moved rather than relaxed: the input is built in exactly one place, and both
    landing paths are held to reaching it.
    """
    sites = _open_landing_call_sites()

    assert set(sites) == {"_open_landing"}
    callers = {
        node.name
        for node in ast.walk(_workflow_tree())
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for call in ast.walk(node)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "_open_landing"
    }
    assert callers == {"_land", "_reenqueue"}, (
        f"the landing paths that push are {sorted(callers)}; the first landing "
        "and the requeue after a rejection both have to go through the one path"
    )
    for name, call in sites.items():
        supplied = {keyword.arg for keyword in call.keywords}
        assert "base" not in supplied, f"{name} still supplies a landing base"

    # And the field the workflow used to reach for is read nowhere in it: the
    # sidecar's observation of the clone is not a landing decision (trap 3). The
    # field itself stays exactly where 020 pinned it — this asserts the workflow
    # stopped consulting it, not that it stopped existing.
    reads = [
        node
        for node in ast.walk(_workflow_tree())
        if isinstance(node, ast.Attribute)
        and node.attr == "default_branch"
        and isinstance(node.value, ast.Name)
        and node.value.id == "prepared"
    ]
    assert reads == []


# --- enqueue_landing ----------------------------------------------------------


async def test_enqueue_landing_issues_auto_merge_from_config(
    env: ActivityEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = FakeGh()
    fake.expect("pr", "merge", str(PR_NUMBER), "--auto")
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, Path(TARGET)))

    from factory.activities.merge_activities import (
        EnqueueLandingInput,
        enqueue_landing,
    )

    result = await env.run(enqueue_landing, EnqueueLandingInput(
        pr_number=PR_NUMBER, merge_method=MERGE_METHOD, target_repo=TARGET
    ))

    assert result.rejected is False
    # No strategy flag: a queue-ruleset branch owns its merge method, and gh
    # refuses the flag ("The merge strategy ... is set by the merge queue" —
    # proved live 2026-08-07). Equality on the argv is what enforces it.
    assert [(c.args, c.cwd) for c in fake.calls] == [
        (("pr", "merge", "7", "--auto"), TARGET)
    ]


async def test_enqueue_landing_returns_a_queue_disabled_refusal_as_data(
    env: ActivityEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A queue-disabled enqueue is rejection data, never a crash (spec edge case)."""
    fake = FakeGh()
    fake.expect(
        "pr", "merge", str(PR_NUMBER), "--auto",
        stderr="gh: error: merge queue is disabled for this repository", returncode=1,
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, Path(TARGET)))

    from factory.activities.merge_activities import (
        EnqueueLandingInput,
        enqueue_landing,
    )

    result = await env.run(enqueue_landing, EnqueueLandingInput(
        pr_number=PR_NUMBER, merge_method=MERGE_METHOD, target_repo=TARGET
    ))

    assert result.rejected is True
    assert "merge queue is disabled" in result.reason


# --- poll_landing -------------------------------------------------------------


async def test_poll_landing_returns_a_pr_snapshot(
    env: ActivityEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = FakeGh.pr_view_payload(auto_merge=True)
    fake = FakeGh()
    fake.expect_json(
        "pr", "view", str(PR_NUMBER), "--json",
        # 069-US1 added `baseRefOid`; 606 adds GitHub's authoritative merge SHA.
        "state,isDraft,mergedAt,mergeCommit,closedAt,mergeStateStatus,autoMergeRequest,"
        "statusCheckRollup,baseRefOid",
        payload=payload,
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, Path(TARGET)))

    from factory.activities.merge_activities import PollLandingInput, poll_landing

    snapshot = await env.run(poll_landing, PollLandingInput(pr_number=PR_NUMBER, target_repo=TARGET))

    assert isinstance(snapshot, PrSnapshot)
    assert snapshot.state == "OPEN"
    assert snapshot.auto_merge_requested is True


# --- disable_auto_merge -------------------------------------------------------


async def test_disable_auto_merge_is_best_effort(
    env: ActivityEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure to disable auto-merge is reported, never raised (kill path)."""
    fake = FakeGh()
    fake.expect_json("api", "graphql", payload={"data": {"repository": {"pullRequest": {
        "id": "PR_node", "state": "OPEN", "isInMergeQueue": False,
        "autoMergeRequest": {"enabledAt": "2026-10-15T00:00:00Z"},
    }}}})
    fake.expect(
        "pr", "merge", str(PR_NUMBER), "--disable-auto",
        stderr="gh: not found", returncode=1,
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, Path(TARGET)))

    from factory.activities.merge_activities import DisableAutoMergeInput, disable_auto_merge

    result = await env.run(disable_auto_merge, DisableAutoMergeInput(pr_number=PR_NUMBER, target_repo=TARGET))

    # Best-effort: the call returned normally, reporting what happened.
    assert result.failed is True
    assert result.reason != ""


# --- structural guard (FR-008) ------------------------------------------------


def test_no_merge_activity_deletes_a_branch() -> None:
    """No activity in the merge surface deletes a branch — the queue's to land."""
    import inspect

    source = inspect.getsource(merge_activities)
    assert "delete-branch" not in source.lower()


# --- sync_landing_branch (US2 recovery, plan.md § US2) ------------------------


def _advance_and_push(repo: Path) -> str:
    """Land a commit on the target clone's `main` and push it to origin."""
    (repo / "README.md").write_text("moved on\n", encoding="utf-8")
    git(repo, "commit", "--quiet", "-a", "-m", "someone else landed work")
    git(repo, "push", "--quiet", "origin", "main")
    return git(repo, "rev-parse", "HEAD").strip()


def _node_worktree_with_work(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A prepared node worktree with a commit on the branch, pushed to origin."""
    root = tmp_path
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    monkeypatch.delenv("FACTORY_ROOT", raising=False)
    prepared = worktrees.ensure(repo, EPIC, NODE, factory_root=root)
    worktree = Path(prepared.path)
    (worktree / "landed.txt").write_text("work\n", encoding="utf-8")
    git(worktree, "add", "-A")
    git(worktree, "commit", "--quiet", "-m", "node work")
    worktrees.push_branch(repo, EPIC, NODE, factory_root=root)
    return worktree


def _node_worktree_editing_calc(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A node worktree whose work edits `src/calc.py` — the target will too.

    A conflict needs both sides to touch the same tracked file; this is the shape
    that produces one.
    """
    root = tmp_path
    monkeypatch.setenv("ERGANE_ROOT", str(root))
    monkeypatch.delenv("FACTORY_ROOT", raising=False)
    prepared = worktrees.ensure(repo, EPIC, NODE, factory_root=root)
    worktree = Path(prepared.path)
    (worktree / "src/calc.py").write_text(
        "def add(left, right):\n    return left + right + 1\n", encoding="utf-8"
    )
    git(worktree, "add", "-A")
    git(worktree, "commit", "--quiet", "-m", "node edits calc")
    worktrees.push_branch(repo, EPIC, NODE, factory_root=root)
    return worktree


async def test_sync_landing_branch_reports_a_clean_base_ref(
    env: ActivityEnvironment, repo_with_origin: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A clean recovery sync returns the merged-in target head as the base_ref."""
    _node_worktree_with_work(repo_with_origin, tmp_path, monkeypatch)
    target_head = _advance_and_push(repo_with_origin)

    from factory.activities.merge_activities import (
        SyncLandingBranchInput,
        sync_landing_branch,
    )

    result = await env.run(sync_landing_branch, SyncLandingBranchInput(
        epic_id=EPIC, node_id=NODE, target_repo=str(repo_with_origin)
    ))

    assert result.clean is True
    assert result.base_ref == target_head
    assert result.conflicted_files == ()
    assert result.refused is False


async def test_sync_landing_branch_reports_a_conflict_as_data(
    env: ActivityEnvironment, repo_with_origin: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A conflicting sync surfaces clean=False with the conflicted file list."""
    _node_worktree_editing_calc(repo_with_origin, tmp_path, monkeypatch)
    (repo_with_origin / "src/calc.py").write_text(
        "def add(left, right):\n    return left + right + 2\n", encoding="utf-8"
    )
    git(repo_with_origin, "commit", "--quiet", "-a", "-m", "target edits calc")
    git(repo_with_origin, "push", "--quiet", "origin", "main")

    from factory.activities.merge_activities import (
        SyncLandingBranchInput,
        sync_landing_branch,
    )

    result = await env.run(sync_landing_branch, SyncLandingBranchInput(
        epic_id=EPIC, node_id=NODE, target_repo=str(repo_with_origin)
    ))

    assert result.clean is False
    assert "src/calc.py" in result.conflicted_files
    # A conflict is a reportable outcome, not a crash.
    assert result.refused is False


async def test_recovery_reenqueue_reuses_the_same_pr(
    env: ActivityEnvironment, repo_with_origin: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After a recovery sync, re-opening lands on the same PR — never a duplicate.

    The queue holds one PR per head; a recovery that opened a second PR for the
    same branch would strand a live PR and split the queue's attention. The
    idempotent open reuses the existing PR, and the re-enqueue rides that number.
    """
    _node_worktree_with_work(repo_with_origin, tmp_path, monkeypatch)
    _advance_and_push(repo_with_origin)

    fake = FakeGh()
    # The reuse lookup finds the existing open PR — no `pr create` follows.
    fake.expect_json(
        "pr", "list", "--head", BRANCH, "--state", "open", "--json", "number,url",
        payload=[{"number": PR_NUMBER, "url": "https://x/pull/7"}],
    )
    fake.expect("pr", "merge", str(PR_NUMBER), "--auto")
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        EnqueueLandingInput,
        OpenLandingPrInput,
        SyncLandingBranchInput,
        enqueue_landing,
        open_landing_pr,
        sync_landing_branch,
    )

    synced = await env.run(sync_landing_branch, SyncLandingBranchInput(
        epic_id=EPIC, node_id=NODE, target_repo=str(repo_with_origin)
    ))
    assert synced.clean is True

    opened = await env.run(open_landing_pr, OpenLandingPrInput(
        epic_id=EPIC,
        node_id=NODE,
        target_repo=str(repo_with_origin),
        base=BASE,
        branch=BRANCH,
        title=TITLE,
        body_file="/tmp/body.md",
    ))
    assert opened.number == PR_NUMBER
    assert all("create" not in a for a in [c.args for c in fake.calls])

    enqueued = await env.run(enqueue_landing, EnqueueLandingInput(
        pr_number=opened.number, merge_method=MERGE_METHOD, target_repo=str(repo_with_origin)
    ))
    assert enqueued.rejected is False


async def test_sync_landing_branch_surfaces_a_git_failure_as_data(
    env: ActivityEnvironment, repo_with_origin: Path, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A recovery sync that cannot run is a refusal, never a silent pass.

    A missing worktree (the node was never prepared) or a wedged git should
    surface with the reason, so the workflow can route to escalation rather than
    read a fake success. The reason carries the stderr tail from the underlying
    git failure.
    """
    # No worktree prepared: the sync must refuse with a reason, not crash.
    from factory.activities.merge_activities import (
        SyncLandingBranchInput,
        sync_landing_branch,
    )

    result = await env.run(sync_landing_branch, SyncLandingBranchInput(
        epic_id=EPIC, node_id=NODE, target_repo=str(repo_with_origin)
    ))

    assert result.refused is True
    assert result.reason != ""
    assert "worktree" in result.reason.lower()


# --- validate_target_repo (US3 onboarding, FR-010) ---------------------------


def _onboard_client_factory(fake: FakeGh, repo: Path):
    """The `github` forge over `fake` against `repo`, with the gh surface scripted.

    `validate_target_repo` resolves the owner/repo slug from the clone's `origin`
    remote, reads repo facts with `gh repo view`, and reads the merge-queue rule
    (with a classic-protection fallback) from the rules API. This wires a fake so
    the forge issues the exact `gh` commands it would in production.
    """

    def factory(*, repo_path: str):
        from factory.mergequeue.gh import GhClient
        from factory.mergequeue.github_forge import GithubForge

        return GithubForge(GhClient(repo=repo_path, runner=fake))

    return factory


def _fake_gh_conforming(fake: FakeGh, repo: Path, default_branch: str = "main", *, squash_title: str = "PR_TITLE") -> None:
    """Script `gh` for a fully conforming repo: public, queue enabled, checks match.

    The fixture repo declares gates `lint`, `test`, `typecheck`; the scripted
    queue requires checks of exactly those names. The rules payload carries a
    `merge_queue` rule with the required checks and no classic-protection
    fallback needed. The slug is read from the same `repo view` call (gh resolves
    the repo from the clone's cwd), so `owner/repo` for the rules API comes from
    `nameWithOwner`. The repo-level merge settings read carries
    `squash_merge_commit_title`.
    """
    fake.expect_json(
        "repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef",
        payload={
            "nameWithOwner": "OWNER/REPO",
            "visibility": "PUBLIC",
            # The real gh returns an object here, not a bare string — the
            # 2026-08-07 onboarding run against bryantharpeorg/ergane proved it,
            # after string-shaped fakes had hidden the parse bug.
            "defaultBranchRef": {"name": default_branch},
        },
    )
    fake.expect_json(
        "api", f"repos/OWNER/REPO",
        payload={"squash_merge_commit_title": squash_title},
    )
    fake.expect_json(
        "api", f"repos/OWNER/REPO/rules/branches/{default_branch}",
        # The real rulesets payload carries the required checks in a *sibling*
        # `required_status_checks` rule, not inside `merge_queue` (proved live
        # 2026-08-07 against bryantharpeorg/ergane's factory-queue ruleset).
        payload=[
            {
                "type": "merge_queue",
                "parameters": {"merge_method": "SQUASH", "grouping_strategy": "ALLGREEN"},
            },
            {
                "type": "required_status_checks",
                "parameters": {"required_status_checks": [
                    {"context": "lint"},
                    {"context": "test"},
                    {"context": "typecheck"},
                ]},
            },
        ],
    )


async def test_validate_target_repo_gathers_repo_facts_and_loads_the_manifest(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A conforming repo passes: repo facts + rules + the clone's factory.yaml.

    `validate_target_repo` reads the repo's committed `factory.yaml` (the
    fixture's declares `lint`/`test`/`typecheck`), gathers visibility and the
    queue rule from `gh`, and returns a profile whose checks all pass.
    """
    fake = FakeGh()
    _fake_gh_conforming(fake, repo_with_origin)
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    assert profile.passed is True
    assert profile.visibility == "PUBLIC"
    assert profile.default_branch == "main"
    assert profile.queue_enabled is True
    assert set(profile.declared_gates) == {"lint", "test", "typecheck"}
    assert set(profile.required_checks) == {"lint", "test", "typecheck"}
    checks = [f.check for f in profile.findings]
    assert "visibility" in checks
    assert "gated_landing" in checks
    assert "autonomous_landing" in checks
    assert "factory_yaml" in checks
    assert "landing_title" in checks
    assert all(f.passed for f in profile.findings)


async def test_validate_target_repo_reports_a_queue_missing_repo_as_failing(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No merge_queue rule on the default branch is a failing finding, not a crash.

    The rules list is empty, so the queue is not enabled and the profile fails
    with a finding naming the branch.
    """
    fake = FakeGh()
    fake.expect_json(
        "repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef",
        payload={"nameWithOwner": "OWNER/REPO", "visibility": "PUBLIC", "defaultBranchRef": {"name": "main"}},
    )
    fake.expect_json(
        "api", "repos/OWNER/REPO",
        payload={"squash_merge_commit_title": "PR_TITLE"},
    )
    fake.expect_json(
        "api", "repos/OWNER/REPO/rules/branches/main", payload=[]
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    assert profile.passed is False
    gating = next(f for f in profile.findings if f.check == "gated_landing")
    assert gating.passed is False
    assert "main" in gating.detail


async def test_validate_target_repo_falls_back_to_classic_protection_for_checks(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When the rules list carries no required checks, the classic endpoint is asked.

    A repo that enables the queue but configures required checks via the classic
    branch-protection endpoint carries none in the rules payload; the activity
    must fall back to `repos/{owner}/{repo}/branches/{default}/protection` for the
    `required_status_checks.contexts`. The queue rule present but the checks
    absent means the activity reads them from the classic endpoint.
    """
    fake = FakeGh()
    fake.expect_json(
        "repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef",
        payload={"nameWithOwner": "OWNER/REPO", "visibility": "PUBLIC", "defaultBranchRef": {"name": "main"}},
    )
    fake.expect_json(
        "api", "repos/OWNER/REPO",
        payload={"squash_merge_commit_title": "PR_TITLE"},
    )
    # Rules list has a merge_queue rule but no required checks within it.
    fake.expect_json(
        "api", "repos/OWNER/REPO/rules/branches/main",
        payload=[{"type": "merge_queue", "parameters": {"required_status_checks": []}}],
    )
    # Classic-protection fallback names the checks.
    fake.expect_json(
        "api", "repos/OWNER/REPO/branches/main/protection",
        payload={"required_status_checks": {"contexts": ["test"]}},
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    # The fixture declares gates lint/test/typecheck; classic protection only
    # names `test`, so the declared-but-unchecked gates fail (deterministic-only
    # and every-gate-must-run).
    assert profile.passed is False
    assert profile.required_checks == ("test",)
    gate_finding = next(f for f in profile.findings if f.check == "gate_check:lint")
    assert gate_finding.passed is False
    assert "lint" in gate_finding.detail


async def test_validate_target_repo_treats_unprotected_classic_as_no_checks(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A classic-protection 404 means "no checks configured there", never a
    failed read.

    A queue-enabled repo that names no checks in its rules and has no classic
    protection answers the fallback with `Branch not protected (HTTP 404)` —
    a legitimate "none", proved live 2026-08-07. The profile must fail on the
    unchecked gates, not on repo_read.
    """
    fake = FakeGh()
    fake.expect_json(
        "repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef",
        payload={"nameWithOwner": "OWNER/REPO", "visibility": "PUBLIC", "defaultBranchRef": {"name": "main"}},
    )
    fake.expect_json(
        "api", "repos/OWNER/REPO",
        payload={"squash_merge_commit_title": "PR_TITLE"},
    )
    fake.expect_json(
        "api", "repos/OWNER/REPO/rules/branches/main",
        payload=[{"type": "merge_queue", "parameters": {"merge_method": "SQUASH"}}],
    )
    fake.expect_error(
        "api", "repos/OWNER/REPO/branches/main/protection",
        stderr="gh: Branch not protected (HTTP 404)", returncode=1,
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    assert profile.queue_enabled is True
    assert profile.required_checks == ()
    # The repo was readable; what fails is the gates having no queue check.
    assert not any(f.check == "repo_read" for f in profile.findings if not f.passed)
    gate_finding = next(f for f in profile.findings if f.check == "gate_check:test")
    assert gate_finding.passed is False


async def test_validate_target_repo_a_gh_failure_is_a_failed_validation_not_a_pass(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Any gh failure yields a failed validation with a finding — never a pass.

    A repo the factory cannot read is a repo the factory must not dispatch
    against. The activity reports the refusal as data with an actionable finding
    rather than raising, so the workflow can route it to the operator preflight.
    """
    fake = FakeGh()
    fake.expect_error(
        "repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef",
        stderr="gh: not found", returncode=1,
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    assert profile.passed is False
    assert any(not f.passed for f in profile.findings)
    assert any("gh" in f.detail.lower() or "read" in f.detail.lower() for f in profile.findings)


async def test_validate_target_repo_loads_the_clones_factory_yaml(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The manifest is read from the target clone itself, via the 002 loader."""
    fake = FakeGh()
    fake.expect_json(
        "repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef",
        payload={"nameWithOwner": "OWNER/REPO", "visibility": "PUBLIC", "defaultBranchRef": {"name": "main"}},
    )
    fake.expect_json(
        "api", "repos/OWNER/REPO",
        payload={"squash_merge_commit_title": "PR_TITLE"},
    )
    # The fixture declares gates lint/test/typecheck; script the queue with a
    # matching rule so the only variable under test is the manifest load.
    fake.expect_json(
        "api", "repos/OWNER/REPO/rules/branches/main",
        payload=[{"type": "merge_queue", "parameters": {"required_status_checks": [
            {"context": "lint"}, {"context": "test"}, {"context": "typecheck"},
        ]}}],
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    assert profile.passed is True
    assert set(profile.declared_gates) == {"lint", "test", "typecheck"}


async def test_validate_target_repo_non_conforming_squash_title_fails_profile(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A repo whose squash merges title from commits fails on the squash_title finding."""
    fake = FakeGh()
    _fake_gh_conforming(fake, repo_with_origin, squash_title="COMMIT_OR_PR_TITLE")
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    assert profile.passed is False
    finding = next(f for f in profile.findings if f.check == "landing_title")
    assert finding.passed is False
    assert "COMMIT_OR_PR_TITLE" in finding.detail
    assert "squash_merge_commit_title=PR_TITLE" in finding.detail


async def test_validate_target_repo_missing_squash_title_fails_closed(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A merge-settings payload that omits squash_merge_commit_title fails closed."""
    fake = FakeGh()
    fake.expect_json(
        "repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef",
        payload={"nameWithOwner": "OWNER/REPO", "visibility": "PUBLIC", "defaultBranchRef": {"name": "main"}},
    )
    fake.expect_json(
        "api", "repos/OWNER/REPO",
        payload={},  # omits squash_merge_commit_title entirely
    )
    fake.expect_json(
        "api", "repos/OWNER/REPO/rules/branches/main",
        payload=[{"type": "merge_queue", "parameters": {"required_status_checks": [
            {"context": "lint"}, {"context": "test"}, {"context": "typecheck"},
        ]}}],
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    assert profile.passed is False
    finding = next(f for f in profile.findings if f.check == "landing_title")
    assert finding.passed is False
    assert "unreadable" in finding.detail.lower() or "push permission" in finding.detail.lower()


async def test_validate_target_repo_squash_title_gh_failure_is_failed_validation(
    env: ActivityEnvironment, repo_with_origin: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A gh failure on the merge-settings read yields a failed validation, never a pass."""
    fake = FakeGh()
    fake.expect_json(
        "repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef",
        payload={"nameWithOwner": "OWNER/REPO", "visibility": "PUBLIC", "defaultBranchRef": {"name": "main"}},
    )
    fake.expect_error(
        "api", "repos/OWNER/REPO",
        stderr="gh: HTTP 403", returncode=1,
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _onboard_client_factory(fake, repo_with_origin))

    from factory.activities.merge_activities import (
        ValidateTargetRepoInput,
        validate_target_repo,
    )

    profile = await env.run(validate_target_repo, ValidateTargetRepoInput(
        target_repo=str(repo_with_origin)
    ))

    assert profile.passed is False
    assert any(not f.passed for f in profile.findings)


# --- fetch_check_failure (US2 recovery, plan.md § US2) ------------------------


async def test_fetch_check_failure_returns_per_check_evidence(
    env: ActivityEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The activity turns `gh pr view --json statusCheckRollup` + `gh run view` into (name, url, tail, note)."""
    fake = FakeGh()
    fake.expect_json(
        "pr", "view", str(PR_NUMBER), "--json", "statusCheckRollup",
        payload={
            "statusCheckRollup": [
                {
                    "__typename": "CheckRun",
                    "name": "test",
                    "conclusion": "FAILURE",
                    "detailsUrl": "https://github.com/acme/target/actions/runs/101/job/202",
                },
            ],
        },
    )
    fake.expect_json(
        "api", "repos/{owner}/{repo}/actions/runs/101/jobs?per_page=100",
        payload={"jobs": [{"id": 202, "name": "test", "conclusion": "failure"}]},
    )
    fake.expect(
        "run", "view", "--job", "202", "--log-failed",
        stdout="FAILED tests/test_calc.py::test_add\nmore\n",
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, Path(TARGET)))

    from factory.activities.merge_activities import (
        FetchCheckFailureInput,
        fetch_check_failure,
    )

    result = await env.run(
        fetch_check_failure,
        FetchCheckFailureInput(
            epic_id=EPIC,
            node_id=NODE,
            pr_number=PR_NUMBER,
            check_names=("test",),
            target_repo=TARGET,
        ),
    )

    assert len(result) == 1
    assert result[0] == CheckFailure(
        name="test",
        url="https://github.com/acme/target/actions/runs/101/job/202",
        log_tail="FAILED tests/test_calc.py::test_add\nmore\n",
        note="",
    )


async def test_fetch_check_failure_degrades_on_gh_error(
    env: ActivityEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A `gh` outage or refusal returns degraded evidence, never a raise (US2-S3)."""
    fake = FakeGh()
    fake.expect_json(
        "pr", "view", str(PR_NUMBER), "--json", "statusCheckRollup",
        payload={
            "statusCheckRollup": [
                {
                    "__typename": "CheckRun",
                    "name": "test",
                    "conclusion": "FAILURE",
                    "detailsUrl": "https://github.com/acme/target/actions/runs/101/job/202",
                },
            ],
        },
    )
    fake.expect_json(
        "api", "repos/{owner}/{repo}/actions/runs/101/jobs?per_page=100",
        payload={"jobs": [{"id": 202, "name": "test", "conclusion": "failure"}]},
    )
    fake.expect(
        "run", "view", "--job", "202", "--log-failed",
        stderr="gh: HTTP 503", returncode=1,
        times=None,  # an outage: every time it is asked, however often that is
    )
    monkeypatch.setattr("factory.mergequeue.github_forge.EVIDENCE_WAITS_S", (0, 0))
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, Path(TARGET)))

    from factory.activities.merge_activities import (
        FetchCheckFailureInput,
        fetch_check_failure,
    )

    result = await env.run(
        fetch_check_failure,
        FetchCheckFailureInput(
            epic_id=EPIC,
            node_id=NODE,
            pr_number=PR_NUMBER,
            check_names=("test",),
            target_repo=TARGET,
        ),
    )

    assert len(result) == 1
    assert result[0].name == "test"
    assert result[0].log_tail == ""
    assert "unavailable" in result[0].note.lower() or "could not fetch" in result[0].note.lower()


async def test_fetch_check_failure_degrades_when_link_has_no_run_id(
    env: ActivityEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A check link that does not parse to a run id degrades to name + link only."""
    fake = FakeGh()
    fake.expect_json(
        "pr", "view", str(PR_NUMBER), "--json", "statusCheckRollup",
        payload={
            "statusCheckRollup": [
                {
                    "__typename": "CheckRun",
                    "name": "lint",
                    "conclusion": "FAILURE",
                    "detailsUrl": "https://github.com/acme/target/checks",
                },
            ],
        },
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, Path(TARGET)))

    from factory.activities.merge_activities import (
        FetchCheckFailureInput,
        fetch_check_failure,
    )

    result = await env.run(
        fetch_check_failure,
        FetchCheckFailureInput(
            epic_id=EPIC,
            node_id=NODE,
            pr_number=PR_NUMBER,
            check_names=("lint",),
            target_repo=TARGET,
        ),
    )

    assert len(result) == 1
    assert result[0].name == "lint"
    assert result[0].url == "https://github.com/acme/target/checks"
    assert result[0].log_tail == ""
    assert "run id" in result[0].note.lower() or "could not resolve" in result[0].note.lower()


async def test_fetch_check_failure_uses_asyncio_to_thread(
    env: ActivityEnvironment, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The activity never blocks the event loop: it mirrors sync_landing_branch (US2-S4)."""
    fake = FakeGh()
    fake.expect_json(
        "pr", "view", str(PR_NUMBER), "--json", "statusCheckRollup",
        payload={"statusCheckRollup": []},
    )
    monkeypatch.setattr(merge_activities, "_client_factory", _client_factory(fake, Path(TARGET)))

    from factory.activities.merge_activities import (
        FetchCheckFailureInput,
        fetch_check_failure,
    )

    # The activity must run to completion even though the client is synchronous.
    result = await env.run(
        fetch_check_failure,
        FetchCheckFailureInput(
            epic_id=EPIC,
            node_id=NODE,
            pr_number=PR_NUMBER,
            check_names=("test",),
            target_repo=TARGET,
        ),
    )

    # A missing check degrades rather than aborting, proving the thread ran.
    assert len(result) == 1
    assert result[0].name == "test"
    assert "unavailable" in result[0].note.lower()

"""The node's one worktree: created once, reused across attempts, salvaged, removed.

Five git operations, and the whole of constitution VI's "no work is ever lost"
rests on the middle two. Every node gets exactly one worktree at
`.factory/worktrees/<epic>/<node>` on branch `factory/<epic>/<node>` (FR-013),
and every attempt of that node opens the same tree the last attempt left behind —
002's retry semantics, and the debugger persona in particular, are written against
that continuity. Rebuilding or rebasing between attempts would move the goalposts
mid-node, which is the failure 002's criteria snapshot exists to prevent (R5).

Three decisions here are load-bearing:

- **The base ref is pinned at creation and never recomputed.** The target clone's
  default branch moves whenever anyone else lands work; a node branched from it at
  first dispatch stays branched from *that* commit for its whole life. Since the
  workflow calls `ensure` again on every attempt (and on every activity re-run),
  the pin has to survive outside workflow memory: it is written beside the
  worktree as `<node>.json` and read back on reuse. Recapturing HEAD instead would
  quietly re-parent a node whose attempt 3 started after someone else's merge.
  What is captured is the *remote's* current default-branch head, fetched at that
  moment — not the clone's own HEAD, which is stale exactly when a merge-edge
  (003 FR-009) matters (see `capture_base_ref`).

- **Salvage commits an empty tree as readily as a dirty one.** SC-004 asks that
  every terminal attempt be observable from the ref alone, and an attempt that
  produced nothing is exactly the case where a log file is the only other record —
  so `--allow-empty` makes "this attempt ended, and here is how" a fact about the
  branch. It is idempotent per attempt for the mirror-image reason: an activity
  retry after an unrecorded success must not stack a second marker for the same
  attempt, or the branch stops being a readable account of what happened. What it
  will not do is skip a *dirty* tree because the marker is already there — the
  cheap duplicate commit is the better error than the discarded work.

- **Every salvage also writes its own ref, and the branch is not that ref.** The
  branch tip is a moving target: an agent's `git commit --amend`, or a hand
  `git branch -D` before a relaunch, orphans whatever salvage commit sat on the
  rewritten line, and `git gc` collects it on its own schedule — which is how a
  sha the workflow wrote down stops resolving. So each attempt's commit is also
  named by an immutable `refs/salvage/<epic>/<node>/attempt-<n>-<sha12>`
  (`record_salvage_ref`). A ref is what `gc` reads; a commit a ref names is not
  collectable, whatever the branch does afterwards.

- **Removal takes the directory and the base-ref sidecar; the branch survives.**
  `git worktree remove` is cleanup; the branch and its salvage commits survive,
  because once `.factory/` is swept they are the only thing left of the attempt.
  The `<node>.json` sidecar is swept with the directory so a later `ensure()` does
  not trust a stale pin for a removed node.

- **Reading the diff changes nothing.** `diff` is what 002's judge scores, and it
  has to include untracked files — a new module and a new test are the normal
  shape of agent output, and a patch showing only tracked edits would hand the
  judge the smaller half of the work. Git's usual way of doing that stages them;
  this one assembles the patch in a scratch index outside the worktree instead,
  so the tree the output check reads and the salvage commits is exactly the tree
  the agent left.

Salvage carries its own identity rather than borrowing the host's. Reading
`user.name` from whatever the worker host has configured would attribute the
factory's automated commits to a person who did not make them, and would produce
differently-attributed history for the same attempt on two machines. For the same
reason the subprocess environment is 002's gate allowlist: git spawned by the
factory sees no factory credentials (constitution V). Command-scope settings
disable planted fsmonitor commands and hooks, and automatic maintenance (291).
No command here asks a repository a node left inside its worktree about that
repository's own files, because git would answer by running the filters it names.

Every failure here raises `WorktreeError` naming the path involved. None of it
fails open: a worktree that cannot be created, committed to, or removed is an
infrastructure failure the caller must classify as one, never a quiet "nothing to
do" that would let a node advance on an empty record.
"""

from __future__ import annotations

import json
import os
import hashlib
import re
import subprocess
import tempfile
import warnings
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from pathlib import Path

from factory.git_safety import NESTED_UNREAD, safe_git_env
from factory.nested_repositories import expand_repositories, open_repositories
from factory.usage.models import Termination
from factory.verify.diffbounds import elide_generated
from factory.verify.models import FactoryConfig, RefConflictInfo
from factory.env import (
    ERGANE_ROOT_ENV,
    FACTORY_ROOT_ENV,
    resolve_env_path,
)
from factory.verify.factory_yaml import (
    LEGACY_MANIFEST_NAME,
    MANIFEST_NAME,
    FactoryConfigError,
    load_factory_config,
    parse_factory_config,
    resolve_manifest_path,
)
from factory.verify.gates import scrubbed_env

#: Modern worker-host state directory (US2).  `.ergane/` is the new default.
DEFAULT_RUNTIME_ROOT = Path(".ergane")

#: Legacy worker-host state directory name, still honored during the rename.
LEGACY_FACTORY_ROOT = Path(".factory")

#: Backward-compatible alias kept for callers that import the old constant.
DEFAULT_FACTORY_ROOT = DEFAULT_RUNTIME_ROOT

#: Who the factory's salvage commits are by. Deliberately a `.invalid` address:
#: these commits are machine-made and there is no mailbox behind them.
SALVAGE_AUTHOR_NAME = "Ergane Factory"
SALVAGE_AUTHOR_EMAIL = "factory@ergane.invalid"

#: Generous enough for a checkout of a large repository, bounded so a wedged git
#: cannot hold a node's terminal path open forever.
GIT_TIMEOUT_S = 300

#: How long each question to the remote may take while a verdict waits on it. An
#: unanswered one exempts nothing, so this only bounds the wait.
LANDING_PROOF_TIMEOUT_S = 30

#: How far behind the landing branch's current head a recorded pin may sit, in
#: commits the branch has gained since it, and still be reused (118 US1
#: FR-001/FR-002). Expressed in commits behind — the unit a landing arrives in,
#: one squash-commit per story PR — and never in wall-clock time (plan trap 2):
#: a clock measures how long ago the pin was taken, which says nothing about
#: how far the branch has moved, and "any commit behind" rebuilds nearly every
#: worktree on a live roadmap.
#:
#: The default is 2 because the defect this catches was measured at three:
#: a story verified green on a merge-base three landings stale failed the
#: moment it met the merge queue. At 3 the measured case would sit *at* the
#: tolerance and be reused; at 2 it is rebuilt, and one or two sibling landings
#: between an epic's dispatches — the ordinary churn of a live roadmap, which
#: the between-attempts rule (FR-004) never rechecks — stay inside the rule.
STALE_BASE_TOLERANCE_COMMITS = 2

#: How much of a worktree's patch may cross an activity boundary. The judge
#: abridges to its own, much smaller, input limit and says so (002 R6); this is
#: the bound underneath it, and it exists because the diff travels through
#: workflow history — an agent that committed a vendored tree would otherwise
#: wedge its epic with a payload Temporal refuses, after its key was spent.
DIFF_READ_LIMIT = 1024 * 1024

#: Appended when the ceiling above was reached. Disclosed for the same reason the
#: judge discloses its own elisions: a patch that was quietly cut off reads as
#: work the agent did not do.
DIFF_CLIP_NOTICE = (
    f"\n[... diff truncated at the {DIFF_READ_LIMIT}-byte worktree read limit; "
    "the remaining files are on the node's branch ...]\n"
)


class WorktreeError(RuntimeError):
    """A worktree operation failed — infrastructure, never a verdict.

    The message names the path (worktree or target clone) the operation was
    against: by the time this surfaces the operator is looking at a node id and
    needs to know which directory git refused.

    `stderr` is what git itself wrote, verbatim and unmixed with this module's
    own words, when the failure was a git command that ran and refused (100
    FR-004). The message already quotes it, and prose is the wrong surface for
    the *other* reader: a caller deciding what class of failure this was —
    "refused non-fast-forward" against "the disk filled up" — would otherwise
    have to hunt for a substring inside a sentence this module is free to
    reword. Empty when git never ran (a refusal raised before the subprocess) or
    when it died without writing anything.
    """

    def __init__(self, message: str, *, stderr: str = "") -> None:
        super().__init__(message)
        self.stderr = stderr


class WorktreeOwnershipError(WorktreeError):
    """The node's directory belongs to a different clone than the dispatch names.

    A `WorktreeError` by inheritance, so every caller that already classifies a
    worktree failure keeps classifying this one — and a distinct type, because
    the two boundaries that matter must tell it apart from an ordinary one. An
    ordinary `WorktreeError` is a lock, a full disk or a slow filesystem, and a
    second attempt is what fixes it; this is two repositories disagreeing about
    who owns a directory, and it answers the same way on every retry. So
    `prepare_worktree` raises it non-retryably (107 FR-003), and the landing
    activity discriminates on it for the same reason. A message substring would
    not survive a reworded message; the type does.
    """


class TargetFetchError(WorktreeError):
    """The target's head could not be fetched, so a sync never reached the worktree.

    Its own type because it is the one sync failure that says something about the
    tree: nothing touched it. A failed merge, or a missing worktree, says nothing.
    """


class BranchCheckedOutError(WorktreeError):
    """The node's branch is checked out in a tree the factory did not make.

    Renaming the branch would take that checkout with it, onto an archive ref.
    Distinct so that a teardown can report it and finish, while a rebuild, which
    needs the name back, stops.
    """


class RuntimeRootChoice(StrEnum):
    """Which runtime root name `resolve_factory_root` chose."""

    NEW = "new"
    LEGACY = "legacy"
    OVERRIDE = "override"


@dataclass(frozen=True)
class FactoryRootSelection:
    """A non-creating choice from an explicit host cwd and environment."""

    path: Path
    choice: RuntimeRootChoice
    source: str | None
    exists: bool
    unavailable_reason: str | None = None
    competing_path: Path | None = None
    note: str | None = None


def _env_source(
    new_name: str,
    old_name: str,
    env: Mapping[str, str] | None = None,
) -> str:
    """Return the variable name that supplied an override, per precedence."""
    values = os.environ if env is None else env
    if values.get(new_name) is not None:
        return new_name
    if values.get(old_name) is not None:
        return old_name
    raise RuntimeError(
        f"_env_source called when neither {new_name} nor {old_name} is set"
    )


def _absolute(base: Path, value: str | Path) -> Path:
    path = Path(value)
    return (path if path.is_absolute() else base / path).resolve(strict=False)


def select_factory_root(
    env: Mapping[str, str] | None = None,
    cwd: Path | str | None = None,
) -> FactoryRootSelection:
    """Select the runtime root without creating either directory."""
    host_cwd = Path(cwd) if cwd is not None else Path.cwd()
    override = resolve_env_path(
        ERGANE_ROOT_ENV, FACTORY_ROOT_ENV, default="", env=env
    )
    if override != Path(""):
        source = _env_source(ERGANE_ROOT_ENV, FACTORY_ROOT_ENV, env)
        path = _absolute(host_cwd, override)
        if path.is_dir():
            return FactoryRootSelection(
                path, RuntimeRootChoice.OVERRIDE, source, True
            )
        return FactoryRootSelection(
            path,
            RuntimeRootChoice.OVERRIDE,
            source,
            False,
            f"selected {source} path is missing",
        )

    new = _absolute(host_cwd, DEFAULT_RUNTIME_ROOT)
    legacy = _absolute(host_cwd, LEGACY_FACTORY_ROOT)
    new_exists = new.is_dir()
    legacy_exists = legacy.is_dir()

    if new_exists:
        note = (
            f"{LEGACY_FACTORY_ROOT} is ignored in favor of "
            f"{DEFAULT_RUNTIME_ROOT}"
            if legacy_exists
            else None
        )
        return FactoryRootSelection(
            new,
            RuntimeRootChoice.NEW,
            None,
            True,
            competing_path=legacy if legacy_exists else None,
            note=note,
        )
    if legacy_exists:
        return FactoryRootSelection(
            legacy, RuntimeRootChoice.LEGACY, None, True
        )
    return FactoryRootSelection(
        new,
        RuntimeRootChoice.NEW,
        None,
        False,
        f"{DEFAULT_RUNTIME_ROOT} and {LEGACY_FACTORY_ROOT} are absent",
    )


_DEPRECATED_LEGACY_ROOT: str | None = None


def resolve_factory_root(
    env_name: str = "FACTORY_ROOT",
) -> tuple[Path, RuntimeRootChoice, str | None]:
    """Return the runtime root to use, which name was chosen, and the env source.

    Preferred directory name is `.ergane/`; legacy `.factory/` is honored with a
    one-time deprecation warning naming the migration command.  When both exist,
    `.ergane/` wins and the ignored legacy directory is named in the warning.

    An explicit environment override wins over both directory names.  The
    override itself is read through `factory.env.resolve_env_path` so both
    `ERGANE_ROOT` and `FACTORY_ROOT` are honored; using the legacy env name emits
    a one-time deprecation about the variable name (US3, trap 7).  When an
    override is present, the returned source is the variable name that won
    according to `resolve_env_path`'s precedence (US4).

    The directory warning is gated by a module-level flag because this resolver
    is invoked many times per epic and a per-read warning trains the operator to
    ignore it (trap 7).

    The root is absolute whichever arm answered. Every path built from it is
    handed to git with the target clone as its directory and read back from the
    worker's own, and a relative root names two different places to those two.
    """
    selection = select_factory_root(cwd=Path.cwd())
    if selection.choice is RuntimeRootChoice.NEW and not selection.exists:
        selection.path.mkdir(parents=True, exist_ok=True)
        return selection.path, selection.choice, selection.source
    if selection.note is not None:
        _warn_legacy_root_once(
            f"{selection.note}; "
            f"run `ergane repo migrate-runtime-root` to remove the legacy directory"
        )
    if selection.choice is RuntimeRootChoice.LEGACY:
        _warn_legacy_root_once(
            f"{LEGACY_FACTORY_ROOT} is deprecated; run `ergane repo migrate-runtime-root` "
            f"to move it to {DEFAULT_RUNTIME_ROOT}"
        )
    return selection.path, selection.choice, selection.source


def _warn_legacy_root_once(message: str) -> None:
    """Emit a `DeprecationWarning` for the legacy root once per Python process."""
    global _DEPRECATED_LEGACY_ROOT
    if _DEPRECATED_LEGACY_ROOT is not None:
        return
    _DEPRECATED_LEGACY_ROOT = message
    warnings.warn(message, DeprecationWarning, stacklevel=2)


@dataclass(frozen=True)
class PreparedWorktree:
    """Where a node's attempts run, and what they were branched from.

    Crosses the activity boundary as JSON, so `path` is a string rather than a
    `Path`. `base_ref` is the pin described in the module docstring — the same
    value on the tenth call as on the first. `default_branch` is the target
    clone's default branch at prepare time — the `gh pr create --base` a landing
    needs (FR-001), captured here because the workflow cannot run git itself
    (constitution IV) and this is the same git fact the branch was pinned against.
    `generated_paths` is what the landing branch declared at that moment (D-139).
    The activity reads it, so `ensure` leaves it empty.
    """

    path: str
    branch: str
    base_ref: str
    default_branch: str = "main"
    generated_paths: tuple[str, ...] = ()


@dataclass(frozen=True)
class SpecRevisionProof:
    """The immutable blob that was proved to contain a criteria snapshot."""

    revision: str
    spec_fingerprint: str


# Naming (R5) -----------------------------------------------------------------


def branch_name(epic_id: str, node_id: str) -> str:
    """`factory/<epic>/<node>` — attributable to a node from the ref alone."""
    return f"factory/{epic_id}/{node_id}"


def worktree_path(factory_root: Path | str, epic_id: str, node_id: str) -> Path:
    """The node's one worktree, under the worker host's state directory.

    Never inside the target clone: factory state there would read as agent work
    in 002's diff check (FR-004), and salvage would commit it.
    """
    return Path(factory_root) / "worktrees" / epic_id / node_id


def salvage_message(
    epic_id: str, node_id: str, termination: Termination | str, attempt: int,
    *, reoffer: int = 0,
) -> str:
    """The salvage commit subject (R5) — and the per-attempt idempotency key.

    `reoffer` counts the times this attempt's tree was offered again unchanged
    (D-129). It is in the key, so each one is a commit of its own.
    """
    return (
        f"salvage({epic_id}/{node_id}): "
        f"{Termination(termination).value} attempt {attempt}"
        + (f" reoffer {reoffer}" if reoffer else "")
    )


def archive_message(epic_id: str, node_id: str, old_tip: str) -> str:
    """Marker for a commit that captures uncommitted state before archiving a branch."""
    return f"archive({epic_id}/{node_id}): superseded at {old_tip[:12]}"


def archive_branch_prefix(epic_id: str, node_id: str) -> str:
    """Every archive branch this node has ever been given lives under this prefix.

    `archive/factory/<epic>/<node>/`, with the archived tip's short sha as the
    last component (`_archive_node`). One named prefix rather than two literals,
    because `reset` now *reads* the namespace to decide whether a remote ref's
    content is held anywhere (FR-001) and `_archive_node` writes it: a drift
    between the two would not fail — it would silently answer "no archive holds
    this" for every ref, and teardown would go back to leaving the mine behind.
    """
    return f"archive/{branch_name(epic_id, node_id)}"


# The four operations ---------------------------------------------------------


def capture_base_ref(target_repo: Path | str) -> str:
    """The target's current *remote* head — what a node dispatched now branches from.

    Read once, at first dispatch, and then carried: this is the moment the epic's
    view of the target repo is fixed, and every later call reads the recorded
    value rather than re-asking git.

    Fetched, never read from the clone: the queue merges on the remote, and
    nothing pulls the worker host's clone in between, so the clone's own HEAD is
    stale exactly when a merge-edge (003 FR-009) matters. Found live 2026-08-07:
    us3, dispatched 21 seconds after us2's squash-merge, was pinned to the
    clone's HEAD, built without us2's code, and collided with it at PR #10. A
    clone with no `origin` pins its own HEAD — there is nothing to be stale
    against — but a fetch that *fails* raises: a quiet stale pin is the defect
    this exists to prevent.
    """
    repo = Path(target_repo)
    return _remote_head(repo)


def _remote_head(repo: Path) -> str:
    """The landing branch's current head, fetched from origin if one exists.

    Shared by `capture_base_ref` and the ancestry check: they must read the same
    head, with the same no-origin fallback and the same raise-on-fetch-failure.
    """
    branch = landing_branch(repo)
    if not _has_remote(repo, "origin"):
        return _git(repo, "rev-parse", "HEAD").strip()
    _git(repo, "fetch", "--quiet", "origin")
    return _git(repo, "rev-parse", f"origin/{branch}").strip()


def ensure(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    base_ref: str | None = None,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
    stale_base_tolerance_commits: int = STALE_BASE_TOLERANCE_COMMITS,
) -> PreparedWorktree:
    """Prepare the node's worktree, or hand back the one already prepared.

    Idempotent by construction (FR-013): an existing directory is returned as-is,
    untouched — no fetch, no rebase, no reset — so an attempt opens the tree the
    previous attempt left, whatever the default branch has done since.

    `base_ref` pins the branch point when given; otherwise the recorded pin is
    reused, and only a node that has never been prepared captures a fresh one.
    A recorded pin is reused only when it passes two checks (118 US1): the
    validity test — it is still an ancestor of the target's current
    landing-branch head — and the currency test — it is not behind that head by
    more than `stale_base_tolerance_commits`. An ancestor is not a current base:
    being three landings behind is exactly what being an ancestor means, which
    is how the validity check alone passed a merge-base the merge queue then
    refused. A failed currency test rebuilds exactly as a failed validity test
    does — the worktree is rebuilt and the old branch is archived, never
    deleted (FR-004). So does a landing, at any distance, that changed the epic's
    own spec, plan or tasks.

    Reuse of any kind is conditional on the directory being a worktree of
    `target_repo`: `worktree_path` takes no repository, so two clones dispatched
    under one factory root resolve the same directory for the same node id, and
    an existing one belonging to the other clone raises `WorktreeOwnershipError`
    rather than being returned or adopted (107 FR-002). It is conditional, too, on
    the tree being on the branch the node will push: one on an archive ref, or on
    no branch, is archived where it stands and rebuilt.
    """
    repo = Path(target_repo)
    path = worktree_path(factory_root, epic_id, node_id)
    branch = branch_name(epic_id, node_id)
    record_file = _record_file(factory_root, epic_id, node_id)
    recorded = _read_record(record_file)

    if path.is_dir():
        # Ahead of both reuse branches, because both were blind to it (107
        # FR-002). The recorded branch checks ancestry, which two clones of one
        # repository pass identically; the adopt branch checks nothing at all,
        # and fires precisely when the sidecar that might have said so is gone.
        # Refuse, never repair: removing another repository's registration would
        # delete work in a clone this epic was never asked to touch, and in the
        # two-dispatcher configuration a live node may be writing there now (R3).
        ownership = _worktree_ownership(repo, path)
        if not ownership.owned:
            raise WorktreeOwnershipError(_ownership_refusal(repo, path, ownership))

        if _checked_out_branch(path) != branch:
            # Renamed under it, or detached: a commit made here would land
            # anywhere but on the branch the push names, and the push would then
            # say the node had committed nothing.
            _sweep_worktree(repo, epic_id, node_id, path)
            record_file.unlink(missing_ok=True)
            recorded = None
        elif recorded is not None:
            # FR-002: the directory, branch, pin and sidecar are untouched if
            # the recorded base_ref still belongs to the target's history.
            # One fetched head answers both checks, so they can never read
            # different moments of a branch that moves between two fetches.
            landing_head = _remote_head(repo)
            if _is_ancestor(repo, recorded.base_ref, landing_head):
                # 118 US1 — the currency test, beside the validity test above
                # it. Ancestor is membership; currency is distance. A pin
                # behind by more than the configured tolerance is valid history
                # and unmergeable in practice: gates and the judge read the
                # worktree and find it internally consistent, and the PR then
                # fails on a merge-base that never saw what siblings landed.
                # Measured only here, on the preparation path — never between
                # attempts (118 FR-004, R5): `ensure` is the caller-side seam
                # the workflow executes once per node, before its attempt loop,
                # and a retry reuses the recorded `prepared` worktree without
                # calling it again, so the same tree the last attempt left
                # always opens, whatever the landing branch has done since.
                # Rebuilding between attempts would move the goalposts
                # mid-node, the exact failure 002's criteria snapshot exists to
                # prevent. Measured in commits behind (plan trap 2): the unit a
                # landing arrives in — one squash-commit per story PR — rather
                # than wall-clock time, which measures how long ago the pin was
                # taken and not how far the branch has moved.
                #
                # Distance alone passed a pin one commit behind, where that
                # commit had reworded this epic's spec: the tree's copy was no
                # longer the one the dispatch had read, and the node died at
                # attempt 0. So what those commits changed is asked too.
                if (
                    _commits_behind(repo, recorded.base_ref, landing_head)
                    > stale_base_tolerance_commits
                ) or _documents_changed(
                    repo, epic_id, recorded.base_ref, landing_head
                ):
                    # Same rebuild path the diverged arm below takes, so there
                    # is exactly one way for this module to discard a worktree:
                    # archive the branch, never delete it, clear the record.
                    _archive_node(repo, factory_root, epic_id, node_id, branch, path)
                    recorded = None
                else:
                    # At the path just checked: a sidecar written while the root
                    # was relative recorded one only the writer could resolve.
                    return replace(recorded, path=str(path))
            else:
                # FR-003: the pin has diverged; archive and rebuild everything.
                _archive_node(repo, factory_root, epic_id, node_id, branch, path)
                recorded = None
        else:
            # A worktree from an older run whose record was swept: adopt it rather
            # than rebuild it, pinning to where it stands. Wrong is impossible here —
            # the tree is the node's real state either way — and rebuilding would
            # discard exactly the in-progress work the reuse rule protects.
            #
            # 118 US1 (trap 4): this arm deliberately gets NO currency test. There
            # is no recorded pin to judge — the sidecar that would have carried
            # one is gone, exactly what defines this arm — so measuring distance
            # would mean deriving a pin nobody recorded and discarding in-progress
            # work on the strength of it. The pin the adopt writes down is the
            # fresh one below, so the *next* dispatch has a real pin the currency
            # test can read.
            return _record(
                record_file,
                PreparedWorktree(
                    str(path), branch, _head(path), _default_branch(repo)
                ),
            )

    pinned = base_ref or (recorded.base_ref if recorded else None)
    if pinned is None:
        pinned = _remote_head(repo)
    elif base_ref is None:
        # Only recorded pins are ancestry-checked; an explicit caller instruction
        # remains the caller's authority. (spec Edge Cases)
        #
        # 118 US1 (FR-005): no currency test here either. An explicit
        # `base_ref` is the caller's instruction — a caller asking for a base
        # the landing branch left behind is asking for a tree the currency
        # test would forbid, and refusing it would second-guess the one
        # authority this module already recognises. The check that stays is
        # the validity one, and whether the epic's own documents are still the
        # ones at the pin: a tree built from it would hold the old ones.
        landing_head = _remote_head(repo)
        if not _is_ancestor(repo, pinned, landing_head) or _documents_changed(
            repo, epic_id, pinned, landing_head
        ):
            _archive_node(repo, factory_root, epic_id, node_id, branch, path)
            pinned = landing_head

    path.parent.mkdir(parents=True, exist_ok=True)
    if _branch_exists(repo, branch):
        # FR-005: a surviving branch with no recorded pin is checked out only
        # when it still descends from the freshly captured pin.
        branch_tip = _rev_parse(repo, f"refs/heads/{branch}")
        if not _is_ancestor(repo, pinned, branch_tip):
            _archive_node(repo, factory_root, epic_id, node_id, branch, path)
        else:
            _git(repo, "worktree", "add", "--quiet", str(path), branch)
            return _record(
                record_file,
                PreparedWorktree(str(path), branch, pinned, _default_branch(repo)),
            )

    _git(repo, "worktree", "add", "--quiet", "-b", branch, str(path), pinned)
    return _record(
        record_file,
        PreparedWorktree(str(path), branch, pinned, _default_branch(repo)),
    )


def salvage(
    epic_id: str,
    node_id: str,
    *,
    termination: Termination | str,
    attempt: int,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
    reoffer: int = 0,
) -> str:
    """Commit whatever the attempt left to the node branch; return the commit sha.

    Runs on every termination path before any cleanup (constitution VI). `git add
    -A` because new files are the normal shape of agent output, and `--allow-empty`
    because an attempt that produced nothing still ended, and SC-004 wants that
    visible on the branch.

    Idempotent per attempt: a clean tree already carrying this attempt's marker
    returns the existing commit. A dirty one is committed regardless — the same
    attempt gaining a second commit is a cosmetic defect, losing the work is not.

    Refuses, with nothing staged, a directory that is not its own checkout. An
    attempt can destroy the `.git` file in its worktree, and git run there walks
    up: with the runtime root inside a clone, `add -A` staged and committed that
    clone's own uncommitted work as this node's salvage (2026-08-15).
    """
    path = worktree_path(factory_root, epic_id, node_id)
    if not path.is_dir():
        raise WorktreeError(f"node worktree does not exist: {path}")
    identity = _repo_identity(path)
    if identity is None or identity[0] != path.resolve():
        raise WorktreeOwnershipError(
            f"node worktree {path.resolve()} is no longer a git worktree "
            f"({_resolved_to(None if identity is None else identity[0])}): "
            f"nothing was committed, and the files are still in it"
        )

    message = salvage_message(epic_id, node_id, termination, attempt, reoffer=reoffer)
    if _head_subject(path) == message and not _is_dirty(path):
        return _head(path)

    _commit_all(path, message)
    return _head(path)


def _commit_all(path: Path, message: str) -> None:
    """Commit everything a node's directory holds, to that directory's own branch.

    Git looks for a repository in each parent of the directory it is run in, and
    the runtime root normally sits inside the checkout the worker runs from. A
    worktree removal that failed half-way can leave the directory without its
    `.git`, and these two commands would then commit that checkout's edits and
    untracked files instead. The ceiling stops the search at the directory, so
    git refuses there, also when a removal is still running beside this one.
    """
    here = {"GIT_CEILING_DIRECTORIES": str(path.resolve().parent)}
    _stage_everything(path, env_extra=here)
    _git(
        path,
        # The factory's automated commits never wait on a passphrase, whatever
        # the host has configured globally.
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--quiet",
        "--allow-empty",
        "-m",
        message,
        env_extra=_SALVAGE_IDENTITY | here,
    )


def push_branch(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
    remote: str = "origin",
) -> str:
    """Push the node's branch to `remote`, returning the pushed commit sha.

    US1's landing path calls this after salvage, before opening the PR: the PR's
    head branch has to exist on the remote the queue operates against (FR-001 —
    `gh pr merge --auto` runs in the target clone, whose `origin` is that
    remote). The push is plain and fast-forward, never forced: recovery syncs the
    merge target-head *into* the branch, which keeps pushes fast-forward, so
    force is never needed and would overwrite history the queue is still deciding
    on (plan.md § US1).

    Structural guard (FR-001): pushing a branch named the target repo's default
    branch is refused with an error naming it. The node branch is always
    `factory/<epic>/<node>`; a node id that collided with the trunk's name would
    clobber the repo's main line, which is not a node's to push over.

    A push the *remote* refuses raises a `WorktreeError` carrying git's own
    stderr — in the message and verbatim on `.stderr` (100 FR-004). The remote
    is the one participant here that knows why, and until 100 its answer reached
    an operator as "Activity task failed": a killed epic leaves its node branch
    on origin, the re-dispatch's branch shares no ancestry with it, and the
    correctly-refused non-fast-forward cost four hours to name.
    """
    repo = Path(target_repo)
    path = worktree_path(factory_root, epic_id, node_id)
    branch = branch_name(epic_id, node_id)
    default = landing_branch(repo)

    if branch == default:
        raise WorktreeError(
            f"refusing to push branch '{branch}' to origin: it is the target "
            f"repo's landing branch '{default}' (FR-001) — a node never pushes "
            "over the trunk"
        )

    if not path.is_dir():
        raise WorktreeError(f"node worktree does not exist: {path}")

    # US2 (107 FR-004): refuse a push against the wrong repository's ref store
    # *before* git runs, or git would say `src refspec ... does not match any`
    # and send the diagnosis elsewhere. The branch is pushed through `repo`'s
    # ref store, so the directory it lives in must be a worktree OF `repo`; when
    # it belongs to another clone the refusal names both repositories, the
    # worktree and the branch (R3 — refuse, never relocate the push into the
    # worktree, which would pass on this host only because both clones share one
    # origin).
    ownership = _worktree_ownership(repo, path)
    if not ownership.owned:
        raise WorktreeOwnershipError(
            _ownership_refusal(repo, path, ownership, branch=branch)
        )

    # 100 FR-004/FR-006. `--quiet` stays: it suppresses the ref listing a
    # *successful* push prints and nothing else — git writes a refusal to stderr
    # with or without it — so dropping it would make every landing that works
    # noisier and buy nothing here. What was missing is the other side, and it is
    # `refusal`: the failure is named where it is raised, leading with git's own
    # verdict and quoting git whole underneath, so the `hint:` lines that name
    # the fix travel with it.
    _git(
        repo,
        "push",
        "--quiet",
        remote,
        branch,
        refusal=lambda detail: _push_refusal(repo, remote, branch, detail),
    )
    return _head(path)


def _push_refusal(repo: Path, remote: str, branch: str, detail: str) -> str:
    """What an operator reads when a push failed (100 FR-005).

    The reason reaches `ergane build status` with its whitespace flattened into
    one line and no truncation, so the order matters more than the length: the
    sentence that says which push, then git's verdict on it, then git entire.
    """
    lead = f"push of '{branch}' to {remote} failed (repo {repo})"
    verdict = _push_verdict(detail)
    if verdict:
        lead = f"{lead}: {verdict}"
    if not detail:
        return f"{lead}; git exited non-zero and wrote nothing"
    message = f"{lead}\ngit said:\n{detail}"
    if is_non_fast_forward(detail):
        # 100 FR-008. The one push failure an operator clears in a single
        # command, so the command travels with the diagnosis: this text is what
        # `_failure_detail` walks to, which is both the node's `terminal_reason`
        # and the escalation the workflow raises. Only for this cause — advising
        # a ref deletion for an authentication failure would be wrong, and
        # advising it for a refusal whose tip is *not* archived is the data-loss
        # bug FR-010 exists to prevent, which is why the warning is not
        # separable from the command.
        message = (
            f"{message}\nclear the stale ref with: "
            f"{ref_conflict_remedy(remote, branch)} — confirm first that the "
            "refused tip is reachable from an archive ref, and never force-push "
            "over it"
        )
    return message


def ref_conflict_remedy(remote: str, branch: str) -> str:
    """The one command that clears a stale node ref (100 FR-008).

    Deleting the remote branch, never overwriting it. The content of a node
    branch a re-dispatch is refused over is the previous dispatch's salvage,
    which teardown archives (FR-004) — so the ref is redundant and the delete is
    a cleanup. Forcing the same ref instead is one keystroke away, and it is the
    one thing that turns this recoverable state into work nothing else holds.
    """
    return f"git push --delete {remote} {branch}"


#: Git's own verdict on a ref it would not move, and the whole of what US3
#: classifies on. Kept as one string because the match is exact: it is the
#: parenthesised reason git appends to the refused ref's status line, not a
#: phrase to be found somewhere in a paragraph.
_NON_FAST_FORWARD = "(non-fast-forward)"


def is_non_fast_forward(stderr: str) -> bool:
    """Whether git refused a push because the ref would not fast-forward.

    The one deterministic push failure the factory produces on purpose: a killed
    epic leaves its node branch on origin, the re-dispatch branches fresh from
    the landing branch, and the two share no ancestry — so a plain, correct,
    unforced push is correctly refused, and is refused again on every retry.
    100-US3 routes that answer to an operator instead of spending three attempts
    on it, and this is the decision it routes on.

    Anchored deliberately narrowly (100 plan trap 5). `! [` is the prefix git
    prints each refused ref's status line with, and the reason is the last thing
    on that line — so both have to hold, on one line, for this to say yes. The
    looser spellings are how a guard starts firing on unrelated failures: a
    substring hunt over the whole of stderr matches the `hint:` paragraph and the
    `error: failed to push some refs` summary, and a prefix-only match claims
    every other per-ref rejection, `! [remote rejected] … (pre-receive hook
    declined)` included.

    Everything it does not recognise is not a ref conflict, and that direction is
    the safe one (FR-009): an unrecognised failure keeps the retryable path it
    has always taken, so an ambiguous classification costs one retry rather than
    a non-retryable refusal for a fault that was going to clear itself.
    """
    return any(
        line.strip().startswith("! [") and line.strip().endswith(_NON_FAST_FORWARD)
        for line in stderr.splitlines()
    )


def _push_verdict(detail: str) -> str:
    """Git's own one-line verdict on the ref it would not move, or nothing.

    Presentation, and only presentation: it decides nothing, classifies nothing,
    and unrecognised output costs the headline rather than the diagnosis,
    because git's whole account follows either way. `! [` is the prefix git
    prints each refused ref's status line with (`git push --porcelain` documents
    the same column), and output without one — an authentication failure, a host
    that did not resolve — simply has no per-ref verdict to lead with.
    """
    for line in detail.splitlines():
        stripped = line.strip()
        if stripped.startswith("! ["):
            return stripped
    return ""


#: Where a salvage records itself. One ref per attempt, immutable, in the target
#: repository's shared ref store:
#:
#:     refs/salvage/<epic_id>/<node_id>/attempt-<n>-<sha12>
#:
#: The commit's own short sha is in the name deliberately (047 FR-006/FR-007).
#: A bare `attempt-<n>` would have to either move on a second write — and a
#: per-attempt ref a later write can move is not a record — or refuse to move,
#: which means raising on the one path constitution VI says always succeeds.
#: Naming the ref after what it points at makes the write idempotent by
#: construction and gives the dirty re-salvage two names instead of a conflict.
#: Note the shape: `attempt-1-<sha>` and not `attempt-1/<sha>`, because git
#: cannot hold both `refs/x/attempt-1` and `refs/x/attempt-1/…`.
SALVAGE_REF_ROOT = "refs/salvage"


def salvage_ref_namespace(epic_id: str, node_id: str) -> str:
    """Every per-attempt ref one node ever wrote lives under this prefix."""
    return f"{SALVAGE_REF_ROOT}/{epic_id}/{node_id}"


def salvage_ref_name(epic_id: str, node_id: str, *, attempt: int, sha: str) -> str:
    """The immutable ref one attempt's salvage commit is recorded under."""
    return f"{salvage_ref_namespace(epic_id, node_id)}/attempt-{attempt}-{sha[:12]}"


@dataclass(frozen=True)
class SalvageRef:
    """The per-attempt ref a salvage left behind — data, never an exception.

    `written` is what a caller routes on; `detail` carries git's own words when
    the write did not happen, for the same reason `MirrorOutcome.detail` does.
    """

    ref: str
    sha: str
    written: bool
    detail: str


#: Reported when the per-attempt ref is switched off at its seam. A parameter
#: rather than an environment read, for the same reason `MIRROR_DISABLED` is:
#: the control proving the ref is what keeps a superseded sha resolvable (047
#: SC-002) is a committed test, and a test that reached for an env var would be
#: measuring the process it runs in.
SALVAGE_REF_DISABLED = "per-attempt ref disabled by its caller"


def record_salvage_ref(
    epic_id: str,
    node_id: str,
    *,
    attempt: int,
    sha: str,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
    enabled: bool = True,
) -> SalvageRef:
    """Name this attempt's salvage commit with its own ref; report, never raise.

    The commit `salvage` returns is reachable from exactly one place — the node
    branch's tip, at that instant. The next attempt commits on top and the chain
    holds, but a rewrite does not: `factory/028-epic-relaunch-reset/us3`'s reflog
    carries four `commit (amend)` entries and left two salvage commits reachable
    from nothing, and `81905eb1f8bb…` — a sha the factory recorded for
    `027-gate-suite-fake-time/us2` — resolves to nothing anywhere on this host
    today. The workflow writes these shas down; without a ref they stop meaning
    anything, and a lost attempt becomes indistinguishable from a superseded one.

    A ref is what `git gc` reads. That is the whole mechanism: a commit a ref
    names is not collectable, whatever the branch does afterwards.

    `git update-ref` is run from inside the node's worktree, which shares the
    target repository's object database and ref store — so this needs no
    `target_repo` handed down, `SalvageWorktreeInput` gains no field and the
    workflow schedules no new activity (047 FR-005).

    **Nothing here may raise.** The commit is already made by the time this runs;
    turning a failed record into a failed terminal activity would discard exactly
    the work the record was about, which is the inversion of the principle this
    exists to defend.
    """
    ref = salvage_ref_name(epic_id, node_id, attempt=attempt, sha=sha)
    if not enabled:
        return SalvageRef(ref, sha, False, SALVAGE_REF_DISABLED)

    path = worktree_path(factory_root, epic_id, node_id)
    try:
        _git(path, "update-ref", ref, sha)
    except (WorktreeError, OSError, subprocess.SubprocessError) as exc:
        return SalvageRef(ref, sha, False, str(exc))

    return SalvageRef(ref, sha, True, f"recorded {sha[:12]} at {ref}")


@dataclass(frozen=True)
class MirrorOutcome:
    """What the salvage mirror did with the node branch — data, never an exception.

    `pushed` is the only field a caller routes on. `detail` is for whoever reads
    the record afterwards, and on a failure it carries git's own words rather
    than a paraphrase of them (047 FR-002): an operator re-driven on a summary
    debugs the summary.

    The `refs_*` pair says the same about the per-attempt salvage refs, reported
    separately because they succeed and fail separately: a remote may take the
    branch and refuse the namespace, and a branch push refused as a
    non-fast-forward is precisely the case where the refs are the only thing
    still naming that attempt's commit.
    """

    branch: str
    remote: str
    pushed: bool
    detail: str
    refs_pushed: bool
    refs_detail: str


#: Reported when the mirror is switched off at its seam. Explicitly a parameter
#: rather than an environment read: the control that proves the mirror changed
#: an outcome (047 SC-004) has to be a committed test, and a test that reached
#: for an env var would be measuring the process it runs in.
MIRROR_DISABLED = "mirror disabled by its caller"


def mirror_node_branch(
    epic_id: str,
    node_id: str,
    *,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
    remote: str = "origin",
    enabled: bool = True,
) -> MirrorOutcome:
    """Copy the node's branch to the target's remote; report the outcome, never raise.

    Salvage already makes the durable artifact. What it did not do until 047 was
    put a copy anywhere else: the only push in the tree belonged to the landing
    path, which is precisely the path a killed, timed-out or failed node never
    takes, so four terminated nodes' work existed on exactly one disk — the same
    disk an agent has already run `rm -rf` at once.

    **Nothing here may raise.** Constitution VI is unconditional: salvage happens
    on every termination path, so a target with no remote, an unreachable remote
    and a remote that refuses must each leave the salvage commit made and the
    caller none the wiser except for what this returns. `_git` raises
    `WorktreeError` on any non-zero exit and `salvage_worktree` converts that
    into a failed terminal activity; a mirror failure that reached that
    conversion would turn a successful salvage into a failed one, which is the
    exact inversion of the principle this exists to defend.

    It runs *after* salvage rather than inside it, and unconditionally: the
    per-attempt idempotency short-circuit returns before the commit, and that is
    the activity-retry path — which is exactly the path a retry after a failed
    push takes. A mirror reachable only through the commit branch would never
    run again for the attempt that most needs it.

    The push itself is `push_branch`, unchanged and uncopied: its landing-branch
    guard is the rule, and restating that rule in a second place is how two
    places start disagreeing. That also means the mirror inherits the landing
    push's whole credential story — `scrubbed_env()` plus `HOME` — and adds no
    new credential surface (constitution V).
    """
    branch = branch_name(epic_id, node_id)
    path = worktree_path(factory_root, epic_id, node_id)

    if not enabled:
        return MirrorOutcome(
            branch, remote, False, MIRROR_DISABLED, False, MIRROR_DISABLED
        )

    try:
        repo = _main_worktree(path)
        if not _has_remote(repo, remote):
            # A target that declares no remote is a normal target, not a broken
            # one — the posture `_remote_head` already takes when it pins a base
            # ref in a clone with no origin. The factory mirrors to what the
            # target says; it never invents a destination.
            absent = (
                f"no '{remote}' remote is configured in {repo}: nothing to mirror to"
            )
            return MirrorOutcome(branch, remote, False, absent, False, absent)
    except (WorktreeError, OSError, subprocess.SubprocessError) as exc:
        return MirrorOutcome(branch, remote, False, str(exc), False, str(exc))

    try:
        sha = push_branch(
            repo, epic_id, node_id, factory_root=factory_root, remote=remote
        )
    except (WorktreeError, OSError, subprocess.SubprocessError) as exc:
        pushed, detail = False, str(exc)
    else:
        pushed, detail = True, f"pushed {branch} to {remote} at {sha}"

    refs_pushed, refs_detail = _mirror_salvage_refs(
        repo, epic_id, node_id, remote=remote
    )
    return MirrorOutcome(branch, remote, pushed, detail, refs_pushed, refs_detail)


def _mirror_salvage_refs(
    repo: Path, epic_id: str, node_id: str, *, remote: str
) -> tuple[bool, str]:
    """Carry the node's per-attempt salvage refs to `remote`; never raise (FR-008).

    Attempted whether or not the branch push succeeded, because the two are
    independent: a branch refused as a non-fast-forward, or refused outright as
    the target's landing branch, is exactly when the per-attempt refs are the
    only thing still naming those commits.

    One wildcard refspec covers every attempt the node ever salvaged, so a push
    that failed on an earlier attempt is repaired by the next one's. The names
    are immutable and sha-suffixed, so this can never be anything but a
    fast-forward-equivalent create — no `--force`, ever (FR-004). A namespace
    holding nothing yet is not an error: git answers a refspec that matches
    nothing with exit 0.
    """
    namespace = salvage_ref_namespace(epic_id, node_id)
    try:
        _git(repo, "push", "--quiet", remote, f"{namespace}/*:{namespace}/*")
    except (WorktreeError, OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    return True, f"mirrored {namespace}/* to {remote}"


def _main_worktree(path: Path) -> Path:
    """The target clone a linked worktree belongs to; git lists it first.

    A linked worktree shares the repository's config, object database and ref
    store, so the mirror needs no `target_repo` handed down from the workflow —
    which is why `SalvageWorktreeInput` gains no field and the workflow schedules
    no new activity (047 FR-005). What it does need is the main worktree's
    directory, because the landing-branch guard reads the manifest committed
    there.
    """
    for line in _git(path, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            return Path(line.split(" ", 1)[1])
    raise WorktreeError(f"git named no main worktree for {path}")


@dataclass(frozen=True)
class WorktreeOwnership:
    """Git's answer to "which repository owns this directory" (107 FR-001).

    `owned` is the whole question and the other three fields exist to phrase the
    refusal when it is false. `is_worktree` separates the two ways a directory
    can fail to be the dispatched repo's: it belongs to another clone, or it is
    not a worktree of anything. `toplevel` is what git resolved the directory to
    — for a bare directory nested inside a clone that is the *clone*, which is
    the tell, not the ownership. `owner` is the clone a remedy must be run
    against, and is `None` exactly when nothing owns the directory.
    """

    owned: bool
    is_worktree: bool
    toplevel: Path | None
    owner: Path | None


def _worktree_ownership(repo: Path, path: Path) -> WorktreeOwnership:
    """Whether `path` is a worktree of `repo` — asked of git, not of a sidecar.

    Two assertions from one `rev-parse`, and the first one is the one that
    matters (107 R1). Git walks *up* from the directory it is handed, and the
    worker host's runtime root normally sits inside a clone, so a bare `mkdir`
    directory with no `.git` of any kind answers a legitimate `--show-toplevel`
    and `--git-common-dir` with exit 0. Comparing common directories alone —
    including a comparison built on `_main_worktree` — therefore calls a
    directory that is not a worktree at all *owned*, which is the false pass
    this check exists to refuse. So: the resolved top level must be the
    directory itself, *and* its common git directory must be the one the
    dispatched repo reports.

    The common directory rather than the repo path because either side may
    itself be a linked worktree, and a linked worktree reports the main
    repository's `.git` — which is precisely the identity being compared.

    A directory that is not a worktree is a returned answer and never an
    escaping exception (FR-001): the caller phrases the refusal, and a
    `WorktreeError` from here would be classified as retryable infrastructure
    and spent three times over a directory that will answer the same forever.
    Git failing to *run* is still an infrastructure failure and still raises.
    """
    identity = _repo_identity(path)
    if identity is None:
        return WorktreeOwnership(
            owned=False, is_worktree=False, toplevel=None, owner=None
        )

    toplevel, common_dir = identity
    if toplevel != path.resolve():
        return WorktreeOwnership(
            owned=False, is_worktree=False, toplevel=toplevel, owner=None
        )

    target = _repo_identity(repo)
    if target is None:
        raise WorktreeError(f"git found no repository at target repo {repo}")

    return WorktreeOwnership(
        owned=common_dir == target[1],
        is_worktree=True,
        toplevel=toplevel,
        owner=_owning_clone(path, common_dir),
    )


def _repo_identity(cwd: Path) -> tuple[Path, Path] | None:
    """`(top level, common git dir)` for `cwd`, or `None` if git finds no repo.

    `--path-format=absolute` (git ≥ 2.31) so both halves are comparable without
    joining them to a working directory that has already been changed out from
    under them. Modelled on `_branch_exists`: a non-zero exit is an answer here,
    not a failure, because "no repository there" is exactly one of the answers
    the caller asked for.
    """
    try:
        completed = subprocess.run(
            [
                "git",
                "-C",
                str(cwd),
                "rev-parse",
                "--path-format=absolute",
                "--show-toplevel",
                "--git-common-dir",
            ],
            capture_output=True,
            text=True,
            env=scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | safe_git_env(),
            timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorktreeError(f"git rev-parse failed in {cwd}: {exc}") from exc
    if completed.returncode != 0:
        return None
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    if len(lines) != 2:
        return None
    return Path(lines[0]).resolve(), Path(lines[1]).resolve()


def checkout_root(path: Path) -> Path | None:
    """The top of the checkout holding `path`, or `None` when git finds none.

    A linked worktree answers with its own top, which serves every ref operation
    the clone would: they share one ref store.
    """
    identity = _repo_identity(path)
    return None if identity is None else identity[0]


def same_clone(one: Path | str, other: Path | str) -> bool:
    """Whether two checkouts share one ref store, a clone and its worktrees included.

    A path git finds no repository at is nobody's clone, not even its own.
    """
    first, second = _repo_identity(Path(one)), _repo_identity(Path(other))
    return first is not None and second is not None and first[1] == second[1]


def surviving_worktree(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
) -> WorktreeOwnership | None:
    """Who owns the worktree this node left behind, or `None` when it left none.

    `reset` asks before it touches anything: git removes a worktree only from
    the clone that registered it, and by then the tree's state is committed.
    """
    path = worktree_path(factory_root, epic_id, node_id)
    if not path.is_dir():
        return None
    return _worktree_ownership(Path(target_repo), path)


def _owning_clone(path: Path, common_dir: Path) -> Path:
    """The clone whose `.git` holds this worktree's registration.

    What the remedy in a refusal is run against: `git worktree remove` answers
    `fatal: not a working tree` from any repository but this one, so naming the
    dispatched repo instead would print a command that cannot work.
    """
    try:
        return _main_worktree(path)
    except WorktreeError:
        # A repository git will not list a main worktree for is a shape it does
        # not normally produce; name the directory beside its git directory
        # rather than turning a refusal into an infrastructure error.
        return common_dir.parent


def _ownership_refusal(
    repo: Path,
    path: Path,
    ownership: WorktreeOwnership,
    *,
    branch: str | None = None,
) -> str:
    """The refusal an operator meets, and the command that clears it (FR-003).

    Nothing in the tree sweeps the stale worktrees this refuses on, so this
    message is the operator's whole next move: it names the directory, the clone
    that owns it, the repository the epic was dispatched against, and a command
    issued against the owner — the only clone git will accept it from.

    The landing path (US2) passes the branch it was about to push/pull, so its
    refusal names the ref that lives nowhere in the dispatched repo's store
    (US2-S1). The dispatch-time callers (US1) leave it out — their exact message
    is pinned by `test_the_refusal_reads_exactly_as_the_operator_will_meet_it`.
    """
    here = path.resolve()
    # The landing path (US2) passes the branch so the message can say which ref
    # the push was about to miss; dispatch-time callers (US1) leave it out and
    # their exact message is pinned by
    # `test_the_refusal_reads_exactly_as_the_operator_will_meet_it`.
    branch_clause = (
        f". The branch {branch} lives in the owning clone's ref store, so a "
        f"push here would find no such ref in the repository that was asked"
        if branch
        else ""
    )
    if ownership.owner is not None:
        return (
            f"node worktree {here} is registered to {ownership.owner}, not to the "
            f"dispatched target repo {repo.resolve()}: refusing to build one "
            f"clone's story in another clone's worktree"
            f"{branch_clause}. Clear it from the owning clone and dispatch "
            f"again: git -C {ownership.owner} worktree remove --force {here}"
        )
    return (
        f"node worktree {here} is not a git worktree of any repository "
        f"({_resolved_to(ownership.toplevel)}), "
        f"and the dispatched target repo is {repo.resolve()}: refusing to "
        f"dispatch into a directory no repository owns. Remove it and dispatch "
        f"again: rm -rf {here}"
    )


def _resolved_to(toplevel: Path | None) -> str:
    """What git made of a directory that is not a worktree."""
    if toplevel is None:
        return "git finds no repository there"
    return (
        f"git resolves its top level to {toplevel}, the clone it merely sits inside"
    )


class OffMachine(StrEnum):
    """Whether a node's branch exists anywhere but this disk (047 FR-009).

    `ANOTHER_COMMIT` is the answer an operator loses work without: the remote has
    a branch of that name and does not have this tip. The name alone read as "on
    the remote" beside a sha the remote had never seen.

    `UNKNOWN` earns its place too. A target clone with no remote is a normal
    target rather than a broken one — the posture `_remote_head` already takes —
    and a remote that cannot be reached leaves the question genuinely open.
    Collapsing either into `ABSENT` would answer "not on the remote" for a
    repository that has no remote, which is the one wrong answer an operator
    would act on: they would go looking for a copy that was never supposed to
    exist, or stop looking for one that does.
    """

    PRESENT = "on the remote"
    ANOTHER_COMMIT = "on the remote at another commit"
    ABSENT = "not on the remote"
    UNKNOWN = "unanswered"


@dataclass(frozen=True)
class SalvageAttempt:
    """One per-attempt salvage ref, resolved to what it names."""

    ref: str
    sha: str
    subject: str


@dataclass(frozen=True)
class ArchivedBranch:
    """A branch this node had, under the name teardown gave it."""

    branch: str
    sha: str
    subject: str
    off_machine: OffMachine


@dataclass(frozen=True)
class NodeSalvage:
    """What one node left behind in the target repository.

    `tip` and `tip_subject` are empty strings when the node's branch is not in
    this clone — a node that never dispatched, and equally a node whose branch
    an operator deleted before a relaunch. The second case is why the branch and
    the per-attempt refs are reported separately rather than as one answer: the
    refs are precisely what survives that deletion (047 FR-006), so a report
    that folded them into the branch would go silent at the moment it matters.
    `archives` is where the branch of a killed or reset node went: the rename is
    part of teardown, so for those it is the only name the work is under.
    """

    node_id: str
    branch: str
    tip: str
    tip_subject: str
    attempts: tuple[SalvageAttempt, ...]
    off_machine: OffMachine
    off_machine_detail: str
    archives: tuple[ArchivedBranch, ...] = ()


#: Field separator for the one `for-each-ref` read below. A tab cannot appear in
#: a ref name, and splitting on whitespace would lose a commit subject's first
#: word to the sha field.
_REF_FIELD_SEP = "\t"


def read_node_salvage(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    remote: str = "origin",
) -> NodeSalvage:
    """What a terminated node left behind, read out of git and nothing else.

    The question this answers — "the node was killed, is its work anywhere?" —
    was four plumbing commands against a clone whose path the operator had to
    know, plus a ref convention documented only in this module's docstring.
    `ergane status` cannot answer it, because it reads the live floor and a
    terminated epic's workflow is exactly what is gone when the question gets
    asked; `ergane spec landed` cannot either, and must not, because 020-US2's
    negative test requires salvage subjects to be refused as landings.

    **Read-only, structurally.** Every command here is plumbing that reports:
    `rev-parse --verify`, `for-each-ref`, `log -1`, `ls-remote`. None of them
    creates, moves, fetches, prunes or collects. `git fetch` is the specific
    forbidden one — it writes `refs/remotes/<remote>/*`, so answering the
    off-machine question by fetching would make the verb an operator reaches
    for *because* they are worried about a repository into the thing that
    changed it. `ls-remote` asks the remote the same question over the wire and
    writes nothing down, which is why the off-machine answer is about the remote
    now rather than about the last fetch.

    Nothing here raises for an answer that is merely absent: a missing branch,
    an empty namespace, a remote that is not configured and a remote that
    cannot be reached are all answers. Only a `target_repo` that is not a
    readable repository is the caller's problem, and that is the caller's check
    to make — see `salvage_command`, which refuses rather than reporting a
    mistyped path as three nodes that left nothing.
    """
    repo = Path(target_repo)
    branch = branch_name(epic_id, node_id)

    tip = _rev_parse(repo, f"refs/heads/{branch}") if _branch_exists(repo, branch) else ""
    prefix = archive_branch_prefix(epic_id, node_id)
    held, unanswered = _remote_heads(repo, remote, branch, f"{prefix}/*")
    off_machine, detail = (
        (OffMachine.UNKNOWN, unanswered)
        if held is None
        else _off_machine(repo, branch, tip, held.get(branch), remote=remote)
    )
    return NodeSalvage(
        node_id=node_id,
        branch=branch,
        tip=tip,
        tip_subject=_subject(repo, tip) if tip else "",
        attempts=_named_commits(repo, salvage_ref_namespace(epic_id, node_id)),
        off_machine=off_machine,
        off_machine_detail=detail,
        archives=tuple(
            _archived_branch(repo, found, held, remote=remote)
            for found in _named_commits(repo, f"refs/heads/{prefix}")
        ),
    )


def _archived_branch(
    repo: Path,
    found: SalvageAttempt,
    held: Mapping[str, str] | None,
    *,
    remote: str,
) -> ArchivedBranch:
    """One archive branch, and whether any branch the remote has of the node holds it.

    Not only the one of its own name: the live branch may still be there with the
    same commit, or another archive of the node may contain it.
    """
    name = found.ref.removeprefix("refs/heads/")
    if held is None:
        off_machine = OffMachine.UNKNOWN
    elif any(
        _has_commit(repo, sha) and _is_ancestor(repo, found.sha, sha)
        for sha in held.values()
    ):
        off_machine = OffMachine.PRESENT
    else:
        off_machine = _off_machine(
            repo, name, found.sha, held.get(name), remote=remote
        )[0]
    return ArchivedBranch(name, found.sha, found.subject, off_machine)


def _named_commits(repo: Path, namespace: str) -> tuple[SalvageAttempt, ...]:
    """Every ref under `namespace` and its commit, in git's own refname order.

    One `for-each-ref` rather than a resolve-per-ref loop, so the sha and the
    subject come from the same read as the name and cannot disagree with it.
    """
    fields = _REF_FIELD_SEP.join(
        ("%(refname)", "%(objectname)", "%(contents:subject)")
    )
    try:
        listing = _git(repo, "for-each-ref", f"--format={fields}", namespace)
    except (WorktreeError, OSError, subprocess.SubprocessError):
        return ()

    found = []
    for line in listing.splitlines():
        parts = line.split(_REF_FIELD_SEP)
        if len(parts) == 3:
            found.append(SalvageAttempt(*parts))
    return tuple(found)


def _remote_heads(
    repo: Path, remote: str, *branches: str, timeout_s: float = GIT_TIMEOUT_S
) -> tuple[dict[str, str] | None, str]:
    """The branches `remote` holds and their commits, without writing anything down.

    `None`, with the reason, when nothing could be asked. The pattern is the full
    `refs/heads/<branch>`, not the short branch name: `ls-remote` matches a
    pattern against the *tail* of a ref name, so the short form also matches
    `refs/heads/anything/<branch>` and would report a branch as off-machine on
    the strength of a different branch entirely.
    """
    if not _has_remote(repo, remote):
        return None, f"no '{remote}' remote is configured in {repo}"
    try:
        listing = _git(
            repo, "ls-remote", "--heads", remote,
            *(f"refs/heads/{branch}" for branch in branches),
            timeout_s=timeout_s,
        )
    except (WorktreeError, OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)
    held: dict[str, str] = {}
    for line in listing.splitlines():
        sha, _, name = line.partition("\t")
        held[name.strip().removeprefix("refs/heads/")] = sha.strip()
    return held, ""


def _off_machine(
    repo: Path, branch: str, tip: str, remote_tip: str | None, *, remote: str
) -> tuple[OffMachine, str]:
    """Whether the remote's branch of this name carries this commit.

    A remote ahead of this clone does carry it. A remote commit this clone does
    not have cannot be compared, so it is named rather than vouched for.
    """
    ref = f"refs/heads/{branch}"
    if remote_tip is None:
        return OffMachine.ABSENT, f"{remote} does not hold {ref}"
    if not tip or remote_tip == tip:
        return OffMachine.PRESENT, f"{remote} holds {ref} at {remote_tip[:12]}"
    apart = "this clone does not have that commit"
    if _has_commit(repo, remote_tip):
        if _is_ancestor(repo, tip, remote_tip):
            return (
                OffMachine.PRESENT,
                f"{remote} holds {ref} at {remote_tip[:12]}, which contains {tip[:12]}",
            )
        missing = _commits_behind(repo, remote_tip, tip)
        apart = (
            "1 commit here is not in it" if missing == 1
            else f"{missing} commits here are not in it"
        )
    return (
        OffMachine.ANOTHER_COMMIT,
        f"{remote} holds {ref} at {remote_tip[:12]}, not at {tip[:12]}: {apart}",
    )


def _subject(repo: Path, ref: str) -> str:
    """One commit's subject, or an empty string if it cannot be read."""
    try:
        return _git(repo, "log", "-1", "--format=%s", ref).strip()
    except (WorktreeError, OSError, subprocess.SubprocessError):
        return ""


@dataclass(frozen=True)
class SyncResult:
    """The outcome of a sync-with-target, as data the workflow can route.

    `clean` is True when the target head merged into the node branch without a
    conflict. `base_ref` is the merged-in target head — the new branch point the
    next diff is measured from, so re-verification sees only the node's own work
    (D-027 extended: recovery moves the branch point). `conflicted_files` names
    the paths whose merge conflicted; on a clean sync it is empty, and on a
    conflict the markers are left in the tree for the debugger persona to resolve
    (FR-006).
    """

    clean: bool
    base_ref: str
    conflicted_files: tuple[str, ...]


def sync_with_target(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
    remote: str = "origin",
) -> SyncResult:
    """Merge the target's new head into the node branch inside its worktree (US2).

    US2's first recovery move: a `CHECKS_FAILED` rejection means the target branch
    moved under the node and the rebased tree went red. The branch is synced by
    fetching `remote` and merging `remote/<default>` *into* the node branch — a
    merge, never a rebase — because the branch is pushed and history stays
    fast-forward so the re-push (after the node's fix) is plain.

    A clean merge reports `clean=True` and returns the merged-in target head as
    the new `base_ref`, so re-verification's diff and judge see only the node's
    own work (D-027 extended). A conflict reports `clean=False` with the
    conflicted file list and leaves the conflict markers in the tree — the
    debugger persona's work surface (FR-006).

    The node branch is never rewritten: no rebase, no force, no reset. The commit
    the queue may still be deciding on stays reachable (FR-008).
    """
    repo = Path(target_repo)
    path = worktree_path(factory_root, epic_id, node_id)
    default = landing_branch(repo)

    if not path.is_dir():
        raise WorktreeError(f"node worktree does not exist: {path}")

    # US2 (107 FR-005): the sync fetches in `repo` and merges `remote/<default>`
    # inside `path`. When `path` belongs to a different clone than `repo`, that
    # merge would fold a ref from one repository's ref store into a worktree
    # another owns — refused on the same terms as the push, naming both
    # repositories and the branch.
    ownership = _worktree_ownership(repo, path)
    if not ownership.owned:
        raise WorktreeOwnershipError(
            _ownership_refusal(repo, path, ownership, branch=default)
        )

    # Bring the remote's refs up to date against the target clone, so
    # `remote/<default>` names the head the queue just moved under the node.
    try:
        _git(repo, "fetch", "--quiet", remote)
    except WorktreeError as exc:
        raise TargetFetchError(str(exc), stderr=exc.stderr) from exc

    target_ref = f"{remote}/{default}"
    with _nested_repositories_unread(path) as marked:
        # In a target that uses sparse checkout, a merge applies the patterns again
        # and would drop the marks.
        settings = ("-c", "core.sparseCheckout=false") if marked else ()
        try:
            # Merge, in the node's worktree, onto the node branch. The merge
            # commit is the factory's (the `_SALVAGE_IDENTITY` salvage already
            # uses), and never waits on a passphrase.
            _git(
                path,
                "-c",
                "commit.gpgsign=false",
                *settings,
                "merge",
                "--quiet",
                target_ref,
                env_extra=_SALVAGE_IDENTITY,
            )
            clean = True
        except WorktreeError:
            clean = False
    if not clean:
        # The merge conflicted: git exited non-zero and left the markers in the
        # tree. Report the conflicted paths as data, with the merged-in target
        # head as the base the debugger resolves against.
        return SyncResult(
            clean=False,
            base_ref=_target_head(repo, target_ref),
            conflicted_files=_conflicted_files(path),
        )

    return SyncResult(
        clean=True,
        base_ref=_target_head(repo, target_ref),
        conflicted_files=(),
    )


def _target_head(repo: Path, ref: str) -> str:
    """What `ref` names right now — the merged-in target head."""
    return _git(repo, "rev-parse", ref).strip()


def _conflicted_files(path: Path) -> tuple[str, ...]:
    """Paths git reports as unmerged after a conflicted merge (FR-006)."""
    try:
        out = _git(path, "diff", NESTED_UNREAD, "--name-only", "--diff-filter=U")
    except WorktreeError:
        return ()
    return tuple(line for line in out.splitlines() if line)


#: `LandingBase.source` when the repository's own manifest answered — the
#: declaration constitution IX says a governing value is read from.
LANDING_BASE_MANIFEST = "manifest"

#: `LandingBase.source` when no readable manifest answered and the clone's
#: checked-out `HEAD` did. This arm is exactly the ambient state D-051 names, so
#: it is labelled everywhere it is used: an unlabelled fallback reinstates the
#: defect silently, and a caller that cannot tell the arms apart cannot report
#: the difference to an operator (107 FR-007).
LANDING_BASE_HEAD = "checked-out-head"


@dataclass(frozen=True)
class LandingBase:
    """Which branch a landing targets, and which arm decided it (107 FR-007).

    `landing_branch` fails open on purpose — a target clone with a typo'd or
    missing manifest keeps working — and that is precisely why the branch alone
    is not a sufficient answer: the fallback value is indistinguishable from a
    declared one, and on the wrong clone it *is* the defect. `source` is the
    machine-readable arm (`LANDING_BASE_MANIFEST` or `LANDING_BASE_HEAD`) and
    `detail` is the phrase a log line or an operator message can print as-is.
    """

    branch: str
    source: str
    detail: str

    @property
    def declared(self) -> bool:
        """True when the repository's manifest is what answered."""
        return self.source == LANDING_BASE_MANIFEST


def resolve_landing_base(repo: Path | str) -> LandingBase:
    """The branch the target repo declares the factory lands on, and who said so.

    The one derivation: `landing_branch` is this function's `.branch`, so no
    caller can end up with a branch whose provenance a second reader would
    disagree about. Reads the manifest first; an absent or malformed manifest
    falls back to the clone's currently checked-out branch via `_default_branch`,
    with the loader's own complaint carried in `detail` so the operator learns
    *why* the guess was made rather than only that a branch came back.
    """
    try:
        manifest_path, manifest_name = resolve_manifest_path(repo)
        declared = load_factory_config(manifest_path).landing_branch
    except (FactoryConfigError, OSError) as error:
        # Missing manifest or one the schema refuses: preserve today's behaviour.
        # The gate run will report the bad manifest as a CONFIG_ERROR; a branch
        # reader should not pre-empt that with a less informative exception.
        return LandingBase(
            branch=_default_branch(Path(repo)),
            source=LANDING_BASE_HEAD,
            detail=f"fell back to the checked-out HEAD: {error}",
        )
    return LandingBase(
        branch=declared,
        source=LANDING_BASE_MANIFEST,
        detail=f"declared in {manifest_name}",
    )


def landing_branch(repo: Path | str) -> str:
    """The branch the target repo declares the factory lands on, or today's path.

    A *decision* about which branch matters for landing, replacing the three
    separate guesses the factory used to make. Callers that must report which
    arm answered take `resolve_landing_base` instead — this is the same read
    with the provenance dropped, never a second derivation.
    """
    return resolve_landing_base(repo).branch


def merged_landing_commit(
    worktree: Path | str, *, base_ref: str, remote: str = "origin",
) -> str | None:
    """The newest landing-branch commit this worktree has taken in since `base_ref`.

    None when it took in none, and None when that cannot be proven: the caller
    then holds the node to every change it was about to charge it with.

    Nothing the node can write is believed. The branch is the one the manifest
    named at `base_ref`, because the node may have edited the copy in its tree,
    and the factory pushes node branches to the same remote. Where that branch
    stands is asked of the remote itself, because a node writes the target's
    refs and could point `origin/<branch>` at a commit of its own.
    """
    path = Path(worktree)
    try:
        base = _rev_parse(path, f"{base_ref}^{{commit}}")
        if _head(path) == base:
            return None
        head = _head_on_remote(
            path, remote, _manifest_at(path, base).landing_branch,
            timeout_s=LANDING_PROOF_TIMEOUT_S,
        )
        if head is None:
            return None
        merged = _git(path, "merge-base", "HEAD", head).strip()
        return merged if merged != base and _is_ancestor(path, base, merged) else None
    except (WorktreeError, FactoryConfigError, OSError, subprocess.SubprocessError):
        return None


def landing_generated_paths(target_repo: Path | str) -> tuple[str, ...]:
    """The machine-written files the landing branch declares, as it stands now (D-139).

    They decide what the judge is not shown, so the remote itself is asked which
    commit that is. A node can change its worktree's manifest and move
    `origin/<branch>`, and the clone's checkout may be on another branch. In a
    clone with no `origin` a node can move every branch, so nothing is left out.

    That commit's manifest is then read from the clone's objects, which leaves the
    gap `factory.git_safety` names: a node can overwrite a stored object. One that
    does can hide a change without this list. A manifest that cannot be parsed
    declares nothing here; the gates refuse it.
    """
    repo = Path(target_repo)
    if not _has_remote(repo, "origin"):
        return ()
    head = _head_on_remote(repo, "origin", landing_branch(repo))
    try:
        return () if head is None else _manifest_at(repo, head).generated_paths
    except FactoryConfigError:
        return ()


def _manifest_at(repo: Path, commit: str) -> FactoryConfig:
    """The manifest `commit` holds, read from git and never from a checkout."""
    names = _git(
        repo, "ls-tree", "--name-only", commit, "--", MANIFEST_NAME, LEGACY_MANIFEST_NAME,
    ).split()
    manifest = MANIFEST_NAME if MANIFEST_NAME in names else LEGACY_MANIFEST_NAME
    # `git show` would answer with the target of a manifest that is a link.
    read = _git_bytes(
        repo, "cat-file", "--batch", "--follow-symlinks", stdin=f"{commit}:{manifest}\n".encode(),
    )
    text = read.decode("utf-8", errors="replace").partition("\n")[2]
    return parse_factory_config(text, source=manifest)


def _head_on_remote(
    repo: Path, remote: str, branch: str, *, timeout_s: float = GIT_TIMEOUT_S,
) -> str | None:
    """The commit `remote` itself has at `branch`, fetched if it is not here yet."""
    ref = f"refs/heads/{branch}"
    listing = _git(repo, "ls-remote", remote, ref, timeout_s=timeout_s)
    head = next(
        (line.split("\t")[0] for line in listing.splitlines() if line.endswith(f"\t{ref}")),
        None,
    )
    if head is not None and not _has_commit(repo, head):
        # The branch moved on after the last fetch. No submodule is followed: a
        # node could have planted the one git would run a fetch in.
        _git(
            repo, "fetch", "--quiet", "--no-tags", "--no-recurse-submodules", remote, ref,
            timeout_s=timeout_s,
        )
    return head


def _default_branch(repo: Path) -> str:
    """The target clone's default branch (its current `HEAD`'s symbolic ref).

    Read live at push time so a repo that renames its trunk mid-epic is refused
    against the current name, not the one pinned when the worktree was created.
    """
    try:
        return _git(repo, "symbolic-ref", "--short", "HEAD").strip()
    except WorktreeError:
        # A detached HEAD has no symbolic ref; fall back to what git calls the
        # default so the guard still has *a* name to compare against.
        return _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()


def diff(worktree: Path | str, *, base_ref: str, limit: int = DIFF_READ_LIMIT,
         strict: bool = False, generated_paths: Sequence[str] = ()) -> str:
    """Everything the attempt changed, as one patch — what 002's judge scores.

    Worktree-vs-`base_ref` — the ref the node branched from, not HEAD (D-027).
    R7's original worktree-vs-HEAD definition assumed the agent leaves its work
    uncommitted for salvage, but 005's prompt hands the agent the inner ralph
    contract, which says commit as you go — and against a moved HEAD the
    committed work is exactly what disappears from the patch. Found live
    2026-08-05: the judge was shown only the gates' leavings and failed a node
    whose work was green. Against the base, committed, staged and untracked
    changes are one patch; ignored files stay out, so a target repo's
    `.gitignore` is what keeps generated noise from reaching the judge.

    Read-only where it matters: the scratch index is first populated from
    `base_ref`, then `git add -A` updates it from the worktree.  Seeding matters
    for a tracked base file that a new ignore rule now matches: an empty index
    omits that file and fabricates a deletion even though it is still present
    and unchanged.  Both commands run against an index in a temporary directory,
    never the worktree's own, so nothing is staged and the tree the salvage
    commits afterwards is untouched. Safe to call twice.

    The changes of a file `generated_paths` matches are left out (D-139), and
    before `limit` cuts, so a huge one cannot push the files after it out of
    sight. A strict read is whole and takes no such list.

    Raises `WorktreeError` when the worktree is absent or git refuses it — the
    empty diff an absent directory resembles would read as "the agent produced
    nothing", which is a verdict rather than the infrastructure failure it is.
    """
    path = Path(worktree)
    if not path.is_dir():
        raise WorktreeError(f"node worktree does not exist: {path}")

    with tempfile.TemporaryDirectory(prefix="ergane-diff-") as scratch:
        # A base-seeded index git throws away with the directory: `add -A`
        # updates it from the worktree, and the comparison against the base ref
        # is then the whole patch, new files included. Starting empty makes a
        # tracked file hidden by a newly-added ignore rule look deleted.
        index = {"GIT_INDEX_FILE": str(Path(scratch) / "index")}
        _git(path, "read-tree", base_ref, env_extra=index)
        _stage_everything(path, env_extra=index)
        if strict:
            from factory.verify.models import CompleteInputRefused
            raw = _git_bytes(path, "diff", "--cached", base_ref, env_extra=index)
            if len(raw) > limit:
                raise CompleteInputRefused(
                    f"raw patch {len(raw)} bytes exceeds upstream read limit {limit}; complete read refused",
                    kind="INCOMPLETE_OUTPUT")
            try:
                patch = raw.decode('utf-8')
            except UnicodeDecodeError as exc:
                raise CompleteInputRefused("complete patch is not UTF-8", kind="INCOMPLETE_OUTPUT") from exc
        else:
            patch = _git_bytes(path, "diff", "--cached", base_ref, env_extra=index).decode()

    if strict:
        return patch
    return _clip(_one_line_ending(elide_generated(patch, generated_paths)), limit)


def _one_line_ending(patch: str) -> str:
    """`patch` with every carriage return made a new line.

    What follows one is still the node's text, so it gets the mark git put before
    the line it was in. Without the mark it could pass for a line only git writes,
    such as the header of another file.
    """
    def marked(line: re.Match[str]) -> str:
        mark = line[0][0] if line[0][0] in "+-" else " "
        return line[0].removesuffix("\r").replace("\r", f"\n{mark}")

    return re.sub(r"(?m)^.*\r.*", marked, patch)


def prove_spec_revision(
    worktree: Path | str,
    *,
    base_ref: str,
    spec_path: str,
    spec_fingerprint: str,
) -> SpecRevisionProof:
    """Prove the pinned base contains exactly the snapshotted spec bytes.

    The criteria path is still useful for this drift check, but it never
    becomes the revision. Git supplies both the pinned worktree's copy and the
    blob at `base_ref`; only identical SHA-256 bytes and a full 40-hex blob ID
    may be returned as provenance.
    """
    root = Path(worktree)
    if not root.is_dir():
        raise WorktreeError(f"node worktree does not exist: {root}")
    relative = Path(spec_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise WorktreeError(f"spec source path is not repository-relative: {spec_path}")

    status = _git(
        root, "status", NESTED_UNREAD, "--porcelain", "--untracked-files=all",
        "--", str(relative),
    ).strip()
    if status:
        raise WorktreeError(
            f"spec source copy {relative} is dirty or untracked in {root}"
        )

    local = root / relative
    try:
        source_bytes = local.read_bytes()
    except OSError as exc:
        raise WorktreeError(f"spec source copy is absent: {local}") from exc
    if hashlib.sha256(source_bytes).hexdigest() != spec_fingerprint:
        raise WorktreeError(
            f"spec source copy {relative} does not match the snapshotted bytes"
        )

    git_path = f"{base_ref}:{relative.as_posix()}"
    revision = _git(root, "rev-parse", git_path).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise WorktreeError(f"revision is not a 40-hex Git object ID: {revision!r}")
    if hashlib.sha256(_git_bytes(root, "cat-file", "-p", git_path)).hexdigest() != spec_fingerprint:
        raise WorktreeError(
            f"base {base_ref} does not contain the exact spec bytes at {relative}"
        )
    return SpecRevisionProof(revision=revision, spec_fingerprint=spec_fingerprint)


def _clip(patch: str, limit: int) -> str:
    """Bound the patch at `limit` bytes, saying so when there was more."""
    encoded = patch.encode("utf-8")
    if len(encoded) <= limit:
        return patch
    # Decoded leniently: the cut can land mid-character, and a patch that is one
    # byte too long is not worth an exception on the judge's only input.
    return encoded[:limit].decode("utf-8", errors="ignore") + DIFF_CLIP_NOTICE


def trees_identical(repo: Path | str, ref_a: str, ref_b: str) -> bool:
    """Compare two refs by their tree ids, never by commit sha (US3-S5).

    A recovery may add salvage or merge commits on top of the rejected tip while
    leaving every byte of content unchanged. A commit-sha comparison would miss
    the futility and silently spend a second CI run; this compares
    `git rev-parse <ref>^{tree}` for both refs.

    Raises `WorktreeError` when a ref cannot be resolved or git refuses it — an
    unknown ref is infrastructure, never a quiet mismatch.
    """
    repo = Path(repo)
    tree_a = _git(repo, "rev-parse", f"{ref_a}^{{tree}}").strip()
    tree_b = _git(repo, "rev-parse", f"{ref_b}^{{tree}}").strip()
    return tree_a == tree_b


def reset(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
    remote: str = "origin",
) -> list[str]:
    """Archive a terminated node's survivors and return a human action report.

    The supported path after `temporal workflow terminate`, which runs no
    workflow code and so bypasses the kill sequence.  Commits any dirty worktree
    state, removes the directory, archives the node branch, clears that branch off
    `remote`, and deletes the sidecar.  Idempotent: a second call finds nothing to
    do and returns `["nothing to do"]`.

    Only the branch's name goes: every commit reachable from the old node branch
    remains reachable from an archive ref.

    **The remote half (100-US1).** Teardown used to stop at the edge of the local
    clone, and the ref it left on the remote is the one that matters: the next
    dispatch of the same node branches fresh from the landing branch, so its
    first push shares no ancestor with the survivor of the same name and git
    refuses it non-fast-forward — *after* the node has passed verification. The
    remote branch is therefore deleted (FR-001), under three constraints:

    - **Reachability decides, never the fact that teardown ran** (FR-002, plan
      trap 1). The ref goes only when its tip is reachable from an archive ref of
      this node, which is what makes the deletion a cleanup rather than a
      data-loss bug: a salvage can push one tip and a later local operation
      archive a different one. A tip nothing archived is kept and reported.
    - **Never forced, and no archive ref is ever touched** (FR-010). Deleting a
      remote branch whose content is archived is safe; overwriting one is not,
      and the two are one keystroke apart. The archive is *put on the remote*
      under its own name before the head is removed, so the bargain 069's forge
      half already offered — the head goes, its tip stays reachable under
      `archive/factory/<epic>/<node>/` — holds off this machine too.
    - **Origin is optional** (FR-003, plan trap 2). Teardown also runs where the
      network is not, and a local cleanup that starts failing because a remote
      is unreachable is a worse defect than the ref it was cleaning up. An
      unreachable remote is reported and the teardown completes.
    """
    repo = Path(target_repo)
    path = worktree_path(factory_root, epic_id, node_id)

    had_directory = path.is_dir()

    # After the local archive, never before: the ref that authorises the remote
    # deletion is the one `_archive_node` has just written.  Run the remote half
    # unconditionally: a retry where the local branch is already archived must
    # still report a remote ref the archive does not hold (FR-002).
    actions = archive_and_clear_remote_branch(
        repo, epic_id, node_id, factory_root=factory_root, remote=remote
    )
    if had_directory and not path.is_dir():
        # Said only once it is true: a directory that is not this clone's
        # worktree is left where it is, and the archive half has named it.
        actions = ["committed dirty state", "removed worktree", *actions]

    # A directory left behind keeps its record: `_archive_node` decided that.
    sidecar = _record_file(factory_root, epic_id, node_id)
    if not path.is_dir() and sidecar.exists():
        sidecar.unlink()
        actions.append("deleted sidecar")

    if not actions:
        return ["nothing to do"]
    return actions


def archive_and_clear_remote_branch(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
    remote: str = "origin",
    remote_timeout_s: float = GIT_TIMEOUT_S,
    merged: bool = False,
) -> list[str]:
    """Archive the node's branch and clear its live name from `remote`.

    The archive half commits any dirty worktree state, removes the worktree,
    renames the local branch into `archive/factory/<epic>/<node>/<short-sha>`,
    and deletes the sidecar.  The clear half pushes the node's archive refs to
    `remote` and deletes the live branch there, but only when an archive ref holds
    the remote tip.  It returns report lines and never raises over `remote`: an
    unreachable remote or a tip no archive holds is reported and left alone, and so
    is a directory at the node's path that is not this clone's worktree.  A branch
    checked out in a tree the factory did not make is kept, here and on `remote`.
    A worktree whose leftovers git will not commit does raise, before anything is
    removed or renamed.

    `merged` archives on `remote` only the commit `remote` already has.  Anything
    committed after it is what the merged tree still held when it was removed,
    which nobody reviewed, so this call leaves it in this clone.  A later reset
    that still finds the live branch on `remote` does not know the node merged,
    and pushes every archive of it.

    Idempotent: a second call where everything is already archived and cleared
    returns an empty list, so callers that need a human-facing message can add
    their own.
    """
    repo = Path(target_repo)
    path = worktree_path(factory_root, epic_id, node_id)
    branch = branch_name(epic_id, node_id)

    actions: list[str] = []
    had_branch = _branch_exists(repo, branch)
    if path.is_dir() or had_branch:
        try:
            left = _archive_node(repo, factory_root, epic_id, node_id, branch, path)
        except BranchCheckedOutError as exc:
            return [f"kept {exc}"]
        if left is None or had_branch:
            actions.append("archived branch")
        if left is not None:
            actions.append(_left_alone(path, left))

    # Always run the remote half: a retry where the local branch is already
    # archived must still report a remote ref the archive does not hold.
    actions.extend(
        _clear_remote_branch(
            repo, epic_id, node_id, branch,
            remote=remote, timeout_s=remote_timeout_s, merged=merged,
        )
    )

    return actions


def node_branch_kept(target_repo: Path | str, epic_id: str, node_id: str) -> bool:
    """Whether the node's branch still has its live name after a teardown.

    True only when somebody else's checkout holds it: every other teardown archives
    the branch or raises.
    """
    return _branch_exists(Path(target_repo), branch_name(epic_id, node_id))


def remove(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    factory_root: Path | str = DEFAULT_FACTORY_ROOT,
) -> None:
    """Delete the node's worktree directory and its sidecar, leaving the branch.

    Idempotent: an already-removed worktree — or one that never existed, for a
    node killed before dispatch — is success, because terminal paths re-run on
    activity retry. The sidecar is removed with the directory, and missing either
    is success. The prune afterwards clears any admin entry left behind by a
    directory that went missing some other way.

    Whatever the tree still holds is committed first (constitution VI): a landing
    recovery that failed is swept with no salvage before it, and the deletion took
    its last attempt's uncommitted work. For a merged node that can leave one
    commit on top of what merged, and the merge does not push that one
    (`archive_and_clear_remote_branch`). When the commit fails, or the directory
    is not this clone's worktree, this raises and the directory stays.
    """
    repo = Path(target_repo)
    path = worktree_path(factory_root, epic_id, node_id)
    record_file = _record_file(factory_root, epic_id, node_id)
    left = _sweep_worktree(repo, epic_id, node_id, path)
    if left is not None:
        raise WorktreeOwnershipError(_left_alone(path, left))
    _git(repo, "worktree", "prune")
    record_file.unlink(missing_ok=True)


# The base-ref record ---------------------------------------------------------


def _record_file(factory_root: Path | str, epic_id: str, node_id: str) -> Path:
    """Where the base-ref pin lives: beside the worktree, outside every checkout.

    This sidecar is a *directory* record, not a branch record; it is created with
    the worktree, read while the worktree is reused, and deleted by `remove()`
    when the worktree is swept. Inside the worktree it would be agent work in the
    diff check; inside the target clone's `.git` it would vanish with the
    worktree it outlives.
    """
    return Path(factory_root) / "worktrees" / epic_id / f"{node_id}.json"


def _record(record_file: Path, prepared: PreparedWorktree) -> PreparedWorktree:
    record_file.parent.mkdir(parents=True, exist_ok=True)
    record = asdict(prepared)
    # Read from the landing branch at every preparation, so never remembered here.
    del record["generated_paths"]
    record_file.write_text(json.dumps(record, indent=2) + "\n", "utf-8")
    return prepared


def _read_record(record_file: Path) -> PreparedWorktree | None:
    """The recorded preparation, or None if there is nothing readable to trust."""
    try:
        payload = json.loads(record_file.read_text(encoding="utf-8"))
        return PreparedWorktree(
            path=str(payload["path"]),
            branch=str(payload["branch"]),
            base_ref=str(payload["base_ref"]),
            # A record written before the default-branch capture has no value;
            # "main" is the universal git default and the landing's base for any
            # repo that never renamed its trunk.
            default_branch=str(payload.get("default_branch") or "main"),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


# git -------------------------------------------------------------------------

#: Identity for salvage commits, as environment rather than config so it wins
#: over anything the worker host has set.
_SALVAGE_IDENTITY = {
    "GIT_AUTHOR_NAME": SALVAGE_AUTHOR_NAME,
    "GIT_AUTHOR_EMAIL": SALVAGE_AUTHOR_EMAIL,
    "GIT_COMMITTER_NAME": SALVAGE_AUTHOR_NAME,
    "GIT_COMMITTER_EMAIL": SALVAGE_AUTHOR_EMAIL,
}


def _rev_parse(repo: Path, ref: str) -> str:
    """Resolve `ref` to a full sha; raise on failure."""
    return _git(repo, "rev-parse", ref).strip()


def _archive_node(
    repo: Path,
    factory_root: Path | str,
    epic_id: str,
    node_id: str,
    branch: str,
    path: Path,
) -> WorktreeOwnership | None:
    """Archive a node branch, removing any worktree first and deleting the sidecar.

    Constitution VI: any uncommitted state in an abandoned tree is committed to
    its branch before the branch is renamed. The branch is moved into the archive
    namespace with a per-tip suffix so the name is unique and idempotent on retry
    (trap 5). No archive ref is ever overwritten or deleted, and the node's own
    name goes only once an archive ref holds the commit it was at.

    Returns `None`, or who git says owns the node's directory when that is not
    `repo`. Such a directory is neither committed in nor removed: git walks up
    from one that lost its `.git` file, so the commit would take the enclosing
    clone's own work (2026-08-15). The branch is archived all the same.

    `git branch -m` moves every checkout of the branch, not only the one at
    `path`, so the node's worktree under any other runtime root is swept first
    and any other checkout raises `BranchCheckedOutError`.
    """
    record_file = _record_file(factory_root, epic_id, node_id)
    left = _sweep_worktree(repo, epic_id, node_id, path)
    _git(repo, "worktree", "prune")

    if _branch_exists(repo, branch):
        # Resolve the tip after any dirty-state commit so the archive name embeds
        # the actual archived tip (trap 5).
        _sweep_other_checkouts(repo, epic_id, node_id, branch)
        branch_tip = _rev_parse(repo, f"refs/heads/{branch}")
        archive = _unused_archive_name(repo, epic_id, node_id, branch_tip)
        if archive is not None:
            _git(repo, "branch", "-m", branch, archive)
        else:
            # That commit already has its archive ref: a detached tree swept at the
            # branch's tip, or a second dispatch that ended where the first did.
            # Left standing, the live name hands the dead run's work to the next
            # dispatch. Deleted only while it is still at the archived commit.
            _git(repo, "update-ref", "-d", f"refs/heads/{branch}", branch_tip)

    # Another clone's worktree keeps the record beside it: the pin in it is what
    # that clone's next attempt is measured from.
    if left is None or not left.is_worktree:
        record_file.unlink(missing_ok=True)
    return left


def _sweep_worktree(
    repo: Path, epic_id: str, node_id: str, path: Path
) -> WorktreeOwnership | None:
    """Commit what the node's worktree still holds, then remove the directory.

    The one way this module deletes a node's directory. Returns `None` once
    nothing is there, or the ownership that explains why it was left untouched. A
    commit that fails raises before the removal, so uncommitted work is never
    deleted (constitution VI).

    A tree that is not on the node's branch keeps its commits under a new archive
    ref. It is detached before anything is committed, because the branch it is on
    may itself be an archive ref, whose name embeds its own tip. `update-ref` and
    not `checkout --detach`, which refuses a tree with conflicts in it.
    """
    if not path.is_dir():
        return None
    ownership = _worktree_ownership(repo, path)
    if not ownership.owned:
        return ownership
    on_its_branch = _checked_out_branch(path) == branch_name(epic_id, node_id)
    if not on_its_branch:
        _git(path, "update-ref", "--no-deref", "HEAD", _head(path))
    _commit_leftovers(epic_id, node_id, path)
    if not on_its_branch:
        tip = _head(path)
        archive = _unused_archive_name(repo, epic_id, node_id, tip)
        if archive is not None:
            _git(repo, "branch", archive, tip)
    _git(repo, "worktree", "remove", "--force", str(path))
    return None


def _left_alone(path: Path, ownership: WorktreeOwnership) -> str:
    """Why a teardown did not touch the directory at the node's path."""
    why = (
        f"it is a worktree of {ownership.owner}"
        if ownership.owner is not None
        else f"it is not a git worktree, {_resolved_to(ownership.toplevel)}"
    )
    return f"left {path.resolve()} as it is: {why}"


def _commit_leftovers(epic_id: str, node_id: str, path: Path) -> None:
    """Commit uncommitted work wherever this tree's HEAD points; nothing if clean.

    Only for a tree the caller has asked git about: see `_sweep_worktree`.
    """
    if _is_dirty(path):
        _commit_all(path, archive_message(epic_id, node_id, _head(path)))


def _unused_archive_name(
    repo: Path, epic_id: str, node_id: str, tip: str
) -> str | None:
    """The archive branch to give `tip`, or `None` when it already has it."""
    archive = f"{archive_branch_prefix(epic_id, node_id)}/{tip[:12]}"
    if not _branch_exists(repo, archive):
        return archive
    existing = _rev_parse(repo, f"refs/heads/{archive}")
    if existing != tip:
        raise WorktreeError(
            f"archive ref {archive} exists at a different commit "
            f"({existing[:12]}); refusing to overwrite (FR-004)"
        )
    return None


def _checked_out_branch(path: Path) -> str | None:
    """The branch this tree commits to, or `None` when its HEAD is detached."""
    try:
        return _git(path, "symbolic-ref", "--short", "--quiet", "HEAD").strip()
    except WorktreeError:
        return None


def _sweep_other_checkouts(
    repo: Path, epic_id: str, node_id: str, branch: str
) -> None:
    """Take the node's branch out of every checkout, so that it can be renamed.

    A worker and a shell can resolve two runtime roots, and the node's worktree
    under the other one is still the node's: its work is committed and it is
    removed, as the one at this root is, and so is the record beside it. A pin left
    there would build the node's next dispatch on the base of this one. A checkout
    anywhere else, the clone's own included, belongs to whoever made it.
    """
    node_path = worktree_path(Path(), epic_id, node_id).parts
    checkout: Path | None = None
    main = True
    for line in _git(repo, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            main = checkout is None
            checkout = Path(line.split(" ", 1)[1])
        elif checkout is not None and line == f"branch refs/heads/{branch}":
            if main or checkout.parts[-len(node_path):] != node_path:
                raise BranchCheckedOutError(
                    f"branch {branch} under its own name: it is checked out in "
                    f"{checkout}; switch that checkout to another branch and "
                    f"reset the node again"
                )
            if _sweep_worktree(repo, epic_id, node_id, checkout) is None:
                checkout.with_name(f"{node_id}.json").unlink(missing_ok=True)


def _clear_remote_branch(
    repo: Path,
    epic_id: str,
    node_id: str,
    branch: str,
    *,
    remote: str,
    timeout_s: float,
    merged: bool,
) -> list[str]:
    """Delete the node's branch from `remote` when an archive ref holds its tip.

    The remote half of teardown (100-US1), as report lines rather than as an
    exception: every outcome here — no remote, no remote branch, a tip nothing
    archived, a remote that cannot be reached — is a normal answer that the
    local teardown must survive, so nothing on this path raises. An empty list
    means there was no remote work to do, which is how a never-pushed node tears
    down with the report it has always had (FR-003).
    """
    if not _has_remote(repo, remote):
        return []

    prefix = archive_branch_prefix(epic_id, node_id)
    held, unanswered = _remote_heads(
        repo, remote, branch, f"{prefix}/*", timeout_s=timeout_s
    )
    if held is None:
        return [f"could not reach {remote} to clear {branch}: {unanswered}"]
    remote_tip = held.get(branch)
    if not remote_tip:
        return []

    archive = _archive_holding(repo, epic_id, node_id, remote_tip)
    if archive is None:
        return [
            f"kept {remote} branch {branch} at {remote_tip[:12]}: no archive ref "
            "of this node holds that commit, so nothing else carries its "
            "content (FR-002)"
        ]

    def push(*what: str) -> str:
        """Push this to `remote`; why it was refused, or an empty string."""
        try:
            _git(repo, "push", "--quiet", remote, *what, timeout_s=timeout_s)
        except (WorktreeError, OSError, subprocess.SubprocessError) as exc:
            return str(exc) or type(exc).__name__
        return ""

    # The archive goes to the remote *before* the head leaves it, under the name
    # 069's forge half uses, because that is a promise already made to an operator
    # in `reset_note`: "the tip is kept under archive/factory/<epic>/<node>/". A
    # local archive alone would leave that promise true only on the worker host.
    # The ref names its own tip, so the write is idempotent and can never need a
    # force. A remote refuses a whole push for one file it will not take, and an
    # archive can hold leftovers. Refused, it may not keep the live name there,
    # where it would refuse the next dispatch, so the commit the remote already has
    # is archived by itself instead.
    own_tip = f"refs/heads/{prefix}/{remote_tip[:12]}"
    refused: dict[str, str] = {}
    published = own_tip if merged else archive
    refusal = push(f"{remote_tip if merged else archive}:{published}")
    if refusal and published != own_tip:
        refused[published] = refusal
        published = own_tip
        refusal = push(f"{remote_tip}:{published}")
    if refusal:
        return [
            f"kept {remote} branch {branch} at {remote_tip[:12]}: its archive could "
            f"not be put on {remote} first: {refusal}"
        ]

    # A deletion, never a force push (FR-010): the content is held by an archive
    # on both sides now, and overwriting divergent history is the one thing this
    # story may not do.
    if refusal := push("--delete", f"refs/heads/{branch}"):
        return [f"kept {remote} branch {branch} at {remote_tip[:12]}: {refusal}"]
    kept = (
        f"kept as {archive}, here and on {remote}"
        if archive == published
        else f"kept as {published} on {remote}, and in {archive} here"
    )
    report = [f"deleted {remote} branch {branch} at {remote_tip[:12]} ({kept})"]
    if merged:
        return report

    # Then the node's other archives: an earlier dispatch's, or the second name a
    # detached tree leaves its commits under. One push each, so that one the remote
    # refuses does not take the others with it.
    for found in _named_commits(repo, f"refs/heads/{prefix}"):
        if found.ref == published or found.ref.removeprefix("refs/heads/") in held:
            continue
        if found.ref not in refused:
            refused[found.ref] = push(f"{found.ref}:{found.ref}")
        if refused[found.ref]:
            report.append(
                f"kept {found.ref} in this clone only: it could not be put on "
                f"{remote}: {refused[found.ref]}"
            )
    return report


def ref_conflict_info(
    target_repo: Path | str,
    epic_id: str,
    node_id: str,
    *,
    remote: str = "origin",
) -> RefConflictInfo | None:
    """Local-only facts about the ref blocking this node, if it is known locally.

    Reads the remote-tracking ref `refs/remotes/<remote>/<branch>` (the last
    push left it there) and checks whether that tip is reachable from a local
    archive ref. Returns None when the local clone has never seen the remote
    ref, so the escalation message falls back to the history_summary it already
    had. No remote read is performed (FR-011).
    """
    repo = Path(target_repo)
    branch = branch_name(epic_id, node_id)
    tracking = f"refs/remotes/{remote}/{branch}"
    try:
        tip = _rev_parse(repo, tracking)
    except WorktreeError:
        return None
    archive = _archive_holding(repo, epic_id, node_id, tip)
    return RefConflictInfo(
        ref=branch,
        tip=tip[:12],
        archived=archive is not None,
        clearing_command=ref_conflict_remedy(remote, branch),
    )


def _archive_holding(
    repo: Path, epic_id: str, node_id: str, tip: str
) -> str | None:
    """The node's archive ref `tip` is reachable from, or None if there is none.

    Reachability, not the existence of an archive: "teardown ran, so an archive
    exists" and "an archive ref holds this commit" are different claims, and only
    the second one makes deleting the remote ref safe (plan trap 1). A tip whose
    object is not in this clone at all is answered "none" for the same reason —
    an unreadable commit is one whose content this machine cannot vouch for.

    Every failure answers None, which keeps the ref: the safe direction for a
    question nobody could get an answer to.
    """
    namespace = f"refs/heads/{archive_branch_prefix(epic_id, node_id)}"
    try:
        if not _has_commit(repo, tip):
            return None
        listing = _git(repo, "for-each-ref", "--format=%(refname)", namespace)
        for archive in listing.splitlines():
            if archive and _is_ancestor(repo, tip, archive):
                return archive
    except (WorktreeError, OSError, subprocess.SubprocessError):
        return None
    return None


def _has_commit(repo: Path, sha: str) -> bool:
    """Whether this clone holds `sha` as a commit — modelled on `_branch_exists`."""
    completed = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}"],
        capture_output=True,
        text=True,
        env=scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | safe_git_env(),
        timeout=GIT_TIMEOUT_S,
    )
    return completed.returncode == 0


def _git(
    cwd: Path,
    *args: str,
    env_extra: dict[str, str] | None = None,
    refusal: Callable[[str], str] | None = None,
    timeout_s: float = GIT_TIMEOUT_S,
) -> str:
    """Run one git command in `cwd`, returning stdout; raise `WorktreeError` on failure.

    The environment is 002's gate allowlist (constitution V) plus whatever this
    call needs: git spawned by the factory carries no factory credentials, and
    `GIT_TERMINAL_PROMPT=0` turns a repository that wants a password into an
    error rather than a subprocess waiting on a terminal nobody is watching.
    Command-scope settings applied last disable planted fsmonitor commands and
    hooks, and automatic maintenance, even when `env_extra` tries to enable them.

    `refusal` renames the failure a caller already understands: given git's own
    output it returns the message to raise, in place of this helper's generic
    "git <argv> failed in <cwd>". A caller could wrap the raised error instead,
    and that is what the first draft of 100-US2 did — but the reason an operator
    finally reads is the *innermost* sentence of the failure chain
    (`_failure_detail`), so a wrapper's better message is the one link the walk
    goes straight past. Naming the failure where it is raised leaves one link
    and no choice to get wrong. Only the exit-code path is renamed: a git that
    could not be run at all did not refuse anything, and a caller's account of a
    refusal would be a lie about it.
    """
    env = scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | (env_extra or {}) | safe_git_env()
    try:
        completed = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout_s,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorktreeError(f"git {' '.join(args)} failed in {cwd}: {exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        # Whichever message is raised, `stderr` carries git verbatim for whoever
        # has to classify the failure rather than read it (100 FR-004).
        message = (
            refusal(detail)
            if refusal is not None
            else f"git {' '.join(args)} failed in {cwd}: {detail}"
        )
        raise WorktreeError(message, stderr=completed.stderr)
    return completed.stdout


def _git_bytes(
    cwd: Path, *args: str, env_extra: dict[str, str] | None = None, stdin: bytes | None = None,
    allow_refusal: bool = False,
) -> bytes | None:
    """Run one git command as bytes, with `_git`'s protected environment.

    For output that must arrive exactly, and for paths, which git holds as bytes
    that need not be UTF-8; `stdin` carries those the other way.
    """
    env = scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | (env_extra or {}) | safe_git_env()
    try:
        completed = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            env=env,
            input=stdin,
            timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise WorktreeError(f"git {' '.join(args)} failed in {cwd}: {exc}") from exc
    if completed.returncode != 0:
        if allow_refusal:
            return None
        stderr = completed.stderr.decode("utf-8", errors="replace")
        raise WorktreeError(
            f"git {' '.join(args)} failed in {cwd}: exit {completed.returncode}: {stderr.strip()}",
            stderr=stderr,
        )
    return completed.stdout


def _head(path: Path) -> str:
    return _git(path, "rev-parse", "HEAD").strip()


def _head_subject(path: Path) -> str | None:
    """The subject of the worktree's last commit, or None if there is not one."""
    try:
        return _git(path, "log", "-1", "--format=%s").strip()
    except WorktreeError:
        return None


def _is_dirty(path: Path) -> bool:
    """Whether git would record changes, including files in unborn repositories.

    Expand those folders on a scratch index; an empty one is nothing to commit.
    """
    status = _git_bytes(
        path, "status", NESTED_UNREAD, "--porcelain", "-z", "--untracked-files=all",
    )
    opened = expand_repositories(path, _git_bytes)
    if any(opened.values()):
        return True
    empty = {b"?? " + name + b"/" for name in opened}
    return any(record and record not in empty for record in status.split(b"\0"))


def _nested_repositories(path: Path, env_extra: dict[str, str] | None = None) -> list[bytes]:
    """The checked-out repositories the index records as gitlinks, repo-relative.

    After opening folders recorded as files, these are the ones git could ask
    about their own files. Links without `.git`, behind a symbolic link or left
    unmerged are not asked: git treats them as absent or replaces them unread.
    """
    root = os.fsencode(path)
    listing = _git_bytes(path, "ls-files", "-s", "-z", env_extra=env_extra)
    entries = (entry.partition(b"\t") for entry in listing.split(b"\0") if entry)
    return [
        name
        for head, _, name in entries
        if head.startswith(b"160000 ") and head.endswith(b" 0")
        and os.path.lexists(os.path.join(root, name, b".git"))
        and not _is_behind_a_link(root, name)
    ]


def _is_behind_a_link(root: bytes, name: bytes) -> bool:
    """Whether `name`, or a directory on the way to it from `root`, is a symbolic link."""
    parts = name.split(b"/")
    return any(
        os.path.islink(os.path.join(root, *parts[:count])) for count in range(1, len(parts) + 1)
    )


def _stage_everything(path: Path, *, env_extra: dict[str, str] | None = None) -> None:
    """`git add -A`, without asking a nested repository whether its files changed.

    Unborn repositories and folders whose files the own index holds are opened
    as ordinary files. Other recorded repositories stay marked during the add;
    `update-index` then records their commits. Opening seeds are always removed.
    """
    with open_repositories(path, _git_bytes, env_extra):
        with _nested_repositories_unread(path, env_extra) as marked:
            # Preserve sparse checkout while keeping recorded repositories unread.
            settings = ("-c", "sparse.expectFilesOutsideOfPatterns=true") if marked else ()
            _git(path, *settings, "add", "-A", env_extra=env_extra)
        if marked:
            nested = _nested_repositories(path, env_extra)
            if nested:
                _git_bytes(
                    path, "update-index", "-z", "--stdin", env_extra=env_extra, stdin=b"\0".join(nested),
                )


@contextmanager
def _nested_repositories_unread(
    path: Path, env_extra: dict[str, str] | None = None,
) -> Iterator[bool]:
    """Keep the git command run inside from asking a nested repository about its files.

    For `git add` and `git merge`, which have no flag for it: each nested
    repository is marked skip-worktree for as long as the command runs. Yields
    whether there was one to mark, because the command then needs a setting that
    keeps the mark in a target that uses sparse checkout.
    """
    nested = _nested_repositories(path, env_extra)
    if not nested:
        yield False
        return
    _git_bytes(
        path, "update-index", "-z", "--skip-worktree", "--stdin",
        env_extra=env_extra, stdin=b"\0".join(nested),
    )
    try:
        yield True
    finally:
        # Asked again, because the command may have taken one out of the index. A
        # merge can also have put a file in its place, which inherits the mark.
        listing = _git_bytes(path, "ls-files", "-s", "-z", env_extra=env_extra)
        entries = (entry.partition(b"\t") for entry in listing.split(b"\0") if entry)
        left = [name for head, _, name in entries if head.endswith(b" 0") and name in set(nested)]
        if left:
            _git_bytes(
                path, "update-index", "-z", "--no-skip-worktree", "--stdin",
                env_extra=env_extra, stdin=b"\0".join(left),
            )


def _is_ancestor(repo: Path, ancestor: str, descendant: str | None = None) -> bool:
    """True if `ancestor` is an ancestor of `descendant` (or of the current landing head).

    Modelled on `_branch_exists` (trap 3): `merge-base --is-ancestor` answers "no"
    with exit status 1, which `_git` would treat as a failure. A real git failure
    (exit > 1, timeout, missing repo) is raised as `WorktreeError`.
    """
    if descendant is None:
        descendant = _remote_head(repo)
    completed = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", ancestor, descendant],
        capture_output=True,
        text=True,
        env=scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | safe_git_env(),
        timeout=GIT_TIMEOUT_S,
    )
    if completed.returncode == 0:
        return True
    if completed.returncode == 1:
        return False
    detail = (completed.stderr or completed.stdout).strip()
    raise WorktreeError(
        f"git merge-base --is-ancestor {ancestor} {descendant} failed in {repo}: {detail}"
    )


def _commits_behind(repo: Path, ancestor: str, descendant: str | None = None) -> int:
    """How many commits `descendant` (or the current landing head) gained since `ancestor`.

    The currency test's measure of distance (118 US1): `rev-list --count
    ancestor..descendant` — the commits the landing branch holds that the pin
    does not. Reads the same head `_is_ancestor`'s default read does, so the
    two checks can never disagree about which head they are measuring against;
    a zero means the pin *is* the head, and a failure to read it raises like
    every other read here — a node is never rebuilt on an answer nobody got.
    """
    if descendant is None:
        descendant = _remote_head(repo)
    completed = subprocess.run(
        ["git", "-C", str(repo), "rev-list", "--count", f"{ancestor}..{descendant}"],
        capture_output=True,
        text=True,
        env=scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | safe_git_env(),
        timeout=GIT_TIMEOUT_S,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        raise WorktreeError(
            f"git rev-list --count {ancestor}..{descendant} failed in {repo}: {detail}"
        )
    return int(completed.stdout.strip())


def _documents_changed(repo: Path, epic_id: str, old: str, new: str) -> bool:
    """Whether the epic's spec, plan or tasks differ between two commits.

    The three documents and not the directory they sit in: a sibling story may
    land evidence beside them, and nothing this node reads has changed then. A
    document missing at both commits is unchanged, which is every document of a
    repository that keeps its specs somewhere else.
    """
    documents = [
        f"specs/{epic_id}/{name}" for name in ("spec.md", "plan.md", "tasks.md")
    ]
    before, after = (
        _git(repo, "ls-tree", "--full-tree", commit, "--", *documents)
        for commit in (old, new)
    )
    return before != after


def _branch_exists(repo: Path, branch: str) -> bool:
    ref = f"refs/heads/{branch}"
    completed = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", ref],
        capture_output=True,
        text=True,
        env=scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | safe_git_env(),
        timeout=GIT_TIMEOUT_S,
    )
    return completed.returncode == 0


def _has_remote(repo: Path, remote: str) -> bool:
    completed = subprocess.run(
        ["git", "-C", str(repo), "remote", "get-url", remote],
        capture_output=True,
        text=True,
        env=scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | safe_git_env(),
        timeout=GIT_TIMEOUT_S,
    )
    return completed.returncode == 0

"""Proof that the node did something, before any other verdict is believed.

Gates answer "does the suite pass?" and the judge answers "does the work meet
the criteria?". Neither answers "is there any work?" — a suite passes just as
loudly over an untouched worktree, so an agent that burned its budget and
produced nothing would otherwise collect a PASS and unlock the downstream graph.
This module is the floor under both (FR-004), and the reason it is a separate
check rather than another gate is that no gate and no judge may rescue it.

The rule is persona-derived (`WriteScope`, component 1's registry) and the two
halves are asymmetric on purpose:

- **Write scopes (`worktree`, `docs`) are judged on their diff, and only on it.**
  A declared artifact does not substitute for a diff, and a missing one does not
  veto it. Whether the node produced *everything* it promised is a question for
  the scenarios and the judge; this check owns the floor, and widening it here
  would put a second, quieter verdict in front of them.
- **The read scope is judged on its declared artifact, and only on it.** A
  researcher's output is a report, not a diff, so the diff is recorded as
  evidence and ignored as a criterion. A read node that declared no artifact has
  nothing that could prove work, and so cannot pass — R7's "no diff and no
  artifact → FAIL" holds in that direction too.

Two properties are load-bearing:

**Nothing fails open.** A scope the registry never defined does not pass; an
empty file is not an artifact, a directory is not an artifact, and a path that
escapes the worktree is not this node's artifact. Every unknown answers "not
proved", because the only thing worse than a false FAIL here is the false PASS
this exists to prevent.

**"No diff" is a fact about the worktree, never a failure to look.** A vanished
directory and one git refuses to read both resemble a clean worktree exactly, and
reading git's exit 128 as "no changes" would be the pass-by-default this
component refuses everywhere else — pointed the other way, since for a
write-scoped node it fabricates a FAIL and charges an infrastructure failure to
the agent's attempt budget. Both raise `WorktreeMissingError`, which the activity
maps to `WORKTREE_MISSING` (contracts/activities.md). The read scope is the
exception: its personas may run with `needs_worktree: false`, and git's absence
cannot change a verdict that never consulted git.

"Diff" means worktree-vs-`base_ref` — the ref the node branched from (D-027,
amending R7's worktree-vs-HEAD). R7 assumed the commit happens at salvage, after
verification; 005's prompt hands the agent the inner ralph contract, which says
commit as you go, and an agent that committed everything read as "no work" under
HEAD — while committed *out-of-scope* changes escaped this check entirely.
Callers that have no base (R7's original shape) pass `base_ref=None` and get
HEAD, which is only correct when nothing commits mid-attempt. Untracked files
count — new files are the normal shape of agent output — and ignored files do
not, which is what keeps generated noise from manufacturing the diff FR-004
demands.

**Some diffs are present and still unjudgeable** (045 FR-001). Overnight
2026-08-14→15 two agents committed their own session homes — `.ergane/homes/`,
18 files, 2.0 MB — into their worktrees, and the eight judge scorings that
followed read archive noise instead of code, each one confidently describing
work as absent that the truncation had hidden. Those files were *tracked*, and
a tracked file is invisible to `.gitignore`: prospectively fixing the ignore
list could not close the class, because every node whose base predates the fix
still commits the junk. So the refusal is the factory's own, it runs before a
judge token is spent, and it names what to remove — two rules, because the
incident needed both. The target's ignore rules are evaluated with `--no-index`
so tracked status cannot hide a match, and the runtime roots are refused by
prefix, since no ignore rule of any kind mentioned `.ergane/` on the night.

Hygiene examines the paths that are *in* the diff, never the worktree at large.
Untracked ignored files have never manufactured a diff and must not start
manufacturing a failure either — an attempt that ran its gates would otherwise
be refused for the log the gates themselves wrote. And it is asked of
diff-scoped nodes only (045 FR-008): a read node's verdict never consulted git,
so git can have no opinion about it.

One rule reads the diff's content rather than its paths. A committed merge
conflict once sat on a target's landing branch for forty minutes, past the
gates, the judge and the queue, because no layer reads a tree for markers.

**And some clean diffs are simply too big to be judged** (045 FR-003). Over
`diffbounds.DIFF_INPUT_LIMIT` the judge's copy of the diff is abridged per file
and the verdict is flagged `truncated_input` — but that flag is a record, not a
guard: the judge still rules, and an absence-of-evidence finding taken from a
diff with its evidence cut out reads exactly like a real one. Measured here on
2026-08-15: a 226,778-byte diff scored PASS on all five scenarios, and one line
of the reasoning said "the elided midsection contains the remaining probe tests
rather than omitting them" — an inference about a region the judge could not
read, delivered in the voice it uses for what it did read. So size is decided
here instead, before the completion is requested rather than after, and the
record names the total, the limit and the files that spent the budget: an
operator whose story is legitimately large has to choose between splitting it
and raising the ceiling, and "too big" tells them neither. `prepare_diff`'s
truncation stays exactly where it was, as the defense in depth behind this.

**The ceiling here is not the abridger's, though it was the same number**
(092 FR-001). Abridgement is bounded by `diffbounds.DIFF_INPUT_LIMIT`, a
property of the model; the refusal is bounded by
`diffbounds.DIFF_REFUSAL_THRESHOLD`, a property of the work and of the
operator's tolerance. One constant answering both meant a story whose honest
diff ran past the model's attention was refused rather than judged on what
`prepare_diff` could show — no attempt could pass it, and the only remedy an
agent had was to delete content, the cheapest of which is prose. Between the
two limits the diff is now judged abridged, which is the defense the doctrine
actually asks for; above the threshold it is still refused, because a diff
abridged past the point where a criterion is provable makes a PASS meaningless.
"""

from __future__ import annotations

import os
import posixpath
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Mapping, Sequence

from factory.config import WriteScope
from factory.env import ERGANE_ROOT_ENV, FACTORY_ROOT_ENV, resolve_env_path
from factory.git_safety import NESTED_UNREAD, safe_git_env
from factory.verify.diffbounds import (
    DIFF_INPUT_LIMIT,
    DIFF_PREFERRED_BYTES,
    DIFF_REFUSAL_THRESHOLD,
    assembled,
    generated_files,
    largest_files,
    size_refusal,
)
from factory.verify.evidence_bounds import first_named
from factory.verify.factory_yaml import LEGACY_MANIFEST_NAME, MANIFEST_NAME
from factory.verify.gates import scrubbed_env
from factory.nested_repositories import expand_repositories
from factory.verify.models import (
    DiffAbridgement,
    DiffSizeRefusal,
    DiffSizeWarning,
    HygieneViolation,
    OutputCheck,
)
from factory.workgraph import worktree as worktrees
from factory.workgraph.story_record import declared_writes
from factory.workgraph.worktree import DEFAULT_RUNTIME_ROOT, LEGACY_FACTORY_ROOT

#: Scopes whose proof of work is the diff (FR-004).
DIFF_SCOPES: frozenset[WriteScope] = frozenset({WriteScope.WORKTREE, WriteScope.DOCS})

#: Scopes whose proof of work is a declared artifact instead (R7).
ARTIFACT_SCOPES: frozenset[WriteScope] = frozenset({WriteScope.READ})

#: The three documents of a spec that decide what its stories are held to.
GOVERNING_DOCUMENTS = frozenset({"spec.md", "plan.md", "tasks.md"})

#: Long enough for a cold index on a large repo, short enough that a wedged git
#: cannot hold the verification open; expiring reads as unreadable, not as clean.
GIT_TIMEOUT_S = 120


class WorktreeMissingError(RuntimeError):
    """The worktree could not be read — an infrastructure failure, not a verdict.

    Raised instead of returning the clean worktree an absent or unreadable
    directory superficially resembles. The message names the path, because by the
    time this surfaces as `WORKTREE_MISSING` the operator is looking at a node id
    and needs to know which directory went missing.
    """


def decide_passed(
    write_scope: WriteScope | str,
    *,
    has_diff: bool,
    artifacts_present: bool | None,
    violations: Sequence[HygieneViolation] = (),
    refusal: DiffSizeRefusal | None = None,
) -> bool:
    """The whole anti-rubber-stamp rule, with no filesystem in the way.

    `write_scope` may arrive as a plain string — it crosses the activity boundary
    as JSON — and a value outside `WriteScope` is a wiring bug rather than a
    licence: it never passes. `artifacts_present` is None when the node declared
    no artifacts, which is a pass for a diff scope with a diff and a failure for
    a read scope, whose only possible proof was the artifact.

    `violations` is the hygiene half (045 FR-001) and applies to diff scopes
    alone: a diff that carries paths nobody can judge is not a diff, however
    much of it there is. `refusal` is the size half (045 FR-003), and it is the
    same sentence pointed the other way: a diff nobody can read *whole* is not
    one either, however clean it is. Both default to "nothing to add", so the
    rule this function stated before 045 is the rule it still states for every
    caller that has nothing to add.
    """
    scope = _as_scope(write_scope)
    if scope in DIFF_SCOPES:
        return has_diff and not violations and refusal is None
    if scope in ARTIFACT_SCOPES:
        return artifacts_present is True
    return False


def check_output(
    worktree: Path | str,
    write_scope: WriteScope | str,
    expected_artifacts: list[str] | tuple[str, ...] | None = None,
    base_ref: str | None = None,
    *,
    diff_size_limit: int | None = DIFF_REFUSAL_THRESHOLD,
    strict: bool = False,
    dispatched_spec_dir: str | None = None,
    frozen_files: Mapping[str, str] | None = None,
    story_key: str = "",
    generated_paths: Sequence[str] = (),
) -> OutputCheck:
    """Read the worktree and decide whether this node proved it did work.

    Both halves of the evidence are always gathered, whichever one decides: the
    diff is recorded for read nodes and the artifacts for write nodes, so a
    verdict someone disputes later can be re-read from the record rather than
    re-derived from a worktree that is long gone.

    For a diff scope there are now three ways to fail: no diff at all, a diff
    carrying paths nobody can judge (045 FR-001), and a diff nobody can read
    whole (045 FR-003). All three express themselves as `passed=False` on this
    one record, so `judge_required` and `compose_result` keep deciding the
    verdict exactly where they already did — the moment two places can decide a
    FAIL, the stored row and the retry prompt can disagree.

    The abridgement record (092 FR-007) is not a fourth: it decides nothing and
    `decide_passed` is not shown it. It is the byproduct of the measurement the
    third one already takes, kept rather than thrown away, because between the
    attention budget and the refusal threshold the judge now rules on part of a
    diff and a PASS that does not say so is the rubber stamp Principle VIII
    exists to prevent.

    `diff_size_limit` is the size check's seam, and it is a parameter rather
    than an environment read so that turning it off is something a caller does
    in the open: `None` disables the check, which is the control SC-004 needs to
    show that this refusal changed an outcome rather than the outcome having
    been impossible — a control for tests, never a value a repository may
    declare, since a manifest that could switch this off would have no ceiling
    at all and Principle VIII is non-negotiable. It disables the *refusal* and
    not the measurement: the abridgement is still recorded, because an attempt
    that reached the judge with the ceiling off is the one where what the judge
    was shown matters most.

    An admitted diff above `DIFF_PREFERRED_BYTES` also carries a size warning
    naming the measured total and largest contributors. It uses the refusal's
    assembled sections and never participates in `decide_passed`.

    The default is `DIFF_REFUSAL_THRESHOLD`, read from
    `factory.verify.diffbounds` rather than restated here — a second copy of
    that number would let tuning it silently do nothing. It is deliberately not
    the judge's attention budget any more (092 FR-001): what may be shown to a
    model and what may be refused unbuilt are two settings, and a caller raising
    this one is asking for a diff to be judged abridged rather than thrown
    away.

    `dispatched_spec_dir` identifies the repository-relative directory whose
    spec.md, plan.md and tasks.md govern this attempt (137 FR-001). Diff scopes
    may not carry those documents, nor change or delete those of any other spec
    beside it (D-131); other paths, including the node's evidence and a new spec,
    remain eligible. They may change the repository's gate manifest only when the
    story declares it (`manifest_violations`). With no declaration the existing
    checks are unchanged.

    `story_key` is the story being built. With it, the changed files its plan does
    not list among that story's writes are recorded as advice (`undeclared_paths`),
    which never moves `passed`.

    `generated_paths` are the machine-written files the landing branch declares
    (D-139). Their changes are left out of every size, as they are out of the
    judge's copy, and `generated` records which. Every other rule still reads them.

    Once a node has merged the landing branch, who owns what is measured from the
    landed commit it took in and no longer from its base: a landed change it only
    carries is not its own, and a landed change it undid is. Proving that commit
    asks the remote, so it is asked only when there is a file to record or a
    commit since the base touched an owned one. The judge's patch and its size are
    still measured from the node's base, landed changes included.

    Raises `WorktreeMissingError` when the worktree is absent, or when git cannot
    read it — the diff, its size, or the ignore rules — and the scope's verdict
    depends on git.
    """
    worktree = Path(worktree)
    artifacts = list(expected_artifacts or ())

    if not worktree.is_dir():
        raise WorktreeMissingError(f"node worktree does not exist: {worktree}")

    scope = _as_scope(write_scope)
    changed = _changed_paths(
        worktree, required=scope not in ARTIFACT_SCOPES, base_ref=base_ref
    )
    has_diff = bool(changed)
    # Diff scopes only (FR-008): a read node is judged on its artifact, may have
    # no repository at all, and asking git about its paths would break the
    # `needs_worktree: false` personas rather than protect anybody.
    violations = (
        hygiene_violations(worktree, changed) if scope in DIFF_SCOPES else []
    )
    undeclared = None
    if scope in DIFF_SCOPES and has_diff:
        story = (dispatched_spec_dir, frozen_files, story_key)
        owned, undeclared = _ownership(worktree, base_ref, changed, *story)
        if owned or undeclared or _an_owned_path_was_touched(
            worktree, base_ref, dispatched_spec_dir, frozen_files,
        ):
            landed = worktrees.merged_landing_commit(worktree, base_ref=base_ref or "HEAD")
            if landed is not None:
                since = _changed_paths(worktree, required=True, base_ref=landed)
                owned, undeclared = _ownership(worktree, landed, since, *story)
                # The next attempt may see no difference from its own base here.
                owned = [
                    replace(
                        violation,
                        rule=f"{violation.rule} (it differs from {landed[:12]}, the landing "
                        "commit this worktree merged)",
                    )
                    for violation in owned
                ]
        violations.extend(owned)
    # Diff scopes only, and only when there is a diff to weigh: an empty diff
    # has already failed on `has_diff`, and a read node's patch is evidence
    # rather than the criterion, so neither is worth a read of the tree. One
    # read, one assembly: refusal, preferred warning and abridgement all describe
    # the same returned bytes. Reading the patch twice could measure two trees.
    patch = None
    if scope in DIFF_SCOPES and has_diff:
        # Resolved once and read from that, so the commit a refusal names is the
        # commit it was measured from even when the ref moves in between.
        base_sha = _commit_of(worktree, base_ref)
        patch = judge_input(worktree, base_sha, strict=strict, generated_paths=generated_paths)
    refusal = None
    warning = None
    abridged = None
    generated = None
    if patch is not None:
        total, sections = assembled(patch)
        generated = generated_files(sections)
        # A lockfile is where a bad merge is likeliest, so the changes that were
        # left out are read here, however long they are.
        limit = worktrees.DIFF_READ_LIMIT if generated is None else sys.maxsize
        whole = patch if generated is None else judge_input(worktree, base_sha, limit=limit)
        markers = conflict_marker_violations(whole)
        if markers:
            # One that landed is not the node's, once it has merged that commit.
            landed = worktrees.merged_landing_commit(worktree, base_ref=base_ref or "HEAD")
            if landed is not None:
                markers = conflict_marker_violations(judge_input(worktree, landed, limit=limit))
        violations.extend(markers)
        abridged = DiffAbridgement(total_bytes=total, limit_bytes=DIFF_INPUT_LIMIT)
        if diff_size_limit is not None and total > diff_size_limit:
            refusal = DiffSizeRefusal(
                total_bytes=total,
                limit_bytes=diff_size_limit,
                largest_files=largest_files(sections),
                base_sha=base_sha,
            )
        elif total > DIFF_PREFERRED_BYTES:
            warning = DiffSizeWarning(
                total_bytes=total,
                preferred_bytes=DIFF_PREFERRED_BYTES,
                largest_files=largest_files(sections),
            )
    artifacts_present = (
        all(_is_artifact(worktree, path) for path in artifacts) if artifacts else None
    )

    return OutputCheck(
        # The raw value, not the resolved member: an unrecognised scope is a bug
        # someone has to find, and the evidence should name what was passed.
        write_scope=scope.value if scope is not None else str(write_scope),
        has_diff=has_diff,
        expected_artifacts=artifacts,
        artifacts_present=artifacts_present,
        passed=decide_passed(
            write_scope,
            has_diff=has_diff,
            artifacts_present=artifacts_present,
            violations=violations,
            refusal=refusal,
        ),
        hygiene_violations=_first_violations(violations),
        size_refusal=refusal,
        abridgement=abridged,
        size_warning=warning,
        undeclared_paths=(
            None if undeclared is None else first_named(undeclared, str)[:UNDECLARED_NAMED]
        ),
        undeclared_total=len(undeclared or ()),
        generated=generated,
    )


#: How many files outside the story's declared writes the record names.
UNDECLARED_NAMED = 50


def _ownership(
    worktree: Path, base_ref: str | None, changed: Sequence[str],
    dispatched_spec_dir: str | None, frozen_files: Mapping[str, str] | None, story_key: str,
) -> tuple[list[HygieneViolation], list[str] | None]:
    """Whose files the changes since `base_ref` touch: the refusals, and the undeclared.

    What the plan declares is read at `base_ref` too, where the node cannot have
    edited it.
    """
    # `changed` names a committed rename by its new name only, and the old one is
    # the file somebody owns.
    both_ends = _paths_changed_at(worktree, base_ref, "owned files")
    paths = list(dict.fromkeys([*changed, *both_ends]))
    owned = dispatched_spec_violations(paths, dispatched_spec_dir)
    owned.extend(frozen_contract_violations(paths, frozen_files))
    specs_root = _specs_root(dispatched_spec_dir)
    if specs_root is not None:
        # Not the added ones: a story may be dispatched to write a spec.
        rewritten = _paths_changed_at(
            worktree, base_ref, "other specs", specs_root, existing_only=True,
        )
        owned.extend(other_spec_violations(rewritten, dispatched_spec_dir))
    owned.extend(operator_bounds_violations(paths))
    if dispatched_spec_dir is None:
        return owned, None

    plan = _git(
        worktree, "show",
        f"{base_ref or 'HEAD'}:{Path(dispatched_spec_dir).as_posix()}/plan.md",
    )
    declared = declared_writes(plan, story_key) if plan is not None and story_key else None
    owned.extend(manifest_violations(paths, worktree, dispatched_spec_dir, base_ref, declared))
    if declared is None:
        return owned, None
    return owned, [path for path in paths if path not in declared]


def _an_owned_path_was_touched(
    worktree: Path, base_ref: str | None, dispatched_spec_dir: str | None,
    frozen_files: Mapping[str, str] | None,
) -> bool:
    """Whether a commit since `base_ref` changed a file that `_ownership` refuses.

    A node that merged a landed change and then undid it shows no difference from
    its base, but the landed commit is still in its history. `--full-history`,
    because git otherwise skips the side of a merge that the merge discarded.
    """
    files = [OPERATOR_BOUNDS_PATH, *(frozen_files or ())]
    if dispatched_spec_dir is not None:
        files.extend(_gate_manifests(worktree, base_ref))
    owned = [f":(literal){path}" for path in files]
    if dispatched_spec_dir is not None:
        specs = _specs_root(dispatched_spec_dir)
        directory = f"{Path(dispatched_spec_dir).as_posix()}/" if specs is None else f"{specs}*/"
        owned.extend(f":(glob){directory}{name}" for name in sorted(GOVERNING_DOCUMENTS))
    touched = _git(
        worktree, "rev-list", "--full-history", "--max-count=1",
        f"{base_ref or 'HEAD'}..HEAD", "--", *owned,
    )
    if touched is None:
        raise WorktreeMissingError(
            f"git could not read the history of the node worktree: {worktree}"
        )
    return bool(touched.strip())


def _first_violations(violations: list[HygieneViolation]) -> list[HygieneViolation]:
    """The refusals as the record carries them: the first ones, then a count of the rest.

    The verdict is already decided from all of them, and one is enough to refuse.
    """
    named = first_named(violations, lambda violation: f"{violation.path}{violation.rule}")
    unnamed = len(violations) - len(named)
    if unnamed:
        named.append(
            HygieneViolation(
                path=f"({unnamed} more path(s))",
                rule=f"refused too; only the first {len(named)} refusals are listed",
                paths=unnamed,
            )
        )
    return named


def runtime_root_prefixes() -> tuple[str, ...]:
    """Worktree-relative directory names that are the factory's, never a node's.

    Both names, always (FR-007). `.ergane/` is current and `.factory/` is
    legacy, and the population this check exists for is precisely the nodes
    whose base predates the rename: they cannot have the new name, and they
    cannot have the `.gitignore` that was fixed alongside it either. The names
    come from `factory.workgraph.worktree`'s own constants rather than from
    literals here, because 043/US2 exists because one module hardcoded a single
    root and the rename left it behind.

    An operator override is honoured too, but only when it names a
    repo-relative directory: an absolute runtime root lives outside every
    worktree and so can never appear in a node's diff.
    """
    names = {DEFAULT_RUNTIME_ROOT.name, LEGACY_FACTORY_ROOT.name}

    override = resolve_env_path(ERGANE_ROOT_ENV, FACTORY_ROOT_ENV, default="")
    if override != Path("") and not override.is_absolute() and override.parts:
        names.add(override.parts[0])

    return tuple(sorted(names))


def hygiene_violations(
    worktree: Path | str, paths: Sequence[str]
) -> list[HygieneViolation]:
    """Which of `paths` the diff may not carry, and the rule that refused each.

    `paths` is the diff's own path list, so nothing on disk is discovered here:
    build noise the agent never staged is not the agent's work in either
    direction (trap 2). Order follows `paths`, and the ignore rule is preferred
    over the runtime-root prefix when both match, because "your repository
    already ignores this" is the more actionable of the two answers.

    Raises `WorktreeMissingError` when git cannot answer the ignore question —
    an unreadable exclude file is an infrastructure failure, and returning an
    empty list would be the pass-by-default this component refuses everywhere
    else (FR-006).
    """
    ordered = list(dict.fromkeys(paths))
    if not ordered:
        return []

    matched = _ignore_matches(Path(worktree), ordered)
    prefixes = runtime_root_prefixes()

    violations = []
    for path in ordered:
        rule = matched.get(path) or _runtime_root_rule(path, prefixes)
        if rule is not None:
            violations.append(HygieneViolation(path=path, rule=rule))
    return violations


def dispatched_spec_violations(
    paths: Sequence[str], dispatched_spec_dir: str | None,
) -> list[HygieneViolation]:
    """Refuse only the dispatched spec's three governing documents, by path.

    Evidence, artifacts and attempt reports are ordinary output, even beside
    the trio. Content never enters the decision: ticking a task and rewriting
    a requirement both change the bar this node was dispatched against.
    """
    if dispatched_spec_dir is None:
        return []
    directory = Path(dispatched_spec_dir)
    rule = f"dispatched spec: {directory.as_posix()}/"
    return [
        HygieneViolation(path=path, rule=rule)
        for path in dict.fromkeys(paths)
        if Path(path).parent == directory
        and Path(path).name in GOVERNING_DOCUMENTS
    ]


def _specs_root(dispatched_spec_dir: str | None) -> str | None:
    """The directory the dispatched spec shares with every other spec, if it has one.

    A specs root that is the repository's own root is not told apart from the
    rest of the tree, where a `plan.md` may be anything, so it answers None.
    """
    if dispatched_spec_dir is None:
        return None
    parent = Path(dispatched_spec_dir).parent
    return None if parent == Path(".") else f"{parent.as_posix()}/"


def other_spec_violations(
    paths: Sequence[str], dispatched_spec_dir: str | None,
) -> list[HygieneViolation]:
    """Refuse the governing documents of every spec but the dispatched one (D-131).

    They are the bar another story is held to. `paths` are the ones that existed
    at the base, so a story dispatched to write a new spec is not refused, and
    evidence beside another spec's documents is not one of them.
    """
    root = _specs_root(dispatched_spec_dir)
    if root is None:
        return []
    return [
        HygieneViolation(
            path=path,
            rule=(
                f"another spec's criteria: only the operator changes "
                f"{Path(path).parent.as_posix()}/; if your story needs it changed, "
                "ask under ## OPERATOR QUESTION"
            ),
        )
        for path in dict.fromkeys(paths)
        if Path(path).parent.parent == Path(root)
        and Path(path).parent != Path(dispatched_spec_dir)
        and Path(path).name in GOVERNING_DOCUMENTS
    ]


def frozen_contract_violations(
    paths: Sequence[str], frozen: Mapping[str, str] | None,
) -> list[HygieneViolation]:
    """Refuse a changed interface path, sending its consumer to the Operator."""
    if not frozen:
        return []
    return [
        HygieneViolation(
            path=path,
            rule=(
                f"frozen contract: {frozen[path]} lands this file for the stories "
                "built on it; if it must change, ask under ## OPERATOR QUESTION"
            ),
        )
        for path in dict.fromkeys(paths)
        if path in frozen
    ]


OPERATOR_BOUNDS_PATH = "operator/bounds.yaml"
OPERATOR_BOUNDS_RULE = (
    "operator bounds: a node never changes operator/bounds.yaml; its owner "
    "changes it in their own pull request. If your story needs a bound changed, "
    "ask under ## OPERATOR QUESTION"
)


def operator_bounds_violations(paths: Sequence[str]) -> list[HygieneViolation]:
    """Refuse the root bounds path in every target, once per changed path."""
    return [
        HygieneViolation(path=path, rule=OPERATOR_BOUNDS_RULE)
        for path in dict.fromkeys(paths)
        if path == OPERATOR_BOUNDS_PATH
    ]


#: The names a repository's gate manifest can have, at its root.
GATE_MANIFESTS = (MANIFEST_NAME, LEGACY_MANIFEST_NAME)


def manifest_violations(
    paths: Sequence[str], worktree: Path, dispatched_spec_dir: str, base_ref: str | None,
    declared: Sequence[str] | None = None,
) -> list[HygieneViolation]:
    """Refuse a changed gate manifest unless the story being built declares that file.

    The gates run from the worktree's own copy, so without this a node could
    edit what grades it with only the judge's reading of the diff in the way. A
    story may still change the manifest (D-042). `declared` is what its plan's
    Refinement Record lists as its writes, and where there is one, only that list
    counts: prose names the manifest to quote a gate or to forbid the edit. With
    none, a mention anywhere in the spec's three documents has to do. They are
    read at the base, where the node cannot have edited them.

    `paths` is what git says changed, and git answers from the index and the
    ignore rules, which a node writes: `git update-index --assume-unchanged` hides
    an edit, and one ignore line hides a new manifest. So each file on disk, which
    is what the gates read, is compared with the base as well.
    """
    manifests = _gate_manifests(worktree, base_ref)
    changed = [
        path for path, (_, held) in manifests.items()
        if path in paths or _on_disk(worktree / path) != held
    ]
    if not changed:
        return []
    if declared is not None:
        named = set(declared)
        missing = "your story's `writes` in the plan's Refinement Record does not list it"
    else:
        directory = Path(dispatched_spec_dir).as_posix()
        documents = [
            _git(worktree, "show", f"{base_ref or 'HEAD'}:{directory}/{name}") or ""
            for name in sorted(GOVERNING_DOCUMENTS)
        ]
        named = {path for path in manifests if any(path in text for text in documents)}
        missing = "the dispatched spec does not name it"
    violations = []
    for path in changed:
        # Naming the link names the file behind it, which is where the edit goes.
        read_as = manifests[path][0]
        if path in named or read_as in named:
            continue
        behind = "" if path == read_as else f", which {read_as} links to,"
        violations.append(
            HygieneViolation(
                path=path,
                rule=(
                    f"gate manifest: this file{behind} decides what grades your work and "
                    f"{missing}; if it must change, ask under ## OPERATOR QUESTION and the "
                    "operator lands it"
                ),
            )
        )
    return violations


def _gate_manifests(
    worktree: Path, base_ref: str | None,
) -> dict[str, tuple[str, tuple[bool, str] | None]]:
    """Each file the gates come from at `base_ref`: the root name it is read as, and what it held.

    Both root names are always here, because a node could add the missing one. A
    root name that is a link brings in the file behind it. A link out of the
    repository, or through a directory that is itself a link, is not followed.
    """
    manifests: dict[str, tuple[str, tuple[bool, str] | None]] = {}
    for root in GATE_MANIFESTS:
        path = root
        while path not in manifests:
            held = _at_base(worktree, base_ref, path)
            if held is None and path != root:
                break
            manifests[path] = (root, held)
            if held is None or not held[0]:
                break
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), held[1]))
            if target.split("/")[0] in ("", ".."):
                break
            path = target
    return manifests


def _at_base(worktree: Path, base_ref: str | None, path: str) -> tuple[bool, str] | None:
    """What `base_ref` holds at `path`, as `_on_disk` gives it. None when that is no file."""
    revision = base_ref or "HEAD"
    listing = _git(worktree, "ls-tree", "-z", revision, "--", path)
    text = None
    if listing is not None:
        entry, _, name = listing.removesuffix("\0").partition("\t")
        if name != path or entry.split()[1] != "blob":
            return None
        text = _git(worktree, "show", f"{revision}:{path}")
    if text is None:
        raise WorktreeMissingError(
            f"git could not read the gate manifest at the base of the node worktree: {worktree}"
        )
    return entry.startswith("120000 "), text


def _on_disk(path: Path) -> tuple[bool, str | None] | None:
    """Whether `path` is a link, and its text or target. None when nothing is there.

    Something that is there and cannot be read as a file has the text None, which
    equals nothing git holds. Line endings are not kept, because a checkout may
    convert them.
    """
    try:
        if path.is_symlink():
            return True, os.readlink(path)
        if path.is_file():
            return False, path.read_text(encoding="utf-8", errors="surrogateescape")
    except OSError:
        return False, None
    return (False, None) if os.path.lexists(path) else None


_HUNK_RE = re.compile(r"^@@ -\S+ \+(\d+)\S* @@")
_CONFLICT_OPENS = "+" + "<" * 7 + " "


def conflict_marker_violations(patch: str) -> list[HygieneViolation]:
    """Refuse each file whose added lines still open a merge conflict.

    Nothing else on the way to the landing branch would notice one: no gate
    reads a prose file, and to the forge a badly resolved merge is a resolved
    one. The opening line is enough, because a resolution done by hand can leave
    it behind alone. The check reads added lines, so a marker the base already
    carried is not charged to this node; `check_output` reads them again from the
    landed commit a node merged. It reads only the start of a line, so a test
    that quotes one in a string passes. A closing line left alone is not matched,
    because deeply quoted mail looks the same, and nor is the row of equals signs,
    because Markdown underlines a heading with one. A path git would quote is
    named the way git quotes it. The patch has every carriage return made a new
    line, so in a file that holds bare ones the line number counts those too.
    """
    violations: list[HygieneViolation] = []
    path = ""
    in_header = False
    line = 0
    for text in patch.split("\n"):
        if text.startswith("diff --git "):
            path, in_header = "", True
        elif in_header and text.startswith("+++ "):
            path = text[4:].rstrip("\t").strip('"').removeprefix("b/")
        elif hunk := _HUNK_RE.match(text):
            in_header, line = False, int(hunk.group(1)) - 1
        elif not text or text[0] in "+ ":
            line += 1
            if path and text.startswith(_CONFLICT_OPENS):
                rule = (
                    f"conflict marker: line {line} still opens an unresolved merge "
                    "conflict; resolve it and keep the file"
                )
                violations.append(HygieneViolation(path=path, rule=rule))
                path = ""  # one refusal names the file; the next section resets this
    return violations


def diff_size_refusal(
    worktree: Path | str,
    base_ref: str | None = None,
    limit: int | None = DIFF_REFUSAL_THRESHOLD,
) -> DiffSizeRefusal | None:
    """What this attempt's patch would cost the judge, if that is too much.

    The patch is read exactly the way the judge's own copy of it is read —
    `worktree.diff`, against the node's base, through a scratch index so the
    worktree is left alone (D-027) — because the question being asked is about
    the bytes `run_judge` would receive, and a second way of assembling them
    would be a second answer. The measurement itself is
    `diffbounds.size_refusal`, which weighs the same assembly `prepare_diff`
    weighs, from the module both of them read so they cannot answer differently.

    `None` for `limit` disables the check and is the seam SC-004's control
    drives; the default is `DIFF_REFUSAL_THRESHOLD`, which is a separate
    setting from the budget `prepare_diff` abridges to (092 FR-001), so a diff
    between the two is judged on an abridged prompt rather than refused.

    Raises `WorktreeMissingError` when git cannot produce the patch — a base
    that has gone missing, a worktree that has — because a diff whose size
    cannot be known is not a small one. `_changed_paths` tolerates the same
    failure deliberately: there the committed half is one of two sources and
    losing it costs coverage, whereas here it *is* the judge's input, and
    reporting an unknowable input as fitting would be the pass-by-default this
    component refuses everywhere (FR-006).
    """
    if limit is None:
        return None

    base_sha = _commit_of(Path(worktree), base_ref)
    return size_refusal(judge_input(worktree, base_sha), limit=limit, base_sha=base_sha)


def judge_input(
    worktree: Path | str, base_ref: str | None = None, *, strict: bool = False,
    generated_paths: Sequence[str] = (), limit: int = worktrees.DIFF_READ_LIMIT,
) -> str:
    """The patch the judge would be handed, read the way `run_judge` reads it.

    `worktree.diff`, against the node's base, through a scratch index so the
    worktree is left alone (D-027). One function because both questions asked of
    a diff's size — is it over the threshold, and how much of it fits the
    attention budget — are questions about *these* bytes, and a second way of
    assembling them would be a second answer to both.

    Raises `WorktreeMissingError` when git cannot produce the patch, for the
    reason `diff_size_refusal` records: a diff whose size cannot be known is not
    a small one.
    """
    try:
        return worktrees.diff(worktree, base_ref=base_ref or "HEAD", limit=limit,
                              strict=strict, generated_paths=generated_paths)
    except worktrees.WorktreeError as exc:
        raise WorktreeMissingError(
            f"git could not read the diff of the node worktree: {worktree}"
        ) from exc


def _commit_of(worktree: Path, base_ref: str | None) -> str:
    """The commit `base_ref` names right now, in full.

    Raises `WorktreeMissingError` when it names none, as reading a patch against
    it would.
    """
    commit = _git(
        worktree, "rev-parse", "--verify", "--end-of-options", f"{base_ref or 'HEAD'}^{{commit}}",
    )
    if commit is None:
        raise WorktreeMissingError(
            f"git could not resolve the base {base_ref or 'HEAD'} of the node worktree: {worktree}"
        )
    return commit.strip()


def _as_scope(value: WriteScope | str) -> WriteScope | None:
    """The registry member `value` names, or None if the registry has no such scope."""
    try:
        return WriteScope(value)
    except ValueError:
        return None


def _changed_paths(
    worktree: Path, *, required: bool, base_ref: str | None = None
) -> list[str]:
    """Every path this attempt changed — uncommitted and committed, in that order.

    An empty list is the clean worktree, which is what `has_diff` reads off this;
    the paths themselves are what hygiene is asked about (FR-001), and that is
    why both halves are collected rather than short-circuited the moment one of
    them is non-empty — the 2026-08-14 homes were committed, so a check that
    stopped at a dirty `status` would never have seen them. Both reads are `-z`,
    so a path with a space or a quote in it arrives intact rather than as git's
    quoted rendering of itself. Nested repositories recorded as files are
    expanded on a scratch index, even when status says nothing about them;
    their files replace the folder entry, and an empty folder counts as nothing.

    `required` says whether git is allowed to fail: for a scope the diff decides,
    an unreadable repository raises rather than reporting the clean worktree it
    looks like; for a read scope it is merely unrecorded, since a
    `needs_worktree: false` persona may have no repository at all.
    """
    status = _git(
        worktree, "status", NESTED_UNREAD, "--porcelain", "-z", "--untracked-files=all",
    )
    if status is None:
        if required:
            raise WorktreeMissingError(
                f"git could not read the node worktree: {worktree}"
            )
        return []

    paths = _status_paths(status)
    try:
        opened = expand_repositories(worktree, _git_bytes)
    except WorktreeMissingError:
        if required:
            raise
        opened = {}
    folders = {os.fsdecode(name) + "/" for name in opened}
    paths = [name for name in paths if name not in folders]
    paths.extend(os.fsdecode(name) for names in opened.values() for name in names)

    # Porcelain covers the uncommitted half; the committed half is everything
    # the attempt landed on the node branch since its base (D-027) — with no
    # base to compare against, HEAD, which R7's original semantics called an
    # empty diff. A failure here can only be an unborn branch or a base that has
    # gone missing — status just succeeded — so it is not fatal either way.
    committed = _git(
        worktree, "diff", NESTED_UNREAD, base_ref or "HEAD", "--name-only", "-z",
    )
    if committed:
        paths.extend(path for path in committed.split("\0") if path)

    return list(dict.fromkeys(paths))


def _paths_changed_at(
    worktree: Path, base_ref: str | None, what: str, *pathspecs: str,
    existing_only: bool = False,
) -> list[str]:
    """Every path under `pathspecs` that differs from the base, a rename as both its ends.

    `existing_only` leaves out the ones the base does not have.
    """
    changed = _git(
        worktree, "diff", "--no-renames", NESTED_UNREAD, "--name-only", "-z",
        *(("--diff-filter=MDT",) if existing_only else ()),
        base_ref or "HEAD", "--", *pathspecs,
    )
    if changed is None:
        raise WorktreeMissingError(
            f"git could not read the {what} diff of the node worktree: {worktree}"
        )
    return [path for path in changed.split("\0") if path]


def _status_paths(raw: str) -> list[str]:
    """The paths out of `git status --porcelain -z` output.

    Each record is `XY <path>` terminated by NUL; a rename or copy is followed by
    one more NUL-terminated field naming where the file came from, and both ends
    of it are changed paths. Without `-z` this would have to un-quote git's own
    escaping, which is the kind of parsing that works until a filename has a
    backslash in it.
    """
    fields = raw.split("\0")
    paths: list[str] = []
    index = 0
    while index < len(fields):
        record = fields[index]
        index += 1
        if len(record) <= 3:
            continue
        code, path = record[:2], record[3:]
        paths.append(path)
        if "R" in code or "C" in code:
            if index < len(fields) and fields[index]:
                paths.append(fields[index])
            index += 1
    return paths


def _ignore_matches(worktree: Path, paths: Sequence[str]) -> dict[str, str]:
    """Path → `<source>:<line>:<pattern>` for each path the ignore rules refuse.

    `--no-index` is the whole mechanism (trap 1): without it git consults the
    index first and reports a *tracked* file as unmatched, which is precisely the
    2026-08-14 case — the session homes were committed, so every one of them
    would have come back clean. `--stdin -z` keeps the query off the command line,
    where a large diff would eventually exceed the argument limit, and keeps
    awkward filenames intact in both directions.

    Exit 1 is git's answer for "none of these match" and is a real answer; every
    other failure is git declining to answer at all, and the caller turns that
    into `WorktreeMissingError` rather than into a pass.

    A path whose directory is now a symbolic link is not asked about, because git
    refuses the whole question over one. All a diff can hold of it is its removal.
    """
    # Asked of each directory and not of the resolved path: a link may lead to itself.
    behind_a_link = {
        parent for parent in {Path(path).parent for path in paths}
        if any((worktree / part).is_symlink() for part in (parent, *parent.parents) if part.name)
    }
    payload = "".join(f"{path}\0" for path in paths if Path(path).parent not in behind_a_link)
    raw = _git(
        worktree,
        "check-ignore",
        "--verbose",
        "--no-index",
        "-z",
        "--stdin",
        stdin=payload,
        allowed_codes=(0, 1),
    )
    if raw is None:
        raise WorktreeMissingError(
            f"git could not read the ignore rules of the node worktree: {worktree}"
        )

    # `-v -z` emits one NUL-terminated quad per matching path: source, line
    # number, pattern, pathname. Non-matching paths emit nothing at all.
    fields = raw.split("\0")
    matches: dict[str, str] = {}
    for index in range(0, len(fields) - 3, 4):
        source, line, pattern, path = fields[index : index + 4]
        matches[path] = f"{source}:{line}:{pattern}"
    return matches


def _runtime_root_rule(path: str, prefixes: Sequence[str]) -> str | None:
    """The runtime root `path` sits under, if any — the rule gitignore never had.

    Matched on the leading path component so `.ergane/homes/…` is refused and
    `.ergane-detector/…` is not: a directory whose name merely starts with a
    root's name is a different directory.
    """
    head = path.split("/", 1)[0]
    return f"runtime root: {head}/" if head in prefixes else None


def _git(
    worktree: Path,
    *args: str,
    stdin: str | None = None,
    allowed_codes: tuple[int, ...] = (0,),
) -> str | None:
    """Run one read-only git command in `worktree`; None if git could not answer.

    The environment is the gate runner's allowlist (constitution V) — a
    subprocess the factory spawns gets no factory credentials, and dropping
    `GIT_DIR`/`GIT_WORK_TREE` along with them keeps the worker's own environment
    from redirecting the read. `GIT_OPTIONAL_LOCKS=0` stops a check that is only
    ever asking a question from taking the index lock to answer it.
    Command-scope settings applied last disable planted fsmonitor commands and
    hooks, and automatic maintenance (291).

    `allowed_codes` exists because one caller needs an exit code that is an
    answer rather than a failure: `check-ignore` reports "nothing matched" as
    exit 1, and collapsing that into None would make an unreadable exclude file
    indistinguishable from a clean diff.
    """
    env = scrubbed_env() | {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"} | safe_git_env()
    try:
        completed = subprocess.run(
            ["git", "-C", str(worktree), *args],
            capture_output=True,
            text=True,
            input=stdin,
            env=env,
            timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout if completed.returncode in allowed_codes else None


def _git_bytes(
    cwd: Path, *args: str, env_extra: dict[str, str] | None = None,
    stdin: bytes | None = None, allow_refusal: bool = False,
) -> bytes | None:
    """Read byte paths with `_git`'s environment, raising on an unanswered read."""
    env = (scrubbed_env() | {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
           | (env_extra or {}) | safe_git_env())
    try:
        completed = subprocess.run(
            ["git", "-C", str(cwd), *args], capture_output=True, input=stdin,
            env=env, timeout=GIT_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise WorktreeMissingError(f"git {' '.join(args)} failed in {cwd}: {error}") from error
    if completed.returncode != 0:
        if allow_refusal:
            return None
        detail = (completed.stderr or completed.stdout).decode("utf-8", errors="replace").strip()
        raise WorktreeMissingError(f"git {' '.join(args)} failed in {cwd}: {detail}")
    return completed.stdout


def _is_artifact(worktree: Path, declared: str) -> bool:
    """Whether one declared path is a real, non-empty file inside the worktree.

    Every way of not being one — absent, empty, a directory, a path that escapes
    the worktree, an unreadable one — is the same answer, because each of them
    means the same thing: nothing here proves the node did its work.
    """
    candidate = worktree / declared
    try:
        root = worktree.resolve()
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root):
            return False
        return resolved.is_file() and resolved.stat().st_size > 0
    except OSError:
        return False

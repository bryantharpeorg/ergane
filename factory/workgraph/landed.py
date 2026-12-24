"""Landed facts and pinned fingerprints: the reader side of delta derivation.

Two pure functions over a target clone:

- `landed_facts(repo, spec_dir, default_branch)` scans the default branch's
  history once, anchors attributions to this spec's `epic_id` (the `spec_dir`
  itself), and returns every story's current landing commit. A story with no
  reachable attributed commit falls back to the spec's attesting commit when
  the frontmatter says `state: landed` — per story, not per spec (FR-002).

- `fingerprint(repo, rev, spec_dir, story_key)` reads the spec at an exact
  revision via `git show rev:specs/<dir>/spec.md`, parses its criteria and work
  graph, and returns a structural hash of the story's judgeable content. The
  working tree never leaks in (FR-003).

Both delegate git invocations to `factory/workgraph/worktree.py`, whose
`_git` helper and `WorktreeError` naming are the template. The reader takes
a repo path and never touches a global git directory.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Mapping, Sequence

import yaml

from factory.verify.criteria import CriteriaParseError, HEADER_RE, mask_fences
from factory.verify.criteria import parse_spec, section_end
from factory.verify.models import RequirementKind
from factory.workgraph.worktree import WorktreeError, _git, _has_remote

#: The landing attribution grammar: `<epic_id>/<node_id>: <STORY_KEY> (#<pr>)`.
#: Rendered by `factory.mergequeue.messages.pr_title`; GitHub appends `(#<pr>)`.
#: The reader anchors on the epic id so commits from other epics do not leak in.
_LANDING_RE = re.compile(
    r"^(?P<epic_id>[^/\s]+)/(?P<node_id>[^:\s]+):\s*(?P<story_key>US\d+)\s*(?:\(#\d+\))?\s*$"
)

#: The historical landing grammar git wrote before the merge queue existed:
#: `Merge branch 'factory/<epic_id>/<node_id>' into <branch>`.
#: Anchored end-to-end so the similar salvage subject (`salvage(...): ...`)
#: and operator subjects (`<epic>: US4 — ...`) do not match.
_HISTORICAL_LANDING_RE = re.compile(
    r"^Merge branch 'factory/(?P<epic_id>[^/\s]+)/(?P<node_id>[^'\s]+)' into "
    r"(?P<branch>[^']+)$"
)

#: The rescue trailer grammar: a line in the commit BODY naming epic, node and
#: story, the third accepted grammar (107 FR-015). It belongs in a commit message
#: on the branch: under `squash_merge_commit_message: COMMIT_MESSAGES` the pull
#: request's description never reaches git. The `node_id` is the story key
#: lowercased, matching the deriver's minting invariant.
#:
#: The render end is `rescue_trailer` below; a change to either must change both,
#: on the same contract D-034 states for `_LANDING_RE` and `messages.pr_title`.
_RESCUE_TRAILER_RE = re.compile(
    r"^Rescue:\s*(?P<epic_id>[^/\s]+)/(?P<node_id>[^:\s]+):\s*(?P<story_key>US\d+)\s*$"
)


def rescue_trailer(*, epic_id: str, node_id: str, story_key: str) -> str:
    """The exact trailer line a rescue must carry, ready to paste (107 FR-017).

    This is the render end of the rescue-attribution contract; the parse end is
    `_RESCUE_TRAILER_RE` above. A change to either must change both, on the same
    contract D-034 states for `_LANDING_RE` and `messages.pr_title`.
    """
    return f"Rescue: {epic_id}/{node_id}: {story_key}"

#: How `git log` separates the body from its subject within one record (`%x1f`,
#: the ASCII unit separator), and how it separates records from each other (`-z`,
#: NUL). Widening the read from subjects to bodies is a change to how the log is
#: SPLIT (107 FR-016, trap 12): a subject may never be mistaken for a body line
#: and a body line may never be mistaken for a subject.
_LOG_SEP = "\x1f"
_LOG_RECORD_SEP = "\x00"


class LandedKind(StrEnum):
    """Provenance of a landing fact: observed by queue grammar, attested by spec,
    historical git merge, or rescued: landed by hand, under a trailer or a title."""

    OBSERVED = "observed"
    ATTESTED = "attested"
    HISTORICAL = "historical"
    RESCUED = "rescued"


@dataclass(frozen=True)
class LandedFact:
    """One story's current landing: key, commit, provenance kind."""

    story_key: str
    commit: str
    kind: LandedKind
    #: US2: whether the attesting frontmatter marks this spec as containing
    #: externally-completed work. None for facts not backed by a `state: landed`
    #: attestation, True when the attestation marks the whole spec, a list of
    #: story keys when it names them, or None when the key is absent/false.
    external_completion: bool | list[str] | None = None


@dataclass(frozen=True)
class Fingerprint:
    """A story's judgeable content pinned at a revision.

    `digest` is a structural hash: sorted, whitespace-normalized text of the
    story's scenarios, the FR bodies it implements, and its work-graph
    declaration. A reflowed paragraph changes nothing; a changed criterion,
    FR body, or declaration changes it.

    `digest` is ``None`` when the spec file did not exist at the pinned
    revision.  Callers treat that as "no baseline for this fact" rather than
    an error (US1 FR-001).
    """

    story_key: str
    revision: str
    digest: str | None


# --- landed facts ------------------------------------------------------------


def landed_facts(
    repo: str | Path,
    spec_dir: str,
    *,
    default_branch: str,
    fetch: bool = True,
) -> dict[str, LandedFact]:
    """Per-story landed facts for one spec, newest attributed landing wins.

    The scan is one `git log` pass over the default branch. Non-matching subjects
    are silently ignored — the grammar is the contract. Attestation is the
    fallback and is applied per story: any story with no reachable attributed
    commit, in a spec whose frontmatter is attested `state: landed`, baselines at
    the commit that introduced the attestation with `kind=ATTESTED`.

    `fetch` is the read-only caller's opt-out (046 FR-002). Derivation and drift
    detection decide what an epic builds, so they must not read a stale baseline
    and they keep the default. A *reporting* caller must not touch the network
    or write a remote-tracking ref to answer a question, so `ergane status`
    passes `fetch=False` and says on its own output that the answer was read
    without fetching — the staleness is then the operator's to see rather than
    the command's to hide.

    A shallow clone raises `IncompleteHistoryError` rather than answering, and a
    branch that does not hold the spec raises `SpecNotOnLandingBranch`. Neither
    waits: this is also called once per landed spec per roadmap pass.
    """
    repo_path = Path(repo)
    epic_id = spec_dir

    # Ensure we read the freshest reachable default-branch head.
    head = _resolve_default_head(repo_path, default_branch, fetch=fetch)

    # Asked after the fetch and before the scan, and raised from here rather than
    # from `_attesting_commit`, whose own `except` reads a failed parent lookup
    # as "this is the root commit".
    incomplete = incomplete_history(repo_path)
    if incomplete is not None:
        raise IncompleteHistoryError(incomplete)

    # One batch scan over the default branch's history, newest first.
    # Two grammars are matched in the same pass: the queue's attribution subject
    # and git's pre-queue merge subject.  Because the scan is newest-first and
    # this loop keeps first-seen for each story, a newer queue landing naturally
    # wins over an older historical merge for the same story.  If the loop order
    # ever changes, that precedence rule (FR-007) must be preserved explicitly.
    observed: dict[str, LandedFact] = {}
    # Kept apart until the scan ends: a hand-typed title fills a story no other
    # grammar found, and never displaces one that did. Otherwise a follow-up
    # titled like the story would move the commit its fingerprint is pinned at.
    hand_typed: dict[str, LandedFact] = {}
    spec_text = _spec_text_at(repo_path, head, spec_dir)
    if spec_text is None:
        raise SpecNotOnLandingBranch(
            f"spec {spec_dir} is not on {default_branch} at {head[:12]}: either the "
            "branch has not caught up, or the spec was never pushed to it"
        )
    story_keys = _story_keys(_requirements(spec_text))
    valid_story_keys = set(story_keys)
    for commit, subject, body in _git_log_subjects(repo_path, head):
        # Precedence (107 FR-015, plan R11): a commit that matches a subject
        # grammar AND carries the rescue trailer is recorded by the SUBJECT
        # grammar, which wins over the trailer. The rule is asserted here, not
        # left to scan order. `_LANDING_RE` first, `_HISTORICAL_LANDING_RE`
        # second, the body trailer last.
        match = _LANDING_RE.match(subject)
        if match is not None and match.group("epic_id") == epic_id:
            story_key = match.group("story_key")
            if story_key not in observed:
                observed[story_key] = LandedFact(
                    story_key=story_key,
                    commit=commit,
                    kind=LandedKind.OBSERVED,
                )
            continue

        # Historical grammar: git's own merge of a node branch.
        # The story key is inferred by upper-casing the node id.  This is valid
        # only because the deriver mints node ids as `story_key.lower()`
        # (factory/workgraph/derive.py:184).  Without that invariant the inference
        # would be a guess, so a node id that does not map to a declared story is
        # ignored (spec § Edge Cases).
        hist = _HISTORICAL_LANDING_RE.match(subject)
        if hist is not None and hist.group("epic_id") == epic_id:
            story_key = hist.group("node_id").upper()
            if story_key in valid_story_keys and story_key not in observed:
                observed[story_key] = LandedFact(
                    story_key=story_key,
                    commit=commit,
                    kind=LandedKind.HISTORICAL,
                )
            continue

        typed = _HAND_TYPED_LANDING_RE.match(subject)
        if typed is not None and typed.group("epic_id") == epic_id:
            story_key = typed.group("story_key")
            if (
                typed.group("node_id") == story_key.lower()
                and story_key in valid_story_keys
                and story_key not in hand_typed
            ):
                hand_typed[story_key] = LandedFact(
                    story_key=story_key,
                    commit=commit,
                    kind=LandedKind.RESCUED,
                )
            # No `continue`: the same commit may carry the trailer as well.

        # Rescue grammar: a trailer in the body naming epic, node and story.
        # It must refuse an epic or story the spec does not declare, exactly as
        # an unrecognised subject is refused — a rescue may never mark an unbuilt
        # story landed (107 FR-015, trap 13). The node id must be the story key
        # lowercased (the deriver's minting invariant), so a trailer whose node
        # does not match its story is malformed and ignored, never credited. Only
        # the FIRST trailer match of a body is considered, so a later body line
        # cannot shadow a declared one or be shadowed by scan order.
        rescue = _rescue_trailer_match(body)
        if rescue is not None and rescue.group("epic_id") == epic_id:
            story_key = rescue.group("story_key")
            node_id = rescue.group("node_id")
            if (
                node_id == story_key.lower()
                and story_key in valid_story_keys
                and story_key not in observed
            ):
                observed[story_key] = LandedFact(
                    story_key=story_key,
                    commit=commit,
                    kind=LandedKind.RESCUED,
                )
            continue

    for story_key, fact in hand_typed.items():
        observed.setdefault(story_key, fact)

    # Attestation fallback is per story, not per spec: gap-fill only stories that
    # did not have a reachable attributed, historical or rescued commit. The
    # attesting commit is the one that introduced the frontmatter `state: landed`.
    frontmatter = _frontmatter_at(repo_path, head, spec_dir)
    if frontmatter.get("state") == "landed":
        attesting = _attesting_commit(repo_path, head, spec_dir)
        external_completion = frontmatter.get("external_completion")
        if external_completion is True:
            external_completion = True
        elif external_completion in (False, None):
            external_completion = None
        elif isinstance(external_completion, list):
            external_completion = list(external_completion)
        else:
            external_completion = None
        if attesting is not None:
            for story_key in story_keys:
                if story_key not in observed:
                    story_external = external_completion
                    if isinstance(external_completion, list):
                        story_external = story_key in external_completion
                    observed[story_key] = LandedFact(
                        story_key=story_key,
                        commit=attesting,
                        kind=LandedKind.ATTESTED,
                        external_completion=story_external,
                    )

    return observed


class IncompleteHistoryError(WorktreeError):
    """This clone's history stops partway, so it cannot say what has landed.

    In a shallow clone the boundary commit has no visible parent, which reads
    exactly like a repository's first commit: every attested story would be
    credited to the boundary, and every landing behind it would be missing.
    Either answer is a wrong baseline for whoever derives from it, so the read
    refuses, and the message carries the remedy.
    """


class SpecNotOnLandingBranch(WorktreeError):
    """The landing branch, as it reads right now, does not hold this spec.

    Said in those words because git's own ("exists on disk, but not in <sha>")
    reads as a corrupt spec, and the spec is fine: either the branch was read a
    moment too early, or nobody pushed the spec to it. It is a refusal rather
    than an empty answer because the second case must not dispatch, and it is a
    type because one caller can do better than report it: the roadmap reads
    again (see `roadmap_activities._baseline_once_the_spec_arrives`).
    """


class SpecTextNotOnLandingBranch(SpecNotOnLandingBranch):
    """The landing branch holds this spec, and not this text of a landed story.

    The same two causes and the same remedy as its parent, so it is one: the
    branch was read too early, or this copy of the spec is not the branch's.
    """


def incomplete_history(repo: str | Path) -> str | None:
    """Why this clone cannot answer what landed, or None when it can.

    True of any shallow clone, one deep enough to hold every landing included:
    from inside it nothing says that it is deep enough.
    """
    if _git(Path(repo), "rev-parse", "--is-shallow-repository").strip() != "true":
        return None
    return (
        f"{repo} is a shallow clone, so its landing history is incomplete and "
        "cannot say which stories have landed; run `git fetch --unshallow` in it"
    )


def _resolve_default_head(repo: Path, default_branch: str, *, fetch: bool = True) -> str:
    """The current default-branch head, fetched if a remote exists.

    Mirrors `capture_base_ref`: a clone's own HEAD is stale exactly when a
    landing just happened, so resolve against `origin/<default_branch>` after a
    fetch, falling back to local HEAD only for remote-less repos.

    With `fetch=False` the remote-tracking ref is still preferred — it is the
    closest thing to the landing branch a clone holds — but it is read as it
    stands, and a clone that has never fetched it falls back to the local
    branch rather than refusing. See `landed_facts` for who is entitled to that
    and why.
    """
    candidates: list[str] = []
    if _has_remote(repo, "origin"):
        if fetch:
            _git(repo, "fetch", "--quiet", "origin")
        candidates.append(f"origin/{default_branch}")
        if not fetch:
            candidates.append(default_branch)
    else:
        candidates.append(default_branch)
    last: WorktreeError | None = None
    for ref in candidates:
        try:
            return _git(repo, "rev-parse", ref).strip()
        except WorktreeError as exc:
            last = exc
    raise WorktreeError(
        f"cannot resolve default branch '{default_branch}' in {repo}: {last}"
    ) from last


def _git_log_subjects(repo: Path, head: str) -> list[tuple[str, str, str]]:
    """All commits reachable from `head`, each as (sha, subject, body).

    Widened from subjects to bodies using a record separator (107 FR-016): a
    NUL (`-z`) separates records and a unit separator (`%x1f`) separates the hash
    from the rest, so the body is the whole remainder — subject on its first
    line, message body below it. Because the separator is a byte git guarantees
    never appears in a message, a multi-line body parses without any body line
    being read as a subject and without any subject being truncated by a
    delimiter a body happens to contain (trap 12). Rewriting the split here is
    the change; the caller's matching is unchanged in shape.
    """
    output = _git(
        repo,
        "log",
        "-z",
        "--format=%H" + _LOG_SEP + "%B",
        head,
        "--",
    )
    results: list[tuple[str, str, str]] = []
    for record in output.split(_LOG_RECORD_SEP):
        if not record:
            continue
        commit, sep, rest = record.partition(_LOG_SEP)
        if sep != _LOG_SEP:
            # Defensive: a record with no separator would otherwise be dropped.
            continue
        body = rest
        subject, _, remainder = body.partition("\n")
        results.append((commit, subject, remainder))
    return results


def _rescue_trailer_match(body: str):
    """The first `_RESCUE_TRAILER_RE` match in `body`, or None.

    The body is the commit's full message below the subject. Only the first
    trailer line that matches is returned, so scan order cannot shadow a
    declared rescue with a later one — and a body with no trailer returns None,
    which the caller treats exactly as an unrecognised subject.
    """
    for line in body.splitlines():
        match = _RESCUE_TRAILER_RE.match(line.strip())
        if match is not None:
            return match
    return None


def _frontmatter_at(repo: Path, rev: str, spec_dir: str) -> dict:
    """The parsed YAML frontmatter of the spec at `rev`, or {} if absent."""
    text = _spec_text_at(repo, rev, spec_dir)
    if text is None:
        return {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            yaml_text = "\n".join(lines[1:index])
            try:
                loaded = yaml.safe_load(yaml_text)
            except yaml.YAMLError:
                return {}
            if isinstance(loaded, dict):
                return loaded
            return {}
    return {}


def _attesting_commit(repo: Path, head: str, spec_dir: str) -> str | None:
    """The commit that introduced the spec's `state: landed` attestation.

    The attesting commit is the one whose own spec file first carries the
    attestation and whose parent (if any) does not. Walking history newest-first
    would return the most recent commit whose file still says `landed`, which is
    wrong: any later edit that preserves `state: landed` is not a new attestation.
    Returns None if no commit introduces the attestation.
    """
    for commit, _subject, _body in _git_log_subjects(repo, head):
        frontmatter = _frontmatter_at(repo, commit, spec_dir)
        if frontmatter.get("state") != "landed":
            continue
        try:
            parent = _git(repo, "rev-parse", f"{commit}^").strip()
        except WorktreeError:
            # Root commit: it is the introduction if it attests.
            return commit
        parent_frontmatter = _frontmatter_at(repo, parent, spec_dir)
        if parent_frontmatter.get("state") != "landed":
            return commit
    return None


def _requirements(spec_text: str) -> list:
    """`parse_spec`, answering nothing for a spec it cannot parse."""
    try:
        return parse_spec(spec_text)
    except Exception:
        return []


def _story_keys(requirements: Sequence) -> list[str]:
    """Story requirement keys in file order."""
    return [
        requirement.key
        for requirement in requirements
        if getattr(requirement, "kind", None) is RequirementKind.STORY
    ]


# --- a landing made by hand ---------------------------------------------------

#: A title a person typed: the landing subject, and then something more. Two
#: shapes only: ` - <text>`, which is what `rescue_title` below renders, and
#: parentheticals, which is how operators have annotated a landing by hand. Any
#: other words after the story key ("US1 criteria fix") are a change *about* the
#: story, not its landing, and stay unattributed (107 FR-015). The shape is all
#: that is read, so both are reserved for landings: "US1 - criteria fix" is one.
#:
#: It is weaker evidence than the three grammars at the top, so it only fills a
#: story none of them found: see `landed_facts`.
_HAND_TYPED_LANDING_RE = re.compile(
    r"^(?P<epic_id>[^/\s]+)/(?P<node_id>[^:\s]+):\s*(?P<story_key>US\d+)\s+"
    r"(?:-\s+\S.*|\([^()]*\)(?:\s*\([^()]*\))*)\s*$"
)


def rescue_title(*, epic_id: str, story_key: str, story_title: str | None = None) -> str:
    """The pull request title a landing made by hand must carry.

    It names the story key first, so the title attributes the landing by itself:
    the trailer rides in a commit body, and a squash merge decides what of that
    is kept. With a story title it is parsed by `_HAND_TYPED_LANDING_RE`; without
    one it is the queue's own subject, which `_LANDING_RE` reads.
    """
    subject = f"{epic_id}/{story_key.lower()}: {story_key}"
    return f"{subject} - {story_title}" if story_title else subject


def rescue_recipe(
    *, epic_id: str, story_key: str, story_title: str | None = None
) -> tuple[str, ...]:
    """How to land one story by hand so that `landed_facts` can see it, as lines.

    Either line is enough on its own. Both are given because they fail
    differently: a title gets edited, and a commit body gets dropped.
    """
    trailer = rescue_trailer(
        epic_id=epic_id, node_id=story_key.lower(), story_key=story_key
    )
    return (
        f"title:   {rescue_title(epic_id=epic_id, story_key=story_key, story_title=story_title)}",
        f"trailer: {trailer}",
        "Put the trailer in a commit message on the branch: a squash merge can "
        "drop the pull request's description.",
    )


def hand_landing_lines(*, epic_id: str, node_id: str) -> tuple[str, ...]:
    """The recipe, said to an operator who holds a node's branch and not its spec.

    `ergane spec landed` prints the recipe once a landing has been looked for and
    missed. These lines go where the operator is *before* landing the branch: a
    landing's escalation page, the epic's own account of a landing that died, and
    the external-completion verb. Those know the node and not the story's title,
    so the title is the bare subject, which is the queue's own.

    Empty for a node id that is not a story's, which no landing can be read for.
    """
    story_key = node_id.upper()
    if re.fullmatch(r"US\d+", story_key) is None:
        return ()
    return (
        "To land this branch by hand instead, open a PR with:",
        *(f"  {line}" for line in rescue_recipe(epic_id=epic_id, story_key=story_key)),
    )


# --- fingerprints ------------------------------------------------------------


@dataclass(frozen=True)
class StoryFingerprint(Fingerprint):
    """A fingerprint with per-component digests, so a reader can say what changed."""

    components: dict[str, str] = field(default_factory=dict)


#: Each component of a fingerprint, in the words an author would use for it.
COMPONENT_NAMES: Mapping[str, str] = {
    "scenarios": "title or scenarios",
    "fr_bodies": "requirements",
    "declaration": "work-graph declaration",
}


def fingerprint(
    repo: str | Path,
    rev: str,
    spec_dir: str,
    story_key: str,
) -> StoryFingerprint:
    """Structural fingerprint of one story at an exact revision.

    Reads `git show <rev>:specs/<dir>/spec.md`. The result is pure against that
    revision's content; any working-tree edit is invisible. When the spec file
    is absent at the revision, returns a sentinel whose ``digest`` is ``None``
    so the caller can treat the fact as having no baseline (US1 FR-001).  Other
    git failures still raise `WorktreeError`.
    """
    text = _spec_text_at(Path(repo), rev, spec_dir)
    if text is None:
        return StoryFingerprint(story_key=story_key, revision=rev, digest=None)
    return fingerprint_for(text, story_key, revision=rev)


def fingerprint_for(
    spec_text: str, story_key: str, *, revision: str = "current"
) -> StoryFingerprint:
    """Structural fingerprint of one story in a spec text already in hand.

    The one place a digest is computed, so a story read from git and the same
    story read from disk cannot come to differ by how they were read.
    """
    scenarios, fr_bodies, declaration = _story_parts(spec_text, story_key)
    parts = {
        "scenarios": scenarios,
        "fr_bodies": fr_bodies,
        "declaration": declaration,
    }
    return StoryFingerprint(
        story_key=story_key,
        revision=revision,
        digest=_structural_digest({"story_key": story_key, **parts}),
        components={
            name: _structural_digest({"value": part}) for name, part in parts.items()
        },
    )


def changed_components(current: Fingerprint, pinned: Fingerprint) -> list[str]:
    """Which parts of a story differ, as keys of `COMPONENT_NAMES`.

    Empty when either side carries no components, which a caller must not read as
    "nothing changed": the digests answer that.
    """
    if not isinstance(current, StoryFingerprint) or not current.components:
        return []
    if not isinstance(pinned, StoryFingerprint) or not pinned.components:
        return []
    return [
        name
        for name in COMPONENT_NAMES
        if pinned.components.get(name) != current.components.get(name)
    ]


def refuse_text_the_branch_lacks(
    repo: str | Path,
    spec_dir: str,
    spec_text: str,
    pinned: Mapping[str, Fingerprint],
    *,
    default_branch: str,
) -> None:
    """Refuse a delta that would reopen landed work over text only this copy has.

    `pinned` is each landed story's fingerprint at its landing commit. A story
    reopens when the text in hand differs from that. When the landing branch
    holds the same text of it, the amendment is real and the story reopens as it
    always has. When it does not, the difference belongs to this copy alone: an
    edit nobody pushed, or a checkout that is behind. The digests cannot tell
    those apart, so the sentence covers both. Building from either is refused at
    dispatch, which wants the base to hold these very bytes, so refusing here
    costs nothing but the wasted epic.

    `spec_text` must compile, so the caller derives from it first: a story of a
    text that does not is the deriver's to refuse, by name. The branch's text has
    been through no such check, and one that does not parse holds no story of
    this one. A story `spec_text` does not declare is left to the delta's own
    identity guard.

    Reads the branch without fetching: `landed_facts` has just done so.
    """
    reopened = {
        story_key: current
        for story_key, landed in sorted(pinned.items())
        if landed.digest is not None
        and _declaration_text(spec_text, story_key) is not None
        and (current := fingerprint_for(spec_text, story_key).digest) != landed.digest
    }
    if not reopened:
        return
    head = _resolve_default_head(Path(repo), default_branch, fetch=False)
    try:
        held = {
            story_key: fingerprint(repo, head, spec_dir, story_key).digest
            for story_key in reopened
        }
    except CriteriaParseError:
        held = {}
    only_here = [
        story_key
        for story_key, current in reopened.items()
        if held.get(story_key) != current
    ]
    if not only_here:
        return
    stories = ", ".join(
        f"{story_key} (landed at {pinned[story_key].revision[:12]})"
        for story_key in only_here
    )
    raise SpecTextNotOnLandingBranch(
        f"this copy of specs/{spec_dir}/spec.md differs from {default_branch} on "
        f"{stories}, so a delta would build landed work again, from text that "
        f"dispatch refuses because {default_branch} does not hold it. If this "
        f"checkout is behind {default_branch}, update it. If the edit is new, land "
        f"it on {default_branch} and derive again, but that builds each story named "
        "here again on a base that already holds its work; for work that is new, "
        "restore the landed text and write a new story"
    )


def _story_parts(
    spec_text: str, story_key: str
) -> tuple[list[str], dict[str, str], str | None]:
    """The three fingerprint components for a story.

    Returns (scenario raw texts, FR-key -> body, declaration YAML text).
    The story title is part of the fingerprint too: a renumbered story can keep
    the scenarios and declaration of another while changing only the title,
    and identity guard must detect that.
    """
    requirements = parse_spec(spec_text)
    story = None
    functional: dict[str, str] = {}
    for requirement in requirements:
        if requirement.kind is RequirementKind.FUNCTIONAL:
            functional[requirement.key] = _normalize(requirement.body)
        if requirement.key == story_key:
            story = requirement

    scenarios: list[str] = []
    title = ""
    if story is not None:
        title = _normalize(story.title)
        scenarios = [
            _normalize(scenario.raw_text) for scenario in story.scenarios
        ]

    declaration = _declaration_text(spec_text, story_key)

    implements: list[str] = []
    if declaration is not None:
        block = _work_graph_block(spec_text)
        if isinstance(block, dict):
            body = block.get(story_key)
            if isinstance(body, dict):
                implements = body.get("implements", [])

    try:
        implemented_bodies = {
            key: body for key, body in functional.items() if key in implements
        }
    except TypeError as error:
        raise CriteriaParseError(
            story_key, f"its 'implements' must be a list of ids, got {implements!r}"
        ) from error
    return [title, *scenarios], implemented_bodies, declaration


def _declaration_text(spec_text: str, story_key: str) -> str | None:
    """The raw YAML text of one story's work-graph declaration, if present.

    The `persona` key is operational routing metadata, not judgeable story
    content.  A change to which persona builds a landed story must not reopen
    it, so persona is stripped before the declaration text enters the
    fingerprint (US1-S7, trap 16).

    A body that is not a mapping raises `CriteriaParseError`, like any other text
    that cannot be read: the deriver refuses one, and a landing commit's text or
    the branch's is read here without having been through it.
    """
    try:
        block = _work_graph_block(spec_text)
    except Exception:
        return None
    if not isinstance(block, dict):
        return None
    body = block.get(story_key)
    if body is None:
        return None
    if not isinstance(body, dict):
        raise CriteriaParseError(
            story_key,
            f"its work-graph declaration must be a mapping, got {type(body).__name__}",
        )
    # Routing is not part of what the story means; keep it out of the digest.
    filtered = {key: value for key, value in body.items() if key != "persona"}
    try:
        return yaml.safe_dump({story_key: filtered}, sort_keys=True, default_flow_style=False)
    except yaml.YAMLError:
        return str(filtered)


def _work_graph_block(spec_text: str) -> dict | None:
    """The parsed YAML mapping inside the `## Work Graph` section."""
    lines = spec_text.splitlines()
    in_code = mask_fences(lines)
    for index, line in enumerate(lines):
        if in_code[index]:
            continue
        header = HEADER_RE.match(line)
        if header is None or len(header.group(1)) != 2:
            continue
        if header.group(2).strip() != "Work Graph":
            continue
        end = section_end(lines, in_code, index, level=2)
        blocks = list(_fenced_blocks(lines, in_code, index + 1, end))
        if len(blocks) != 1:
            return None
        try:
            loaded = yaml.safe_load("\n".join(blocks[0]))
        except yaml.YAMLError:
            return None
        if isinstance(loaded, dict):
            return loaded
        return None
    return None


def _fenced_blocks(
    lines: Sequence[str], in_code: Sequence[bool], start: int, end: int
) -> list[list[str]]:
    """Fence-masked block runs, identical to the criteria/derive scanners."""
    blocks: list[list[str]] = []
    index = start
    while index < end:
        if not in_code[index]:
            index += 1
            continue
        run = index
        while run < end and in_code[run]:
            run += 1
        blocks.append(list(lines[index + 1 : max(index + 1, run - 1)]))
        index = run
    return blocks


def _structural_digest(payload: dict) -> str:
    """A stable, whitespace-tolerant hash of the fingerprint components."""
    text = _normalize(_serialize(payload))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _serialize(value: object) -> str:
    """JSON-ish canonical text: lists and dicts rendered deterministically."""
    if isinstance(value, dict):
        items = sorted(value.items())
        return "{" + ", ".join(f"{_serialize(k)}: {_serialize(v)}" for k, v in items) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(_serialize(v) for v in value) + "]"
    if isinstance(value, str):
        return value
    return str(value)


def _normalize(text: str) -> str:
    """Collapse whitespace without changing the words or their order."""
    return " ".join(text.split())


# --- git helpers -------------------------------------------------------------


def _spec_text_at(repo: Path, rev: str, spec_dir: str) -> str | None:
    """The spec file's text at `rev`, or None if the file is absent there.

    Whether a refused `git show` meant "no such file at this revision" is asked
    of git's tree listing, never read out of the sentence it printed: that
    wording is git's own and moves between releases (D-098). `ls-tree` exits 0
    with nothing to say about an absent path, and refuses a revision it cannot
    read, so an unreachable commit still raises rather than passing for a spec
    with no baseline. It is asked only after a refusal, because the attestation
    walk reads one revision per commit and the ordinary read is a hit.
    """
    path = f"specs/{spec_dir}/spec.md"
    try:
        return _git(repo, "show", f"{rev}:{path}")
    except WorktreeError:
        if not _git(repo, "ls-tree", "--full-tree", "--name-only", "-z", rev, "--", path):
            return None  # absent at this revision (US1 FR-001)
        raise

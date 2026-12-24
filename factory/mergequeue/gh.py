"""`GhClient`: the one place this component spawns `gh` (plan.md § US1).

The merge-queue component talks to GitHub through this client and only through
it. `gh` runs against the target clone — `cwd` is the clone, never a worktree
(FR-001) — with the scrubbed environment a gate gets and, unlike a gate, the
forge's own token when the worker holds one (`forge_env`). No other credential of
the factory reaches the subprocess (constitution V).

The command surface is exactly the plan's table:

| operation | command |
|---|---|
| find existing PR | `gh pr list --head <branch> --state open --limit <n> --json number,url,isCrossRepository,baseRefName` |
| open PR | `gh pr create --base <default> --head <branch> --title <t> --body-file <f>` |
| enqueue | `gh pr merge <n> --auto --match-head-commit <sha>` |
| poll | `gh pr view <n> --json state,isDraft,mergedAt,mergeCommit,closedAt,mergeStateStatus,autoMergeRequest,statusCheckRollup` |
| withdraw, armed | `gh pr merge <n> --disable-auto` |
| withdraw, queued | `gh api graphql` with the `dequeuePullRequest` mutation |

Two structural guards hold here, and the tests assert them against the module
source so a future edit cannot silently widen the surface:

- **The only merge invocation is the queue's** (FR-002). `enqueue_pr` issues
  `gh pr merge --auto`; `disable_auto_merge` issues `--disable-auto`,
  which takes back an armed request and does nothing to a queued one.
  There is no direct-merge form anywhere in this module.
- **No path ever asks a landing command to take the branch with it** (FR-008).
  The branch is the queue's to land; the node's cleanup never deletes it. `gh`'s
  delete-branch flag is what would, so that flag must never appear in the
  commands this module builds — the structural guard greps for the literal, and
  this file may not spell it even in prose.

  069-US3 added the one act that removes a ref, and it is deliberately none of
  the above: `remove_ref` addresses `refs/heads/factory/<epic>/<node>` by name,
  on the reset path, after the epic is terminated (`ergane build reset` refuses
  while the workflow is running) and after `create_ref` has put the tip beyond
  reach of loss. It is not a flag riding along with a landing, which is the
  thing the guard exists to keep out.

Failures are classified into a small taxonomy rather than raised as generic
crashes, so an activity can catch them and return the refusal as data — an
enqueue rejected because the queue was disabled mid-flight is a queue rejection
routed to escalation (spec edge case), not a workflow failure.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Callable, Protocol, Sequence

from factory.git_safety import safe_git_env
from factory.mergequeue.models import CheckFailure, PrSnapshot, QueueEvent, _EXECUTION_CONCLUSIONS
from factory.verify.gates import scrubbed_env

#: Failure taxonomy (plan.md § US1). A `GhError` carries one of these as `kind`.
GH_AUTH = "GH_AUTH"
GH_NOT_FOUND = "GH_NOT_FOUND"
GH_REFUSED = "GH_REFUSED"
GH_UNAVAILABLE = "GH_UNAVAILABLE"
#: The merge was refused, and the PR's head is not the commit it was asked for.
GH_HEAD_DIFFERS = "GH_HEAD_DIFFERS"

#: What tells the factory's own PR from another on a branch of the same name.
_LOOKUP_FIELDS = "number,url,isCrossRepository,baseRefName"

#: How many PRs of one head the lookup reads. They are filtered here, after `gh`
#: has listed them newest first, and its own limit is 30: a stranger's could fill
#: that and hide the factory's.
_LOOKUP_LIMIT = 1000

#: The `gh pr view` field set that `poll_landing` needs — exactly the classifier's
#: inputs, nothing wider. `baseRefOid` is 069-US1's: the base commit GitHub holds
#: for this PR. GitHub refreshes it only when the PR's own head moves, so it does
#: *not* say that a sibling landed while the PR waited; `_QUEUE_PR_QUERY` reads
#: the branch's head for that, and this value stands in when the forge reports no
#: branch.
_VIEW_FIELDS = (
    "state,isDraft,mergedAt,mergeCommit,closedAt,mergeStateStatus,autoMergeRequest,"
    "statusCheckRollup,baseRefOid"
)

# gh pr view's exported rollup omits isRequired. Ask the same forge for a fresh
# complete observation only when an execution conclusion needs that fact. The
# owner/repo placeholders resolve from this client's declared target clone.
_REQUIRED_PR_QUERY = """query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      state isDraft mergedAt closedAt mergeStateStatus baseRefOid
      autoMergeRequest { enabledAt }
      mergeCommit { oid }
      commits(last: 1) { nodes { commit {
        statusCheckRollup { contexts(first: 100) {
          nodes {
            __typename
            ... on CheckRun { name conclusion isRequired(pullRequestNumber: $number) }
            ... on StatusContext { context state isRequired(pullRequestNumber: $number) }
          }
          pageInfo { hasNextPage }
        } }
      } } }
    }
  }
}"""

# What `gh pr view` cannot say about a waiting landing: whether the queue still
# holds it, why it was removed, and where the base branch is now. `baseRef.target`
# is the branch's head at this read; `baseRefOid` above is not.
_QUEUE_PR_QUERY = """query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      baseRef { target { oid } }
      isInMergeQueue
      mergeQueueEntry { state }
      timelineItems(last: 20, itemTypes: [REMOVED_FROM_MERGE_QUEUE_EVENT, AUTO_MERGE_DISABLED_EVENT]) {
        nodes {
          __typename
          ... on RemovedFromMergeQueueEvent { createdAt reason }
          ... on AutoMergeDisabledEvent { createdAt reason reasonCode }
        }
      }
    }
  }
}"""

# How a pull request is currently held for merging, and the id a mutation needs.
_HELD_PR_QUERY = """query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) { id state isInMergeQueue autoMergeRequest { enabledAt } }
  }
}"""

_DEQUEUE_PR_MUTATION = """mutation($id: ID!) {
  dequeuePullRequest(input: {id: $id}) { clientMutationId }
}"""

# The commit the merge queue was testing when it last removed a pull request. The
# additions are listed beside the removals so that a pull request put back in the
# queue, whose next removal has not been published, is not read as the last one's.
_REJECTED_BUILD_QUERY = """query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      timelineItems(last: 20, itemTypes: [ADDED_TO_MERGE_QUEUE_EVENT, REMOVED_FROM_MERGE_QUEUE_EVENT]) {
        nodes {
          ... on AddedToMergeQueueEvent { createdAt }
          ... on RemovedFromMergeQueueEvent { createdAt beforeCommit { oid } }
        }
      }
    }
  }
}"""

# The files of one folder on one branch, contents included, in one read. `object`
# is null when the branch or the folder is not there.
_FOLDER_QUERY = """query($owner: String!, $name: String!, $tree: String!) {
  repository(owner: $owner, name: $name) {
    object(expression: $tree) {
      ... on Tree { entries { name object { ... on Blob { text } } } }
    }
  }
}"""

#: The `_VIEW_FIELDS` entries this factory knowingly sends ahead of the oldest
#: `gh` still in the wild — the ones a sufficiently old binary will not declare.
#: `baseRefOid` reached `gh pr view` well after the rest of the set, so a host
#: whose `gh` predates it is behind this tree rather than in conflict with it.
#:
#: This is deliberately **not** a second copy of the field set (078 trap 5) and
#: deliberately **not** a `gh` version number. It is the strictly smaller set of
#: fields whose absence from a host's `gh` is a fact about that host, and
#: `tests/test_gh_argv_contract.py` both holds it to being a subset of
#: `_VIEW_FIELDS` and refuses to excuse anything outside it: a field named here
#: degrades explicitly when the local `gh` lacks it, and a field *not* named
#: here — a typo, a rename, an invention — fails the suite on every host. Adding
#: a name here is therefore a claim that the field is real and merely new, and
#: it is the only way to make the check tolerate its absence.
_VERSION_SENSITIVE_VIEW_FIELDS = frozenset({"baseRefOid"})

#: How long one `gh` command may run. `gh` sets no limit of its own, and a call
#: that never returns holds its caller's thread for good. Well inside the two
#: minutes the workflow allows a landing activity, so the refusal still has
#: somebody waiting for it.
GH_TIMEOUT_S = 60

#: The same limit for `gh run download`, the one command that moves files rather
#: than answers a question. Its caller allows ten minutes.
GH_DOWNLOAD_TIMEOUT_S = 300

#: What `gh` prints when a request got no answer: a 5xx from the server, the
#: GraphQL endpoint's own form of one, or a connection that failed or was closed
#: before the reply. `gh` states no such difference in its exit status, so this
#: reads its text, and it decides one thing only: whether a read may be asked
#: again. Text it does not recognise is a refusal, believed at once. No word here
#: stands alone where a repository's name could supply it: `gh` quotes that too.
_NO_ANSWER_RE = re.compile(
    r"\bHTTP 5\d\d\b|Something went wrong while executing your query"
    r"|error connecting to|\b(?:dial|read|write) tcp\b|no such host"
    r"|connection re(?:fused|set)|TLS handshake|timed out|i/o timeout"
    r"|timeout awaiting|Client\.Timeout|context deadline|unexpected EOF|: EOF$"
    r"|http2: (?:client connection lost|server sent GOAWAY)|stream error: stream ID",
    re.IGNORECASE | re.MULTILINE,
)

#: What `gh` prints when GitHub says that a thing is not there, and that a
#: credential is no good. The status is read with its `HTTP`, because the digits
#: alone also turn up in a port, a pull request's number and a commit's hash.
_NOT_FOUND_RE = re.compile(r"\bHTTP 404\b|not found", re.IGNORECASE)
_UNAUTHORIZED_RE = re.compile(r"\bHTTP 401\b", re.IGNORECASE)

#: `gh help exit-codes`: the command requires authentication. Its words cannot
#: tell: it also says `gh auth login` for a remote on a host it does not know.
_GH_EXIT_NEEDS_LOGIN = 4

#: What `gh` prints when the refusal it reports is GitHub's own. Like the pattern
#: above it decides one thing only, and text it does not recognise changes nothing.
_FROM_GITHUB_RE = re.compile(r"\bHTTP \d{3}\b|\bGraphQL: ")

#: How much of a refused command's stderr is kept for the escalation to quote.
_STDERR_TAIL_LIMIT = 2048

#: The names `gh` reads a github.com token from. `GH_HOST` and `GH_REPO` are not
#: here: they carry no credential, and they would point the call somewhere else.
_FORGE_TOKENS = ("GH_TOKEN", "GITHUB_TOKEN")


def forge_env() -> dict[str, str]:
    """The environment for the factory's own forge calls: a gate's, plus its login.

    `scrubbed_env` keeps every credential from a command the target repository
    wrote. These calls are the factory's, and without a token `gh` has only the
    login stored on the machine, which a container does not have. A name exported
    empty is left out, as `scrubbed_env` does, so it cannot hide a stored login.
    """
    tokens = {name: os.environ[name] for name in _FORGE_TOKENS if os.environ.get(name)}
    return scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | tokens


#: US2: how much of one failing check's log tail is quoted in the recovery prompt.
#: pytest and most CI tools print the failure summary last, so the tail is the
#: useful part; this bound keeps one oversized check from blowing the context.
_FAILED_LOG_PER_CHECK_LIMIT = 4096

#: US2: how much log tail is quoted across all failing checks combined.
_FAILED_LOG_TOTAL_LIMIT = 8192


class GhError(RuntimeError):
    """A classified `gh` failure — data an activity can return, not a crash.

    `kind` is one of the taxonomy constants; `stderr_tail` is the last of what
    `gh` printed, so `GH_REFUSED` is actionable without re-running the command.
    `unanswered` is true when the request reached no answer at all (an outage, a
    broken connection, a command that ran out of time), which says nothing about
    what was asked. It is beside `kind` rather than one of its values because it
    cuts across them: a `gh` that is not installed is `GH_UNAVAILABLE` and will
    not be there on a second try either.
    """

    def __init__(
        self, kind: str, message: str, stderr_tail: str = "", *, unanswered: bool = False
    ) -> None:
        super().__init__(message)
        self.kind = kind
        self.stderr_tail = stderr_tail
        self.unanswered = unanswered


@dataclass(frozen=True)
class PrRef:
    """A PR's identity as `gh pr list --json` reports it."""

    number: int
    url: str


@dataclass(frozen=True)
class CreatedPr:
    """A PR's identity as `gh pr create --json` reports it."""

    number: int
    url: str


@dataclass(frozen=True)
class PrCheckEntry:
    """US1: one row from `gh pr view --json statusCheckRollup`."""

    name: str
    state: str
    link: str


#: The runner seam: a callable `(argv: list[str], cwd: str) -> GhRunResult`.
#: The real `GhClient` uses `GhRunner` (subprocess); tests inject `FakeGh`.
class GhRunner(Protocol):
    def __call__(self, argv: Sequence[str], cwd: str) -> "GhRunResult": ...


@dataclass(frozen=True)
class GhRunResult:
    """What one `gh` invocation returned: stdout, stderr, and the exit code."""

    stdout: str
    stderr: str
    returncode: int


@dataclass(frozen=True)
class _Completed:
    """The minimal subprocess-completion shape the taxonomy reads."""

    stdout: str
    stderr: str
    returncode: int


class GhClient:
    """Runs `gh` against the target clone, parsing and classifying the results.

    `runner` is injectable so tests can script `gh` without a network; it
    defaults to a subprocess runner that spawns the real `gh` binary.
    """

    def __init__(
        self,
        *,
        repo: str,
        runner: Callable[..., Any] | None = None,
    ) -> None:
        self._repo = repo
        self._runner = runner if runner is not None else self._subprocess_runner

    @property
    def clone(self) -> str:
        """The clone every command runs in, for a report that has to name it."""
        return self._repo

    # --- the command surface -------------------------------------------------

    def find_existing_pr(self, head: str, *, base: str | None = None) -> PrRef | None:
        """The factory's open PR for `head`, if any — idempotency: reuse before create.

        `--head` matches the branch's name and nothing else, so on a repository
        anyone can fork it also lists a stranger's PR from a branch they gave the
        same name. The factory pushes its branches to the target itself, so a PR
        is its own only where GitHub says outright that the head is not in another
        repository. With `base`, one offered to a different branch is passed over
        too: GitHub allows one open PR for each pair, so a new one can be opened.
        """
        payload = self._run_json("pr", "list", "--head", head, "--state", "open",
                                 "--limit", str(_LOOKUP_LIMIT), "--json", _LOOKUP_FIELDS)
        for entry in payload:
            if not isinstance(entry, dict) or entry.get("isCrossRepository") is not False:
                continue
            if base is not None and entry.get("baseRefName") != base:
                continue
            number = entry.get("number")
            url = entry.get("url")
            if number is None or url is None:
                continue
            return PrRef(number=int(number), url=str(url))
        return None

    def create_pr(
        self,
        *,
        base: str,
        head: str,
        title: str,
        body_file: str,
    ) -> CreatedPr:
        """Open a ready (never draft) PR; the body is passed via file (plan.md).

        `gh pr create` prints the created PR's URL on stdout, not JSON, so the
        number is derived from that URL. A follow-up `find_existing_pr(head)` is
        avoided here: it is a second network round-trip and a second chance to
        fail, and the URL `gh` prints is the authoritative answer (FR-008).
        """
        result = self._run(
            "pr", "create",
            "--base", base,
            "--head", head,
            "--title", title,
            "--body-file", body_file,
        )
        url = result.stdout.strip()
        number = _pr_number_from_url(url)
        if number is None:
            raise GhError(
                GH_REFUSED,
                f"gh pr create printed an unrecognised URL: {url!r}",
                _tail(result.stderr),
            )
        return CreatedPr(number=number, url=url)

    def enqueue_pr(
        self, pr_number: int, *, merge_method: str, head_sha: str | None = None
    ) -> None:
        """Enqueue the PR through GitHub's merge queue (FR-002).

        This is the factory's *only* merge invocation — `--auto`, never a direct
        merge. No strategy flag rides along: a branch governed by a merge-queue
        ruleset owns its merge method (ours declares SQUASH), and gh refuses
        the flag outright — "The merge strategy for <branch> is set by the
        merge queue", proved live 2026-08-07 by the queue canary. The
        `merge_method` from `LandingConfig` stays as the operator's declared
        intent, which must match the queue's own configuration.

        `head_sha` is the commit the factory pushed. GitHub then refuses a PR that
        holds any other, and the refusal is raised as `GH_HEAD_DIFFERS`, naming both.
        """
        pinned = ("--match-head-commit", head_sha) if head_sha else ()
        try:
            self._run("pr", "merge", str(pr_number), "--auto", *pinned)
        except GhError as error:
            if head_sha and not error.unanswered:
                self._raise_if_head_differs(pr_number, head_sha, error)
            raise

    def _raise_if_head_differs(
        self, pr_number: int, head_sha: str, refused: GhError
    ) -> None:
        """Ask what the PR holds, rather than read it out of `gh`'s wording."""
        try:
            payload = self._run_json("pr", "view", str(pr_number), "--json", "headRefOid")
        except GhError:
            return
        held = payload.get("headRefOid") if isinstance(payload, dict) else None
        if not held or held == head_sha:
            return
        said = (
            f"PR #{pr_number} holds commit {held}, not {head_sha}, the commit the "
            "factory pushed, so the factory did not ask for its merge. If the other "
            "commit is meant to land, ask for the merge by hand. "
            f"gh said: {refused.stderr_tail}"
        )
        raise GhError(GH_HEAD_DIFFERS, said, said) from refused

    def poll_pr(self, pr_number: int) -> PrSnapshot:
        """Read the PR, resolving requiredness and an absent arm only as needed.

        Two landings need the second reading: one whose arm is gone, which may
        have been ejected, and one with a failed check, whose cause depends on
        where the base branch is now. A pull request that is armed and not
        failing costs one call.
        """
        payload = self._run_json("pr", "view", str(pr_number), "--json", _VIEW_FIELDS)
        rollup = payload.get("statusCheckRollup") or []
        # Terminal PR facts win without a second provider reading, just as
        # they do in classify. Requiredness matters only to an open landing.
        if payload.get("state") == "OPEN" and payload.get("mergedAt") is None and any(
            isinstance(entry, dict) and entry.get("conclusion") in _EXECUTION_CONCLUSIONS
            for entry in rollup
        ):
            payload = self._required_pr_observation(pr_number)
        snapshot = PrSnapshot.from_gh_json(payload, observed_at=_now_utc())
        unarmed = payload.get("autoMergeRequest") is None
        if (payload.get("state") == "OPEN" and payload.get("mergedAt") is None
                and (unarmed or snapshot.failing_required_checks)):
            membership, entry_state, events, base = self._queue_pr_observation(pr_number)
            snapshot = replace(snapshot, base_sha=base or snapshot.base_sha)
            if unarmed:
                # Read only for an absent arm: an armed PR is not in the queue
                # yet, and "not in the queue" is how an ejection is recognised.
                snapshot = replace(snapshot, in_merge_queue=membership,
                                   queue_entry_state=entry_state, queue_removals=events)
        return snapshot

    def _queue_pr_observation(
        self, pr_number: int
    ) -> tuple[bool, str | None, tuple[QueueEvent, ...], str | None]:
        """One queue read: membership, entry state, removals and the base's head.

        Partial or malformed queue evidence is a failed forge read. The base's
        head is `None` when the forge reports no branch, which leaves the caller
        with the base `gh pr view` gave it.
        """
        result = self._run_json(
            "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
            "-F", f"number={pr_number}", "-f", f"query={_QUEUE_PR_QUERY}",
        )
        if not isinstance(result, dict) or result.get("errors"):
            raise GhError(GH_REFUSED, "queue observation: GraphQL error or invalid response")
        try:
            pr = result["data"]["repository"]["pullRequest"]
        except (KeyError, TypeError):
            raise GhError(GH_REFUSED, "queue observation: missing repository/PR reading")
        if pr is None:
            raise GhError(GH_NOT_FOUND, f"queue observation: PR {pr_number} not found")
        try:
            membership = pr["isInMergeQueue"]
            entry = pr["mergeQueueEntry"]
            if type(membership) is not bool:
                raise ValueError("missing queue membership")
            entry_state = None if entry is None else entry["state"]
            if entry is not None and not isinstance(entry_state, str):
                raise ValueError("malformed queue entry")
            nodes = pr["timelineItems"]["nodes"]
            if not isinstance(nodes, list):
                raise ValueError("malformed event list")
            events = []
            for event in nodes:
                kind, at, reason = event["__typename"], event["createdAt"], event["reason"]
                if (kind not in {"RemovedFromMergeQueueEvent", "AutoMergeDisabledEvent"}
                        or not isinstance(at, str) or not isinstance(reason, str)):
                    raise ValueError("malformed queue event")
                if datetime.fromisoformat(at.replace("Z", "+00:00")).tzinfo is None:
                    raise ValueError("queue event has no timezone")
                code = event["reasonCode"] if kind == "AutoMergeDisabledEvent" else None
                if kind == "AutoMergeDisabledEvent" and not isinstance(code, str):
                    raise ValueError("missing auto-merge disable reason code")
                events.append(QueueEvent(kind, at, reason, code))
        except (KeyError, TypeError, ValueError) as error:
            raise GhError(GH_REFUSED, f"queue observation: {error}") from error
        base = ((pr.get("baseRef") or {}).get("target") or {}).get("oid")
        return membership, entry_state, tuple(events), None if base is None else str(base)

    def _required_pr_observation(self, pr_number: int) -> dict[str, Any]:
        """Read requiredness without trusting optional rollup entries or stale joins.

        Partial, missing and provider-error results refuse; a clipped connection
        cannot establish that every mandatory gate was observed. No new forge
        abstraction, retry or acceptance policy is introduced here.
        """
        result = self._run_json(
            "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
            "-F", f"number={pr_number}", "-f", f"query={_REQUIRED_PR_QUERY}",
        )
        if not isinstance(result, dict) or result.get("errors"):
            raise GhError(GH_REFUSED, "required check observation: GraphQL error or invalid response")
        try:
            pr = result["data"]["repository"]["pullRequest"]
        except (KeyError, TypeError):
            raise GhError(GH_REFUSED, "required check observation: missing repository/PR reading")
        if pr is None:
            raise GhError(GH_NOT_FOUND, f"required check observation: PR {pr_number} not found")
        try:
            commits = pr["commits"]["nodes"]
            if len(commits) != 1:
                raise ValueError("missing head commit")
            rollup = commits[0]["commit"]["statusCheckRollup"]
            entries = []
            if rollup is not None:
                connection = rollup["contexts"]
                if connection["pageInfo"]["hasNextPage"] is not False:
                    raise ValueError("incomplete check connection")
                entries = connection["nodes"]
                if not isinstance(entries, list) or any(
                    not isinstance(entry, dict) or type(entry.get("isRequired")) is not bool
                    for entry in entries
                ):
                    raise ValueError("requiredness unavailable")
            if not isinstance(pr.get("state"), str):
                raise ValueError("missing PR state")
        except (KeyError, TypeError, ValueError) as error:
            raise GhError(GH_REFUSED, f"required check observation: {error}") from error
        return {**pr, "statusCheckRollup": entries}

    def withdraw_pr(self, pr_number: int, *, unless_queued: bool = False) -> bool:
        """Stop GitHub from merging this PR, however it is being held (FR-008).

        GitHub holds a merge request in one of two places, and each has its own
        way out. An armed PR is disarmed. A queued one has left auto-merge
        behind: `gh pr merge --disable-auto` exits 0 on it and leaves it in the
        queue, so its exit code proves nothing and the queue entry is removed by
        mutation instead. A PR can join the queue while it is being disarmed,
        which is why that path reads once more.

        A closed, merged or unrequested PR needs nothing. A read or a mutation
        that fails raises: the caller has to know the PR may still merge.

        `unless_queued` only disarms. A PR found in the queue, on either read, is
        left there and `True` says so: taking it out would cost it its place.
        """
        node_id, queued, armed = self._held_pr_observation(pr_number)
        if armed and not queued:
            self.disable_auto_merge(pr_number)
            node_id, queued, _ = self._held_pr_observation(pr_number)
        if queued and not unless_queued:
            self._graphql_reading(
                "dequeue", "-f", f"id={node_id}", "-f", f"query={_DEQUEUE_PR_MUTATION}"
            )
            queued = False
        return queued

    def disable_auto_merge(self, pr_number: int) -> None:
        """Disarm auto-merge. No effect on a queued PR: `withdraw_pr` is the way out."""
        self._run("pr", "merge", str(pr_number), "--disable-auto")

    def _held_pr_observation(self, pr_number: int) -> tuple[str, bool, bool]:
        """The PR's node id, whether it is queued, and whether it is armed."""
        data = self._graphql_reading(
            "withdraw", "-F", "owner={owner}", "-F", "name={repo}",
            "-F", f"number={pr_number}", "-f", f"query={_HELD_PR_QUERY}",
        )
        try:
            pr = data["repository"]["pullRequest"]
            if pr is None:
                raise GhError(GH_NOT_FOUND, f"withdraw: PR {pr_number} not found")
            node_id, state, queued = pr["id"], pr["state"], pr["isInMergeQueue"]
            armed = pr["autoMergeRequest"] is not None
        except (KeyError, TypeError) as error:
            raise GhError(GH_REFUSED, f"withdraw: incomplete PR reading: {error}") from error
        is_open = state == "OPEN"
        return str(node_id), is_open and queued is True, is_open and armed

    def _graphql_reading(self, what: str, *fields: str) -> dict[str, Any]:
        """One GraphQL call's `data`, or a refusal: an error is never a reading."""
        result = self._run_json("api", "graphql", *fields)
        data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(data, dict) or result.get("errors"):
            raise GhError(GH_REFUSED, f"{what}: GraphQL error or invalid response")
        return data

    # --- US2 check-failure evidence (FR-005/006/007) -------------------------

    def pr_checks(self, pr_number: int) -> tuple[PrCheckEntry, ...]:
        """The checks table for a PR: name, state, and run link.

        `gh pr checks` has no `--json` flag, so this reads the same data from
        `gh pr view --json statusCheckRollup`. The rollup mixes CheckRun entries
        (`conclusion`, `detailsUrl`) with legacy StatusContext entries
        (`state`, `targetUrl`); an unrecognised entry is skipped so the rest of
        the batch still returns evidence (FR-005).
        """
        payload = self._run_json(
            "pr", "view", str(pr_number), "--json", "statusCheckRollup"
        )
        rollup = payload.get("statusCheckRollup") if isinstance(payload, dict) else None
        if not isinstance(rollup, list):
            return ()
        entries: list[PrCheckEntry] = []
        for entry in rollup:
            if not isinstance(entry, dict):
                continue
            typename = entry.get("__typename")
            if typename == "CheckRun":
                name = entry.get("name")
                state = entry.get("conclusion")
                link = entry.get("detailsUrl")
            elif typename in ("StatusCheckRollup", "StatusContext"):
                name = entry.get("context")
                state = entry.get("state")
                link = entry.get("targetUrl")
            else:
                continue
            if name is None or state is None or link is None:
                continue
            entries.append(
                PrCheckEntry(
                    name=str(name), state=str(state), link=str(link)
                )
            )
        return tuple(entries)

    def run_failed_log(self, run_id: str) -> str:
        """The failing-step log for one run, bounded to the per-check limit."""
        result = self._run("run", "view", str(run_id), "--log-failed")
        return _failure_tail(result.stdout)

    def job_failed_log(self, job_id: int) -> str:
        """The same log for one job of a run. A run's own log is every failed
        job's in turn, so its tail is only ever the last one's.

        `gh` starts every line with the job's name and the step's, and a step
        without a name of its own is named by its whole command. Both are dropped
        here, because repeating them can fill the limit by itself. `gh` refuses
        this log until the job's whole run has ended.
        """
        result = self._run("run", "view", "--job", str(job_id), "--log-failed")
        return _failure_tail(_LOG_LINE_ORIGIN_RE.sub("", result.stdout))

    def rejected_queue_build(self, pr_number: int) -> str | None:
        """The commit the merge queue was testing when it last removed this PR.

        The queue builds each entry on a commit of its own, and its checks attach
        there and never to the PR's head. The removal event names that commit,
        which is what tells this rejection's build from an earlier one's.
        `None` when the PR's latest queue event is not a removal that names one.
        """
        result = self._run_json(
            "api", "graphql", "-F", "owner={owner}", "-F", "name={repo}",
            "-F", f"number={pr_number}", "-f", f"query={_REJECTED_BUILD_QUERY}",
        )
        try:
            nodes = result["data"]["repository"]["pullRequest"]["timelineItems"]["nodes"]
            latest = max(nodes, key=lambda event: event["createdAt"], default={})
            return (latest.get("beforeCommit") or {}).get("oid")
        except (AttributeError, KeyError, TypeError) as error:
            raise GhError(
                GH_REFUSED, "queue removal: GraphQL error or invalid response"
            ) from error

    # --- 069-US3 reset cleanup (FR-010) --------------------------------------

    def close_pr(self, pr_number: int, *, comment: str) -> None:
        """`gh pr close <n> --comment <text>` — end it, and say what ended it.

        The comment is a parameter rather than a default because the only caller
        is a reset, and an operator who finds a closed PR has to be able to read
        which one closed it. `gh`'s delete-branch flag is not passed and never
        may be (FR-008): the ref is removed by name below, after its tip is
        archived.
        """
        self._run("pr", "close", str(pr_number), "--comment", comment)

    def ref_sha(self, owner_repo: str, ref: str) -> str | None:
        """What `refs/<ref>` points at, or `None` when the repo has no such ref.

        `ref` is spelled the way the git-refs API wants it — `heads/<branch>` —
        so a branch name carrying slashes needs no escaping. A 404 is an answer
        here, not a failure: "the head is already gone" is the state a second
        reset finds.
        """
        try:
            payload = self._run_json("api", f"repos/{owner_repo}/git/ref/{ref}")
        except GhError as error:
            if error.kind == GH_NOT_FOUND:
                return None
            raise
        obj = payload.get("object") if isinstance(payload, dict) else None
        sha = obj.get("sha") if isinstance(obj, dict) else None
        return str(sha) if sha else None

    def create_ref(self, owner_repo: str, ref: str, sha: str) -> None:
        """Point `refs/<ref>` at `sha` for the first time — the archive write."""
        self._run(
            "api", "-X", "POST", f"repos/{owner_repo}/git/refs",
            "-f", f"ref=refs/{ref}", "-f", f"sha={sha}",
        )

    def remove_ref(self, owner_repo: str, ref: str) -> None:
        """Remove `refs/<ref>`. Issued only by reset, only for a node head, and
        only once that head's tip is reachable from an archive ref (FR-010)."""
        self._run("api", "-X", "DELETE", f"repos/{owner_repo}/git/refs/{ref}")

    # --- US3 onboarding (FR-010) ---------------------------------------------

    def repo_view(self) -> dict[str, Any]:
        """The repo's identity, visibility and ownership, as `gh` resolves them.

        `gh repo view` resolves owner/repo from the clone's `origin` remote (the
        client runs with `cwd` = the clone), so the slug, visibility and default
        branch all come back in one call — the activity needs the slug to address
        the rules API, and the visibility/default-branch to judge the repo.

        `isInOrganization` is added here (US2, FR-008) so the wiring precondition
        can decide merge-queue eligibility from owner type and visibility together
        without a second `gh` invocation.

        This is the first command that resolves the remote, so it is where a
        remote `gh` cannot resolve is refused, with what to do about it. A refusal
        that came from GitHub is past that: `gh` resolved the remote to ask.
        """
        try:
            payload = self._run_json(
                "repo", "view", "--json",
                "nameWithOwner,visibility,isInOrganization,defaultBranchRef"
            )
        except GhError as error:
            asked = error.unanswered or _FROM_GITHUB_RE.search(error.stderr_tail)
            remedy = "" if asked else _remote_remedy(self._repo)
            if error.kind != GH_REFUSED or not remedy:
                raise
            raise GhError(
                error.kind, f"{error}\n{remedy}", f"{error.stderr_tail.rstrip()}\n{remedy}"
            ) from error
        if not isinstance(payload, dict):
            raise GhError(
                GH_REFUSED, "gh repo view returned an unexpected JSON shape"
            )
        return payload

    def organization_plan(self, owner_repo: str) -> str | None:
        """Return the owning organization's GitHub plan when it is visible.

        Private repositories can host merge queues on Enterprise Cloud.  The
        repository view exposes ownership but not the organization's plan, so
        onboarding asks the organization endpoint for the missing eligibility
        fact instead of treating every private repository as Free-tier.
        """
        owner, separator, _ = owner_repo.partition("/")
        if not separator or not owner:
            return None
        payload = self._run_json("api", f"orgs/{owner}")
        if not isinstance(payload, dict):
            return None
        plan = payload.get("plan")
        if not isinstance(plan, dict):
            return None
        name = plan.get("name")
        return str(name).strip().lower() if name else None

    def rules_for_branch(self, owner_repo: str, branch: str) -> list[dict[str, Any]]:
        """The branch rules list for `owner_repo`'s `branch` (the merge_queue rule).

        The `merge_queue` rule (when present) carries the required checks the
        queue will demand of a PR. `gh api` prints the endpoint's JSON verbatim,
        so a list is returned and the caller reads the merge-queue rule from it.
        """
        payload = self._run_json("api", f"repos/{owner_repo}/rules/branches/{branch}")
        if isinstance(payload, list):
            return [p for p in payload if isinstance(p, dict)]
        if isinstance(payload, dict):
            # Some endpoints nest under a key; tolerate it rather than guess.
            nested = payload.get("rules") or payload.get("branches")
            if isinstance(nested, list):
                return [p for p in nested if isinstance(p, dict)]
        raise GhError(
            GH_REFUSED, "gh api rules/branches returned an unexpected JSON shape"
        )

    def classic_branch_protection(self, owner_repo: str, branch: str) -> dict[str, Any]:
        """The classic branch-protection payload, when the rules list carries no checks.

        A repo that enables the queue but configures its required checks through
        the classic protection endpoint names none in the rules payload; this
        reads the `required_status_checks.contexts` fallback (plan.md § US3).
        """
        payload = self._run_json(
            "api", f"repos/{owner_repo}/branches/{branch}/protection"
        )
        if not isinstance(payload, dict):
            raise GhError(
                GH_REFUSED, "gh api branches/protection returned an unexpected JSON shape"
            )
        return payload

    def merge_settings(self, owner_repo: str) -> dict[str, Any]:
        """The repo-level merge settings payload (`gh api repos/{owner_repo}`).

        `gh repo view --json` cannot express `squash_merge_commit_title` (its
        field set has `squashMergeAllowed` but no title source), so this reads the
        REST repo endpoint directly. The setting is repo-scoped, not branch-scoped.
        """
        payload = self._run_json("api", f"repos/{owner_repo}")
        if not isinstance(payload, dict):
            raise GhError(
                GH_REFUSED, "gh api repos returned an unexpected JSON shape"
            )
        return payload

    # --- 034/US3 wiring: the writes that make a repo dispatchable -------------

    def auth_status(self) -> str:
        """`gh auth status` — the prerequisite probe, and a read.

        Wiring calls this first so "gh is missing" and "gh is not logged in" are
        refusals, not a traceback halfway through a half-applied change. An
        absent binary surfaces as `GH_UNAVAILABLE` (the runner's `OSError`).
        """
        return self._run("auth", "status").stdout

    def set_squash_merge_commit_title(self, owner_repo: str, value: str) -> None:
        """Set the repo's squash-merge title source; repo-scoped, and read back
        through `merge_settings` — which is what `evaluate_repo` judges."""
        self._run(
            "api", "-X", "PATCH", f"repos/{owner_repo}",
            "-f", f"squash_merge_commit_title={value}",
        )

    def set_allow_auto_merge(self, owner_repo: str, value: bool) -> None:
        """Set the repo's `allow_auto_merge` flag — a precondition for the queue
        driver's only merge invocation, `gh pr merge --auto`.
        """
        self._run(
            "api", "-X", "PATCH", f"repos/{owner_repo}",
            "-f", f"allow_auto_merge={str(value).lower()}",
        )

    def workflow_files(self, owner_repo: str, branch: str) -> dict[str, str]:
        """The workflow files GitHub holds on `branch`, by name; none is `{}`.

        Read from GitHub and not from a remote-tracking ref in the clone, which is
        as old as its last fetch and may belong to a remote of another name.
        """
        owner, _, name = owner_repo.partition("/")
        result = self._run_json(
            "api", "graphql", "-f", f"owner={owner}", "-f", f"name={name}",
            "-f", f"tree=refs/heads/{branch}:.github/workflows",
            "-f", f"query={_FOLDER_QUERY}",
        )
        if not isinstance(result, dict) or result.get("errors"):
            raise GhError(GH_REFUSED, "workflow files: GraphQL error or invalid response")
        try:
            folder = result["data"]["repository"].get("object")
            entries = (folder or {}).get("entries") or []
            return {
                str(entry["name"]): str((entry.get("object") or {}).get("text") or "")
                for entry in entries
                if str(entry["name"]).endswith((".yml", ".yaml"))
            }
        except (AttributeError, KeyError, TypeError) as error:
            raise GhError(
                GH_REFUSED, "workflow files: GraphQL error or invalid response"
            ) from error

    def list_rulesets(self, owner_repo: str) -> list[dict[str, Any]]:
        """The repo's branch rulesets, as summaries (`id`, `name`, `target`)."""
        payload = self._run_json("api", f"repos/{owner_repo}/rulesets")
        if isinstance(payload, list):
            return [p for p in payload if isinstance(p, dict)]
        raise GhError(GH_REFUSED, "gh api rulesets returned an unexpected JSON shape")

    def ruleset(self, owner_repo: str, ruleset_id: int) -> dict[str, Any]:
        """One ruleset in full — its conditions and its rules, which summaries omit."""
        payload = self._run_json("api", f"repos/{owner_repo}/rulesets/{ruleset_id}")
        if not isinstance(payload, dict):
            raise GhError(
                GH_REFUSED, "gh api rulesets/<id> returned an unexpected JSON shape"
            )
        return payload

    def create_ruleset(self, owner_repo: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Create a branch ruleset from `payload`, returning what GitHub stored."""
        with _json_body(payload) as body_file:
            created = self._run_json(
                "api", "-X", "POST", f"repos/{owner_repo}/rulesets",
                "--input", body_file,
            )
        return created if isinstance(created, dict) else {}

    def update_ruleset(
        self, owner_repo: str, ruleset_id: int, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Replace a branch ruleset's contents with `payload`."""
        with _json_body(payload) as body_file:
            updated = self._run_json(
                "api", "-X", "PUT", f"repos/{owner_repo}/rulesets/{ruleset_id}",
                "--input", body_file,
            )
        return updated if isinstance(updated, dict) else {}

    # --- 274-US2: a landed change's runs, and their files ---------------------

    def commit_change_list(self, sha: str) -> list[dict[str, Any]]:
        """The pull requests containing `sha`, as the forge reports each.

        A payload that is not a list reads as none: the caller then refuses the
        commit for mapping to no change, which is the truth of what it read.
        """
        payload = self._run_json("api", f"repos/{{owner}}/{{repo}}/commits/{sha}/pulls")
        if not isinstance(payload, list):
            return []
        return [entry for entry in payload if isinstance(entry, dict)]

    def workflow_runs(self, head_sha: str) -> list[dict[str, Any]]:
        """The workflow runs whose head is `head_sha`."""
        payload = self._run_json(
            "api",
            f"repos/{{owner}}/{{repo}}/actions/runs?head_sha={head_sha}&per_page=100",
        )
        return _entries(payload, "workflow_runs")

    def run_jobs(self, run_id: int) -> list[dict[str, Any]]:
        """The jobs of one workflow run."""
        payload = self._run_json(
            "api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}/jobs?per_page=100"
        )
        return _entries(payload, "jobs")

    def run_artifacts(self, run_id: int) -> list[dict[str, Any]]:
        """The artifacts one workflow run kept."""
        payload = self._run_json(
            "api",
            f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}/artifacts?per_page=100",
        )
        return _entries(payload, "artifacts")

    def download_run_artifact(self, run_id: int, name: str, directory: str) -> None:
        """`gh run download <id> --name <name> --dir <directory>`.

        `gh` writes the artifact's files itself, under `directory`, which it
        creates. Nothing comes back through the runner, whose stdout is text:
        an artifact is a zip, and decoding one would corrupt it.
        """
        self._run(
            "run", "download", str(run_id), "--name", name, "--dir", directory
        )

    # --- plumbing ------------------------------------------------------------

    def _run_json(self, *args: str) -> dict[str, Any] | list[Any]:
        result = self._run(*args)
        try:
            payload = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise GhError(
                GH_REFUSED,
                f"gh {' '.join(args)} returned non-JSON output",
                _tail(result.stderr),
            ) from exc
        if isinstance(payload, (dict, list)):
            return payload
        raise GhError(
            GH_REFUSED,
            f"gh {' '.join(args)} returned an unexpected JSON shape",
            _tail(result.stderr),
        )

    def _run(self, *args: str) -> GhRunResult:
        try:
            completed = self._runner(list(args), self._repo)
        except (OSError, subprocess.SubprocessError) as exc:
            raise GhError(
                GH_UNAVAILABLE,
                f"could not run gh {' '.join(args)} in {self._repo}: {exc}",
                unanswered=isinstance(exc, subprocess.TimeoutExpired),
            ) from exc
        return self._classify(list(args), completed)

    @staticmethod
    def _classify(args: list[str], completed: Any) -> GhRunResult:
        """Turn a subprocess completion into a success or a classified `GhError`.

        `gh` exits non-zero for many reasons; only the ones an operator or the
        interpreter can act on are told apart. Everything else is `GH_REFUSED`
        carrying the stderr tail, because refusing is the one shape an activity
        can route to escalation as data.
        """
        result = GhRunResult(
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
            returncode=int(completed.returncode),
        )
        if result.returncode == 0:
            return result

        stderr = result.stderr or result.stdout or ""
        tail = _tail(stderr)
        lower = stderr.lower()
        unanswered = _NO_ANSWER_RE.search(stderr) is not None

        if (
            "not authenticated" in lower
            or result.returncode == _GH_EXIT_NEEDS_LOGIN
            or "auth" in lower and _UNAUTHORIZED_RE.search(stderr)
        ):
            raise GhError(GH_AUTH, f"gh {args}: not authenticated", tail)
        # A request that got no answer has not been told that anything is missing.
        if not unanswered and _NOT_FOUND_RE.search(stderr):
            raise GhError(GH_NOT_FOUND, f"gh {args}: not found", tail)
        raise GhError(
            GH_REFUSED, f"gh {args} refused: {tail}", tail, unanswered=unanswered
        )

    def _subprocess_runner(self, argv: Sequence[str], cwd: str) -> _Completed:
        """The real runner: spawn `gh` in the target clone, in `forge_env`.

        A command that outlives its limit is killed and raises
        `subprocess.TimeoutExpired`, which `_run` reports as `GH_UNAVAILABLE`:
        the forge did not answer, and nothing is known about the repository.
        """
        env = forge_env()
        downloading = tuple(argv[:2]) == ("run", "download")
        completed = subprocess.run(
            ["gh", *argv],
            capture_output=True,
            text=True,
            cwd=cwd,
            env=env,
            timeout=GH_DOWNLOAD_TIMEOUT_S if downloading else GH_TIMEOUT_S,
        )
        return _Completed(
            stdout=completed.stdout,
            stderr=completed.stderr,
            returncode=completed.returncode,
        )


# --- 078-US2: what the `gh` on this host can actually answer -------------------
#
# The 2026-08-20 parked epic: `poll_landing` asked for a `--json` field the
# host's `gh` did not have, the activity raised, and the operator found out
# hours later from a node stuck in ENQUEUED. Everything below exists so that
# `ergane install --verify` says it first, on the host where it is true.
#
# It lives in this module rather than beside the probe because this is the
# module that owns `_VIEW_FIELDS` and the module allowed to spell the binary's
# own vocabulary (`tests/test_forge_sweep.py`). The probe that renders it is
# `factory/controlplane/verify.py`'s `ForgeCapabilityProbe`, which carries no
# field names of its own — it cannot, and that is the point.


#: The named conditions `inspect_forge_capability` reports. Absent and incapable
#: are separate values because they have separate remedies (FR-006): one binary
#: is installed, the other upgraded, and an operator sent to the wrong one loses
#: an evening. `undetermined` is the fourth, for a binary that is present and
#: will not say what it declares — neither a pass nor an accusation, because
#: nothing was measured.
FORGE_ABSENT = "absent"
FORGE_INCAPABLE = "incapable"
FORGE_CAPABLE = "capable"
FORGE_UNDETERMINED = "undetermined"

#: Where this factory's `gh` comes from and is replaced from. One home for the
#: sentence, read by `wiring.py`'s refusals and by the capability check below,
#: so a version remedy can never say two different things in two places.
GH_SOURCE_URL = "https://cli.github.com"

#: The PR number the derivation feeds the poller. Never sent anywhere: the
#: recording runner below answers it, and the digit is dropped again before the
#: command is used, so this is a placeholder in the strictest sense.
_CAPABILITY_PROBE_PR = 1

#: How long any single capability question may take. Both are local, offline
#: questions — a version string and a completion list — so a binary that has
#: not answered by now is not going to.
_CAPABILITY_TIMEOUT_S = 10


def upgrade_remedy(reason: str) -> str:
    """The one sentence this factory prints when `gh` is too old for it.

    `reason` completes "upgrade `gh` to a version that ...". Callers pass what
    they needed and did not get — a field, a JSON key — so the operator reads
    why rather than a bare version number they would have to look up.
    """
    return (
        f"upgrade `gh` to a version that {reason} "
        f"(run: gh --version and update from {GH_SOURCE_URL})"
    )


def install_remedy() -> str:
    """The one sentence this factory prints when there is no `gh` at all."""
    return f"install it from {GH_SOURCE_URL}, then run: gh auth login"


@dataclass(frozen=True)
class ForgeCapability:
    """Whether the installed `gh` can answer what the landing poller asks it.

    `detail` is the operator-facing sentence, built here because this is where
    the vocabulary lives. `condition` is what a caller decides on; the rest is
    the evidence behind the sentence — which binary answered, at what version,
    which command and fields were checked, and which of those it does not
    declare — so nothing downstream has to re-derive any of it.
    """

    condition: str
    binary: str | None
    version: str
    command: tuple[str, ...]
    fields: tuple[str, ...]
    undeclared: tuple[str, ...]
    detail: str


class _PollerArgvRecorder:
    """A stand-in subject for `poll_pr`: it records the argv and runs nothing.

    Deliberately *not* a `GhClient`. A capability check must not be able to
    reach the forge even by accident, and the surest way to guarantee that is a
    subject that has no runner in it at all — there is nothing here for a
    subprocess to come out of. It also leaves 049-US1's construction seam where
    it is: `factory/mergequeue/github_forge.py` remains the one module that
    builds a real client (`tests/test_forge_seam.py`), and a derivation that
    only wants to know what the poller *asks* has no business becoming a second.

    Both plumbing entry points record, so a poller rewritten onto `_run` is
    still read rather than crashing this into an unexplained probe failure.
    """

    def __init__(self) -> None:
        self.recorded: list[list[str]] = []
        self._repo = os.curdir

    def _run(self, *args: str) -> GhRunResult:
        self.recorded.append(list(args))
        return GhRunResult(stdout="{}", stderr="", returncode=0)

    def _run_json(self, *args: str) -> dict[str, Any]:
        self.recorded.append(list(args))
        return {}


def poller_view_argv() -> tuple[str, ...]:
    """The argv `poll_landing` sends, recorded from the poller itself.

    Not a description of it, and above all not a copy of `_VIEW_FIELDS`: the
    2026-08-20 defect was one hand-maintained list disagreeing with another, and
    a capability check carrying a third list would rebuild it one layer up (078
    trap 5). So the poller's own method is run against a recorder, and what it
    built is what gets checked. A field added to the set, or a command the
    poller switches to, is followed with no edit here.
    """
    recorder = _PollerArgvRecorder()
    GhClient.poll_pr(recorder, _CAPABILITY_PROBE_PR)  # type: ignore[arg-type]
    if not recorder.recorded:
        raise GhError(GH_REFUSED, "the landing poller issued no command to check")
    return tuple(recorder.recorded[0])


def inspect_forge_capability() -> ForgeCapability:
    """Ask the installed `gh` whether it declares every field the poller sends.

    The question is asked of the binary, offline: `gh __complete <command>
    --json ''` is the shell-completion interface, which prints one field name
    per line with no credential, no network and no repository. Reading the
    vocabulary rather than running the poll is what makes this answerable on a
    fresh host — and what keeps it honest across versions, since where `gh`
    validates `--json` names relative to its authentication check moved between
    2.45 and 2.98, so the exit status of a real poll means different things on
    the two.

    Nothing here runs a command against the forge, and nothing here writes: an
    unusable `gh` is reported, never repaired.
    """
    argv = poller_view_argv()
    index = argv.index("--json")
    # The poller's command with its PR number dropped — the probe asks what the
    # command declares, and a completion request needs no subject. Subcommand
    # words are never digits, so this removes the placeholder and nothing else.
    command = tuple(word for word in argv[:index] if not word.isdigit())
    fields = tuple(field for field in argv[index + 1].split(",") if field)
    asked = f"`gh {' '.join(command)} --json {','.join(fields)}`"

    binary = shutil.which("gh")
    if binary is None:
        return ForgeCapability(
            condition=FORGE_ABSENT,
            binary=None,
            version="",
            command=command,
            fields=fields,
            undeclared=(),
            detail=(
                "the GitHub CLI (`gh`) is not on PATH: the landing poller has "
                "nothing to ask, so every epic dispatched from this host would "
                f"park at its first landing — {install_remedy()}"
            ),
        )

    version = _installed_gh_version(binary)
    declared = _declared_json_fields(binary, command)
    if declared is None:
        return ForgeCapability(
            condition=FORGE_UNDETERMINED,
            binary=binary,
            version=version,
            command=command,
            fields=fields,
            undeclared=(),
            detail=(
                f"the gh at {binary} ({version}) would not say which --json "
                f"fields it declares for `gh {' '.join(command)}`, so whether "
                "this host can answer the landing poller is unproven — run "
                f"`gh __complete {' '.join(command)} --json ''` by hand and "
                "read what it prints"
            ),
        )

    undeclared = tuple(field for field in fields if field not in declared)
    if undeclared:
        named = ", ".join(undeclared)
        return ForgeCapability(
            condition=FORGE_INCAPABLE,
            binary=binary,
            version=version,
            command=command,
            fields=fields,
            undeclared=undeclared,
            detail=(
                f"the gh at {binary} ({version}) does not declare {named}, which "
                f"the landing poller sends in {asked}: a landing polled from "
                "this host fails on its first poll and the node sits in ENQUEUED "
                f"until somebody looks — {upgrade_remedy(f'declares {named}')}"
            ),
        )

    return ForgeCapability(
        condition=FORGE_CAPABLE,
        binary=binary,
        version=version,
        command=command,
        fields=fields,
        undeclared=(),
        detail=(
            f"the gh at {binary} ({version}) declares all {len(fields)} of the "
            f"--json fields the landing poller sends in {asked}, checked against "
            "the field vocabulary that binary itself reports"
        ),
    )


def _run_capability_question(binary: str, args: Sequence[str]) -> _Completed | None:
    """Ask `binary` one offline question, or `None` if it could not be asked.

    Run outside any repository, with a gate's scrubbed environment and no
    terminal prompt, and without the token the real runner adds: the question is
    offline and needs none. So the answer is a property of the binary and not of
    where it was invoked or what credential happened to be lying around.
    """
    env = scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"}
    try:
        completed = subprocess.run(
            [binary, *args],
            capture_output=True,
            text=True,
            cwd=tempfile.gettempdir(),
            env=env,
            timeout=_CAPABILITY_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return _Completed(
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
        returncode=completed.returncode,
    )


def _installed_gh_version(binary: str) -> str:
    """What `gh --version` reports, verbatim, or that it would not say.

    A refused `--json` field is far more often a version gap than a typo, so the
    version is the first thing the reader of a refusal needs. Reported as the
    binary spelled it — this factory pins no version number of its own, because
    a pinned number is the same hand-maintained fact that caused all this.
    """
    completed = _run_capability_question(binary, ["--version"])
    if completed is None or completed.returncode != 0:
        return "version unknown"
    lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    return lines[0] if lines else "version unknown"


def _declared_json_fields(
    binary: str, command: Sequence[str]
) -> frozenset[str] | None:
    """The `--json` field names `binary` declares for `command`, or `None`.

    `None` is "could not tell", which the caller reports as its own condition
    rather than as a refusal: a check that accuses on ignorance is the
    deny-everything failure mode wearing a different hat, and an operator told a
    field is missing when nothing was measured goes looking for the wrong thing.
    """
    completed = _run_capability_question(
        binary, ["__complete", *command, "--json", ""]
    )
    if completed is None or completed.returncode != 0:
        return None
    fields = {
        line.split("\t", 1)[0].strip()
        for line in completed.stdout.splitlines()
        # Cobra terminates a completion list with a `:<directive>` line.
        if line.strip() and not line.startswith(":")
    }
    return frozenset(fields) or None


@contextlib.contextmanager
def _json_body(payload: dict[str, Any]):
    """Write `payload` to a temp file and yield its absolute path, then remove it.

    `gh api --input <file>` is how the nested rulesets payload is sent: `-f`
    fields express only a flat mapping, and the runner seam is `(argv, cwd)` with
    no stdin. `create_pr` passes its body the same way (`--body-file`). The path
    is absolute because the client's `cwd` is the target clone.
    """
    handle = tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", encoding="utf-8", delete=False
    )
    try:
        json.dump(payload, handle)
        handle.close()
        yield handle.name
    finally:
        try:
            os.unlink(handle.name)
        except OSError:
            pass


#: The names `gh` knows this forge by in a remote, with nothing configured.
_GITHUB_HOSTS = frozenset({"github.com", "www.github.com", "ssh.github.com"})

#: The host of a remote URL, in either form git takes: `scheme://[user@]host/`
#: or `[user@]host:path`. A local path has neither.
_REMOTE_HOST_RE = re.compile(r"^(?:[\w+.-]+://(?:[^/]*@)?([^/:]+)|(?:[^/:]*@)?([^/:]+):)")


def _remote_remedy(repo: str) -> str:
    """How to make `repo`'s remote readable to `gh`, or `""` when it already is.

    Decided from the remotes as git holds them, before any rewrite, because that
    is what `gh` reads. Only the host is quoted: a remote URL can carry a
    credential.
    """
    try:
        listed = subprocess.run(
            ["git", "-C", repo, "config", "--local", "-z",
             "--get-regexp", r"^remote\..*\.url$"],
            capture_output=True,
            text=True,
            env=scrubbed_env() | {"GIT_TERMINAL_PROMPT": "0"} | safe_git_env(),
            timeout=_CAPABILITY_TIMEOUT_S,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    hosts: dict[str, str] = {}
    for entry in listed.stdout.split("\0"):
        key, _, url = entry.partition("\n")
        found = _REMOTE_HOST_RE.match(url)
        if found is not None:
            name = key.removeprefix("remote.").removesuffix(".url")
            hosts[name] = (found[1] or found[2]).lower()
    if not hosts or _GITHUB_HOSTS & set(hosts.values()):
        return ""
    remote = "origin" if "origin" in hosts else next(iter(hosts))
    return (
        f"`{remote}` names the host `{hosts[remote]}`. gh reads .git/config itself: it "
        "ignores url.insteadOf, and it resolves an SSH host alias only through a "
        "readable ~/.ssh/config, which the engine container does not have. If that "
        f"host is an alias for github.com, run: git remote set-url {remote} "
        "https://github.com/<owner>/<repo>.git"
    )


def _entries(payload: Any, key: str) -> list[dict[str, Any]]:
    """The object entries listed under `key` in an Actions listing's payload.

    A payload that lists none under `key` reads as none, as `pr_checks` reads a
    missing rollup.
    """
    listed = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(listed, list):
        return []
    return [entry for entry in listed if isinstance(entry, dict)]


#: How the Actions runner marks the end of a failed command in a job's log, then
#: how it marks any error. The second also marks what an action says went wrong,
#: such as an upload that found no file because the command before it failed.
_RUNNER_FAILURE_MARKS = ("##[error]Process completed with exit code", "##[error]")

#: What `gh run view --log-failed` puts before each line: job, tab, step, tab.
_LOG_LINE_ORIGIN_RE = re.compile(r"^[^\t\n]*\t[^\t\n]*\t", re.MULTILINE)


def _failure_tail(log: str) -> str:
    """The end of a failed log, measured from the failure rather than the end.

    The steps that run after a failure (uploads, clean-up) print more than the
    limit holds, so a plain tail can hold none of the failure. A log carrying no
    error mark keeps its plain tail.
    """
    failed_at = next(
        (at for mark in _RUNNER_FAILURE_MARKS if (at := log.rfind(mark)) != -1), -1
    )
    if failed_at != -1:
        end_of_line = log.find("\n", failed_at)
        log = log if end_of_line == -1 else log[: end_of_line + 1]
    return _tail(log, _FAILED_LOG_PER_CHECK_LIMIT)


def _tail(text: str, limit: int = _STDERR_TAIL_LIMIT) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    window = encoded[-limit:]
    return window.decode("utf-8", errors="ignore")


_RUN_ID_RE = re.compile(r"/actions/runs/(\d+)")

#: The job a check run links to, which is the job that check reports.
_JOB_ID_RE = re.compile(r"/actions/runs/\d+/job/(\d+)")

#: US2: extract the PR number from the URL `gh pr create` prints on stdout.
_PR_NUMBER_RE = re.compile(r"/pull/(\d+)")


def _parse_run_id(link: str) -> str | None:
    """US2: extract the run id from a GitHub Actions run link, if present."""
    match = _RUN_ID_RE.search(link)
    if match is None:
        return None
    return match.group(1)


def _parse_job_id(link: str) -> int | None:
    """The job id of a GitHub Actions job link, if it is one."""
    match = _JOB_ID_RE.search(link)
    return None if match is None else int(match.group(1))


def _pr_number_from_url(url: str) -> int | None:
    """US2: extract the PR number from the URL `gh pr create` prints."""
    match = _PR_NUMBER_RE.search(url)
    if match is None:
        return None
    return int(match.group(1))


def _now_utc() -> str:
    """A UTC instant for `observed_at` — the subprocess has no clock worth trusting.

    Kept as the interpreter's own spelling (ISO 8601, `Z` suffix); the workflow
    stamps its own `observed_at` in production, this is only the fallback when
    the client is used directly.
    """
    import datetime

    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds"
    ).replace("+00:00", "Z")

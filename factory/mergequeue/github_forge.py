"""GitHub as the reference implementation of the forge seam (049-US1, D-046 §4).

Everything GitHub-shaped about reading a target repository lives here: the
rulesets payload, the classic branch-protection fallback, the repo-level merge
settings, and `nameWithOwner` — and, since US3, the landing half beside it.
`factory/mergequeue/gh.py` stays exactly what it was — the one place this
component spawns `gh` — and this module sits *above* it rather than through it,
which is why nothing in `gh.py` had to move.

Two payload parsers came here verbatim from
`factory/activities/merge_activities.py`, where they were GitHub implementation
detail in a shared activity module. Both carry facts proved live on 2026-08-07
and easy to lose in a rewrite: the required checks ride a *sibling*
`required_status_checks` rule rather than the queue rule, and "Branch not
protected" is an answer rather than a failure.

A seam needing this repository re-provisioned would be a failed seam (FR-003),
so a GitHub target sees the same commands in the same order as before the seam.

049's US2 moved D-007 here, where it is true: "the repo must be public" is a
GitHub billing constraint, not a readiness question, so it arrives as a finding
on `RepositoryDescription` instead of being asked of forges with no notion of
visibility (FR-007) — as does `landing_title_remedy`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from factory.mergequeue.forge import (
    DEFAULT_FORGE,
    DeliveryRun,
    ForgeError,
    LandingPolicy,
    LandedChange,
    Proposal,
    RepositoryDescription,
    RunArtifact,
    WiringStep,
    register_forge,
)
from factory.mergequeue.gh import (
    GH_NOT_FOUND,
    GhClient,
    GhError,
    _FAILED_LOG_TOTAL_LIMIT,
    _parse_run_id,
    _tail,
)
from factory.mergequeue.models import CheckFailure, Finding, PrSnapshot
from factory.mergequeue.wiring import wire_repo

#: US1 (FR-004): degraded evidence paths are recorded here so an operator can see
#: them without opening an agent transcript. The list is append-only and bounded
#: in code by the number of checks requested in one call.
_DEGRADED_PATH_RECORDS: list[tuple[str, str]] = []


def degraded_path_records() -> tuple[tuple[str, str], ...]:
    """The degraded-path notes recorded since process start."""
    return tuple(_DEGRADED_PATH_RECORDS)


#: What GitHub calls "title this landing from the proposal" (D-041), spelled
#: once, here, where it is true.
_TITLE_FROM_PROPOSAL = "PR_TITLE"


class GithubForge:
    """Reads a GitHub repository through `client`, and answers in neutral terms."""

    def __init__(self, client: GhClient) -> None:
        self.client = client
        self._description: RepositoryDescription | None = None

    def describe_repository(self) -> RepositoryDescription:
        """One `gh repo view`, cached: the address every later call addresses."""
        if self._description is not None:
            return self._description
        try:
            payload = self.client.repo_view()
        except GhError as error:
            raise _refused(error) from error

        # `defaultBranchRef` is an object (`{"name": ...}`), not a bare string —
        # stringifying the dict sent the rules query to a branch named
        # "{'name': 'ergane-buildout'}" on the first real onboarding run.
        default_ref = payload.get("defaultBranchRef") or {}
        default_branch = (
            str(default_ref.get("name") or "")
            if isinstance(default_ref, dict)
            else str(default_ref)
        )
        visibility = str(payload.get("visibility") or "")
        org_flag = payload.get("isInOrganization")
        is_in_organization = None if org_flag is None else bool(org_flag)
        organization_plan = None
        if visibility.strip().lower() == "private" and is_in_organization is True:
            try:
                organization_plan = self.client.organization_plan(
                    str(payload.get("nameWithOwner") or "")
                )
            except GhError as error:
                raise _refused(error) from error
        self._description = RepositoryDescription(
            address=str(payload.get("nameWithOwner") or ""),
            default_branch=default_branch,
            visibility=visibility,
            is_in_organization=is_in_organization,
            # D-007 is GitHub's own answer about whether this repository can be
            # gated and landed at all, so GitHub is where it is stated (FR-007).
            findings=(
                _readiness_visibility_finding(
                    visibility,
                    is_in_organization=is_in_organization,
                    organization_plan=organization_plan,
                ),
            ),
        )
        return self._description

    def landing_policy(self, branch: str) -> LandingPolicy:
        """GitHub's answer to Q2, Q3 and Q5 for one branch.

        The merge queue answers Q2 and Q3 together — a branch it governs refuses
        a landing until the required checks pass, then lands it with no human in
        the loop — so both come off the same rule. They stay separate fields
        because that is GitHub's coincidence, not a property of forges.
        """
        address = self.describe_repository().address
        try:
            settings = self.client.merge_settings(address)
            title_source = settings.get("squash_merge_commit_title")
            if title_source is not None:
                title_source = str(title_source)

            gated, checks = _queue_from_rules(
                self.client.rules_for_branch(address, branch)
            )
            if checks is None:
                # The queue is on but names no check in the rules payload: the
                # repository may configure them through classic protection.
                try:
                    checks = _classic_contexts(
                        self.client.classic_branch_protection(address, branch)
                    )
                except GhError as error:
                    if error.kind != GH_NOT_FOUND:
                        raise
                    # "Branch not protected" is an answer, not a failure (proved
                    # live 2026-08-07): the repo configures no checks there.
                    checks = []
        except GhError as error:
            raise _refused(error) from error

        return LandingPolicy(
            branch=branch,
            gates_on_named_checks=gated,
            required_checks=tuple(checks or ()),
            lands_without_a_human=gated,
            landing_title_from_proposal=title_source == _TITLE_FROM_PROPOSAL,
            landing_title_source=title_source,
            # GitHub's own one-call fix, which no neutral sentence can express.
            landing_title_remedy=_readiness_title_remedy(address, title_source),
        )

    # --- the landing half (049-US3, FR-009) ----------------------------------
    #
    # One `GhClient` call each, plus a translation into a neutral record: this
    # class is all that stands between `gh.py` and the activities.

    def find_proposal(self, head: str) -> Proposal | None:
        """`gh pr list --head <head> --state open`, as a proposal or nothing."""
        try:
            found = self.client.find_existing_pr(head)
        except GhError as error:
            raise _refused(error) from error
        return None if found is None else Proposal(found.number, found.url)

    def open_proposal(
        self, *, base: str, head: str, title: str, body_file: str
    ) -> Proposal:
        """`gh pr create` — ready, never `--draft`: a draft never enters the queue."""
        try:
            made = self.client.create_pr(
                base=base, head=head, title=title, body_file=body_file
            )
        except GhError as error:
            raise _refused(error) from error
        return Proposal(made.number, made.url)

    def request_landing(self, proposal: int, *, declared_method: str = "") -> None:
        """`gh pr merge <n> --auto` — the factory's only merge invocation.
        `declared_method` crosses the seam and stops here, proved live
        2026-08-07: a branch governed by a merge-queue ruleset owns its merge
        method and `gh` refuses the flag outright ("The merge strategy for
        <branch> is set by the merge queue"), so the operator's declared intent
        is something their configuration must agree with, not a flag sent."""
        try:
            self.client.enqueue_pr(proposal, merge_method=declared_method)
        except GhError as error:
            raise _refused(error) from error

    def observe_proposal(self, proposal: int) -> PrSnapshot:
        """One `gh pr view`. `from_gh_json` is GitHub's own payload reader and the
        record's constructor is where `mergeStateStatus` becomes the neutral
        conflict fact (FR-010), so this is a call and a translation."""
        try:
            return self.client.poll_pr(proposal)
        except GhError as error:
            raise _refused(error) from error

    def withdraw_landing(self, proposal: int, *, unless_queued: bool = False) -> bool:
        """Out of the queue if it is queued, disarmed if it is armed (FR-008)."""
        try:
            return self.client.withdraw_pr(proposal, unless_queued=unless_queued)
        except GhError as error:
            raise _refused(error) from error

    # --- the cleanup half (069-US3, FR-010) ----------------------------------

    def close_proposal(self, proposal: int, *, note: str) -> None:
        """`gh pr close <n> --comment <note>` — ended, and saying what ended it."""
        try:
            self.client.close_pr(proposal, comment=note)
        except GhError as error:
            raise _refused(error) from error

    def retire_head(self, head: str, *, archive_prefix: str) -> str:
        """Archive `head`'s tip under `archive_prefix`, then remove the head.

        Three GitHub-shaped facts live here and nowhere above. The tip has to be
        read before anything is written, because the archive name embeds it — the
        same convention `worktree.py` uses locally, which makes the write
        idempotent by construction rather than by a flag. An archive ref that
        already exists is left alone: its name names its own content, so a second
        run finds the same ref rather than a conflict. And an absent head is
        `""`, never an error, because that is what a second reset meets.
        """
        address = self.describe_repository().address
        ref = f"heads/{head}"
        try:
            tip = self.client.ref_sha(address, ref)
            if tip is None:
                return ""
            archive = f"{archive_prefix}/{tip[:12]}"
            if self.client.ref_sha(address, f"heads/{archive}") is None:
                self.client.create_ref(address, f"heads/{archive}", tip)
            self.client.remove_ref(address, ref)
        except GhError as error:
            raise _refused(error) from error
        return f"{head} archived at {archive} and removed"

    # --- the wiring half (049-US4, FR-012/FR-013) ----------------------------

    def apply_landing_policy(
        self, branch: str, required_checks: Sequence[str]
    ) -> tuple[WiringStep, ...]:
        """GitHub's answer to "make this branch gate, land and title correctly".

        034/US3's `wire_repo` *is* this answer, reached here rather than moved:
        a merge-queue ruleset on `branch` requiring exactly `required_checks`,
        and `squash_merge_commit_title` at PR_TITLE. It is unchanged and
        unreverted (FR-012) — the `enforcement` field GitHub's rulesets API
        demands is still spelled only in `merge_queue_ruleset.json`, because this
        package's own vocabulary sweep reserves that word.

        `WiringRefused` travels up as it always did: `gh` missing, `gh` logged
        out, no GitHub remote, a private repository (D-007), a token without
        admin rights.
        """
        return wire_repo(
            self.client, landing_branch=branch, gates=tuple(required_checks)
        )

    def failing_check_evidence(
        self, proposal: int, check_names: tuple[str, ...], *,
        head_revision: str | None = None,
    ) -> tuple[CheckFailure, ...]:
        """`gh pr view --json statusCheckRollup` plus one `gh run view --log-failed`
        per named check. Came here whole from `merge_activities.py`, where the
        run-id parsing and log bounds were GitHub detail in an activity module.
        Every `gh` failure returns degraded evidence stating the absence, never a
        raise."""
        unreported = (
            () if head_revision is None else self._runs_without_a_check(head_revision)
        )
        if head_revision is not None and not check_names:
            return unreported
        try:
            entries = {entry.name: entry for entry in self.client.pr_checks(proposal)}
        except GhError as error:
            note = f"log unavailable: could not list checks ({error.kind})"
            _DEGRADED_PATH_RECORDS.extend(
                (name, note) for name in check_names
            )
            return unreported + tuple(
                CheckFailure(name, "", "", note) for name in check_names
            )

        results: list[CheckFailure] = list(unreported)
        spent = 0
        for name in check_names:
            entry = entries.get(name)
            if entry is None:
                note = "log unavailable: check not present in gh pr checks"
                _DEGRADED_PATH_RECORDS.append((name, note))
                results.append(CheckFailure(name, "", "", note))
                continue
            run_id = _parse_run_id(entry.link)
            if run_id is None:
                note = "log unavailable: could not resolve run id from check link"
                _DEGRADED_PATH_RECORDS.append((name, note))
                results.append(CheckFailure(name, entry.link, "", note))
                continue
            try:
                log = self.client.run_failed_log(run_id)
            except GhError as error:
                note = f"log unavailable: could not fetch run log ({error.kind})"
                _DEGRADED_PATH_RECORDS.append((name, note))
                results.append(CheckFailure(name, entry.link, "", note))
                continue
            if spent + len(log.encode("utf-8")) > _FAILED_LOG_TOTAL_LIMIT:
                log = _tail(log, max(_FAILED_LOG_TOTAL_LIMIT - spent, 0))
            spent += len(log.encode("utf-8"))
            results.append(CheckFailure(name, entry.link, log, ""))
        return tuple(results)

    def _runs_without_a_check(self, revision: str) -> tuple[CheckFailure, ...]:
        """Runs on `revision` that ended badly without starting a job.

        GitHub reports checks per job, so a workflow file it could not start
        leaves a failed run and no check: the rollup looks merely quiet. The
        event is not asked about, because GitHub files such a run under `push`,
        even on a branch the workflow's push trigger leaves out (run
        36517034165). It also names it by its file path, having read no other
        name. So a workflow is known here by its path, and only its latest run
        counts.
        """
        try:
            latest: dict[str, dict[str, Any]] = {}
            for run in self.client.workflow_runs(revision):
                _keep_latest(latest, run, by="path")
            return tuple(
                CheckFailure(
                    str(run.get("name") or path), str(run.get("html_url") or ""), "",
                    f"the workflow run ended as {_stated(run.get('conclusion'))} with "
                    "no jobs, so no check was reported",
                )
                for path, run in sorted(latest.items())
                if run.get("status") == "completed"
                and run.get("conclusion") not in _RUN_NEEDS_NO_REPORT
                and not self.client.run_jobs(int(run["id"]))
            )
        except (GhError, KeyError, TypeError, ValueError) as error:
            note = f"could not read the workflow runs: {error}"
            return (CheckFailure("workflow runs", "", "", note),)

    # --- the evidence half (274-US2, FR-008) ---------------------------------

    def landed_change_runs(self, landed_revision: str) -> LandedChange:
        """The change whose merge commit is `landed_revision`, and what tested it.

        A commit can sit in several pull requests; only one landed as it. The
        proposal side is the change's own head, under the `pull_request` event;
        the landing side is the landed revision, under `merge_group`. On each
        side a workflow is reported by its run with the greatest id — the latest
        one — and only those runs have their jobs and artifacts read.
        """
        try:
            changes = [
                change
                for change in self.client.commit_change_list(landed_revision)
                if change.get("merge_commit_sha") == landed_revision
                and change.get("state") == "MERGED"
            ]
        except GhError as error:
            raise _refused(error) from error
        if len(changes) != 1:
            raise ForgeError(
                "FORGE_NOT_FOUND" if not changes else "FORGE_AMBIGUOUS",
                f"landed revision {landed_revision} is the merge commit of "
                f"{len(changes)} merged pull requests, not exactly one",
            )
        try:
            return self._change_runs(changes[0], landed_revision)
        except GhError as error:
            raise _refused(error) from error
        except (KeyError, TypeError, ValueError) as error:
            raise _unreadable(error) from error

    def _change_runs(
        self, change: dict[str, Any], landed_revision: str
    ) -> LandedChange:
        """The change and its runs, as the forge reported them.

        This raises rather than translates: a `GhError` is the forge refusing
        to answer, and a `KeyError`, `TypeError` or `ValueError` is an entry
        this reader cannot make sense of. The caller turns each into the seam's
        own refusal.
        """
        head = str((change.get("head") or {}).get("sha") or "")
        runs: list[DeliveryRun] = []
        for side, revision, event in (
            ("proposal", head, "pull_request"),
            ("landing", landed_revision, "merge_group"),
        ):
            latest: dict[str, dict[str, Any]] = {}
            for run in self.client.workflow_runs(revision):
                if run.get("event") == event:
                    _keep_latest(latest, run)
            runs.extend(
                self._delivery_run(latest[workflow], side) for workflow in sorted(latest)
            )
        return LandedChange(
            proposal=int(change["number"]),
            head_revision=head,
            landed_revision=landed_revision,
            runs=tuple(runs),
        )

    def _delivery_run(self, run: dict[str, Any], side: str) -> DeliveryRun:
        """One workflow run with its jobs and artifacts, as the seam's record."""
        run_id = int(run["id"])
        return DeliveryRun(
            side=side,
            workflow=str(run.get("name") or ""),
            run_id=run_id,
            attempt=int(run.get("run_attempt") or 0),
            head_revision=str(run.get("head_sha") or ""),
            status=str(run.get("status") or ""),
            conclusion=_stated(run.get("conclusion")),
            jobs=tuple(
                (str(job.get("name") or ""), _stated(job.get("conclusion")))
                for job in self.client.run_jobs(run_id)
            ),
            artifacts=tuple(
                RunArtifact(
                    name=str(artifact.get("name") or ""),
                    size=int(artifact.get("size_in_bytes") or 0),
                    expired=bool(artifact.get("expired")),
                )
                for artifact in self.client.run_artifacts(run_id)
            ),
        )

    def download_run_artifact(
        self, run_id: int, name: str, destination: Path
    ) -> None:
        """`gh run download`, with `destination` as the folder `gh` writes into."""
        try:
            self.client.download_run_artifact(run_id, name, str(destination))
        except GhError as error:
            raise _refused(error) from error


def _readiness_visibility_finding(
    visibility: str,
    *,
    is_in_organization: bool | None,
    organization_plan: str | None,
) -> Finding:
    """Judge GitHub merge-queue eligibility from visibility and account plan.

    Internal visibility exists only under an enterprise account, so it needs
    no plan read (D-082).
    """
    if str(visibility).strip().lower() == "public":
        return Finding("visibility", True, "repo is public")
    if (
        str(visibility).strip().lower() == "internal"
        and is_in_organization is True
    ):
        return Finding(
            "visibility",
            True,
            "repo is internal, which GitHub offers only to "
            "enterprise-owned organizations",
        )
    if (
        str(visibility).strip().lower() == "private"
        and is_in_organization is True
        and organization_plan == "enterprise"
    ):
        return Finding(
            "visibility",
            True,
            "repo is private in an organization on GitHub Enterprise Cloud",
        )
    return Finding(
        "visibility",
        False,
        f"repo is {visibility!r}; private repositories require organization "
        "ownership on GitHub Enterprise Cloud — upgrade the organization, "
        "make the repo public, or dispatch against an eligible target (D-007)",
    )


def _readiness_title_remedy(address: str, title_source: str | None) -> str:
    """How to make GitHub title a landing from the proposal — one `gh` call.

    An absent setting gets the cause too: GitHub hides these fields from a token
    without push permission, so PATCH alone would be run and watched to fail.
    """
    call = (
        f"run `gh api -X PATCH repos/{address} "
        "-f squash_merge_commit_title=PR_TITLE`"
    )
    if title_source is None:
        return (
            "the setting was not returned by the repo endpoint — this usually "
            "means the token lacks push permission on the repo, which is what "
            f"hides GitHub's merge-settings fields — {call}"
        )
    return call


def _refused(error: GhError) -> ForgeError:
    """Carry `gh`'s own taxonomy across the seam rather than flattening it."""
    return ForgeError(error.kind, str(error), error.stderr_tail)


#: Run conclusions that leave nothing for an operator to look at.
_RUN_NEEDS_NO_REPORT = frozenset({"success", "neutral", "skipped"})


def _keep_latest(
    latest: dict[str, dict[str, Any]], run: dict[str, Any], *, by: str = "name"
) -> None:
    """Hold `run` for its workflow unless a greater run id is held already."""
    workflow = str(run.get(by) or run.get("name") or "")
    if workflow not in latest or int(run["id"]) > int(latest[workflow]["id"]):
        latest[workflow] = run


def _stated(value: Any) -> str:
    """A conclusion as the forge stated it, or `""` while it states none."""
    return "" if value is None else str(value)


def _unreadable(error: Exception) -> ForgeError:
    """An entry the forge listed that this reader cannot make sense of."""
    return ForgeError("FORGE_REFUSED", f"the forge's listing could not be read: {error}")


def _queue_from_rules(rules: list[dict[str, Any]]) -> tuple[bool, list[str] | None]:
    """The merge-queue rule from a branch-rules list, and its required checks.

    Returns `(queue_enabled, required_checks)`. In the real rulesets payload
    the required checks ride a *sibling* `required_status_checks` rule (proved
    live 2026-08-07); a queue rule may also embed them, and both places are
    read. `required_checks` is `None` when the queue is enabled but no rule
    names a check (so the caller falls back to classic protection); it is `[]`
    when the queue rule is absent.
    """
    queue_enabled = False
    contexts: list[str] = []
    for rule in rules:
        rule_type = str(rule.get("type") or "")
        parameters = rule.get("parameters")
        if rule_type == "merge_queue":
            queue_enabled = True
        elif rule_type != "required_status_checks":
            continue
        if not isinstance(parameters, dict):
            continue
        checks = parameters.get("required_status_checks")
        if isinstance(checks, list):
            contexts += [
                str(c.get("context") or "") for c in checks if isinstance(c, dict)
            ]
    if not queue_enabled:
        return False, []
    return True, [c for c in contexts if c] or None


def _classic_contexts(protection: dict[str, Any]) -> list[str]:
    """The required-check contexts a classic branch-protection payload names."""
    checks = protection.get("required_status_checks")
    if isinstance(checks, dict):
        contexts = checks.get("contexts")
        if isinstance(contexts, list):
            return [str(c) for c in contexts]
    return []


def _build_github(
    *, repo_path: str = "", client: Any = None, **_unused: Any
) -> GithubForge:
    """The registered builder: a forge over the clone at `repo_path`.

    `client` is the seam beneath the seam — tests that script `gh` hand one in,
    so no test reaches the default and spawns a subprocess.
    """
    return GithubForge(client if client is not None else GhClient(repo=repo_path))


register_forge(DEFAULT_FORGE, _build_github)

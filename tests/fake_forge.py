"""A fake forge that is a *model of a repository*, never a call recorder (FR-004).

`RepositoryModel` is the repository: its address, its branches, and each
branch's landing policy. `FakeForge` serves every read out of that state, so
changing the model changes what the factory's own `evaluate_repo` says about it
— which is why the tests assert on the *judgment of the model*, never on which
calls were made.

**Why not `tests/fake_gh.py`.** It is a script of expected calls: it can say
that a command was issued as often as planned, but it has no repository in it
for a second write to be redundant against. (When this was written it could not
even count: its match loop consumed nothing, so an idempotence claim made
through it could not fail —
`ci/the-scripted-gh-fake-never-consumes-an-expectation`, since fixed.) The bar
this copies is `FakeGitHub` in `tests/test_ergane_init_wiring.py`: mutable
state, reads derived from it, the factory's own reader judging the object.

`gate_on` is the repository's own act rather than a test helper: 049's US4 wires
a repository by issuing exactly that change, and must mutate this model rather
than get a scripted answer back.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from factory.mergequeue.forge import (
    ALREADY_SATISFIED,
    APPLIED,
    ForgeError,
    LandingPolicy,
    LandedChange,
    Proposal,
    RepositoryDescription,
    WiringRefused,
    WiringStep,
)
from factory.mergequeue.models import CheckFailure, Finding, PrSnapshot

#: What this forge calls "the landing takes the proposal's title" — its own
#: spelling, deliberately not GitHub's, so a judgment deciding from the spelling
#: rather than from the answer fails here.
WIRED_TITLE_SOURCE = "proposal-title"


@dataclass
class BranchPolicy:
    """What one branch does to a proposal; the default is a branch nobody
    configured — gates on nothing, lands on nothing, says nothing."""

    gates_on_named_checks: bool = False
    required_checks: tuple[str, ...] = ()
    lands_without_a_human: bool = False
    landing_title_from_proposal: bool = False
    landing_title_source: str | None = None


@dataclass
class RepositoryModel:
    """One repository, as mutable state — the thing the fake forge reads.

    `visibility` defaults to `""`: *this forge has no notion of who can see a
    repository*. US2 is where a model in that shape passes readiness; in US1 the
    shared judgment still asks GitHub's questions, so a model must answer them.
    `unreachable` is what the forge says when it cannot read the repository.
    """

    address: str = "acme/app"
    default_branch: str = "main"
    visibility: str = ""
    #: 190-US3: the forge's own answer about organization ownership. `None`
    #: means the forge could not report the fact, never "not an organization".
    is_in_organization: bool | None = None
    findings: tuple[Finding, ...] = ()
    unreachable: str = ""
    #: US4: why this forge's credentials cannot change this repository. Non-empty
    #: is a forge that refuses every write, before making any of them.
    refuse_writes: str = ""
    #: US4: every change actually made to this repository, in order — the list an
    #: idempotence claim is asserted against. "The wiring ran twice" is a fact
    #: about the caller; "the repository changed twice" is a fact about the
    #: world, and only the second one can fail.
    mutations: list[str] = field(default_factory=list)
    branches: dict[str, BranchPolicy] = field(default_factory=dict)
    #: 274-US2: the landed changes this repository holds, by landed revision.
    #: A revision absent here is the landing of no change.
    landed_changes: dict[str, LandedChange] = field(default_factory=dict)
    #: 274-US2: each run artifact's files, by `(run_id, name)`, as
    #: `(path under the artifact, text)`.
    artifact_files: dict[tuple[int, str], tuple[tuple[str, str], ...]] = field(
        default_factory=dict
    )
    #: 069-US3: the heads this repository holds, name → tip. A *ref store*, not a
    #: policy table (`branches` above is what a branch does to a proposal), and
    #: the thing a rebuilt node's push collides with when a reset left it behind.
    heads: dict[str, str] = field(default_factory=dict)
    #: US3: the proposals offered to this repository. The factory is deferred
    #: through a lambda so `LandingModel` can live at the module's end, where a
    #: diff cannot shadow the two siblings building against it (trap 14).
    landings: "LandingModel" = field(default_factory=lambda: LandingModel())

    def gate_on(
        self,
        branch: str,
        checks: tuple[str, ...],
        *,
        lands_without_a_human: bool = True,
        title_source: str | None = None,
    ) -> None:
        """Make `branch` refuse a landing until exactly `checks` pass."""
        self.branches[branch] = BranchPolicy(
            gates_on_named_checks=True,
            required_checks=tuple(checks),
            lands_without_a_human=lands_without_a_human,
            landing_title_from_proposal=title_source is not None,
            landing_title_source=title_source,
        )

    def push_head(self, name: str, tip: str) -> None:
        """Somebody pushed `name` here — the repository's own act, as `gate_on` is."""
        self.heads[name] = tip

    def retire(self, name: str, archive_prefix: str) -> str:
        """Keep `name`'s tip under `archive_prefix`, then stop holding `name`.

        The archive name embeds the tip, so running this twice on a repository
        that already lost the head leaves it exactly as it was — which is what
        makes "a second reset changed nothing" a claim about the repository
        rather than about how many times a method ran.
        """
        tip = self.heads.pop(name, None)
        if tip is None:
            return ""
        archive = f"{archive_prefix}/{tip[:12]}"
        self.heads[archive] = tip
        return f"{name} archived at {archive} and removed"

    def policy_for(self, branch: str) -> BranchPolicy:
        """The branch's policy, or the unconfigured default — never a mutation."""
        return self.branches.get(branch) or BranchPolicy()

    def wire(self, branch: str, checks: tuple[str, ...]) -> tuple[WiringStep, ...]:
        """US4: the repository's own wiring act — read the state, then write.

        Nothing is written when nothing would change, which is what makes an
        idempotence claim falsifiable here: a caller that wrote unconditionally
        would leave a second entry in `mutations` even though the repository
        already said what it was asked to say.
        """
        desired = BranchPolicy(
            gates_on_named_checks=True,
            required_checks=tuple(checks),
            lands_without_a_human=True,
            landing_title_from_proposal=True,
            landing_title_source=WIRED_TITLE_SOURCE,
        )
        named = ", ".join(checks) or "(nothing declared)"
        if self.branches.get(branch) == desired:
            return (WiringStep(
                "landing policy", ALREADY_SATISFIED,
                f"'{branch}' already gates on exactly: {named}",
            ),)
        self.branches[branch] = desired
        self.mutations.append(f"landing policy on {branch}")
        return (WiringStep(
            "landing policy", APPLIED,
            f"'{branch}' now gates on exactly: {named}, lands with no human, and "
            "titles a landing from the proposal",
        ),)


class FakeForge:
    """A forge whose answers are derived from `model`, and from nothing else."""

    def __init__(self, model: RepositoryModel) -> None:
        self.model = model

    def _must_be_reachable(self) -> None:
        """A forge nobody can reach answers nothing — the FR-011 case."""
        if self.model.unreachable:
            raise ForgeError(
                "FORGE_NOT_FOUND", self.model.unreachable, self.model.unreachable
            )

    def describe_repository(self) -> RepositoryDescription:
        if self.model.unreachable:
            raise ForgeError(
                "FORGE_NOT_FOUND", "the fake forge cannot read this repository",
                self.model.unreachable,
            )
        return RepositoryDescription(
            address=self.model.address,
            default_branch=self.model.default_branch,
            visibility=self.model.visibility,
            is_in_organization=self.model.is_in_organization,
            findings=tuple(self.model.findings),
        )

    def landing_policy(self, branch: str) -> LandingPolicy:
        policy = self.model.policy_for(branch)
        return LandingPolicy(
            branch=branch,
            gates_on_named_checks=policy.gates_on_named_checks,
            required_checks=policy.required_checks,
            lands_without_a_human=policy.lands_without_a_human,
            landing_title_from_proposal=policy.landing_title_from_proposal,
            landing_title_source=policy.landing_title_source,
        )

    # --- the wiring half (049-US4) ------------------------------------------

    def apply_landing_policy(
        self, branch: str, required_checks: Sequence[str]
    ) -> tuple[WiringStep, ...]:
        """Make `branch` gate on exactly `required_checks` — or refuse, whole.

        A forge that cannot write refuses before its first act and carries the
        by-hand steps (FR-013), so this repository is never left gating on half
        of what it was asked to gate on.
        """
        if self.model.refuse_writes:
            raise WiringRefused(
                f"this forge cannot change {self.model.address}: "
                f"{self.model.refuse_writes}",
                remedies=(
                    "use an account this forge lets change repository settings",
                ),
                manual=(
                    f"1. make '{branch}' refuse a landing until these pass: "
                    f"{', '.join(required_checks)}",
                    f"2. make '{branch}' complete the landing itself once they do",
                    "3. make a landing commit take the proposal's title",
                ),
            )
        return self.model.wire(branch, tuple(required_checks))

    # --- the landing half (049-US3) -----------------------------------------
    #
    # Same rule: answers derived from `model.landings`, writes changing it, and
    # no call log to assert against — a test that passes because a method was
    # called would pass if the method did nothing.

    def find_proposal(self, head: str, *, base: str | None = None) -> Proposal | None:
        self._must_be_reachable()
        found = self.model.landings.by_head(head, base)
        return None if found is None else Proposal(found.number, found.url)

    def open_proposal(
        self, *, base: str, head: str, title: str, body_file: str
    ) -> Proposal:
        opened = self.model.landings.open(head, self.model.address, base=base)
        return Proposal(opened.number, opened.url)

    def request_landing(
        self, proposal: int, *, declared_method: str = "",
        head_revision: str | None = None,
    ) -> None:
        state = self.model.landings.require(proposal)
        if self.model.landings.refuse_landing:
            raise ForgeError(
                "FORGE_REFUSED", "this repository will not take a landing request",
                self.model.landings.refuse_landing,
            )
        state.landing_requested = True

    def observe_proposal(self, proposal: int) -> PrSnapshot:
        state = self.model.landings.require(proposal)
        return PrSnapshot(
            state=state.state,
            is_draft=False,
            auto_merge_requested=state.landing_requested,
            # Empty on purpose: this forge never heard of GitHub's status
            # vocabulary, which makes the conflict case a control.
            merge_state_status="",
            merged_at=state.merged_at,
            closed_at=None,
            failing_required_checks=state.failing_checks,
            observed_at=self.model.landings.observed_at,
            in_conflict=state.in_conflict,
            base_sha=state.base_sha,
        )

    def withdraw_landing(self, proposal: int, *, unless_queued: bool = False) -> bool:
        # This forge has no queue of its own, so nothing is ever left in one.
        self.model.landings.require(proposal).landing_requested = False
        return False

    # --- the cleanup half (069-US3) -----------------------------------------

    def close_proposal(self, proposal: int, *, note: str) -> None:
        self._must_be_reachable()
        self.model.landings.close(proposal, note=note)

    def retire_head(self, head: str, *, archive_prefix: str) -> str:
        self._must_be_reachable()
        return self.model.retire(head, archive_prefix)

    def failing_check_evidence(
        self, proposal: int, check_names: tuple[str, ...], *,
        head_revision: str | None = None,
    ) -> tuple[CheckFailure, ...]:
        state = self.model.landings.require(proposal)
        base = f"https://forge.invalid/{self.model.address}/proposals/{proposal}"
        return tuple(
            CheckFailure(
                name,
                f"{base}/checks/{name}" if name in state.failing_checks else "",
                state.logs.get(name, ""),
                "" if state.logs.get(name)
                else "log unavailable: the forge kept none for this check",
            )
            for name in check_names
        )

    # --- the evidence half (274-US2) -----------------------------------------

    def landed_change_runs(self, landed_revision: str) -> LandedChange:
        self._must_be_reachable()
        change = self.model.landed_changes.get(landed_revision)
        if change is None:
            raise ForgeError(
                "FORGE_NOT_FOUND",
                f"landed revision {landed_revision} is the merge commit of "
                "0 merged changes, not exactly one",
            )
        return change

    def download_run_artifact(
        self, run_id: int, name: str, destination: Path
    ) -> None:
        self._must_be_reachable()
        files = self.model.artifact_files.get((run_id, name))
        if files is None:
            raise ForgeError("FORGE_NOT_FOUND", f"run {run_id} kept no artifact {name}")
        root = Path(destination)
        for relative, text in files:
            target = (root / relative).resolve()
            if not target.is_relative_to(root.resolve()):
                raise ForgeError(
                    "FORGE_REFUSED", f"artifact {name} holds a file outside its folder"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")


# --- the landing half's model (049-US3) ---------------------------------------


@dataclass
class ProposalState:
    """One proposal offered to this repository, and what became of it."""
    number: int
    url: str
    head: str
    state: str = "OPEN"
    landing_requested: bool = False
    merged_at: str | None = None
    in_conflict: bool = False
    failing_checks: tuple[str, ...] = ()
    logs: dict[str, str] = field(default_factory=dict)
    #: 069-US1: the head this proposal is offered against, as this forge reports
    #: it. `None` models a forge that does not report one at all — the case the
    #: classifier has to charge rather than guess about.
    base_sha: str | None = None
    #: 069-US3: what was said on this proposal, in order. A close that leaves no
    #: note is indistinguishable from a person's mistake to whoever finds it, so
    #: the note is state the repository holds rather than an argument that went
    #: past.
    notes: list[str] = field(default_factory=list)
    #: The branch it is offered to.
    base: str = "main"


@dataclass
class LandingModel:
    """The proposals a repository holds — mutable state, not a script.

    Its methods are *acts*: things a forge or a person does, after which the test
    asks the factory what it makes of the result. `refuse_landing`, when
    non-empty, is a repository that will not take a landing request at all.
    """

    proposals: dict[int, ProposalState] = field(default_factory=dict)
    next_number: int = 1
    refuse_landing: str = ""
    observed_at: str = "2026-08-16T10:05:00Z"

    def open(
        self, head: str, address: str = "acme/app", *, base: str = "main"
    ) -> ProposalState:
        """Offer `head`, reusing the open proposal for it — one landing per head."""
        existing = self.by_head(head, base)
        if existing is not None:
            return existing
        number = self.next_number
        self.next_number += 1
        self.proposals[number] = ProposalState(
            number, f"https://forge.invalid/{address}/proposals/{number}", head, base=base
        )
        return self.proposals[number]

    def by_head(self, head: str, base: str | None = None) -> ProposalState | None:
        """The *open* proposal for `head`, if this repository holds one."""
        for proposal in self.proposals.values():
            if (proposal.head == head and proposal.state == "OPEN"
                    and base in (None, proposal.base)):
                return proposal
        return None

    def require(self, number: int) -> ProposalState:
        """The proposal, or a forge refusal — an unknown handle is not silence."""
        found = self.proposals.get(number)
        if found is None:
            raise ForgeError("FORGE_NOT_FOUND", f"no proposal {number} here", "")
        return found

    def land(self, number: int, *, at: str = "2026-08-16T10:04:00Z") -> None:
        """The forge landed it."""
        proposal = self.require(number)
        proposal.state, proposal.merged_at = "MERGED", at

    def close(self, number: int, *, note: str) -> None:
        """069-US3: it was closed without landing, and this is what was said."""
        proposal = self.require(number)
        proposal.state = "CLOSED"
        proposal.notes.append(note)

    def fail_checks(self, number: int, checks: tuple[str, ...], *, log: str = "") -> None:
        """The named gates failed, and this is what they left behind."""
        proposal = self.require(number)
        proposal.failing_checks = checks
        proposal.logs = {name: log for name in checks} if log else {}

    def target_moved(self, number: int) -> None:
        """The target moved under it: the change no longer applies."""
        self.require(number).in_conflict = True

    def base_advanced(self, number: int, sha: str) -> None:
        """Something landed: the head this proposal is offered against is now `sha`."""
        self.require(number).base_sha = sha

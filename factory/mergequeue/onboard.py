"""The pure onboarding judgment: what a forge reported + gates → findings.

`onboard_target_repo` (the activity) reads a repository through a forge: what it
calls the repository, what the branch a landing goes into does to a proposal,
and the clone's committed `factory.yaml`. This module turns those readings into a
`TargetRepoProfile` whose `findings` say, one check at a time, whether the repo
is ready for the factory to dispatch against it. It is pure — no forge, no git,
no filesystem, no clock — so it is table-tested with no fakes at all
(`tests/test_onboard.py`).

049's US2 made these questions forge-neutral: they were three settings only
GitHub has, so a target elsewhere failed onboarding not for being unready but
because they did not apply (D-046). Nothing here spells one forge's
configuration; `tests/test_forge_readiness.py` reads this source to keep it so.

- **`gated_landing`** (Q2) — the branch must refuse a landing until *named*
  checks pass: the gates the manifest declares are the gates the forge runs.
- **`autonomous_landing`** (Q3) — and then complete the merge itself, separate
  because separately actionable: a branch that gates and waits for a click is
  one this factory cannot land through (D-024).
- **`factory_yaml`** — the repo must commit a valid, non-empty-gated
  `factory.yaml`. A missing or malformed manifest is a failing finding carrying
  the 002 loader's error, never a pass by default: a verifier that shrugged at
  a broken manifest would find no gates, therefore see nothing fail.
- **`landing_title`** (Q5) — the commit the forge writes when it lands must
  carry the proposal's title, because `ergane spec landed` reads the story out
  of that subject line. The forge's spelling of the setting travels as evidence
  and its remedy as the fix; neither is decided here.
- **`gate_check:<gate>`** — every declared gate must have a required check
  named *exactly* after it. The naming convention is the contract between
  `factory.yaml` and the repo's CI; a declared gate with no matching check
  would land a PR that never runs that gate.
- **`noop_gate:<gate>`** — and the command behind that check must be able to
  fail. 061's US3: `gate_check` asked only whether the two names matched, so a
  gate declared as `true` — which the init interview itself wrote on any repo
  whose tree suggested no command — satisfied it and printed as a pass. Every
  word of that pass was true and it described a repository that lands whatever
  an agent writes. This is the one finding here that does **not** fail the
  report (`Severity.WARNING`, FR-009): an operator evaluating Ergane without
  gates is making a choice, and the requirement is that the choice be visible,
  not that it be forbidden. A wall in front of it is edited around, and what
  replaces it is a no-op nothing recognises.
- **`unknown_check:<name>`** — every required check must map back to a declared
  gate. Deterministic gates only is FR-003 made structural: a required check
  that is not a declared gate is a check the factory does not control, and this
  is precisely what keeps the LLM judge out of CI.

Each check fails closed: `passed` is the conjunction over `Finding.blocking`,
and a repo that fails any *blocking* check is rejected for dispatch with
instructions for the operator (spec US3 AS2).
What a forge alone knows arrives on `RepositoryDescription.findings` and is
appended here without this module knowing what it means (FR-007) — which is how
a forge-specific rule fails a repository without the judgment learning that
forge's vocabulary, and is where the rule that a GitHub repo must be public now
lives.

**034 US4 extends this judgment; it does not fork it.** `ergane init --check`
gathers four more facts and passes them as `init_facts`; the 003 dispatch path
passes nothing and sees exactly the checks it always saw, so a check added here
can never start refusing a dispatch it used to allow. Both doors share this
function, so the gate↔check parity an operator reads at their terminal is the
same `Finding`, detail and all, the interpreter reads at dispatch (FR-010). The
added checks are `runtime_root_ignored` (whose detail names the exact
`.gitignore` line, because a runtime root reaching git history is how a node
commits its own transcripts onto a landing branch), `runtime_root_migration`
(only for a repo still on legacy `.factory/`, trap 12), `registry_entry`,
`landing_branch`, and one `control_plane` summary over 033's probes — a summary
because the control plane is a property of the host rather than of this repo,
and `ergane install --verify` renders its checks individually.

**034 US6 adds one more**: `roadmap_schedule`, failing when the repo has no
Temporal schedule, when the one it has is paused, and when that schedule's
arguments disagree with the committed manifest. Here rather than in a second
judgment for the reason the rest of this module exists — "ready" is decided in
exactly one place, and a joined repo with no scheduler is not ready.

**104 US6 adds `engine_container`**, and it is the first finding here that is
*conditional on the host*: a repo the engine container does not mount is one the
supervisor refuses to start against (088 FR-009), but only on a host that runs
that tier at all. `engine_project_dir` is empty everywhere else and the check
renders nothing — "not applicable" is a claim a passing finding cannot make.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

from factory.constitution import DEFAULT_FLOOR_VERSION
from factory.mergequeue.forge import LandingPolicy, RepositoryDescription
from factory.mergequeue.governance import (
    AccountExecutionDeclaration,
    account_execution_evaluation_requested,
    account_execution_finding,
    execution_readings,
    observation_from_reading,
)
from factory.mergequeue.models import Finding, Severity, TargetRepoProfile
from factory.verify.factory_yaml import MANIFEST_NAME


@dataclass(frozen=True)
class InitFacts:
    """What `ergane init --check` gathered, for this module to judge (034 FR-010).

    Facts only — every field is something the CLI read from git, the registry or
    033's probes — so the judgment over them stays pure and table-testable. The
    `None` fields are "could not be determined", and each renders a *failing*
    finding: `control_plane=()` with no error fails, because unknown readiness is
    not readiness.
    """

    #: Absolute path of the repository judged; quoted in every remedy.
    repo_root: str
    #: 064 US2.  The directory the operator pointed `ergane init` at, when a
    #: caller knew one.  Empty means "not stated" — a programmatic caller named
    #: the repository outright, so nothing was resolved upwards to report.
    invocation_dir: str = ""
    #: The root this repo has — `.ergane`, or `.factory` when unmigrated.
    runtime_root: str = ".ergane"
    runtime_root_is_legacy: bool = False
    runtime_root_ignored: bool = True
    #: The other name's directory, when it is here too and git would commit it.
    unignored_runtime_roots: tuple[str, ...] = ()
    #: The `.gitignore` a remedy would edit, so the fix is copy-pasteable.
    gitignore: str = ""
    registry_path: str = ""
    #: The slug whose entry points here, or None when no entry does.
    registry_slug: str | None = None
    registry_error: str | None = None
    #: The manifest's landing branch, or None when the manifest did not load.
    landing_branch: str | None = None
    landing_branch_exists: bool = False
    #: 033's probe findings, carried through rather than re-derived.
    control_plane: tuple[Finding, ...] = field(default_factory=tuple)
    control_plane_error: str | None = None
    #: 034 US6.  The schedule this repo's slug names, and what is wrong with it.
    #: The defaults fail closed on purpose: a caller that gathered nothing has
    #: not established that a scheduler exists, and a repo with no scheduler is
    #: one whose `ready` specs dispatch nothing.
    schedule_id: str = ""
    schedule_present: bool = False
    schedule_paused: bool = False
    #: One line per declared field the live schedule states differently.
    schedule_drift: tuple[str, ...] = field(default_factory=tuple)
    #: Why the schedule could not be read at all — unreachable engine, or no
    #: registry entry naming the slug that would identify it.
    schedule_error: str | None = None
    #: 104 US6.  The engine container project's directory, or "" on a host that
    #: does not run the container tier at all.  A directory rather than a bool
    #: because "" means *not applicable*: the judgment below renders no finding
    #: for a tier this host does not have, and a host that has one is judged
    #: against it by name.
    engine_project_dir: str = ""
    #: Whether that project mounts this repository at its own path.
    engine_repo_mounted: bool = False
    #: Why the project could not be read — a hand-mangled compose, most likely.
    engine_error: str | None = None
    #: 057/US1. Path to the declared standards document, or "" when the manifest
    #: did not load so the check cannot know one. A missing file is a failing
    #: readiness finding: a repository the factory dispatches against has
    #: nothing to hold its agents to.
    standards_path: str = ""
    standards_exists: bool = False
    #: 057/US3. The floor version recorded in the seeded standards document, or
    #: None when the document does not record one (e.g. a hand-written file).
    standards_recorded_version: str | None = None
    #: 057/US3. The installed Ergane floor version to compare against.
    installed_floor_version: str = DEFAULT_FLOOR_VERSION


def evaluate_repo(
    *,
    repo: str,
    reading: "RepositoryDescription",
    policy: "LandingPolicy",
    declared_gates: Sequence[str],
    gate_commands: Mapping[str, str] | None = None,
    boundary_only_gates: Sequence[str] | None = None,
    account_execution: AccountExecutionDeclaration | None = None,
    factory_yaml_error: str | None = None,
    init_facts: "InitFacts | None" = None,
) -> TargetRepoProfile:
    """Judge a repository's two readings against what the factory needs.

    Each argument is something the caller already read; this holds no I/O.
    `reading` answers Q1 and carries what only this forge knows (FR-007),
    appended without understanding it and read *first*, so a forge-authored
    refusal lands where an operator has always found the repo's own health.
    `policy` answers Q2, Q3 and Q5 for the branch a landing goes into and
    carries the checks it requires, so Q4 can be asked without knowing where a
    forge keeps them. `factory_yaml_error` is the 002 loader's message — a
    broken manifest fails, never passes by default.

    `gate_commands` is 061-US3's addition: the command each declared gate runs,
    so Q4 can ask whether the gate *can fail* and not only whether its name
    matches a check. It is additive and defaults to nothing, and "not stated" is
    deliberately not "declared empty" — a caller that gathered no commands
    reports exactly the findings it reported before, rather than calling every
    gate a no-op.

    `boundary_only_gates` is 128-US2's addition, read off the same loaded
    manifest (FR-010): the gates the operator declared as binding the boundary
    alone. A declared gate the landing branch does not require is then a
    *choice* rather than a defect — the gate still runs for every node at the
    boundary (`_run_gate_list_from_config` iterates every declared gate) — so
    the parity finding becomes a warning that names the gate and never a
    refusal. Same rule as `gate_commands`: a caller that says nothing reports
    exactly what it reported before, because the exemption is the operator's
    declaration, not this judgment's guess.
    """

    observation = observation_from_reading(repo, reading)
    # The non-landing pilot is a fallback for a private target that the forge
    # says is otherwise ineligible.  A private Enterprise target whose forge
    # finding is already green follows the ordinary landing path. A forge that
    # could only warn leaves the question to the branch, and one that gates
    # nothing answers it as ineligible.
    evaluation_requested = account_execution is not None or (
        account_execution_evaluation_requested(None, observation)
        and any(
            finding.blocking or not (finding.passed or policy.gates_on_named_checks)
            for finding in reading.findings
        )
    )
    execution_finding = (
        account_execution_finding(account_execution, observation)
        if evaluation_requested
        else None
    )
    execution_allowed = execution_finding is not None and execution_finding.passed
    findings: list[Finding] = []
    if execution_finding is not None and execution_allowed:
        findings.extend(execution_readings(reading.findings))
        findings.append(execution_finding)
    elif execution_finding is not None:
        findings.extend(reading.findings)
        findings.append(execution_finding)
    else:
        findings.extend(reading.findings)

    # Q2: the branch must refuse a landing until named checks pass, and Q3: it
    # must then finish the job itself. One forge may answer both from a single
    # setting; that is its coincidence, not a property of forges, so they are
    # two findings and an operator is told which one is missing.
    if not execution_allowed:
        _gated_landing_finding(findings, policy)
        _autonomous_landing_finding(findings, policy)

    # The manifest must be present, valid, and declare gates. A broken manifest
    # is a failing finding carrying the loader's error — never a shrug that
    # would read as "no gates, so nothing to fail".
    _manifest_finding(findings, factory_yaml_error)

    # Q5: the landing commit must carry the proposal's title so the landing
    # grammar survives the merge. A forge that would not say fails closed,
    # matching the factory_yaml precedent.
    if not execution_allowed:
        _landing_title_finding(findings, policy)

    # Q4: the gate ↔ check mapping, by name (position is irrelevant), and
    # whether the command behind the matched check can fail at all (061 US3).
    # 128-US2: the operator's boundary-only declaration rides in beside the
    # commands, so the parity question for a listed gate is "is this the
    # declared arrangement?" rather than "is this gate missing?".
    declared = set(declared_gates)
    required = set(policy.required_checks)
    commands: Mapping[str, str] = gate_commands or {}
    boundary_only = set(boundary_only_gates or ())
    if not execution_allowed:
        for gate in declared:
            _gate_check_finding(
                findings,
                gate,
                gate in required,
                commands.get(gate),
                boundary_only,
            )
        for check in sorted(required - declared):
            _unknown_check_finding(findings, check)

    # Init's own checks, when the caller gathered them (034 FR-010). Appended
    # rather than interleaved so the 003 report an operator already knows how to
    # read does not change shape underneath them.
    findings.extend(evaluate_init_facts(init_facts))

    return TargetRepoProfile.from_readiness(
        repo=repo,
        reading=reading,
        policy=policy,
        declared_gates=tuple(declared_gates),
        findings=tuple(findings),
        # `blocking` rather than `passed`: the no-op gate finding is a fact an
        # operator must see and may keep, and a verdict that read it as a
        # refusal would fail every repository that had deliberately turned its
        # gates off (061 FR-009).
        passed=not any(f.blocking for f in findings),
    )


# --- the checks ----------------------------------------------------------------


def _gated_landing_finding(findings: list[Finding], policy: "LandingPolicy") -> None:
    if policy.gates_on_named_checks:
        findings.append(Finding(
            "gated_landing", True,
            f"{policy.branch} refuses a landing until its named checks pass",
        ))
    else:
        findings.append(Finding(
            "gated_landing", False,
            f"{policy.branch!r} does not refuse a landing until named checks pass, "
            "so a change could land with no gate having run; configure the branch "
            "to require the gates this repository declares",
        ))


def _autonomous_landing_finding(
    findings: list[Finding], policy: "LandingPolicy"
) -> None:
    if policy.lands_without_a_human:
        findings.append(Finding(
            "autonomous_landing", True,
            f"{policy.branch} completes a landing without a human",
        ))
    else:
        findings.append(Finding(
            "autonomous_landing", False,
            f"{policy.branch!r} will not complete a landing without a human; this "
            "factory has no human in the loop by construction (D-024), so configure "
            "the branch to land a proposal itself once its named checks pass",
        ))


def _manifest_finding(
    findings: list[Finding], factory_yaml_error: str | None
) -> None:
    if factory_yaml_error is None:
        findings.append(Finding("factory_yaml", True, "manifest is valid"))
    else:
        findings.append(
            Finding(
                "factory_yaml",
                False,
                f"manifest failed to load: {factory_yaml_error} — fix the "
                "manifest so the repo declares its gates",
            )
        )


def _landing_title_finding(findings: list[Finding], policy: "LandingPolicy") -> None:
    if policy.landing_title_from_proposal:
        findings.append(Finding(
            "landing_title", True, "a landing commit takes the proposal's title",
        ))
        return

    if policy.landing_title_source is None:
        observed = "the forge would not report its title source, so it is unreadable"
    else:
        observed = f"the forge reports its title source as {policy.landing_title_source!r}"

    findings.append(Finding(
        "landing_title", False,
        f"a landing commit will not take the proposal's title — {observed}; "
        "`ergane spec landed` reads a story out of the landed subject line, so a "
        "landing titled from anything else is work this factory cannot see it did"
        + (f" — {policy.landing_title_remedy}" if policy.landing_title_remedy else ""),
    ))


#: Commands that exit 0 having run nothing (061 FR-008). `true` and `:` are the
#: shell's two canonical do-nothings; the empty string is what a gate reaches by
#: declaring the key and writing nothing after it. The absolute paths are here
#: because `bash -c /bin/true` is the same gate wearing a longer name, and a set
#: that recognised only the bare word would be trivially stepped around by
#: accident. This is a floor, not a proof: no finite table can decide whether an
#: arbitrary shell command can fail, and this one does not try — it names the
#: spellings that mean "no gate" on purpose.
_NOOP_GATE_COMMANDS = frozenset({"", "true", ":", "/bin/true", "/usr/bin/true"})


def _is_noop_gate_command(command: str | None) -> bool:
    """Whether `command` is a gate that cannot fail — `None` being "not stated".

    The `None` case is load-bearing and is not the same as `""`: a caller that
    gathered no commands has said nothing about this gate, while a manifest
    declaring an empty command has said something specific. Collapsing them
    would make every call site that has not been taught to pass commands report
    every gate as a no-op.

    Stripped before matching, because the command is handed to `bash -c`, which
    does its own word splitting: `"  true  "` runs `true` and a command that is
    only whitespace runs nothing at all.
    """
    if command is None:
        return False
    return command.strip() in _NOOP_GATE_COMMANDS


def _noop_gate_finding(findings: list[Finding], gate: str, command: str) -> None:
    """Name the gate that cannot fail, and do not fail the run for it.

    Worded so the consequence is true whatever else the repository declares: a
    single no-op among real gates leaves the others deciding, while a repository
    whose gates are *all* like this one has no gate that can fail. Both readings
    are in the sentence, because the finding is per gate and the danger is not.
    """
    findings.append(
        Finding(
            f"noop_gate:{gate}",
            False,
            f"gate '{gate}' is declared as {command!r}, a command that exits 0 "
            "without running anything — a gate that cannot fail, which is not a "
            f"pass. Nothing '{gate}' is meant to check can refuse a landing, and "
            f"if every gate this repository declares is like '{gate}', no gate "
            "can fail and this factory lands whatever an agent writes. Declare "
            "the command that decides this repository's green, or keep it and "
            "read this line as the choice it is",
            Severity.WARNING,
        )
    )


def _gate_check_finding(
    findings: list[Finding],
    gate: str,
    matched: bool,
    command: str | None = None,
    boundary_only: set[str] | None = None,
) -> None:
    """The gate ↔ check parity finding, and 061-US3's no-op finding beside it.

    A matched gate whose command is a no-op reports the no-op *instead of* the
    parity pass. The pass is not false — the check really does exist — but it is
    the line an operator read as "gates work", and leaving it in beside the
    warning would leave the reassurance intact next to the reason not to be
    reassured. An *unmatched* gate keeps its failing parity finding and gets the
    no-op finding as well: those are two independent problems and reporting only
    one of them would be the masking this module forbids.

    128-US2 adds the operator's own answer to the parity question. The gate
    still runs — `_run_gate_list_from_config` iterates every declared gate
    before a node opens a pull request — so a listed gate whose landing branch
    requires no check is the arrangement the manifest describes, and the
    finding reports the choice as a warning (FR-005) instead of refusing it.
    A listed gate that *is* required is a manifest that drifted (FR-006): the
    list describes a gate that now binds the queue too, which is a stale
    declaration rather than a broken repository, and also only a warning. An
    unlisted gate keeps today's blocking finding byte-for-byte (FR-007) — the
    typo case the check exists for — and severity is passed explicitly in both
    branches, following `_noop_gate_finding`, because widening `blocking`
    would soften `unknown_check:` too (FR-008).
    """
    if command is not None and _is_noop_gate_command(command):
        _noop_gate_finding(findings, gate, command)
        if matched:
            return

    if matched and not (boundary_only and gate in boundary_only):
        findings.append(
            Finding(f"gate_check:{gate}", True, f"required check '{gate}' exists")
        )
    elif matched:
        findings.append(
            Finding(
                f"gate_check:{gate}",
                False,
                f"gate '{gate}' is listed in boundary_only_gates but the landing "
                f"branch requires a check named '{gate}', so the declaration is "
                "stale: the list says the gate binds the boundary alone, and the "
                "branch now demands it too — remove the stale entry, or drop the "
                "required check, whichever matches what this repository is meant "
                "to do",
                Severity.WARNING,
            )
        )
    elif boundary_only and gate in boundary_only:
        findings.append(
            Finding(
                f"gate_check:{gate}",
                False,
                f"gate '{gate}' is declared in {MANIFEST_NAME} and listed in "
                "boundary_only_gates, so the landing branch's requiring no check "
                f"named '{gate}' is the declared arrangement — the gate still "
                "runs for every node at the boundary, and this report is where "
                "the choice stays visible",
                Severity.WARNING,
            )
        )
    else:
        findings.append(
            Finding(
                f"gate_check:{gate}",
                False,
                f"gate '{gate}' is declared in {MANIFEST_NAME} but the landing "
                f"branch requires no check named '{gate}' — add it to the "
                "branch's required checks so the forge runs the gate the "
                "factory declares",
            )
        )


def _unknown_check_finding(findings: list[Finding], check: str) -> None:
    findings.append(
        Finding(
            f"unknown_check:{check}",
            False,
            f"required check '{check}' is not a declared gate in {MANIFEST_NAME} — "
            "deterministic gates only (FR-003): a required check must map to a "
            "declared gate, so the LLM judge can never be a CI check",
        )
    )


# --- 034 US4: the checks init's own facts answer -------------------------------


def evaluate_init_facts(init_facts: "InitFacts | None") -> tuple[Finding, ...]:
    """Judge the facts `ergane init --check` gathered — or nothing, when it did not.

    Split out of `evaluate_repo` for one reason: `onboard_target_repo` short
    circuits into `_profile_from_gh_failure` when `gh` cannot read the repo, and
    a repo with no GitHub remote is exactly the repo whose *local* findings
    matter most. Both paths call this, so a `gh` refusal never masks the
    gitignore check ("no failure masking another").

    Every check renders unconditionally: no early return, no exception skipping
    the rest. An unknown answer is a failing finding, never an absent one.
    """
    if init_facts is None:
        return ()

    findings: list[Finding] = []
    _resolved_root_finding(findings, init_facts)
    _runtime_root_findings(findings, init_facts)
    _registry_finding(findings, init_facts)
    _landing_branch_finding(findings, init_facts)
    _standards_finding(findings, init_facts)
    _control_plane_finding(findings, init_facts)
    _roadmap_schedule_finding(findings, init_facts)
    _engine_container_finding(findings, init_facts)
    return tuple(findings)


def _resolved_root_finding(findings: list[Finding], facts: "InitFacts") -> None:
    """Which repository this report is about — first, and as a finding (064 FR-008).

    The near-miss that produced 064 was caught from a header line the reporter
    happened to read, and a header is not the surface an operator scans: the
    findings are.  So the root is named where they are looking, above every
    finding that goes on to say something about it, and it says so whether or
    not anything was resolved upwards — a line that appeared only in the
    ambiguous case is one nobody learns to look for.

    It never fails.  Resolving upwards is not a defect in the repository — the
    operator was asked and consented before init wrote anything (FR-005) — and
    the exit code of `--check` is a claim about readiness, which a directory the
    command was typed in cannot change.
    """
    if facts.invocation_dir and facts.invocation_dir != facts.repo_root:
        findings.append(Finding(
            "resolved_root", True,
            f"this report is about {facts.repo_root}, resolved by walking up from "
            f"{facts.invocation_dir}, which is not a repository root — run "
            f"`ergane init {facts.repo_root}` to name it outright",
        ))
        return
    findings.append(
        Finding("resolved_root", True, f"this report is about {facts.repo_root}")
    )


def _runtime_root_findings(findings: list[Finding], facts: "InitFacts") -> None:
    """The runtime root must be ignored by git — the root this repo *has*.

    Trap 12: a repo that never ran `ergane repo migrate-runtime-root` keeps its
    state in `.factory/`. Demanding `.ergane/` there reports a failure the
    operator cannot act on while missing the directory actually holding their
    evidence, so the resolved root is judged and the legacy name earns a second
    finding naming its remedy.

    The other name is judged too when it is there: several stores still default
    to `.factory/`, so a migrated repository can hold live state in both.
    """
    root = facts.runtime_root
    exposed = (() if facts.runtime_root_ignored else (root,)) + (
        facts.unignored_runtime_roots
    )
    if not exposed:
        findings.append(
            Finding("runtime_root_ignored", True, f"{root}/ is ignored by git")
        )
    else:
        names = " and ".join(f"{name}/" for name in exposed)
        lines = " and ".join(f"`{name}/`" for name in exposed)
        one = len(exposed) == 1
        findings.append(
            Finding(
                "runtime_root_ignored",
                False,
                f"{names} {'is' if one else 'are'} not ignored by git; add the "
                f"{'line' if one else 'lines'} {lines} to "
                f"{facts.gitignore} — the runtime root holds worktrees, session "
                "transcripts and verification evidence, and one that reaches git "
                "history lands megabytes of agent output on a landing branch",
            )
        )

    if facts.runtime_root_is_legacy:
        findings.append(
            Finding(
                "runtime_root_migration",
                False,
                f"this repository's runtime root is still the legacy {root}/; run "
                "`ergane repo migrate-runtime-root` to move it to .ergane/",
            )
        )


def _registry_finding(findings: list[Finding], facts: "InitFacts") -> None:
    """The engine must know where this repo is; the registry is how it knows."""
    if facts.registry_error is not None:
        findings.append(
            Finding(
                "registry_entry",
                False,
                f"the engine registry {facts.registry_path} could not be read: "
                f"{facts.registry_error} — it is a cache: re-derive it with "
                f"`ergane repo rebuild {facts.repo_root}`",
            )
        )
        return

    if facts.registry_slug is not None:
        findings.append(
            Finding(
                "registry_entry",
                True,
                f"registered as '{facts.registry_slug}' in {facts.registry_path}",
            )
        )
        return

    findings.append(
        Finding(
            "registry_entry",
            False,
            f"no entry in the engine registry {facts.registry_path} points at "
            f"{facts.repo_root}; run `ergane init` here to register it — the "
            "committed manifest is what makes a repo managed, but the engine "
            "cannot enumerate repos it has no pointer to",
        )
    )


def _landing_branch_finding(findings: list[Finding], facts: "InitFacts") -> None:
    """The branch the manifest declares must be a branch the repo has."""
    if facts.landing_branch is None:
        findings.append(
            Finding(
                "landing_branch",
                False,
                "the landing branch could not be judged: this repository's "
                "manifest did not load (see the factory_yaml finding)",
            )
        )
        return

    branch = facts.landing_branch
    if facts.landing_branch_exists:
        findings.append(
            Finding("landing_branch", True, f"landing branch '{branch}' exists")
        )
        return

    findings.append(
        Finding(
            "landing_branch",
            False,
            f"the manifest declares `landing_branch: {branch}` but "
            f"{facts.repo_root} has no such branch; create it with "
            f"`git -C {facts.repo_root} branch {branch}`, or declare the branch "
            "this repository actually lands on",
        )
    )


def _control_plane_finding(findings: list[Finding], facts: "InitFacts") -> None:
    """One summary finding over 033's probes, carrying their detail through.

    Fails closed three ways: the probes could not run, some probe failed, or no
    probe ran at all. The last is the one worth naming — "reachable" because
    nothing was probed would be worse than no check. A probe the caller left
    un-run arrives as a warning, and is the third case when it is all there is.
    """
    if facts.control_plane_error is not None:
        findings.append(
            Finding(
                "control_plane",
                False,
                f"the control plane could not be probed: {facts.control_plane_error}"
                " — `ergane install --verify` reports each subsystem separately",
            )
        )
        return

    passed: list[Finding] = []
    failed: list[Finding] = []
    unrun: list[Finding] = []
    for probe in facts.control_plane:
        if probe.passed:
            passed.append(probe)
        elif probe.blocking:
            failed.append(probe)
        else:
            unrun.append(probe)

    if not passed and not failed:
        findings.append(
            Finding(
                "control_plane",
                False,
                "no control-plane probe ran, so control-plane readiness is "
                "unknown; run `ergane install --verify` to see why",
            )
        )
        return

    # Named, never counted: a probe this door left out is neither a pass nor a
    # failure, and a report that omitted it would claim more than was checked.
    left_out = "".join(f"; {probe.check}: {probe.detail}" for probe in unrun)

    if not failed:
        findings.append(
            Finding(
                "control_plane",
                True,
                f"control plane reachable: {len(passed)} probes passed "
                f"({', '.join(probe.check for probe in passed)}){left_out}",
            )
        )
        return

    reasons = "; ".join(f"{probe.check}: {probe.detail}" for probe in failed)
    findings.append(
        Finding(
            "control_plane",
            False,
            f"{len(failed)} of {len(passed) + len(failed)} control-plane probes "
            f"failed — {reasons}{left_out}",
        )
    )


def _roadmap_schedule_finding(findings: list[Finding], facts: "InitFacts") -> None:
    """The repo must have a scheduler, running, pointed here (034 FR-016).

    One finding whose detail names *every* problem found rather than the first:
    a schedule both paused and drifted has two things wrong with it, and naming
    only one would be the masking this judgment forbids.  Each failure ends in
    the command that fixes it — the operator reading it is at a terminal.
    """
    if facts.schedule_error is not None:
        findings.append(
            Finding(
                "roadmap_schedule",
                False,
                "this repository's roadmap schedule could not be judged: "
                f"{facts.schedule_error}",
            )
        )
        return

    if not facts.schedule_present:
        findings.append(
            Finding(
                "roadmap_schedule",
                False,
                f"no roadmap schedule '{facts.schedule_id}' exists on the control "
                f"plane, so no tick will ever dispatch {facts.repo_root}'s specs — "
                f"run `ergane init {facts.repo_root}` to create it; flipping a spec "
                "to `ready` without one does nothing, with no error",
            )
        )
        return

    problems: list[str] = []
    if facts.schedule_paused:
        problems.append(
            "it is paused, so no tick will start a run — resume it with "
            "`ergane roadmap resume <specs root>` when you mean dispatch to run"
        )
    for line in facts.schedule_drift:
        problems.append(line)

    if not problems:
        findings.append(
            Finding(
                "roadmap_schedule",
                True,
                f"roadmap schedule '{facts.schedule_id}' is running and matches "
                "the manifest",
            )
        )
        return

    remedy = f" — re-run `ergane init {facts.repo_root}`" if facts.schedule_drift else ""
    findings.append(
        Finding(
            "roadmap_schedule",
            False,
            f"roadmap schedule '{facts.schedule_id}' disagrees with this "
            f"repository: {'; '.join(problems)}{remedy}",
        )
    )


def _engine_container_finding(findings: list[Finding], facts: "InitFacts") -> None:
    """On a container-tier host, the engine must mount this repo (104 US6-S1).

    Rendered only where the tier exists.  The generated project on disk *is* the
    record that this host runs the engine container (104 R1), so a host with no
    project is not judged against a requirement it does not have — an absent
    finding here means "not applicable", which a passing one could not say.

    What it catches is the state the supervisor's same-path check refuses at
    startup (088 FR-009): a repo registered after the engine came up, mounted
    nowhere, invisible to it.  The remedy is the same verb in both places.
    """
    if not facts.engine_project_dir:
        return

    if facts.engine_error is not None:
        findings.append(
            Finding(
                "engine_container",
                False,
                f"the engine container project at {facts.engine_project_dir} could "
                f"not be read, so whether it mounts {facts.repo_root} is unknown: "
                f"{facts.engine_error} — re-run `ergane install`, which regenerates "
                "the project it names",
            )
        )
        return

    if not facts.engine_repo_mounted:
        findings.append(
            Finding(
                "engine_container",
                False,
                f"the engine container project at {facts.engine_project_dir} does "
                f"not mount {facts.repo_root} at its own path, so the engine cannot "
                f"see this repository — run `ergane init {facts.repo_root}` to "
                "regenerate the mount list and reconcile the engine; without it the "
                "supervisor refuses at startup and a dispatch here finds no worktree",
            )
        )
        return

    findings.append(
        Finding(
            "engine_container",
            True,
            f"the engine container project at {facts.engine_project_dir} mounts "
            f"{facts.repo_root} at its own path",
        )
    )


def _standards_finding(findings: list[Finding], facts: "InitFacts") -> None:
    """A repository managed by Ergane must declare and contain a standards document."""
    if not facts.standards_path:
        findings.append(
            Finding(
                "standards",
                False,
                "the manifest does not declare a standards document; run "
                f"`ergane init {facts.repo_root}` to have one seeded at the "
                "default path",
            )
        )
        return

    if not facts.standards_exists:
        findings.append(
            Finding(
                "standards",
                False,
                f"the manifest declares `standards: {facts.standards_path}` but "
                f"{facts.repo_root}/{facts.standards_path} does not exist; run "
                f"`ergane init {facts.repo_root}` to seed it",
            )
        )
        return

    # The existence check is the readiness gate; it passes before the advisory
    # age check is added, so an out-of-date floor never blocks readiness.
    findings.append(
        Finding(
            "standards",
            True,
            f"standards document {facts.standards_path} exists",
        )
    )

    _standards_floor_finding(findings, facts)


def _standards_floor_finding(findings: list[Finding], facts: "InitFacts") -> None:
    """Report whether the seeded floor is current, behind, or unknown.

    Advisory only (FR-019). A missing recorded version means the document was
    written by hand and is not behind; an older recorded version is information
    for the operator, never a blocker.
    """
    if facts.standards_recorded_version is None:
        findings.append(
            Finding(
                "standards_floor",
                False,
                f"{facts.standards_path} records no floor version, so its age is "
                "unknown — a hand-written document is not behind; run "
                f"`ergane init {facts.repo_root}` if you want it seeded from the "
                f"installed floor ({facts.installed_floor_version})",
                Severity.WARNING,
            )
        )
        return

    if facts.standards_recorded_version == facts.installed_floor_version:
        findings.append(
            Finding(
                "standards_floor",
                True,
                f"{facts.standards_path} is at the installed floor version "
                f"({facts.installed_floor_version})",
            )
        )
        return

    findings.append(
        Finding(
            "standards_floor",
            False,
            f"{facts.standards_path} was seeded from floor "
            f"{facts.standards_recorded_version}, and the installed floor is "
            f"{facts.installed_floor_version} — newer starter material exists; "
            "this is information, not a defect, and the document is left unchanged",
            Severity.WARNING,
        )
    )

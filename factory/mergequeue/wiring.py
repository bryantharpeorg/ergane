"""034/US3: making true what `onboard.py` judges — GitHub's half of it.

049's US4 put wiring on the forge seam, and this became the `github` forge's
implementation of `apply_landing_policy` (FR-012): unchanged, not reverted and
not rewritten, reached only through `GithubForge`. What crossed the seam is the
*record* — `WiringStep`, `WiringRefused` and the three status words now live in
`factory/mergequeue/forge.py`, because every forge reports its acts in them and
a neutral forge cannot import GitHub's module to say so. They are imported back
here, so `wiring.WiringRefused` still names the one class it always did.

`evaluate_repo` (beside this file) decides whether a repo is dispatchable, and
`EpicWorkflow._onboard_target` runs that decision at *every* epic start. Until
now the only way to satisfy it was `gh` surgery by hand. This module changes the
repo until that judgment passes, reporting every act. Of its five checks,
`factory_yaml` is US1's scaffold and `visibility` is refused here (D-007); the
queue, the squash title and gate<->check parity are what this applies.

Merge-queue eligibility
-----------------------

GitHub's documented availability rule (the vendor sentence this module uses):

    "Pull request merge queues are available in any public repository owned by an organization, or in private repositories owned by organizations using GitHub Enterprise Cloud."

That rule is the source of truth for the precondition below. Expressed as a
matrix over (owner type, visibility):

    owner type    | visibility | eligible?
    Organization  | public     | yes
    Organization  | private    | only when its plan is Enterprise Cloud
    Organization  | internal   | yes (internal exists only under an enterprise account)
    User          | public     | no  (organization ownership required)
    User          | private    | no  (both properties missing)
    User          | internal   | no  (GitHub has no user-owned internal repository)

`INTERNAL` is GitHub's third visibility, offered only to organizations owned by
an enterprise account, whose repositories can host the queue. The visibility
itself is therefore the plan fact, so no plan is read (D-082). For a private
repository in an organization the plan is read, and GitHub shows it only to the
organization's owners. A token that is shown none has learned nothing, so the
wiring goes on, says so, and leaves the answer to GitHub.

The implementation uses a single predicate, `repository_can_host_merge_queue`,
so the documented matrix and the code decision share one source, and readiness
(`github_forge.py`) asks it too, so the two doors cannot disagree. A change to
either that breaks this table is caught by the four-cell parametrized test in
`tests/test_wiring_us3.py` and the internal cells in
`tests/test_270_us1_internal_repository_is_eligible.py`.

Three decisions, each a place a plausible implementation goes quietly wrong:

**The branch.** The queue goes on **the declared landing branch**, the one builds
land on and onboarding judges, whatever GitHub's default branch is. The two may
differ on purpose, because a repository can land on one branch and promote to
another, so a difference is reported and is not a fault. This never changes a
repo's default branch.

**Exactly the gates, and no more.** A generated workflow with a helpful extra job
wired as a required check makes the repo fail its own check one step later, via
`evaluate_repo`'s `unknown_check:<name>` finding — which is what keeps the LLM
judge out of CI. One required check per declared gate, one job named after each.

**Idempotence is read-then-decide.** Every act reads current state first and
reports `already satisfied` without writing; a re-run makes no mutating call.

The `enforcement` field GitHub's rulesets API requires is spelled in
`merge_queue_ruleset.json`, not here: this package's vocabulary sweep
(`tests/test_final_sweep.py`) reserves that word for the spend enforcement D-021
defers. The collision is GitHub's, not ours, and the payload is data — so it
lives in a data file and the sweep stays intact.
"""

from __future__ import annotations

import itertools
import json
import re
import shlex
import textwrap
from pathlib import Path
from typing import Any, Mapping, Sequence

import yaml

from factory.mergequeue.forge import (
    ALREADY_SATISFIED,
    APPLIED,
    ATTENTION,
    WiringRefused,
    WiringStep,
)
from factory.mergequeue.gh import (
    GH_NOT_FOUND,
    GH_REFUSED,
    GH_UNAVAILABLE,
    GhError,
    install_remedy,
    upgrade_remedy,
)

#: The squash-title source the landing grammar depends on: the merge queue
#: squashes, and the delta reader parses the landing off the squashed subject.
SQUASH_TITLE = "PR_TITLE"

#: The ruleset this module owns, found by name so a re-run edits rather than
#: duplicates. Rulesets a repo already had are never touched.
RULESET_NAME = "ergane merge queue"

#: The workflow file scaffolded into a target repo, relative to its root.
WORKFLOW_PATH = Path(".github/workflows/ergane-gates.yml")

#: The payload GitHub's rulesets API expects, as data (see module docstring).
_RULESET_TEMPLATE = Path(__file__).with_name("merge_queue_ruleset.json")

_QUEUE_RULE = "merge_queue"
_CHECKS_RULE = "required_status_checks"


def manual_steps(
    *,
    landing_branch: str,
    gates: Sequence[str],
    owner_repo: str = "<owner>/<repo>",
) -> list[str]:
    """The by-hand equivalent of `wire_repo`; `owner_repo` is a placeholder when
    the refusal preceded reading it."""
    names = ", ".join(gates)
    return [
        f"1. gh api -X PATCH repos/{owner_repo} -f squash_merge_commit_title={SQUASH_TITLE}",
        f"2. gh api -X PATCH repos/{owner_repo} -f allow_auto_merge=true",
        f"3. commit {WORKFLOW_PATH} and push it to '{landing_branch}', so CI",
        f"   produces a check named after each gate: {names}. Do it before the",
        f"   next step: a queued branch takes no direct push",
        f"4. add a branch ruleset targeting '{landing_branch}' with the Merge queue",
        f"   rule (Settings -> Rules -> Rulesets), merging by squash",
        f"5. in that same ruleset, require exactly these checks and no others:",
        f"   {names}",
    ]


_WORKFLOW_HEADER = """\
# Generated by `ergane init --wire`: one job per gate declared in ergane.yaml.
#
# The job names below ARE the gate names. GitHub names each check run after the
# job's `name`, and the merge queue requires a check named after each declared
# gate — rename a job here and the factory refuses to dispatch against this repo.
#
# `fetch-depth: 0` fetches the whole history, which the worktree a gate runs in
# during a build has too. Without it, a gate that reads an earlier commit passes
# there and fails here.
#
# A gate whose command starts with uv, uvx, npm, npx or node gets the setup that
# program needs. A job that got none, or none of its packages, says so.
name: ergane gates

on:
  pull_request:
  merge_group:

jobs:
"""


def render_gates_workflow(gates: Mapping[str, str], repo_root: Path) -> str:
    """The GitHub Actions workflow that produces one check per declared gate.

    `repo_root` is read for one thing: which npm projects have a lockfile.

    Triggers on `merge_group` as well as `pull_request`: the queue runs its
    required checks against the merge group, and a workflow that fires only on
    pull requests leaves it waiting on a check that never starts. Names and
    commands are emitted as JSON scalars — valid YAML double-quoted scalars — so
    a command containing a colon or a quote survives the round trip.
    """
    job_ids: list[str] = []
    blocks: list[str] = []
    for gate, command in gates.items():
        # `name:`, not the id, is what the check run is called, so it is the gate
        # name exactly; the id only has to be one GitHub accepts.
        job_ids.append(_job_id(gate, job_ids))
        setup = _setup_steps(command, repo_root) or [
            f"# No setup was derived for {json.dumps(gate)}. If its command needs a\n"
            f"# tool the runner does not have, add the step that installs it here.\n"
        ]
        blocks.append(
            f"  {job_ids[-1]}:\n"
            f"    name: {json.dumps(gate)}\n"
            f"    runs-on: ubuntu-latest\n"
            f"    steps:\n"
            f"      - uses: actions/checkout@v4\n"
            f"        with:\n"
            f"          fetch-depth: 0\n"
            f"{textwrap.indent(''.join(setup), ' ' * 6)}"
            f"      - name: {json.dumps(gate)}\n"
            f"        run: {json.dumps(command)}\n"
        )
    return _WORKFLOW_HEADER + "\n".join(blocks)


#: The `NAME=value` words in front of a shell command's program.
_ASSIGNMENTS_RE = re.compile(
    r"""\s*(?:[A-Za-z_]\w*=(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s"'\\])*\s+)*"""
)

#: `npx` options whose next word is their value, not the program to run.
_NPX_VALUE_OPTIONS = frozenset(
    {"--prefix", "-C", "-p", "--package", "-w", "--workspace", "-c", "--call"}
)

#: The lockfiles of a project npm does not install. `npm install` there fails on
#: what npm cannot read, a `workspace:*` version for one, or installs other
#: versions than the locked ones.
_OTHER_LOCKFILES = ("pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb")

_NO_PACKAGES_NOTE = """\
# No package install was derived: the lockfile here is not npm's. If the command
# needs the project's packages, add the step that installs them here.
"""

_PLAYWRIGHT_NOTE = """\
# This works because HOME on a runner lasts for the whole job. During a build
# the same gate runs in a sandbox whose HOME is an empty tmpfs, so there the
# browsers have to be under the worktree, in PLAYWRIGHT_BROWSERS_PATH.
"""


def _setup_steps(command: str, repo_root: Path) -> list[str]:
    """The workflow steps that give a gate's command the program it starts with.

    Read off the first word the shell would run, never found somewhere in the
    text, so `pytest -k "uv run"` asks for nothing. An empty list is "cannot
    tell", which the caller writes into the file instead of guessing.
    """
    assignments = _ASSIGNMENTS_RE.match(command).group()
    lexer = shlex.shlex(command[len(assignments):], posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        words = list(itertools.takewhile(lambda word: word.strip("();<>|&"), lexer))
    except ValueError:
        return []

    program = words[0] if words else ""
    if program in ("uv", "uvx"):
        # Not followed by `uv sync`: both install what the gate needs, with the
        # gate's own flags, and `uv sync` fails where there is no pyproject.toml.
        return ["- uses: astral-sh/setup-uv@v5\n"]
    if program not in ("npm", "npx", "node"):
        return []

    # Where the options of `npm` or `npx` itself end; after that, `--prefix`, or
    # `-C` for short, is a word for the program they run.
    options: Sequence[str] = ()
    if program == "npm":
        options = list(itertools.takewhile(lambda word: word != "--", words))
    runs = _npx_program_at(words) if program == "npx" else None
    if runs is not None:
        options = words[:runs]

    steps = ["- uses: actions/setup-node@v4\n"]
    steps.extend(_package_steps(_option_value(options, "--prefix", "-C"), repo_root))
    if runs is not None and words[runs].split("@")[0] == "playwright":
        browsers = f"{shlex.join(words[: runs + 1])} install --with-deps"
        steps.append(_PLAYWRIGHT_NOTE)
        steps.append(f"- run: {json.dumps(assignments.lstrip() + browsers)}\n")
    return steps


def _npx_program_at(words: Sequence[str]) -> int | None:
    """Where the program `npx` is asked to run stands among its words."""
    after_option = False
    for at, word in enumerate(words[1:], start=1):
        if after_option:
            after_option = False
        elif word in _NPX_VALUE_OPTIONS:
            after_option = True
        elif not word.startswith("-"):
            return at
    return None


def _option_value(words: Sequence[str], *spellings: str) -> str:
    """The value an option has among `words`, or `""` when it is not there."""
    for at, word in enumerate(words):
        name, given, value = word.partition("=")
        if name in spellings:
            return value if given else "".join(words[at + 1 : at + 2])
    return ""


def _package_steps(directory: str, repo_root: Path) -> list[str]:
    """What installs the packages of the npm project in `directory`, if it is one.

    `npm ci` is the one that installs exactly what was locked, and it refuses to
    run without a lockfile. A workspace keeps its lockfile at the root, so that is
    where another package manager's is looked for too.
    """
    project = repo_root / directory
    if any((project / name).is_file() for name in ("package-lock.json", "npm-shrinkwrap.json")):
        verb = "ci"
    elif directory and _is_npm_workspace(directory, repo_root):
        # Installed from inside, it would ask the registry for its sibling packages.
        return [f"- run: {json.dumps('npm ci')}\n"]
    elif not (project / "package.json").is_file():
        return []
    elif any(
        (folder / name).is_file()
        for folder in (project, repo_root)
        for name in _OTHER_LOCKFILES
    ):
        return [_NO_PACKAGES_NOTE]
    else:
        verb = "install"
    where = f" --prefix {shlex.quote(directory)}" if directory else ""
    return [f"- run: {json.dumps(f'npm {verb}{where}')}\n"]


def _is_npm_workspace(directory: str, repo_root: Path) -> bool:
    """Whether npm's lockfile at the repository root also locks `directory`."""
    try:
        lock = json.loads((repo_root / "package-lock.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    packages = lock.get("packages") if isinstance(lock, dict) else None
    return isinstance(packages, dict) and Path(directory).as_posix() in packages


def _job_id(gate: str, taken: Sequence[str]) -> str:
    """A job id for `gate` that is not in `taken`.

    Manifest version 2 accepts any gate name. GitHub accepts letters, digits, `-`
    and `_` in a job id, wants a letter or `_` first, and compares ids without
    regard to case. A gate name that already is one is used as it stands.
    """
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", gate)
    if not re.match(r"[A-Za-z_]", stem):
        stem = f"_{stem}"
    used = {job_id.lower() for job_id in taken}
    job_id, count = stem, 1
    while job_id.lower() in used:
        count += 1
        job_id = f"{stem}-{count}"
    return job_id


def _parsed(workflow: str) -> Mapping[Any, Any]:
    """A workflow file as data; nothing when it cannot be read.

    A file nobody can parse does not answer "does a check by this name already
    exist", so it counts as covering none.
    """
    try:
        parsed = yaml.safe_load(workflow)
    except yaml.YAMLError:
        return {}
    return parsed if isinstance(parsed, Mapping) else {}


def _jobs_by_check_name(workflow: str) -> dict[str, Any]:
    """The jobs one workflow file defines, by the check run each one produces.

    A job's check run is named after its `name:`, or its job id when it has none.
    A matrix adds its values to that (`test (3.11)`) and a called workflow the job it
    runs (`test / unit`), so neither kind ever reports the plain name.
    """
    jobs = _parsed(workflow).get("jobs")
    if not isinstance(jobs, Mapping):
        return {}
    named: dict[str, Any] = {}
    for job_id, job in jobs.items():
        if isinstance(job, Mapping):
            strategy = job.get("strategy")
            if "uses" in job or (isinstance(strategy, Mapping) and "matrix" in strategy):
                continue
        name = job.get("name") if isinstance(job, Mapping) else None
        named.setdefault(name if isinstance(name, str) else str(job_id), job)
    return named


def _runs_on_merge_group(workflow: str) -> bool:
    """Whether this file says it runs for the merge group the queue built.

    An unfiltered `push` runs on the queue's branches too, but that is a side effect
    of where GitHub keeps them. `merge_group` is the event it documents for this, so
    it is the one asked for. YAML 1.1 reads the bare key `on` as the boolean true.
    """
    parsed = _parsed(workflow)
    events = parsed.get("on", parsed.get(True))
    if isinstance(events, (list, Mapping)):
        return "merge_group" in events
    return events == "merge_group"


def _check_sources(
    gates: Sequence[str], workflows: Mapping[str, str]
) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """Which of these workflow files answers the queue for each gate.

    Returned as three parts: the gates a file answers for, by file; the gates that
    only have a job in a file the queue never runs, by file; the gates with no job.
    """
    queued: dict[str, str] = {}
    unqueued: dict[str, str] = {}
    for file, workflow in workflows.items():
        found = queued if _runs_on_merge_group(workflow) else unqueued
        for name in _jobs_by_check_name(workflow):
            found.setdefault(name, file)
    return (
        {gate: queued[gate] for gate in gates if gate in queued},
        {gate: unqueued[gate] for gate in gates if gate in unqueued and gate not in queued},
        [gate for gate in gates if gate not in queued and gate not in unqueued],
    )


def _files(sources: Mapping[str, str]) -> str:
    return ", ".join(str(WORKFLOW_PATH.with_name(name)) for name in sorted(set(sources.values())))


def _fetches_one_commit(job: Any) -> bool:
    """Whether a job checks the repository out without its history."""
    steps = job.get("steps") if isinstance(job, Mapping) else None
    for step in steps if isinstance(steps, list) else []:
        if not isinstance(step, Mapping):
            continue
        if not str(step.get("uses") or "").startswith("actions/checkout@"):
            continue
        inputs = step.get("with")
        depth = inputs.get("fetch-depth") if isinstance(inputs, Mapping) else None
        if str(depth) != "0":
            return True
    return False


def _workflows_in_tree(repo_root: Path) -> dict[str, str]:
    """The workflow files in the repo's tree, by name."""
    directory = repo_root / ".github" / "workflows"
    found: dict[str, str] = {}
    for path in sorted(directory.glob("*.yml")) + sorted(directory.glob("*.yaml")):
        try:
            found[path.name] = path.read_text(encoding="utf-8")
        except OSError:
            continue
    return found


def scaffold_gates_workflow(repo_root: Path, gates: Mapping[str, str]) -> WiringStep:
    """Write the gates workflow into the tree — unless CI already makes the checks.

    Written, never committed: the repo's history belongs to its operator. An
    existing file at the managed path is reported, never overwritten.
    """
    target = repo_root / WORKFLOW_PATH
    desired = render_gates_workflow(gates, repo_root)
    declared = ", ".join(gates)

    covered, unqueued, missing = _check_sources(list(gates), _workflows_in_tree(repo_root))

    if target.is_file():
        current = target.read_text(encoding="utf-8")
        if current == desired:
            return WiringStep(
                "gates workflow",
                ALREADY_SATISFIED,
                f"{WORKFLOW_PATH} already declares one job per declared gate ({declared})",
            )
        return WiringStep(
            "gates workflow",
            ATTENTION,
            f"{WORKFLOW_PATH} exists and differs; it was NOT overwritten. "
            + _what_a_kept_workflow_lacks(current, gates, unqueued, missing),
        )

    if gates and not missing:
        # Not a second file with the same job names: GitHub would then hold two
        # checks of one name against every pull request.
        if unqueued:
            return WiringStep(
                "gates workflow",
                ATTENTION,
                f"existing CI has a job named after every declared gate ({declared}), "
                f"so no workflow was written, but {_needs_merge_group(unqueued)}",
            )
        return WiringStep(
            "gates workflow",
            ALREADY_SATISFIED,
            f"existing CI already defines a job named after every declared gate "
            f"({declared}) in {_files(covered)}; no workflow was written",
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(desired, encoding="utf-8")
    detail = (
        f"wrote {WORKFLOW_PATH}, one job per declared gate ({declared}); commit it "
        f"and land it on the landing branch, where the queue waits for the checks "
        f"its jobs produce"
    )
    setups = {gate: _setup_steps(command, repo_root) for gate, command in gates.items()}
    bare = [gate for gate, setup in setups.items() if not setup]
    if bare:
        detail += (
            f"\nno toolchain setup was derived for {', '.join(bare)}: if a command "
            f"there needs a tool the runner does not have, add its step first"
        )
    unpacked = [gate for gate, setup in setups.items() if _NO_PACKAGES_NOTE in setup]
    if unpacked:
        detail += (
            f"\nno package install was derived for {', '.join(unpacked)}: the "
            f"lockfile there is not npm's. If a command needs the project's "
            f"packages, add the step that installs them first"
        )
    return WiringStep("gates workflow", APPLIED, detail)


def _needs_merge_group(unqueued: Mapping[str, str]) -> str:
    """What is wrong with a job the queue never runs, and the line that mends it."""
    return (
        f"{_files(unqueued)} does not run on `merge_group`, the event the queue waits "
        f"on for {', '.join(unqueued)}: add `merge_group:` under `on:` there"
    )


def _what_a_kept_workflow_lacks(
    current: str,
    gates: Mapping[str, str],
    unqueued: Mapping[str, str],
    missing: Sequence[str],
) -> str:
    """What to tell the operator about a managed file that is no longer ours."""
    declared = ", ".join(gates)
    if missing:
        return (
            f"Give it a job named after every declared gate ({declared}), or delete "
            f"it and re-run."
        )
    if unqueued:
        return f"There is a job for every declared gate, but {_needs_merge_group(unqueued)}."
    shallow = [
        name
        for name, job in _jobs_by_check_name(current).items()
        if name in gates and _fetches_one_commit(job)
    ]
    if shallow:
        return (
            f"It has a job for every declared gate, but the checkout in "
            f"{', '.join(shallow)} fetches one commit. A gate that reads an earlier "
            f"one passes during a build, where the whole history is there, and "
            f"fails in this check. Under `uses: actions/checkout` add:\n"
            f"  with:\n"
            f"    fetch-depth: 0\n"
            f"or delete the file and re-run."
        )
    return (
        f"It has a job for every declared gate ({declared}), which is what the queue "
        f"needs; check that each still runs the command ergane.yaml declares."
    )


def wire_repo(
    client: Any, *, landing_branch: str, gates: Sequence[str]
) -> tuple[WiringStep, ...]:
    """Wire one repo's GitHub side to match its declarations, idempotently.

    `client` is a `GhClient`, passed in rather than constructed so a test can
    drive this against a model of a repository instead of a real one.
    """
    gate_names = list(gates)
    _require_gh(client, landing_branch=landing_branch, gates=gate_names)

    owner_repo = ""
    plan_unread = False
    try:
        view = client.repo_view()
        owner_repo = str(view.get("nameWithOwner") or "")
        visibility = str(view.get("visibility") or "")
        org_flag = view.get("isInOrganization")
        if org_flag is None:
            raise WiringRefused(
                "`gh repo view` did not return `isInOrganization`, which this "
                "wiring step needs to decide whether the repository can host a "
                "merge queue; upgrade `gh` to a version that supports the "
                "`isInOrganization` field (GitHub CLI 2.55 or later)",
                remedies=(
                    # 078-US2: the upgrade sentence has one home, in `gh.py`
                    # beside the capability check that prints the same one for a
                    # refused `--json` field. Two spellings of "your gh is too
                    # old" is how one of them ends up naming a stale URL.
                    upgrade_remedy("supports `isInOrganization`") + ", or",
                    "run the manual wiring steps below on a host with a current `gh`",
                ),
                manual=manual_steps(
                    landing_branch=landing_branch,
                    gates=gate_names,
                    owner_repo=owner_repo or "<owner>/<repo>",
                ),
            )
        is_in_organization = bool(org_flag)
        reference = view.get("defaultBranchRef") or {}
        default_branch = (
            str(reference.get("name") or "")
            if isinstance(reference, Mapping)
            else str(reference)
        )
        plan = None
        if is_in_organization and _is_private(visibility):
            plan = visible_organization_plan(client, owner_repo)
            plan_unread = plan is None
        if not plan_unread:
            # A `WiringRefused` from here is the operator's answer, not gh's, and
            # passes straight through the handler below.
            _require_eligible(
                is_in_organization=is_in_organization,
                visibility=visibility,
                organization_plan=plan,
                owner_repo=owner_repo,
                landing_branch=landing_branch,
                gates=gate_names,
            )
        if plan_unread:
            # The queue goes first here, because GitHub may still refuse it, and a
            # repository it refuses has no use for the two settings. While the
            # queue waits GitHub has not been asked, so they wait too.
            queue = _queue_step(client, owner_repo, landing_branch, gate_names)
            steps = [_unread_plan_step(owner_repo), queue]
            if queue.status == ATTENTION:
                steps.append(_settings_wait_step())
            else:
                steps.append(_squash_title_step(client, owner_repo))
                steps.append(_auto_merge_step(client, owner_repo))
        else:
            steps = [
                _squash_title_step(client, owner_repo),
                _auto_merge_step(client, owner_repo),
                _queue_step(client, owner_repo, landing_branch, gate_names),
            ]
    except GhError as error:
        # No `origin` on GitHub, a repo the token cannot see, a token without
        # admin rights, an API outage: every one is a refusal with a remedy,
        # never a traceback out of a half-applied change.
        raise WiringRefused(
            f"`gh` refused while wiring {owner_repo or 'this repository'} "
            f"({error.kind}): {error.stderr_tail.strip() or error}",
            remedies=(
                "check the checkout has an `origin` remote on GitHub that your "
                "token can see (git remote -v), and",
                "check the token has admin rights on it — without them it cannot "
                "change repo settings or rulesets. `gh auth login` with the `repo` "
                "scope, or ask an admin to run the steps below",
                *(
                    (
                        "check the organization's plan, which was not returned to your "
                        "token: a private repository can host a merge queue on GitHub "
                        "Enterprise Cloud only",
                    )
                    if plan_unread
                    else ()
                ),
            ),
            manual=manual_steps(
                landing_branch=landing_branch,
                gates=gate_names,
                owner_repo=owner_repo or "<owner>/<repo>",
            ),
        ) from None

    divergence = _divergence_step(owner_repo, landing_branch, default_branch)
    if divergence is not None:
        steps.append(divergence)
    return tuple(steps)


def _require_gh(client: Any, *, landing_branch: str, gates: Sequence[str]) -> None:
    """Refuse before touching anything if `gh` is missing or not logged in.

    `gh auth status` is the first call this module makes, so a refusal here
    proves nothing was read and nothing was changed.
    """
    try:
        client.auth_status()
    except GhError as error:
        manual = manual_steps(landing_branch=landing_branch, gates=gates)
        if error.kind == GH_UNAVAILABLE:
            raise WiringRefused(
                "github wiring needs the GitHub CLI, and `gh` is not installed "
                "(or is not on PATH)",
                remedies=(install_remedy(),),
                manual=manual,
            ) from None
        detail = error.stderr_tail.strip() or str(error)
        raise WiringRefused(
            f"github wiring needs an authenticated GitHub CLI, and `gh` refused: {detail}",
            remedies=("run: gh auth login",),
            manual=manual,
        ) from None


def repository_can_host_merge_queue(
    *,
    is_in_organization: bool,
    visibility: str,
    organization_plan: str | None = None,
) -> bool:
    """US3: the single named predicate that decides merge-queue eligibility.

    GitHub's documented rule (quoted in the module docstring) is:

        any public repository owned by an organization, or in private
        repositories owned by organizations using GitHub Enterprise Cloud.

    An organization-owned public or internal repository is eligible, and a
    private one is when `organization_plan` says `enterprise`. User-owned
    repositories of any visibility are refused. A plan nobody read is `None` and
    makes nothing eligible here: whoever asks decides what not knowing means. The
    matrix is documented in the module docstring and exercised cell-by-cell in
    `tests/test_wiring_us3.py` and
    `tests/test_270_us1_internal_repository_is_eligible.py`.
    """
    if not is_in_organization:
        return False
    if _is_private(visibility):
        return organization_plan == "enterprise"
    return visibility.strip().lower() in ("public", "internal")


def _is_private(visibility: str) -> bool:
    return visibility.strip().lower() == "private"


def visible_organization_plan(client: Any, owner_repo: str) -> str | None:
    """The plan GitHub shows this token for the owning organization, or `None`.

    Refused to this token is the same fact as not returned to it: the plan is
    unread. No answer, no credential or no `gh` is a failed read, as it is
    everywhere else, and is raised.
    """
    try:
        return client.organization_plan(owner_repo)
    except GhError as error:
        if error.unanswered or error.kind not in (GH_REFUSED, GH_NOT_FOUND):
            raise
        return None


def _unread_plan_step(owner_repo: str) -> WiringStep:
    return WiringStep(
        "organization plan",
        ATTENTION,
        f"{owner_repo} is private, and its organization's plan was not returned to "
        f"your token; GitHub shows it only to the organization's owners. A private "
        f"repository needs GitHub Enterprise Cloud to host a merge queue, so whether "
        f"this one can is GitHub's answer to the ruleset",
    )


def _settings_wait_step() -> WiringStep:
    return WiringStep(
        "squash-merge title and auto-merge",
        ATTENTION,
        "neither was changed: the run that enables the queue sets them, once GitHub "
        "has accepted it",
    )


def _require_eligible(
    *,
    is_in_organization: bool,
    visibility: str,
    organization_plan: str | None,
    owner_repo: str,
    landing_branch: str,
    gates: Sequence[str],
) -> None:
    """US2: decide eligibility from owner type and visibility together (FR-004).

    A user-owned repository is refused regardless of public, private or internal
    visibility (FR-005). A private repository's remedy names GitHub Enterprise
    Cloud and states that GitHub Team is insufficient (FR-006). A repository
    failing on both properties has both named in one refusal (FR-007).
    """
    if repository_can_host_merge_queue(
        is_in_organization=is_in_organization,
        visibility=visibility,
        organization_plan=organization_plan,
    ):
        return

    vis = visibility.strip().lower()
    queue_visibility = vis in ("public", "internal")
    missing: list[str] = []
    if not is_in_organization:
        missing.append("organization ownership")
    if not queue_visibility:
        missing.append("public visibility")

    if len(missing) == 2:
        headline = (
            f"{owner_repo} cannot host a merge queue: it is "
            f"user-owned and {vis}, but the merge queue requires organization "
            f"ownership and a public repository"
        )
    elif not is_in_organization:
        headline = (
            f"{owner_repo} cannot host a merge queue: it is user-owned, but the "
            f"merge queue requires organization ownership"
        )
    else:
        headline = (
            f"{owner_repo} is {vis}, and GitHub's merge queue for private "
            f"repositories is available on GitHub Enterprise Cloud — GitHub Team "
            f"does not include it"
        )

    remedies: list[str] = []
    if not queue_visibility:
        remedies.append(f"make {owner_repo} public, or")
        remedies.append(
            "move to GitHub Enterprise Cloud (GitHub Team does not cover merge "
            "queue for private repositories)"
        )
    if not is_in_organization:
        remedies.append(
            "transfer the repository to an organization, or create it under one"
        )

    raise WiringRefused(
        headline,
        remedies=tuple(remedies),
        manual=manual_steps(
            landing_branch=landing_branch,
            gates=gates,
            owner_repo=owner_repo or "<owner>/<repo>",
        ),
    )


def _squash_title_step(client: Any, owner_repo: str) -> WiringStep:
    """Title squash merges from the PR title, or report that they already are.

    Invisible in the spec's scenarios and fatal if missed: the queue squashes and
    the delta reader parses the landing off the squashed subject, so any other
    title source loses the landing grammar.
    """
    settings = client.merge_settings(owner_repo)
    current = settings.get("squash_merge_commit_title")
    if current is not None:
        current = str(current)

    if current == SQUASH_TITLE:
        return WiringStep(
            "squash-merge title",
            ALREADY_SATISFIED,
            f"squash_merge_commit_title is {SQUASH_TITLE}",
        )

    client.set_squash_merge_commit_title(owner_repo, SQUASH_TITLE)
    observed = "unreadable" if current is None else repr(current)
    return WiringStep(
        "squash-merge title",
        APPLIED,
        f"squash_merge_commit_title {observed} -> {SQUASH_TITLE}; the landing grammar "
        f"is read off the squashed subject, so it must come from the PR title",
    )


def _auto_merge_step(client: Any, owner_repo: str) -> WiringStep:
    """Enable `allow_auto_merge`, or report that it already is.

    The merge driver in this component issues only one merge invocation:
    `gh pr merge --auto`. That command is a no-op unless the repository's
    `allow_auto_merge` flag is on, so wiring the flag is a precondition of
    the landing path rather than a convenience.
    """
    settings = client.merge_settings(owner_repo)
    current = settings.get("allow_auto_merge")
    if current is not None:
        current = bool(current)

    if current is True:
        return WiringStep(
            "auto-merge",
            ALREADY_SATISFIED,
            "allow_auto_merge is already enabled",
        )

    client.set_allow_auto_merge(owner_repo, True)
    return WiringStep(
        "auto-merge",
        APPLIED,
        "enabled allow_auto_merge; without it `gh pr merge --auto` is a no-op",
    )


def _queue_step(
    client: Any, owner_repo: str, landing_branch: str, gates: Sequence[str]
) -> WiringStep:
    """Enable the queue on the landing branch and require exactly the declared gates.

    Not before the branch has a job for each of them. A queued branch takes no
    direct push, so the commit that brings the jobs would be locked out, and a
    check nothing produces holds every pull request that does not bring its job.
    No bypass is granted to get round that: a bypass outlives the bootstrap, and
    lets an ungated push onto the branch every build starts from.
    """
    desired = _ruleset_payload(landing_branch, gates)
    names = ", ".join(gates) or "(none declared)"
    by_pull_request = f"# '{landing_branch}' is queued: commits go there through a pull request"

    existing_id = None
    current: Mapping[str, Any] = {}
    for summary in client.list_rulesets(owner_repo):
        if str(summary.get("name") or "") == RULESET_NAME:
            existing_id = summary.get("id")
            break

    if existing_id is not None:
        current = client.ruleset(owner_repo, int(existing_id))
        if _ruleset_satisfies(current, desired, gates):
            return WiringStep(
                "merge queue",
                ALREADY_SATISFIED,
                f"ruleset '{RULESET_NAME}' already queues '{landing_branch}' "
                f"requiring exactly: {names}",
                follow_up=(by_pull_request,),
            )

    _, unqueued, missing = _check_sources(
        gates, client.workflow_files(owner_repo, landing_branch)
    )
    queued = _ruleset_covers(current, desired)
    # A gate was renamed or removed: the pull request that drops its job can never
    # pass a ruleset that still requires it. Requiring the new checks at once does
    # not lock that one out, because GitHub runs the workflows it proposes.
    outdated = queued and not _required_checks(current) <= set(gates)
    if (missing or unqueued) and not outdated:
        return _queue_waits_step(
            client.clone,
            landing_branch,
            unqueued,
            missing,
            by_pull_request=by_pull_request if queued else "",
        )

    detail = f"ruleset '{RULESET_NAME}': '{landing_branch}' is queued, requiring exactly: {names}"
    if missing or unqueued:
        detail += (
            f"; {_what_the_branch_lacks(unqueued, missing)}. The pull request that "
            f"mends this can pass and every other one waits for it, so land it first"
        )
    if existing_id is not None:
        client.update_ruleset(owner_repo, int(existing_id), desired)
        detail = f"updated {detail}"
    else:
        client.create_ruleset(owner_repo, desired)
        detail = f"created {detail}"
    return WiringStep("merge queue", APPLIED, detail, follow_up=(by_pull_request,))


def _what_the_branch_lacks(unqueued: Mapping[str, str], missing: Sequence[str]) -> str:
    """Why the queue would wait for a check, about the branch as GitHub holds it.

    A file is named for an edit only when that edit is all it takes: where a job is
    missing, the workflow `init` writes has one for every gate.
    """
    if missing:
        return (
            f"no workflow on that branch that runs on `merge_group` has a job named "
            f"{', '.join([*missing, *unqueued])}"
        )
    return f"on that branch {_needs_merge_group(unqueued)}"


def _queue_waits_step(
    clone: str,
    landing_branch: str,
    unqueued: Mapping[str, str],
    missing: Sequence[str],
    *,
    by_pull_request: str,
) -> WiringStep:
    """The queue is left as it is until the branch can satisfy what it would ask.

    `by_pull_request` is empty while the branch still takes a push.
    """
    if by_pull_request:
        state = f"ruleset '{RULESET_NAME}' was left as it is"
        why = "requiring a check before then holds every pull request without its job"
        how = "through a pull request, because the branch is queued already"
        land = by_pull_request
    else:
        state = f"'{landing_branch}' is NOT queued yet"
        why = "a queued branch takes no direct push"
        how = "with a push"
        land = f"git -C {clone} push origin {landing_branch}"
    follow_up = [land, f"ergane init --wire {clone}"]
    if unqueued and not missing:
        # `init` wrote no file for these, so its own `git add` has nothing to say.
        follow_up.insert(
            0,
            f"# add `merge_group:` under `on:` in {_files(unqueued)}, and commit that too",
        )
    return WiringStep(
        "merge queue",
        ATTENTION,
        f"{state}: {_what_the_branch_lacks(unqueued, missing)}. Commit the workflow, "
        f"land it there {how}, then run `ergane init --wire` again: {why}",
        follow_up=tuple(follow_up),
        commit_on="" if by_pull_request else landing_branch,
    )


def _divergence_step(
    owner_repo: str, landing_branch: str, default_branch: str
) -> WiringStep | None:
    """Say aloud that this repository lands on one branch and defaults to another.

    That is a model Ergane supports, and it is also what a manifest that names
    the wrong branch looks like. The operator is the one who can tell.
    """
    if not default_branch or default_branch == landing_branch:
        return None
    return WiringStep(
        "default branch",
        ATTENTION,
        f"the queue belongs on '{landing_branch}', the landing branch ergane.yaml "
        f"declares, and {owner_repo}'s default branch is '{default_branch}'. Builds "
        f"land on '{landing_branch}' and are judged there; '{default_branch}' moves "
        f"only when you move it, and a pull request you open by hand goes there "
        f"unless you name another base.",
    )


def _ruleset_payload(landing_branch: str, gates: Sequence[str]) -> dict[str, Any]:
    """The rulesets API body: queue this branch, require exactly these checks."""
    payload = json.loads(_RULESET_TEMPLATE.read_text(encoding="utf-8"))
    payload["conditions"]["ref_name"]["include"] = [f"refs/heads/{landing_branch}"]
    contexts = []
    for gate in gates:
        contexts.append({"context": gate})
    for rule in payload["rules"]:
        if rule.get("type") == _CHECKS_RULE:
            rule["parameters"]["required_status_checks"] = contexts
    return payload


def _ruleset_covers(current: Mapping[str, Any], desired: Mapping[str, Any]) -> bool:
    """Is `current` active on the branch `desired` is for, whatever it requires there?"""
    return all(current.get(key) == value for key, value in desired.items() if key != "rules")


def _required_checks(ruleset: Mapping[str, Any]) -> set[str]:
    """The check names a ruleset requires."""
    contexts: set[str] = set()
    for rule in ruleset.get("rules") or []:
        parameters = rule.get("parameters") if isinstance(rule, Mapping) else None
        if not isinstance(parameters, Mapping):
            continue
        for check in parameters.get(_CHECKS_RULE) or []:
            if isinstance(check, Mapping) and check.get("context"):
                contexts.add(str(check["context"]))
    return contexts


def _ruleset_satisfies(
    current: Mapping[str, Any], desired: Mapping[str, Any], gates: Sequence[str]
) -> bool:
    """Does the ruleset GitHub holds already say what `desired` says?

    Compared by meaning, not bytes: GitHub echoes back ids, timestamps and
    defaults it filled in, and churning on those would make "changes nothing" a
    lie. Every top-level field but `rules` must match; the rules must carry the
    queue and require precisely the declared gates.
    """
    queued = any(
        isinstance(rule, Mapping) and rule.get("type") == _QUEUE_RULE
        for rule in current.get("rules") or []
    )
    return (
        queued
        and _ruleset_covers(current, desired)
        and _required_checks(current) == set(gates)
    )

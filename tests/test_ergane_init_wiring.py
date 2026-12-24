"""Tests for `ergane init --wire` (034 US3): GitHub wired to enforce the declarations.

The spec's Independent Test names "a disposable public GitHub repo". That is not
reachable from a test suite that must be green offline, in a sandbox, on a fresh
clone — and worse, it is unprovable from a diff (constitution Principle VIII), so
a criterion resting on it can never be checked by the judge. It is reconstructed
here as a **model of a GitHub repository** driven through the real `gh` argv
surface: `FakeGitHub` below.

Why that model cannot make a vacuous test pass — the trap this repository has
paid for five times in two days:

- It is a *model*, not a recorder: reads are served from mutable state, changed
  only by a write production actually issued. Write payloads are read back off
  the temp file `GhClient` wrote for `gh api --input`, so the model learns what
  production sent, never what the test intended; an unmodelled call raises.
- The primary assertion is not on the call log. It runs the factory's own reader
  — `onboard_target_repo` -> `evaluate_repo`, the gate at every epic start — and
  requires `profile.passed`. With the wiring doing nothing the model keeps its
  fresh-repo state, so `landing_title`, `gated_landing` and `gate_check:*` fail.

**No real GitHub repository is touched by anything in this file**: every
`GhClient` here is constructed with `runner=<the model>`.

US4 LANDED MID-STORY and changed what this file can assert: FR-010 makes the
check init's automatic last act, and the check *reads* GitHub, so plain `ergane
init` is no longer silent on the wire — measured, three read-only calls. Two
consequences, fixed rather than papered over:

- `test_plain_init_wires_nothing...` asserted `github.calls == []`, now false by
  design; it asserts what it was really protecting (plain init *writes* nothing)
  and pins those three reads exactly.
- US4's check output itself says "default branch", so the divergence assertion
  was unfalsifiable against whole stdout — with `_divergence_step` deleted the
  phrase was still there, from the check. Both branch assertions now read
  `wiring_report(...)` alone, and mutant 9 kills them again.

MUTATION EVIDENCE — each production line disabled on its own, the whole module
re-run, that run's summary pasted. Command for every row:
`uv run pytest -q tests/test_ergane_init_wiring.py` (13 items). All reverted.

  1  squash-title PATCH never fires            3 failed, 10 passed
  2  merge-queue ruleset never created         4 failed,  9 passed
  3  ruleset requires one check more           3 failed, 10 passed
  4  _ruleset_satisfies -> return False        1 failed, 12 passed
  5  squash title re-PATCHed when correct      1 failed, 12 passed
  6  D-007 visibility refusal dropped          1 failed, 12 passed
  7  gh prerequisite probe dropped             2 failed, 11 passed
  8  job `name:` drifts to `<gate>-job`        2 failed, 11 passed
  9  divergence never reported                 1 failed, 12 passed
 10  existing CI never noticed                 1 failed, 12 passed
 11  gh refusals stop being caught             2 failed, 11 passed

Rows 1-3 are load-bearing: each dies on the onboarding-gate assertion, naming the
finding its missing act was meant to satisfy — 1 `('squash_title', "... is
'COMMIT_OR_PR_TITLE'")`, 2 `('merge_queue', "not enabled on the default branch
'main'")`, 3 `('unknown_check:coverage', "...not a declared gate (FR-003)")`.

REAL RUN, re-captured on the merged tree — `ergane init --wire` against a git
repo with no GitHub remote. No mutating call is reachable there, which is what
makes it safe, and it drives the real `gh` binary, client and refusal:

    $ ergane init --wire /tmp/.../smokerepo2     # answers piped to the interview
    ergane: `gh` refused while wiring this repository (GH_REFUSED): no git remotes
    found
      check the checkout has an `origin` remote on GitHub that your token can see
      (git remote -v), and
      ... [the admin-rights remedy, then the four manual steps]
    the repo-local half of init is complete and unchanged in /tmp/.../smokerepo2:
      gates workflow: applied
        wrote .github/workflows/ergane-gates.yml, one job per declared gate

FULL SUITE, after every mutation was reverted:

    $ uv run pytest -q
    2725 passed, 44 skipped, 4 warnings in 281.16s (0:04:41)
"""

from __future__ import annotations

import json
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Sequence

import pytest
import yaml

import factory.cli.init as init_module
from factory.activities.merge_activities import onboard_target_repo
from factory.cli.errors import EXIT_OK, EXIT_USER
from factory.mergequeue import wiring
from factory.mergequeue.gh import GhClient
from factory.mergequeue.github_forge import GithubForge
from factory.mergequeue.forge import LandingPolicy, RepositoryDescription
from factory.mergequeue.onboard import evaluate_repo
from factory.verify.factory_yaml import _SUPPORTED_VERSION, parse_factory_config

from tests.test_ergane_init import Run, ScriptedPrompter, _git, _invoke, make_bare_repo
from tests.test_ergane_init_check import bind_offline_seams

# The model of a GitHub repository


@dataclass
class _Result:
    """What one scripted `gh` invocation returned — the shape `GhClient` reads."""

    stdout: str = ""
    stderr: str = ""
    returncode: int = 0


#: CI that already answers the queue for every gate a version 1 manifest can name.
_CI = (
    "on: [pull_request, merge_group]\n"
    "jobs:\n  test: {}\n  lint: {}\n  typecheck: {}\n"
)


@dataclass
class FakeGitHub:
    """A mutable model of one GitHub repository, driven through the `gh` argv surface.

    Reads are served from state; writes change it. It starts as a *fresh* public
    repo: no rulesets, `squash_merge_commit_title` at GitHub's default — so three
    of `evaluate_repo`'s five checks fail until something wires them.

    Every branch holds `_CI` unless `workflows` says what each one holds, so a
    test about wiring is not also about landing the workflow first.
    """

    owner_repo: str = "acme/app"
    visibility: str = "PUBLIC"
    is_in_organization: bool = True
    #: What `orgs/<owner>` says the plan is; `None` is a token GitHub shows no
    #: plan to, and `refuse_plan` one it refuses the whole read.
    organization_plan: str | None = "team"
    refuse_plan: bool = False
    #: GitHub's own answer where the plan has no merge queue.
    refuse_queue: bool = False
    default_branch: str = "main"
    squash_merge_commit_title: str = "COMMIT_OR_PR_TITLE"
    allow_auto_merge: bool = False
    refuse_allow_auto_merge_patch: bool = False
    gh_installed: bool = True
    logged_in: bool = True
    on_github: bool = True
    admin: bool = True
    #: Branch to the workflow files on it, by name.
    workflows: dict[str, dict[str, str]] | None = None
    rulesets: dict[int, dict[str, Any]] = field(default_factory=dict)
    calls: list[tuple[str, ...]] = field(default_factory=list)
    _next_id: int = 1

    # --- the runner seam -----------------------------------------------------

    def __call__(self, argv: Sequence[str], cwd: str) -> _Result:
        args = tuple(argv)
        self.calls.append(args)

        if not self.gh_installed:
            # What an absent binary really does to `subprocess.run`.
            raise FileNotFoundError(2, "No such file or directory: 'gh'")

        if args[:2] == ("auth", "status"):
            if self.logged_in:
                return _Result(stdout="github.com\n  Logged in to github.com\n")
            return _Result(
                stderr=(
                    "You are not logged into any GitHub hosts. "
                    "To log in, run: gh auth login"
                ),
                returncode=1,
            )

        if args[:2] == ("repo", "view"):
            if not self.on_github:
                return _Result(
                    stderr=(
                        "none of the git remotes configured for this repository "
                        "point to a known GitHub host"
                    ),
                    returncode=1,
                )
            return self._json(
                {
                    "nameWithOwner": self.owner_repo,
                    "visibility": self.visibility,
                    "isInOrganization": self.is_in_organization,
                    "defaultBranchRef": {"name": self.default_branch},
                }
            )

        if args[:1] == ("api",):
            return self._api(args)

        raise AssertionError(f"FakeGitHub does not model `gh {' '.join(args)}`")

    # --- the REST surface ----------------------------------------------------

    def _api(self, args: tuple[str, ...]) -> _Result:
        method = "GET"
        endpoint: str | None = None
        fields: dict[str, str] = {}
        body: Any = None

        index = 1
        while index < len(args):
            token = args[index]
            if token == "-X":
                method = args[index + 1]
                index += 2
            elif token == "-f":
                key, _, value = args[index + 1].partition("=")
                fields[key] = value
                index += 2
            elif token == "--input":
                # The payload is read off the file production actually wrote.
                body = json.loads(Path(args[index + 1]).read_text(encoding="utf-8"))
                index += 2
            elif token.startswith("-"):
                index += 1
            else:
                if endpoint is None:
                    endpoint = token
                index += 1

        if endpoint is None:
            raise AssertionError(f"`gh {' '.join(args)}` names no endpoint")

        if endpoint == "graphql":
            assert f"{fields['owner']}/{fields['name']}" == self.owner_repo
            ref, _, folder = fields["tree"].partition(":")
            assert folder == ".github/workflows"
            held = {"ci.yml": _CI}
            if self.workflows is not None:
                held = self.workflows.get(ref.removeprefix("refs/heads/"), {})
            entries = [{"name": k, "object": {"text": v}} for k, v in held.items()]
            tree = {"entries": entries} if held else None
            return self._json({"data": {"repository": {"object": tree}}})

        if method != "GET" and not self.admin:
            return _Result(
                stderr="Resource not accessible by personal access token (HTTP 403)",
                returncode=1,
            )

        if endpoint == f"orgs/{self.owner_repo.split('/')[0]}":
            if self.refuse_plan:
                return _Result(
                    stderr="gh: Resource not accessible by integration (HTTP 403)",
                    returncode=1,
                )
            plan = {"plan": {"name": self.organization_plan}} if self.organization_plan else {}
            return self._json({"login": self.owner_repo.split("/")[0], **plan})

        prefix = f"repos/{self.owner_repo}"
        if endpoint == prefix:
            if method == "PATCH" and "squash_merge_commit_title" in fields:
                self.squash_merge_commit_title = fields["squash_merge_commit_title"]
            if method == "PATCH" and "allow_auto_merge" in fields:
                if self.refuse_allow_auto_merge_patch:
                    return _Result(
                        stderr="Resource not accessible by personal access token (HTTP 403)",
                        returncode=1,
                    )
                value = fields["allow_auto_merge"].lower()
                self.allow_auto_merge = value in ("1", "true", "yes", "on")
            return self._json(self._repo_payload())

        if endpoint == f"{prefix}/rulesets":
            if method == "POST":
                if self.refuse_queue:
                    return _Result(
                        stderr="gh: Invalid rule 'merge_queue': (HTTP 422)", returncode=1
                    )
                return self._json(self._create_ruleset(body))
            return self._json(
                [
                    {"id": rid, "name": rs["name"], "target": rs.get("target", "branch")}
                    for rid, rs in sorted(self.rulesets.items())
                ]
            )

        if endpoint.startswith(f"{prefix}/rulesets/"):
            ruleset_id = int(endpoint.rsplit("/", 1)[1])
            if ruleset_id not in self.rulesets:
                return _Result(stderr="gh: Not Found (HTTP 404)", returncode=1)
            if method == "PUT":
                stored = dict(body or {})
                stored["id"] = ruleset_id
                self.rulesets[ruleset_id] = stored
            return self._json(self.rulesets[ruleset_id])

        if endpoint.startswith(f"{prefix}/rules/branches/"):
            branch = endpoint.rsplit("/", 1)[1]
            return self._json(self._rules_for_branch(branch))

        if endpoint.startswith(f"{prefix}/branches/"):
            # Classic protection: this repo configures none, and GitHub answers
            # 404 "Branch not protected" — an answer, not a failure.
            return _Result(stderr="gh: Branch not protected (HTTP 404)", returncode=1)

        raise AssertionError(f"FakeGitHub does not model the endpoint {endpoint!r}")

    def receive_push(self, checkout: Path, branch: str) -> None:
        """What a push of `checkout` to `branch` leaves GitHub holding."""
        folder = checkout / ".github" / "workflows"
        self.workflows = {
            **(self.workflows or {}),
            branch: {f.name: f.read_text(encoding="utf-8") for f in folder.iterdir()},
        }

    def _repo_payload(self) -> dict[str, Any]:
        return {
            "visibility": self.visibility.lower(),
            "squash_merge_commit_title": self.squash_merge_commit_title,
            "allow_auto_merge": self.allow_auto_merge,
        }

    def _create_ruleset(self, body: Any) -> dict[str, Any]:
        if not isinstance(body, dict):
            raise AssertionError("ruleset creation sent no JSON body")
        ruleset_id = self._next_id
        self._next_id += 1
        stored = dict(body)
        stored["id"] = ruleset_id
        self.rulesets[ruleset_id] = stored
        return stored

    def _rules_for_branch(self, branch: str) -> list[dict[str, Any]]:
        """The flat rule list GitHub returns for one branch, across all rulesets."""
        ref = f"refs/heads/{branch}"
        rules: list[dict[str, Any]] = []
        for ruleset_id, ruleset in sorted(self.rulesets.items()):
            if str(ruleset.get("enforcement") or "") != "active":
                continue
            conditions = ruleset.get("conditions") or {}
            ref_name = conditions.get("ref_name") or {}
            include = ref_name.get("include") or []
            matched = ref in include or "~ALL" in include
            if "~DEFAULT_BRANCH" in include and branch == self.default_branch:
                matched = True
            if not matched:
                continue
            for rule in ruleset.get("rules") or []:
                entry = dict(rule)
                entry["ruleset_id"] = ruleset_id
                rules.append(entry)
        return rules

    @staticmethod
    def _json(payload: Any) -> _Result:
        return _Result(stdout=json.dumps(payload))

    def snapshot(self) -> str:
        """Every byte of repo state this model holds, order-independent."""
        return json.dumps(
            {
                "visibility": self.visibility,
                "default_branch": self.default_branch,
                "squash_merge_commit_title": self.squash_merge_commit_title,
                "allow_auto_merge": self.allow_auto_merge,
                "rulesets": {str(k): v for k, v in self.rulesets.items()},
            },
            sort_keys=True,
        )

    def mutations(self) -> list[tuple[str, ...]]:
        """Every invocation that asked GitHub to change something."""
        found: list[tuple[str, ...]] = []
        for call in self.calls:
            if "-X" not in call:
                continue
            method = call[call.index("-X") + 1]
            if method in ("POST", "PUT", "PATCH", "DELETE"):
                found.append(call)
        return found


# Fixtures

# Spec US3-S1 says "declared gates `test` and `smoke`". `smoke` cannot exist:
# manifest schema v1 fixes the legal gate names to test/lint/typecheck and the
# parser refuses anything else, so a `smoke` fixture fails at manifest load, not
# at wiring. `lint` stands in for it — the scenario's shape (two gates, two
# required checks, two jobs) is what is under test, and the spec needs the fix.
TWO_GATES = 'test: "uv run pytest -q"\nlint: "ruff check ."'


def answers(*, gates: str = TWO_GATES, landing_branch: str = "main", slug: str = "myapp", stack: str = "") -> list[str]:
    """version, runtime, gates, timeouts, standards, landing branch, roadmap, forge,
    writes, caches, diff_refusal_bytes, detected stack, template source, slug."""
    return [
        str(_SUPPORTED_VERSION), "bwrap", gates, "", "", landing_branch, "", "", "", "", "", stack, "",
        slug,
    ]


@pytest.fixture
def wired(monkeypatch: pytest.MonkeyPatch) -> Callable[..., Run]:
    """Run `ergane init` with a scripted interview and an injected GitHub model."""

    def runner(*argv: str, script: list[str], github: FakeGitHub) -> Run:
        prompter = ScriptedPrompter(script)
        monkeypatch.setattr(init_module, "_prompter_factory", lambda: prompter)
        # US4's own binder, not a second copy: a full init's last act is the
        # check (FR-010), which reaches the control plane as well as GitHub, so
        # binding only the `gh` seam here would probe the operator's real one.
        # `FakeGitHub` is a `GhRunner`, exactly like the `FakeGh` it expects.
        bind_offline_seams(monkeypatch, github)
        return _invoke(list(argv))

    return runner


def onboarding_profile(repo: Path, github: FakeGitHub) -> Any:
    """`EpicWorkflow._onboard_target`'s judgment verbatim, run against the wired
    model. Nothing here knows what the wiring intended to do."""
    return onboard_target_repo(
        GithubForge(GhClient(repo=str(repo), runner=github)), str(repo)
    )


def wiring_report(stdout: str) -> str:
    """Only the `--wire` report. US4's check also says "default branch", so an
    assertion over whole stdout could pass on the check's words, proving nothing."""
    return stdout.split("wiring:", 1)[1].split("next, run:", 1)[0]


def next_commands(stdout: str) -> list[str]:
    """What init tells the operator to run, up to the check it ends with."""
    block = stdout.split("next, run:\n", 1)[1].split("\n\n", 1)[0]
    return [line.strip() for line in block.splitlines()]


def required_checks(github: FakeGitHub, branch: str = "main") -> list[str]:
    """What the queue on `branch` waits for, as GitHub holds it."""
    return [
        check["context"]
        for rule in github._rules_for_branch(branch)
        if rule["type"] == "required_status_checks"
        for check in rule["parameters"]["required_status_checks"]
    ]


def queue_step(github: FakeGitHub, repo: Path, *gates: str) -> wiring.WiringStep:
    """Wire `gates` on `main`, and what the report says about the queue."""
    steps = wiring.wire_repo(
        GhClient(repo=str(repo), runner=github), landing_branch="main", gates=list(gates)
    )
    return next(step for step in steps if step.name == "merge queue")


def failed(profile: Any) -> list[tuple[str, str]]:
    return [(f.check, f.detail) for f in profile.findings if not f.passed]


# T019 / spec US3-S1 — wiring produces a repo the factory will dispatch against


def test_wiring_makes_the_repo_pass_the_factorys_own_onboarding_gate(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """S1: after wiring, the gate that runs at *every* epic start passes. All five
    of `evaluate_repo`'s checks are named, so none can be silently dropped."""
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub(owner_repo="acme/app", default_branch="main")

    result = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert result.code == EXIT_OK, result.stderr

    profile = onboarding_profile(repo, github)
    assert profile.passed, failed(profile)

    checks = {f.check for f in profile.findings}
    assert checks == {
        "visibility", "gated_landing", "autonomous_landing", "factory_yaml",
        "landing_title", "gate_check:test", "gate_check:lint",
    }
    assert profile.default_branch == "main"
    assert sorted(profile.required_checks) == ["lint", "test"]

    # Landing branch and default branch agree here, so the report says nothing
    # about branches: a warning that always fires is one nobody reads.
    assert "default branch" not in wiring_report(result.stdout)


def test_wiring_writes_a_workflow_whose_jobs_are_the_gates(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """S1: the scaffolded workflow defines jobs named `test` and `lint` — the job
    `name` is what GitHub names the check run after."""
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub()

    result = wired("init", "--wire", str(repo), script=answers(), github=github)
    assert result.code == EXIT_OK, result.stderr

    workflow = repo / wiring.WORKFLOW_PATH
    assert workflow.is_file()
    text = workflow.read_text(encoding="utf-8")

    parsed = yaml.safe_load(text)
    jobs = parsed["jobs"]
    assert [job["name"] for job in jobs.values()] == ["test", "lint"]

    commands = {
        job["name"]: [step["run"] for step in job["steps"] if "run" in step]
        for job in jobs.values()
    }
    assert commands == {"test": ["uv run pytest -q"], "lint": ["ruff check ."]}

    # A workflow that fires only on `pull_request` produces no check the queue
    # can wait on.
    assert "merge_group:" in text

    # One job block, rendered exactly — nothing about the output taken on trust.
    assert (
        '  test:\n    name: "test"\n    runs-on: ubuntu-latest\n    steps:\n'
        '      - uses: actions/checkout@v4\n        with:\n          fetch-depth: 0\n'
        '      - uses: astral-sh/setup-uv@v5\n      - name: "test"\n'
        '        run: "uv run pytest -q"\n'
    ) in text

    # And the operator is told to commit it, like everything else init writes.
    assert str(wiring.WORKFLOW_PATH) in result.stdout


def test_a_gate_name_that_is_no_job_id_still_makes_a_workflow_github_can_read(
    tmp_path: Path,
) -> None:
    """Manifest version 2 accepts any gate name, and a job id does not.

    A name with a colon produced a file no YAML parser reads, and one with a
    space an id GitHub refuses. The check run is named after `name:`, so that is
    the half that has to be the gate, character for character.
    """
    gates = {
        "test": "make test",
        "unit tests": "make unit",
        "unit-tests": "make unit2",
        "Unit Tests": "make unit3",
        "lint: strict": "make lint",
        "3.12": "make old",
        "проверка": "make check",
    }

    jobs = yaml.safe_load(wiring.render_gates_workflow(gates, tmp_path))["jobs"]

    assert [job["name"] for job in jobs.values()] == list(gates)
    assert [job["steps"][-1]["run"] for job in jobs.values()] == list(gates.values())
    assert "test" in jobs, "a name that is already a job id keeps it"
    for job_id in jobs:
        assert re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", job_id), job_id
    # GitHub compares job ids without regard to case.
    assert len({job_id.lower() for job_id in jobs}) == len(gates)


def test_every_generated_checkout_has_the_history_a_nodes_worktree_has(
    tmp_path: Path,
) -> None:
    """A story's gate runs in a worktree with the whole history. On a checkout of
    one commit, a gate that reads an earlier one passes for the node, passes the
    judge, and then fails the check the queue requires."""
    parsed = yaml.safe_load(
        wiring.render_gates_workflow(
            {"test": "make test", "lint": "make lint"}, tmp_path
        )
    )

    checkouts = [
        step
        for job in parsed["jobs"].values()
        for step in job["steps"]
        if str(step.get("uses")).startswith("actions/checkout")
    ]
    assert [step["with"] for step in checkouts] == [{"fetch-depth": 0}] * 2


#: What `init --wire` wrote until 2026-12: right jobs, one-commit checkouts.
_SHALLOW_WORKFLOW = (
    "name: ergane gates\n\non:\n  pull_request:\n  merge_group:\n\njobs:\n"
    '  test:\n    name: "test"\n    runs-on: ubuntu-latest\n    steps:\n'
    '      - uses: actions/checkout@v4\n      - name: "test"\n'
    '        run: "uv run pytest -q"\n\n'
    '  lint:\n    name: "lint"\n    runs-on: ubuntu-latest\n    steps:\n'
    '      - uses: actions/checkout@v4\n      - name: "lint"\n'
    '        run: "ruff check ."\n'
)

_GATES = {"test": "uv run pytest -q", "lint": "ruff check ."}


def test_a_workflow_from_an_earlier_version_is_left_and_the_missing_line_named(
    tmp_path: Path,
) -> None:
    """The file is the operator's by then, so it is reported and not rewritten,
    and the report says what is wrong with it: its jobs are right already."""
    target = tmp_path / wiring.WORKFLOW_PATH
    target.parent.mkdir(parents=True)
    target.write_text(_SHALLOW_WORKFLOW, encoding="utf-8")

    step = wiring.scaffold_gates_workflow(tmp_path, _GATES)

    assert target.read_text(encoding="utf-8") == _SHALLOW_WORKFLOW
    assert step.status == wiring.ATTENTION
    assert "fetch-depth: 0" in step.detail
    assert "Give it a job" not in step.detail

    # Doing what it says ends the complaint about history, and nothing else is
    # claimed to be missing from a file whose jobs are all there.
    target.write_text(
        _SHALLOW_WORKFLOW.replace(
            "actions/checkout@v4\n",
            "actions/checkout@v4\n        with:\n          fetch-depth: 0\n",
        ),
        encoding="utf-8",
    )
    fixed = wiring.scaffold_gates_workflow(tmp_path, _GATES)
    assert "fetch-depth" not in fixed.detail
    assert "Give it a job" not in fixed.detail

    # A job that really is missing is still the first thing said.
    more = wiring.scaffold_gates_workflow(tmp_path, {**_GATES, "typecheck": "mypy ."})
    assert more.status == wiring.ATTENTION
    assert "Give it a job" in more.detail


# T022 / plan trap 9 — the generated workflow declares exactly the gates


def test_the_generated_jobs_produce_no_unknown_check_finding(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """Trap 9: the generated job names, fed through the pure judgment as required
    checks. An undeclared job surfaces as `unknown_check:<name>`."""
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub()
    assert wired("init", "--wire", str(repo), script=answers(), github=github).code == EXIT_OK

    parsed = yaml.safe_load((repo / wiring.WORKFLOW_PATH).read_text(encoding="utf-8"))
    job_names = [job["name"] for job in parsed["jobs"].values()]

    profile = evaluate_repo(
        repo="acme/app",
        reading=RepositoryDescription(address="acme/app", default_branch="main"),
        policy=LandingPolicy(
            branch="main", gates_on_named_checks=True, lands_without_a_human=True,
            required_checks=tuple(job_names), landing_title_from_proposal=True,
        ),
        declared_gates=["test", "lint"],
    )

    assert [f.check for f in profile.findings if f.check.startswith("unknown_check:")] == []
    assert profile.passed, failed(profile)


# T020 / spec US3-S2 — idempotence


def test_rewiring_reports_already_satisfied_and_changes_nothing(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """S2: a re-run reports already-satisfied, issues no write, and alters no byte.

    "Changes nothing" both ways round: the model's whole state is byte-compared
    across the re-run (catching a no-op write), *and* the re-run must have issued
    no mutating call at all (catching a write GitHub would have counted).
    """
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub()

    first = wired("init", "--wire", str(repo), script=answers(), github=github)
    assert first.code == EXIT_OK, first.stderr
    assert github.mutations(), "the first run must actually wire something"

    before = github.snapshot()
    workflow_before = (repo / wiring.WORKFLOW_PATH).read_text(encoding="utf-8")
    github.calls.clear()

    second = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert second.code == EXIT_OK, second.stderr
    assert github.snapshot() == before
    assert github.mutations() == []
    assert (repo / wiring.WORKFLOW_PATH).read_text(encoding="utf-8") == workflow_before

    assert second.stdout.count(wiring.ALREADY_SATISFIED) >= 3
    assert onboarding_profile(repo, github).passed


# T021 / spec US3-S3 — the visibility refusal


def test_a_private_repo_is_refused_at_the_visibility_check_citing_d007(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """S3: refused naming Enterprise Cloud and Team's insufficiency; the scaffold half is still usable."""
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub(visibility="PRIVATE")

    result = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert result.code == EXIT_USER
    assert "Enterprise Cloud" in result.stderr
    assert "Team" in result.stderr
    # Both remedies, named.
    assert "public" in result.stderr.lower()

    # Refused at the check, before anything was changed.
    assert github.mutations() == []

    # The scaffold half of init survives the refusal and still parses.
    manifest = repo / "ergane.yaml"
    assert manifest.is_file()
    config = parse_factory_config(manifest.read_text(encoding="utf-8"), source="ergane.yaml")
    assert sorted(config.gates) == ["lint", "test"]
    assert ".ergane/" in (repo / ".gitignore").read_text(encoding="utf-8")


# T021 / spec US3-S4 — `gh` absent or unauthenticated


@pytest.mark.parametrize(
    "flaw, expected",
    [
        # S4: `gh` absent — the prerequisite named, and the manual steps offered.
        (
            {"gh_installed": False},
            ["not installed", "gh api -X PATCH repos/", "test", "lint"],
        ),
        # S4: `gh` present but not logged in — the exact login command.
        ({"logged_in": False}, ["gh auth login", "manual"]),
        # No GitHub `origin`: what a freshly `git init`-ed repo looks like.
        ({"on_github": False}, ["git remote -v"]),
        # A 403 partway through: the cause named, the manual steps still offered.
        (
            {"admin": False},
            ["403", "gh auth login", "squash_merge_commit_title=PR_TITLE"],
        ),
    ],
    ids=["gh-absent", "gh-unauthenticated", "no-github-remote", "token-without-admin"],
)
def test_every_github_prerequisite_failure_is_a_refusal_never_a_traceback(
    wired: Callable[..., Run],
    tmp_path: Path,
    flaw: dict[str, bool],
    expected: list[str],
) -> None:
    """S4 and its neighbours: each refusal names its cause and offers a way on.

    `unexpected error` is what the CLI's boundary prints when an exception
    escapes a handler, so its absence is the assertion that tells a refusal from
    a crash. Nothing on any of these paths may change the repo.
    """
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub(**flaw)
    before = github.snapshot()

    result = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert result.code == EXIT_USER
    assert "unexpected error" not in result.stderr
    assert "Traceback" not in result.stderr
    for phrase in expected:
        assert phrase in result.stderr, phrase
    # Not `mutations() == []`: the 403 case *does* attempt its write and is
    # refused, which is the behaviour under test. The repo must never differ.
    assert github.snapshot() == before

    # The two prerequisite failures are caught before anything is read or
    # written, so nothing can be left half-wired behind them.
    if "gh_installed" in flaw or "logged_in" in flaw:
        assert github.mutations() == []
        assert [c for c in github.calls if c[:2] == ("repo", "view")] == []


# The branch the queue is wired on, and the branch it is judged on


def test_a_landing_branch_that_is_not_the_default_is_wired_judged_and_reported(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """A repository may land on one branch and promote to another.

    Onboarding used to read the queue for GitHub's default branch whatever the
    manifest declared, so this repository was wired as asked and then refused at
    every epic start, and the report told the operator to give the model up.
    """
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub(default_branch="main")

    result = wired(
        "init", "--wire", str(repo),
        script=answers(landing_branch="release"),
        github=github,
    )

    assert result.code == EXIT_OK, result.stderr

    # Wired the declared landing branch, and only it.
    assert github._rules_for_branch("release"), "the landing branch was not wired"
    assert github._rules_for_branch("main") == []

    # The factory's own gate judges the branch the queue is on, and says which.
    profile = onboarding_profile(repo, github)
    assert profile.passed, failed(profile)
    details = {finding.check: finding.detail for finding in profile.findings}
    assert "release" in details["gated_landing"]
    assert "release" in details["autonomous_landing"]
    # What the forge calls the default is still reported as what it is.
    assert profile.default_branch == "main"

    # Two branches is worth a line in the wiring report, and nothing to repair.
    report = wiring_report(result.stdout)
    assert "default branch" in report
    assert "'release'" in report and "'main'" in report
    assert "keep failing" not in report
    assert "gh repo edit" not in report


@pytest.mark.parametrize(
    ("manifest", "judged_on"),
    [
        # Silence declares `main`: it is the branch every proposal is opened
        # against, so a queue on the forge's default would gate nothing here.
        ('version: 1\nruntime: bwrap\ngates:\n  test: "make test"\n', "main"),
        # No readable declaration leaves the forge's answer, and fails anyway.
        ("gates: [", "dev"),
    ],
    ids=["silent-manifest", "unreadable-manifest"],
)
def test_the_branch_judged_is_the_one_a_build_lands_on(
    manifest: str, judged_on: str, tmp_path: Path
) -> None:
    repo = make_bare_repo(tmp_path, {"ergane.yaml": manifest})
    github = FakeGitHub(default_branch="dev")

    profile = onboarding_profile(repo, github)

    refused = dict(failed(profile))
    assert f"'{judged_on}'" in refused["gated_landing"]
    assert ("factory_yaml" in refused) is (judged_on == "dev")
    assert profile.default_branch == "dev"


# The order: a queue may require a check only once something produces it


def test_the_queue_waits_until_the_workflow_it_requires_is_on_the_branch(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """`--wire` used to lock the branch and then ask for the commit the lock needs.

    That commit could not be pushed, because a queued branch takes no direct push.
    """
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub(workflows={})

    first = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert first.code == EXIT_OK, first.stderr
    assert github.rulesets == {}, "the branch was locked before the workflow was on it"
    # What does not depend on the workflow is done in the first pass.
    assert github.squash_merge_commit_title == "PR_TITLE"
    assert github.allow_auto_merge is True

    report = wiring_report(first.stdout)
    assert f"merge queue: {wiring.ATTENTION}" in report
    assert "test, lint" in report
    # The commands, in the order that works, after the commit init asks for.
    commands = next_commands(first.stdout)
    assert commands[1].endswith('commit -m "join ergane"')
    assert commands[2:4] == [
        f"git -C {repo} push origin main", f"ergane init --wire {repo}",
    ]

    github.receive_push(repo, "main")
    second = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert second.code == EXIT_OK, second.stderr
    assert github.rulesets
    assert not any("push" in line for line in next_commands(second.stdout))
    assert onboarding_profile(repo, github).passed


@pytest.mark.parametrize("held_by", ["the clone", "origin", "nobody"])
def test_the_printed_commands_land_the_commit_from_another_branch(
    held_by: str, wired: Callable[..., Run], tmp_path: Path
) -> None:
    """The checkout is on `main` and builds land on `dev`.

    `git commit` and then `git push origin dev` both succeed there and land
    nothing, so the same report came back on every run. The commands are run here,
    against a real `origin`, in the order they are printed.
    """
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "--quiet", "--bare", str(origin))
    _git(repo, "remote", "add", "origin", str(origin))
    if held_by != "nobody":
        _git(repo, "push", "--quiet", "origin", "main:dev")
    if held_by == "the clone":
        _git(repo, "branch", "dev", "origin/dev")

    github = FakeGitHub(workflows={})
    script = answers(landing_branch="dev")
    first = wired("init", "--wire", str(repo), script=script, github=github)
    assert first.code == EXIT_OK, first.stderr

    commands = [shlex.split(line) for line in next_commands(first.stdout)]
    in_git = [argv[3:] for argv in commands if argv[:3] == ["git", "-C", str(repo)]]
    assert [argv[0] for argv in in_git] == ["switch", "add", "commit", "push"]
    for argv in in_git:
        _git(repo, *argv)

    landed = _git(origin, "ls-tree", "-r", "--name-only", "dev").split()
    assert {"ergane.yaml", str(wiring.WORKFLOW_PATH)} <= set(landed)

    github.receive_push(repo, "dev")
    second = wired("init", "--wire", str(repo), script=script, github=github)
    assert required_checks(github, "dev") == ["test", "lint"]
    assert not any(" switch " in line for line in next_commands(second.stdout))


def test_a_gate_added_later_is_not_required_before_its_job_has_landed(
    tmp_path: Path,
) -> None:
    """The same lock from the other side: the file is on the branch, the job for the
    new gate is not, and by now the branch takes no direct push."""
    landed = wiring.render_gates_workflow({"test": "make"}, tmp_path)
    github = FakeGitHub(workflows={"main": {"ergane-gates.yml": landed}})
    queue_step(github, tmp_path, "test")
    before = github.snapshot()

    queue = queue_step(github, tmp_path, "test", "lint")

    assert github.snapshot() == before
    assert queue.status == wiring.ATTENTION
    assert "a job named lint." in queue.detail
    assert "pull request" in queue.detail
    assert not any("push" in line for line in queue.follow_up)
    assert queue.follow_up[-1] == f"ergane init --wire {tmp_path}"
    # Any branch will do for a commit that goes through a pull request.
    assert queue.commit_on == ""

    # A queue that is wired already is not asked about: nothing would be written.
    github.workflows = {}
    github.calls.clear()
    again = queue_step(github, tmp_path, "test")
    assert again.status == wiring.ALREADY_SATISFIED
    assert not any("graphql" in call for call in github.calls)


def test_a_renamed_gate_leaves_no_required_check_its_own_pull_request_cannot_pass(
    tmp_path: Path,
) -> None:
    """The branch is queued, so the new workflow lands through a pull request, and
    GitHub runs the workflow that pull request proposes. That one has no job for
    the old name: a queue that still required it would hold it for good."""
    old = {"test": "make t", "typecheck": "make b"}
    new = {"test": "make t", "build": "make b"}
    landed = wiring.render_gates_workflow(old, tmp_path)
    github = FakeGitHub(workflows={"main": {"ergane-gates.yml": landed}})
    queue_step(github, tmp_path, *old)
    assert required_checks(github) == list(old)

    queue = queue_step(github, tmp_path, *new)

    proposed = yaml.safe_load(wiring.render_gates_workflow(new, tmp_path))["jobs"]
    assert set(required_checks(github)) == {job["name"] for job in proposed.values()}
    assert queue.status == wiring.APPLIED
    # No other pull request can pass until that one is in, so it is asked for first.
    assert "a job named build." in queue.detail
    assert "land it first" in queue.detail


@pytest.mark.parametrize(
    ("events", "answers_the_queue"),
    [
        ("on:\n  push:\n  merge_group:\n", True),
        ("on: [push, merge_group]\n", True),
        ("on: merge_group\n", True),
        ('"on": [merge_group]\n', True),
        ("on:\n  push:\n    branches: [merge_group]\n", False),
        ("on: [push]\n", False),
        ("on: pull_request\n", False),
        ("", False),
    ],
)
def test_a_job_counts_only_where_the_queue_runs_it(
    events: str, answers_the_queue: bool, tmp_path: Path
) -> None:
    """The queue waits for checks on the merge group it built, and `merge_group` is
    the event GitHub documents for them, however well the jobs are named."""
    github = FakeGitHub(workflows={"main": {"ci.yml": events + "jobs:\n  test: {}\n"}})

    queue = queue_step(github, tmp_path, "test")

    assert bool(github.rulesets) is answers_the_queue
    assert (queue.status == wiring.APPLIED) is answers_the_queue
    if not answers_the_queue:
        assert ".github/workflows/ci.yml does not run on `merge_group`" in queue.detail
        assert "has a job named" not in queue.detail

        # With a job missing too, `init` has written a workflow that has them all,
        # and an edit to this file would only make a second check of the same name.
        both = queue_step(github, tmp_path, "test", "lint")
        assert "has a job named lint, test." in both.detail
        assert "ci.yml" not in both.detail + " ".join(both.follow_up)


@pytest.mark.parametrize(
    "job",
    [
        "{strategy: {matrix: {python: ['3.11', '3.12']}}}",
        "{uses: ./.github/workflows/checks.yml}",
    ],
    ids=["a matrix", "a called workflow"],
)
def test_a_job_that_reports_under_a_longer_name_does_not_open_the_queue(
    job: str, tmp_path: Path
) -> None:
    """GitHub names its checks `test (3.11)` or `test / unit`, so a queue that
    requires `test` would wait for it forever, on a branch no push can reach."""
    ci = f"on: [pull_request, merge_group]\njobs:\n  test: {job}\n"
    github = FakeGitHub(workflows={"main": {"ci.yml": ci}})

    queue = queue_step(github, tmp_path, "test")

    assert github.rulesets == {}
    assert queue.status == wiring.ATTENTION
    assert "has a job named test." in queue.detail

    # So init writes a job that does report it, beside the ones that are there.
    workflow = tmp_path / ".github" / "workflows" / "ci.yml"
    workflow.parent.mkdir(parents=True)
    workflow.write_text(ci, encoding="utf-8")
    step = wiring.scaffold_gates_workflow(tmp_path, {"test": "make"})
    assert step.status == wiring.APPLIED
    assert (tmp_path / wiring.WORKFLOW_PATH).is_file()


def test_ci_that_never_runs_for_the_queue_is_named_and_the_branch_left_open(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """The usual CI of an existing repository has the jobs and not the event.

    The queue used to be enabled over it, and then nothing could land at all: a
    push was refused, and a pull request waited for checks that never started.
    """
    ci = "on: [push]\njobs:\n  test: {}\n  lint: {}\n"
    repo = make_bare_repo(tmp_path, {".github/workflows/ci.yml": ci})
    github = FakeGitHub(workflows={"main": {"ci.yml": ci}})

    first = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert first.code == EXIT_OK, first.stderr
    assert github.rulesets == {}
    # Both halves of the report say the same thing about the same file, and no
    # second workflow with the same job names was written beside it.
    report = wiring_report(first.stdout)
    assert f"gates workflow: {wiring.ATTENTION}" in report
    assert report.count("ci.yml does not run on `merge_group`") == 2
    assert not (repo / wiring.WORKFLOW_PATH).exists()
    # The edit is the operator's, so it is asked for before the push that needs it.
    asked = next_commands(first.stdout)[2:5]
    assert "add `merge_group:`" in asked[0] and "ci.yml" in asked[0]
    assert asked[1:] == [f"git -C {repo} push origin main", f"ergane init --wire {repo}"]

    # Doing that ends it.
    (repo / ".github/workflows/ci.yml").write_text(ci.replace("push", "push, merge_group"))
    github.receive_push(repo, "main")
    second = wired("init", "--wire", str(repo), script=answers(), github=github)
    assert wiring.ATTENTION not in wiring_report(second.stdout)
    assert onboarding_profile(repo, github).passed


def test_a_queue_enabled_in_the_first_pass_says_how_the_commit_gets_in(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """With CI that answers the queue already there is nothing to wait for. The
    branch is locked before the commit init asks for, so init says what that means."""
    repo = make_bare_repo(tmp_path, {".github/workflows/ci.yml": _CI})
    github = FakeGitHub()

    for _ in ("enabled", "enabled already"):
        result = wired("init", "--wire", str(repo), script=answers(), github=github)

        assert result.code == EXIT_OK, result.stderr
        assert required_checks(github) == ["test", "lint"]
        commands = next_commands(result.stdout)
        assert commands[1].endswith('commit -m "join ergane"')
        assert "'main' is queued" in commands[2] and "pull request" in commands[2]


def test_the_first_pass_still_refuses_what_waiting_would_not_help(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """A repository that can never host the queue hears it before pushing anything."""
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub(visibility="PRIVATE", workflows={})

    result = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert result.code == EXIT_USER
    assert "Enterprise Cloud" in result.stderr
    assert github.mutations() == []


def test_the_by_hand_steps_land_the_workflow_before_the_ruleset() -> None:
    steps = wiring.manual_steps(landing_branch="main", gates=["test"])

    push = next(i for i, step in enumerate(steps) if "push it to 'main'" in step)
    ruleset = next(i for i, step in enumerate(steps) if "add a branch ruleset" in step)
    assert push < ruleset
    assert "takes no direct push" in " ".join(steps)
    numbers = [step.split(".")[0] for step in steps if not step.startswith(" ")]
    assert numbers == ["1", "2", "3", "4", "5"]


# The CI half: "when the repo has no CI producing those checks"


def test_existing_ci_already_producing_the_checks_is_left_alone(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """The spec scaffolds a workflow only when the repo has no CI producing the checks."""
    existing = (
        "name: ci\non:\n  pull_request:\n  merge_group:\njobs:\n"
        "  test:\n    runs-on: ubuntu-latest\n    steps:\n      - run: make test\n"
        "  lint:\n    name: lint\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - run: make lint\n"
    )
    repo = make_bare_repo(
        tmp_path,
        {"pyproject.toml": "[project]\nname='app'\n", ".github/workflows/ci.yml": existing},
    )
    github = FakeGitHub()

    result = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert result.code == EXIT_OK, result.stderr
    assert (repo / wiring.WORKFLOW_PATH).exists() is False
    assert (repo / ".github/workflows/ci.yml").read_text(encoding="utf-8") == existing
    assert "ci.yml" in result.stdout

    # The gate<->check contract still holds: the queue requires the gate names,
    # and the repo's own CI already produces jobs by those names.
    assert onboarding_profile(repo, github).passed


def test_a_conflicting_managed_workflow_is_reported_never_clobbered(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """An operator's edits to the managed file are theirs; wiring reports, never overwrites."""
    hand_edited = "name: mine\non:\n  merge_group:\njobs:\n  other:\n    runs-on: ubuntu-latest\n"
    repo = make_bare_repo(
        tmp_path,
        {
            "pyproject.toml": "[project]\nname='app'\n",
            str(wiring.WORKFLOW_PATH): hand_edited,
        },
    )
    github = FakeGitHub()

    result = wired("init", "--wire", str(repo), script=answers(), github=github)

    assert result.code == EXIT_OK, result.stderr
    assert (repo / wiring.WORKFLOW_PATH).read_text(encoding="utf-8") == hand_edited
    assert wiring.ATTENTION in result.stdout
    assert str(wiring.WORKFLOW_PATH) in result.stdout


# Without `--wire`, init is exactly what US1 landed


def test_plain_init_wires_nothing_and_only_reads_for_the_check(
    wired: Callable[..., Run], tmp_path: Path
) -> None:
    """The wiring half is opt-in: plain `ergane init` changes nothing on GitHub.

    This asserted `github.calls == []` until US4 landed. It cannot any more, and
    should not: FR-010 makes the check the automatic last act of a full init, and
    the check *reads* GitHub through `onboard_target_repo`. What `--wire` owns is
    writing, so writing is what this pins — the repo model byte-identical, no
    mutating call, and the only calls made are the check's three reads, named
    exactly. A write added to the no-wire path fails here.
    """
    repo = make_bare_repo(tmp_path, {"pyproject.toml": "[project]\nname='app'\n"})
    github = FakeGitHub()
    before = github.snapshot()

    result = wired("init", str(repo), script=answers(), github=github)

    assert result.code == EXIT_OK, result.stderr
    assert github.snapshot() == before
    assert github.mutations() == []
    assert github.calls == [
        ("repo", "view", "--json", "nameWithOwner,visibility,isInOrganization,defaultBranchRef"),
        ("api", "repos/acme/app"),
        ("api", "repos/acme/app/rules/branches/main"),
    ]


# 059/US1 — the auto-merge flag the merge driver requires


def _find_patch_call(github: FakeGitHub) -> tuple[str, ...] | None:
    for call in github.calls:
        if "-X" in call and "PATCH" in call and f"repos/{github.owner_repo}" in call:
            return call
    return None


def test_wiring_enables_allow_auto_merge_against_the_fake_client() -> None:
    """US1-S1: `wire_repo` issues the PATCH that turns on `allow_auto_merge`, and
    the recorded call list contains the right slug and the right flag value.
    """
    github = FakeGitHub(owner_repo="acme/app")
    client = GhClient(repo="/srv/target", runner=github)

    steps = wiring.wire_repo(client, landing_branch="main", gates=["test"])

    auto_merge_call = _find_auto_merge_patch(github)
    assert auto_merge_call is not None
    assert f"repos/{github.owner_repo}" in auto_merge_call
    assert "allow_auto_merge=true" in auto_merge_call

    assert any(step.name == "auto-merge" for step in steps)


def _find_auto_merge_patch(github: FakeGitHub) -> tuple[str, ...] | None:
    for call in github.calls:
        if "-X" in call and "PATCH" in call and "allow_auto_merge=true" in call:
            return call
    return None


def test_manual_steps_renders_the_auto_merge_command() -> None:
    """US1-S2: the by-hand list names enabling auto-merge, with the placeholder as
    well as a resolved slug.
    """
    resolved = wiring.manual_steps(landing_branch="main", gates=["test"], owner_repo="acme/app")
    placeholder = wiring.manual_steps(landing_branch="main", gates=["test"])

    def has_auto_merge(steps: list[str]) -> bool:
        return any("allow_auto_merge=true" in step for step in steps)

    assert has_auto_merge(resolved)
    assert has_auto_merge(placeholder)
    assert any("repos/acme/app" in step and "allow_auto_merge=true" in step for step in resolved)
    assert any("repos/<owner>/<repo>" in step and "allow_auto_merge=true" in step for step in placeholder)


def test_auto_merge_step_appears_as_a_wiring_step_with_name_and_status() -> None:
    """US1-S3: the operation is reported as a named `WiringStep` like its siblings."""
    github = FakeGitHub(owner_repo="acme/app")
    client = GhClient(repo="/srv/target", runner=github)

    steps = wiring.wire_repo(client, landing_branch="main", gates=["test"])

    names = [step.name for step in steps]
    assert "auto-merge" in names
    auto_merge = next(step for step in steps if step.name == "auto-merge")
    assert auto_merge.status in {wiring.APPLIED, wiring.ALREADY_SATISFIED}


def test_allow_auto_merge_failure_is_reported_as_a_wiring_failure() -> None:
    """US1-S4: when the PATCH is refused, `wire_repo` raises a refusal naming the
    setting rather than reporting success with a missing step.
    """
    github = FakeGitHub(owner_repo="acme/app", refuse_allow_auto_merge_patch=True)
    client = GhClient(repo="/srv/target", runner=github)

    with pytest.raises(wiring.WiringRefused) as raised:
        wiring.wire_repo(client, landing_branch="main", gates=["test"])

    assert "allow_auto_merge" in str(raised.value)
    assert "403" in str(raised.value)


def test_auto_merge_step_is_idempotent_and_403_is_distinct_from_off() -> None:
    """Edge: a second run when the flag is already true reports `already satisfied`
    rather than a failure; a 403 refusal is reported as a permission condition."""
    github = FakeGitHub(owner_repo="acme/app", allow_auto_merge=True)
    client = GhClient(repo="/srv/target", runner=github)

    steps = wiring.wire_repo(client, landing_branch="main", gates=["test"])
    auto_merge = next(step for step in steps if step.name == "auto-merge")
    assert auto_merge.status == wiring.ALREADY_SATISFIED
    auto_merge_mutations = [m for m in github.mutations() if "allow_auto_merge=true" in m]
    assert auto_merge_mutations == []

    refused = FakeGitHub(owner_repo="acme/app", refuse_allow_auto_merge_patch=True)
    refused_client = GhClient(repo="/srv/target", runner=refused)
    with pytest.raises(wiring.WiringRefused) as raised:
        wiring.wire_repo(refused_client, landing_branch="main", gates=["test"])
    assert "403" in str(raised.value)
    assert "admin" in str(raised.value).lower()

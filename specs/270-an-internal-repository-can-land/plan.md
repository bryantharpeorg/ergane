# Plan: An internal repository can land

## Reviewed source

Reviewed at `946a4c390d0902364428b78d15074dc54289c195` on `ergane-buildout`
(269 landed), plus this spec's own pull request, which adds D-082, constitution
2.21.0 and test 190's D-082 test. Recheck every anchor by symbol at your
assignment base. The line numbers are hints.

- `factory/mergequeue/github_forge.py:73` — `describe_repository` (the plan read at `factory/mergequeue/github_forge.py:95` runs only for `PRIVATE`; leave it so)
- `factory/mergequeue/github_forge.py:319` — `_readiness_visibility_finding` (readiness's verdict and its D-007 refusal text)
- `factory/mergequeue/wiring.py:28` — the eligibility table in the module docstring, below GitHub's quoted availability sentence
- `factory/mergequeue/wiring.py:246` — `wire_repo` (reads `visibility` and `isInOrganization` from one `gh repo view`, then calls `_require_eligible`)
- `factory/mergequeue/wiring.py:356` — `repository_can_host_merge_queue` (the one named predicate; returns at `factory/mergequeue/wiring.py:375`)
- `factory/mergequeue/wiring.py:378` — `_require_eligible` (the refusal: `is_public` at `factory/mergequeue/wiring.py:400`, the remedies at `factory/mergequeue/wiring.py:426`)
- `factory/mergequeue/gh.py:501` — `organization_plan` (not called for an internal repository, at either door)
- `factory/mergequeue/gh.py:142` — `GhError`, and `GH_REFUSED` (`factory/mergequeue/gh.py:61`)
- `factory/activities/merge_activities.py:639` — `onboard_target_repo` (the judgment readiness, `ergane repo onboard` and epic start share)
- `factory/mergequeue/onboard.py:169` — `evaluate_repo` (unchanged: it appends the forge's own findings without reading them)
- `factory/mergequeue/governance.py:90` — `account_execution_evaluation_requested` (asks only of `PRIVATE`; unchanged)
- `_CODEX_OWNER_TARGETS` (`factory/workgraph/workflow.py:427`): the subscription builder allow-list; out of scope
- `tests/test_forge_readiness.py:147` — `GithubRepositoryModel` (the GitHub model readiness tests drive; `is_in_organization` defaults to False)
- `D007_REMEDY` (`tests/test_forge_readiness.py:40`): today's private refusal, verbatim
- `tests/test_forge_readiness.py:187` — `test_the_github_forge_authors_the_d007_finding_for_a_private_repository` (its public control passes with `is_in_organization` False)
- `tests/test_forge_readiness.py:215` — `test_private_enterprise_organization_is_merge_queue_eligible`
- `tests/test_forge_readiness.py:260` — `test_the_shared_judgment_names_no_forges_own_configuration` (bans `visibility` and `merge queue` from `onboard.py`)
- `GITHUB_AVAILABILITY_SENTENCE` (`tests/test_wiring_us3.py:18`): GitHub's sentence the docstring must keep
- `tests/test_wiring_us3.py:52` — `test_repository_can_host_merge_queue_predicate` and `tests/test_wiring_us3.py:66` — `test_predicate_inverts_detectably` (D-049's four cells)
- `tests/test_wiring_us2.py:43` — `test_owner_and_visibility_matrix` and `tests/test_wiring_us2.py:94` — `test_repo_view_requests_isinorganization_and_no_extra_call`
- `tests/test_ergane_init_wiring.py:115` — `FakeGitHub` (a mutable repository model; it raises `AssertionError` on any endpoint it does not model, `orgs/…` included)
- `tests/test_190_us3_governance.py:443` — `test_merge_queue_predicate_keeps_its_exact_four_cells`
- `tests/target_repo.py:102` — `build_target_repo` (the fixture clone whose gates match `GithubRepositoryModel`'s required checks)
- `docs/getting-started.md:59` — the "A GitHub merge queue you are allowed to enable" bullet

## US1 design

**Readiness.** In `_readiness_visibility_finding`, after the `public` branch
and before the `private` branch, add:

```python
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
```

The rendered detail is exactly `repo is internal, which GitHub offers only to
enterprise-owned organizations`. Leave the refusal at the end of the function
byte-identical. An internal repository that is not reported organization-owned
falls through to it, which is FR-002. Leave `describe_repository` alone. Its
plan read stays `PRIVATE`-only, which is FR-001's "no plan read". Add one
sentence to `_readiness_visibility_finding`'s docstring: internal visibility
exists only under an enterprise account, so it needs no plan read (D-082).

**Wiring.** In `repository_can_host_merge_queue`, return
`is_in_organization and vis in ("public", "internal")`. Rewrite its docstring's
second paragraph: an organization-owned public or internal repository is
eligible, and a private or user-owned one is refused. Leave the quoted rule
lines above it as they are.

In `_require_eligible`, replace `is_public = vis == "public"` with
`queue_visibility = vis in ("public", "internal")`, and use it in both places
that read `is_public` today: the `missing.append("public visibility")` guard and
the `if not is_public:` remedy guard. Every existing cell keeps its exact
headline and remedies, because for `public` and `private` the two expressions
agree. A user-owned internal repository now misses only organization ownership.
It takes the existing user-owned headline and the transfer remedy, which is
FR-004. Add "internal" to the docstring's first sentence about what is refused
regardless of visibility.

**The module docstring.** Keep GitHub's availability sentence verbatim. Add
these two rows to the table, after the `Organization  | private` row and after
the `User          | private` row respectively, aligned like the rows already
there:

```text
    Organization  | internal   | yes (internal exists only under an enterprise account)
    User          | internal   | no  (GitHub has no user-owned internal repository)
```

Under the table, add one short paragraph. It says `INTERNAL` is GitHub's third
visibility, that GitHub offers it only to organizations owned by an enterprise
account, whose repositories can host the queue, and that the visibility itself
is therefore the plan fact, so no plan is read (D-082). Change the "two-by-two
matrix" wording above the table to "matrix". In the "single predicate"
paragraph, name `tests/test_270_us1_internal_repository_is_eligible.py`'s
internal cells beside the four-cell test, and change nothing else in it.

**Docs.** In `docs/getting-started.md`, the bullet's first sentence becomes:
"Merge queues are available on public and internal repositories owned by an
organization, and on private repositories only under GitHub Enterprise Cloud."
Change nothing else in that file.

**Tests** in `tests/test_270_us1_internal_repository_is_eligible.py`. Import
`GithubRepositoryModel` and `D007_REMEDY` from `tests.test_forge_readiness`,
`FakeGitHub` from `tests.test_ergane_init_wiring`, `GITHUB_AVAILABILITY_SENTENCE`
from `tests.test_wiring_us3`, and `build_target_repo` from `tests.target_repo`.
None of those modules is edited.
- A model whose plan cannot be read: a `GithubRepositoryModel` subclass whose
  `organization_plan` raises `GhError(GH_REFUSED, "plan not visible to this
  token")`. A plan read for an internal repository then surfaces as a failed
  `repo_read` finding, so the readiness assertions prove FR-001's "no plan read"
  without recording calls. The readiness models are repositories as state,
  not call recorders.
- **S1 and S2:** a parametrized readiness table through `onboard_target_repo`
  and `GithubForge`. Rows:
  - `INTERNAL`, organization-owned, plan unreadable: passes with scenario 1's
    finding first;
  - `internal`, organization-owned, plan unreadable: passes;
  - `INTERNAL` with `is_in_organization` False: fails `visibility`;
  - `INTERNAL` with `is_in_organization` None: fails `visibility`;
  - `PUBLIC`, `is_in_organization` False: passes with `repo is public`;
  - `PRIVATE`, organization-owned, plan `enterprise`: passes with today's
    Enterprise detail;
  - `PRIVATE`, organization-owned, plan `team`: fails with `D007_REMEDY`.
- **S3:** `wire_repo` over `GhClient(repo="/srv/target", runner=FakeGitHub(visibility="INTERNAL"))`
  returns a step named `merge queue`, and `FakeGitHub.rulesets` is non-empty
  afterwards. `FakeGitHub.calls` holds exactly one `("repo", "view", …)` call and
  no argument containing `orgs/`.
- **S4:** the same with `owner_repo="user/app"` and `is_in_organization=False`.
  It raises `WiringRefused`, and no recorded call is a ruleset call. Its message
  contains `organization` and contains neither `make user/app public` nor
  `Enterprise Cloud`.
- **S5:** the predicate, both internal cells, `repository_can_host_merge_queue(is_in_organization=True, visibility="INTERNAL")` true and `(False, "INTERNAL")` false, plus the lowercase spelling. The unedited suites named in the development command are the rest of S5's proof.
- **S6:** `wiring.__doc__` contains `GITHUB_AVAILABILITY_SENTENCE` and both new
  rows, stripped of leading spaces. `docs/getting-started.md` contains "public
  and internal repositories owned by an organization".

**Evidence** in `specs/270-an-internal-repository-can-land/artifacts/us1-evidence.md`:
- the new module failing on your unchanged base, where the internal rows are
  refused;
- then the passing run of the development command below, pasted, not described.

**Writes**:
- `factory/mergequeue/github_forge.py`
- `factory/mergequeue/wiring.py`
- `tests/test_270_us1_internal_repository_is_eligible.py`
- `docs/getting-started.md`
- `specs/270-an-internal-repository-can-land/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_270_us1_internal_repository_is_eligible.py tests/test_forge_readiness.py tests/test_wiring_us2.py tests/test_wiring_us3.py tests/test_ergane_init_wiring.py tests/test_onboard.py tests/test_190_us3_governance.py tests/test_final_sweep.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

Two small production edits, one docs sentence, one test module and the
evidence. Expect about 12 to 20 KB. If it passes 40 KB, stop and ask rather
than trimming.

## Named traps

1. **Every existing string stays byte-identical.** That covers `D007_REMEDY`,
   `repo is public`, the private Enterprise detail, and wiring's headlines and
   remedies for public, private and user-owned repositories. The unedited suites
   are FR-005's proof. Do not edit `tests/test_forge_readiness.py`,
   `tests/test_wiring_us2.py`, `tests/test_wiring_us3.py`,
   `tests/test_ergane_init_wiring.py`, `tests/test_onboard.py` or
   `tests/test_190_us3_governance.py`. Import their helpers.
2. **Don't merge the two doors into one predicate.** Readiness passes a public
   repository whatever its ownership: `GithubRepositoryModel` defaults
   `is_in_organization` to False, and its public control expects a pass.
   Readiness relies on the queue findings to refuse a user-owned repository.
   Wiring checks ownership itself. Extend each function in place.
3. **No plan read for an internal repository.** Leave `describe_repository`'s
   `PRIVATE`-only plan read alone, and add no `organization_plan` call to
   wiring. `FakeGitHub` raises `AssertionError` on an `orgs/…` read, so a plan
   read fails S3.
4. **Principle XI is out of scope.** Do not touch `_CODEX_OWNER_TARGETS`, the
   subscription judge's private check in `factory/workgraph/workflow.py`, or
   `factory/mergequeue/governance.py`. D-082 says no subscription target is
   added.
5. **Don't touch `factory/mergequeue/onboard.py`.**
   `test_the_shared_judgment_names_no_forges_own_configuration` bans
   `visibility` and `merge queue` from the forge-neutral judgment. GitHub's
   rules belong in `github_forge.py` and `wiring.py`.
6. **ENFORCEMENT_WORDS.** `tests/test_final_sweep.py` scans every module under
   `factory/`. Outside docstrings it forbids "budget", "cap", "quota",
   "throttle", "breach", "enforce", "exceed" and "overspend", with their
   inflections. Keep them out of new identifiers and string constants.
7. **You are not given the factory's CLI (D-081).** Do not run `ergane` in any
   form, `repo onboard` included. Your evidence is pytest output.
8. **The judge sees only the diff.** S6's rows and sentence are in the diff
   itself. FR-005's unchanged behavior is the unedited suites passing: paste
   that run into the evidence, and say which modules it covers.

## Refinement Record

```yaml
version: 1
reviewed_revision: 946a4c390d0902364428b78d15074dc54289c195
stories:
  US1:
    tests:
    - path: tests/test_270_us1_internal_repository_is_eligible.py
      status: new
      disposition: add
      assertion: An organization-owned internal repository passes readiness with the internal detail and no plan read, in either letter case; one without reported ownership fails; wiring wires an organization-owned internal repository with one repo view and no orgs read, and refuses a user-owned one naming ownership but not public visibility or Enterprise Cloud; the predicate admits internal only when organization-owned; the module table and getting-started name internal; public, private Enterprise and private Team cells keep their exact findings.
      decision: spec.md FR-001 to FR-006; docs/decisions.md D-082
    - path: tests/test_forge_readiness.py
      status: existing
      disposition: preserve
      assertion: D-007's private refusal, the public control and the private Enterprise pass are unchanged, and the shared judgment still names no forge configuration.
      decision: spec.md FR-005
    - path: tests/test_wiring_us2.py
      status: existing
      disposition: preserve
      assertion: The four owner and visibility cells refuse or proceed exactly as before, with the same headlines and remedies, and repo view stays one call.
      decision: spec.md FR-005; docs/decisions.md D-049
    - path: tests/test_wiring_us3.py
      status: existing
      disposition: preserve
      assertion: GitHub's availability sentence stays verbatim in the docstring and D-049's four predicate cells keep their answers.
      decision: spec.md FR-005, FR-006; docs/decisions.md D-049
    - path: tests/test_ergane_init_wiring.py
      status: existing
      disposition: preserve
      assertion: Init wiring and its D-007 visibility refusal are unchanged.
      decision: spec.md FR-005
    - path: tests/test_onboard.py
      status: existing
      disposition: preserve
      assertion: The forge-neutral judgment's table is unchanged.
      decision: spec.md FR-005
    - path: tests/test_190_us3_governance.py
      status: existing
      disposition: preserve
      assertion: The four predicate cells D-057 relies on are unchanged, and D-082 widens no subscription target.
      decision: docs/decisions.md D-082
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - Every public, private and user-owned cell keeps its verdict and its exact finding, headline and remedy text at both doors.
    - The organization plan is read only for an organization-owned private repository, as today.
    - Principle XI's subscription targets, the subscription judge's private requirement and the account-execution cell are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_270_us1_internal_repository_is_eligible.py tests/test_forge_readiness.py tests/test_wiring_us2.py tests/test_wiring_us3.py tests/test_ergane_init_wiring.py tests/test_onboard.py tests/test_190_us3_governance.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; readiness runs inside the worker''s validate_target_repo activity, so an internal target passes epic start only after a worker deploy at or past the landing commit, on Bryan''s word. ergane repo onboard runs from the Operator CLI and can prove readiness first. A live proof needs an internal repository, and creating or converting one is Bryan''s call.'
    writes:
    - factory/mergequeue/github_forge.py
    - factory/mergequeue/wiring.py
    - tests/test_270_us1_internal_repository_is_eligible.py
    - docs/getting-started.md
    - specs/270-an-internal-repository-can-land/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```

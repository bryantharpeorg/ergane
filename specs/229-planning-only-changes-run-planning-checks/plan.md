# Plan: Planning-only changes run planning checks

## Declared target and observed problem

Refinement checkout: `/home/admin/ergane-ops/0.7/worktrees/229-planning-only-ci`,
based on protected `ergane-buildout` at
`3f8581b0b25ac92b4f412a7324ebacf35945e7fb`. The factory target remains
`/home/admin/code/ergane-roadmap-target`. Active `ergane.yaml` keeps the full
local `uv run pytest -q` gate, its 1800-second limit, standards and output-first
verification. This story changes only the hosted planning exception.

PR721 changed only 227's plan and its release-DAG plan hash. Its full PR and
merge-group runs each took approximately 37 minutes, followed by another full
protected-push run. The user approved cancelling that redundant push and
prioritizing this correction on September 29. The supported validator checked
the protected 227 trio locally in 0.693 seconds with no findings; semantic
correctness remained explicitly unavailable. This is one command observation,
not a forecast for the complete route or hosted execution.

Inspected interfaces (symbols govern over line hints):

- `factory/spec/composition.py:65` — `validate_spec` is the real supported validator, using explicit target and specs roots.
- `factory/spec/report.py:43` — `SpecValidation` keeps refusals, advisories, information and skipped layers separate.
- `factory/workgraph/derive.py:142` — `derive_workgraph` derives task-aware story nodes and edges from the actual trio.
- `factory/workgraph/delta.py:48` — `fingerprint_for` supplies story-content identity; do not invent a looser criteria comparison.
- `scripts/ci_evidence/test_lanes.py:411` — `_event_pairs` accepts existing selector shapes but does not handle protected-push before/after; its PR head must not be confused with the tested synthetic merge checkout.
- `scripts/ci_evidence/test_lanes.py:440` — `select` always includes routine tests and is not this planning-only exception. Preserve its schema, markers, six families and 228's separate routing scope.
- `tests/test_185_required_ci_headroom.py:26` — `_protected_workflow_surface` currently requires exactly four serial steps; only that incompatible equality is superseded, not its timeout or trigger protections.
- `tests/test_220_shadow_workflow.py:45` — `_required_job` repeats the exact-step equality; `_shadow_policy` preserves the dormant job graph and permissions.
- `.github/workflows/test.yml` owns the real required job and its event bindings.

## US1: one bounded route through the existing required job

Keep one always-created `test` job with the existing 60-minute timeout, host,
locked setup and permissions. A small route-and-check command may own both the
planning path and full-suite fallback so missing workflow output cannot leave
both branches skipped. Use the actual workflow command in tests. Do not add a
second required context, a path-filtered whole workflow or a ruleset exception.

The closed planning allowlist is:

- Direct trio documents `specs/<feature>/spec.md`, `plan.md` and `tasks.md`.
- `docs/operator-release-2026-09-19/release-packages.json` and `release-dag.json`.
- Direct Markdown planning documents in that same release directory.

No recursive `specs/**` or generic `docs/**` exemption is permitted. Executable
contracts, artifacts, symlinks, file-type/executable-mode changes, tests and
helpers under an otherwise planning-looking directory are not planning inputs.
Standards, `ergane.yaml`, legacy manifest, dependency locks, CI scripts/workflows,
configuration and all unknown paths retain full tests. A mixed patch selects
the full suite. New-spec admission that also changes a test's corpus-count
snapshot is a mixed test change and remains full; do not weaken that assertion.

Resolve explicit event identity for PR, merge-group and protected push from the
actual event payload plus the checked-out commit, never ambient branch names.
Keep PR source head, base and synthetic tested merge identity distinct. Fetch
the required refs using supported Git checkout/fetch; a shallow or unavailable
base cannot authorize planning-only work. For a PR, bind the actual tested
merge and its declared source/base relationship and inspect its complete diff
against the validated base. For merge-group use its own base/head, including
all speculative members. For push use its before/after and exact protected
checkout; a deleted/zero/unavailable before SHA falls back. Reject ambiguous
event shapes, inconsistent parents, stale identities and dirty/untracked input
as planning exceptions. Do not replace actual provider fields with a fabricated
test-only normalized event that production never constructs.

Read a complete NUL-delimited Git change set with both rename sides (or disable
rename collapse); include deletions and mode/type changes. Do not rely on the
limited file list embedded in a webhook, line splitting, a PR-title label, file
extensions alone or an API response that may be paginated/truncated. An empty
or unreadable diff does not authorize an exception. Bound input/output and
retain a reason when classification falls back. Unknown means full tests.

### Planning validation

Use the supported library/CLI for the actual changed trios with explicit roots.
Validate complete trios and task-aware derivation, then reconcile references in
the current corpus affected by additions/deletions/dependency changes. Check
that dependencies exist and that the resulting spec graph is acyclic. Compare
existing landed story fingerprints with the exact base; historical deletions
or criteria rewrites are not admitted as harmless planning changes.

When the release declarations change or refer to a changed trio, check their
actual package membership, unique story identities, trio hashes, derived nodes
and pass/merge edges, declared dependencies and aggregate counts. Check schedule
rows for complete unique membership, predecessor ordering and declared epic/
story capacity; a schedule is a structural projection, never a timing claim.
Keep this a validator for the existing release shape, not a new planning engine.
Other corpus specs may carry pre-existing advisory findings: preserve those
channels and fail on actual refusals, not on a fabricated all-green summary.

Run relevant bounded planning integrity controls, including the new router's
real CLI/workflow tests. Do not collect or execute the full runtime suite, image
builds or repeated full-corpus profiling as part of the planning route. Small
Git/trio fixtures and exact declared checks suffice for the route's self-tests;
the changed real planning content must also be checked. The command exits
nonzero on any required check failure, missing/unparseable report or lost child
exit status. A validation failure must not be laundered into success by falling
back to unrelated green tests. Report skipped semantic judgment explicitly.

### Preservation and evidence

Both routes record the event, base, tested commit/tree, complete changed paths,
selected checks, return statuses and durations. No credential values, raw
environment dumps or invented avoided-time estimates. Full fallback remains
literal unfiltered `uv run pytest -q` with failure propagation. Local factory
and handoff gates remain unchanged, as does exact-candidate complete regression.
Keep every dormant shadow step and its existing source/checkout/runner binding;
preserve the protected predecessor content at fresh dispatch; later 227 recovery must retain the new required-job route.

The old exact-four-step tests conflict with the explicitly approved exception.
Replace only that equality with stronger assertions for the locked setup and
the complete route command; keep timeout, missing-timeout, trigger, job-list,
permissions, shadow opt-in, phase order and failure controls. Add mutations for
missing routing evidence, removed fallback, reversed conditions, masked exits,
job-level skips and source/native-checkout confusion. Never delete a test to
make the new workflow pass. Run the real workflow through checksum-verified
actionlint v1.7.12 before the expensive gate and again before return.

Append the next unused decision (D-064 on the inspected base), superseding only
D-063's unconditional full serial requirement for proven planning-only changes.
The original D-063, 185/220 story identities and evidence remain immutable. This
does not activate shadow qualification or 221's general routine admission.

**Writes**: `scripts/ci_evidence/planning_only.py`,
`.github/workflows/test.yml`, `tests/test_229_planning_only_ci.py`,
`tests/test_185_required_ci_headroom.py`, `tests/test_220_shadow_workflow.py`,
`docs/ci/test-strategy.md`, `docs/decisions.md`, and
`specs/229-planning-only-changes-run-planning-checks/artifacts/us1-evidence.md`.

**Sizing**: one routing/validation integration path with real command controls;
expect 20–40 KiB plus compact evidence, comfortably below the preferred 64 KiB
and hard 98,304-byte refusal. Reuse existing validation rather than copying its
implementation. Reopen refinement if this turns into a generic impact engine
or requires unrelated validator repairs. Preserve all controls when sizing.

**Development checks**: `uv run pytest -q tests/test_229_planning_only_ci.py tests/test_185_required_ci_headroom.py tests/test_220_shadow_workflow.py tests/test_219_test_lanes.py`.
Then the unchanged declared full factory gate and independent pipeline.
Run the exact frozen-base `ergane check output` worktree/hygiene preflight with
limit 98,304 before the full gate and immediately before return. Keep raw logs
outside the judged patch and commit compact actual evidence.

## Named traps and dispatch boundary

- **The tested tree owns the decision**: PR source and synthetic merge SHAs can differ; native merge groups can combine a planning PR with code. Exercise real disposable merge commits and all three raw event shapes, not repeated labels on one fixture.
- **A skipped job can look successful**: keep the required job present; the route command must run something and propagate every failure. A missing output must never skip both paths.
- **A green validator is not semantic approval**: retain advisory and skipped channels, test malformed content independently and state exactly what was checked.
- **Unknown paths are not documentation**: direct path components, both rename sides, executable modes and symlinks govern; do not use a recursive wildcard exemption.
- **A shared artifact is a writer conflict**: 227 and 229 both change the workflow and 220 policy controls. Do not run their producers concurrently. 229 takes the next empty-floor slot under the new approval; 227 recovery preserves the new accepted required-job route.
- **A passing mock can miss the production command**: source commands from the actual YAML and use the actual validator with tiny real trios; expected path/check sets are independent data.
- **The bootstrap still has current protection**: the factory proves the spec at the pinned protected base. Land this reviewed planning input through current required checks before fresh dispatch; do not claim a local spec snapshot satisfies that content proof or bypass the queue.

No dependency on unadopted 228 or the held 221 pilot is introduced. Admission
adds only 229-US1; 221 must consume accepted 229 before its broader workflow
activation. Worker refresh remains supported, exact-head and empty-floor only.

## Refinement Record

```yaml
version: 1
reviewed_revision: 3f8581b0b25ac92b4f412a7324ebacf35945e7fb
stories:
  US1:
    tests:
    - path: tests/test_229_planning_only_ci.py
      status: new
      disposition: add
      assertion: Real Git histories, raw PR/native/push event shapes, actual workflow commands and small real trios prove planning-only execution, complete-path classification, exact candidate identity, corpus/DAG integrity and independently corrupted fallback/failure controls.
      decision: Explicit Operator approval on 2026-09-29 for specs/229-planning-only-changes-run-planning-checks/spec.md US1.
    - path: tests/test_185_required_ci_headroom.py
      status: existing
      disposition: replace
      assertion: Replace only incompatible exact-four-step equality with the approved complete route contract; preserve locked setup, 60-minute timeout, missing/short-timeout refusals, events, required identity and job-set protections.
      decision: Explicit September29 planning-only CI exception; append a bounded successor to D-063 without rewriting landed185 evidence.
    - path: tests/test_220_shadow_workflow.py
      status: existing
      disposition: replace
      assertion: Replace only required-job exact-step equality; retain permissions, opt-in, shadow jobs, runner contexts, failure behavior, phase order, fanout and all compatible assertions.
      decision: Explicit September29 planning-only exception; shadow activation and the accepted220 contract remain unchanged.
    - path: tests/test_219_test_lanes.py
      status: existing
      disposition: preserve
      assertion: Separate selector identity, family, inventory and fallback controls remain unchanged; planning-only routing does not replace219 or228.
      decision: Preserve accepted219-US4 and separate228 scope.
    preserved_behavior:
    - Full local factory/handoff gates, full fallback for runtime/test/configuration/unknown changes and complete release regression remain required.
    - Required test identity, 60-minute hosted timeout, locked setup, permissions, triggers and default-disabled shadow are preserved.
    - Landed story identities and prior decisions are immutable; no model, credential, pilot or release authority is added.
    checks:
      development:
      - actionlint -shellcheck= -pyflakes= .github/workflows/test.yml
      - uv run pytest -q tests/test_229_planning_only_ci.py tests/test_185_required_ci_headroom.py tests/test_220_shadow_workflow.py tests/test_219_test_lanes.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator proves exact-head/native checks, protected content and independent replay; a real later planning-only hosted run precedes latency claims.
    writes:
    - scripts/ci_evidence/planning_only.py
    - .github/workflows/test.yml
    - tests/test_229_planning_only_ci.py
    - tests/test_185_required_ci_headroom.py
    - tests/test_220_shadow_workflow.py
    - docs/ci/test-strategy.md
    - docs/decisions.md
    - specs/229-planning-only-changes-run-planning-checks/artifacts/us1-evidence.md
    shared_writes:
    - path: .github/workflows/test.yml
      other_spec: 220-hosted-partitions-prove-complete-execution
      other_story: US4
      disposition: merge_order
      reason: 220-US4 supplies the dormant workflow predecessor;229 follows its protected landing. Serialize future227 recovery after accepted229.
    - path: tests/test_220_shadow_workflow.py
      other_spec: 220-hosted-partitions-prove-complete-execution
      other_story: US4
      disposition: merge_order
      reason: 220-US4 supplies the current required-job policy; preserve its compatible assertions and serialize future227 controls after229.
    - path: docs/ci/test-strategy.md
      other_spec: 219-validator-optimization-preserves-fresh-evidence
      other_story: US4
      disposition: merge_order
      reason: Accepted219 owns the previous strategy;229 follows it, and separate later228 refinement preserves the planning-only exception.
    - path: docs/decisions.md
      other_spec: 220-hosted-partitions-prove-complete-execution
      other_story: US4
      disposition: merge_order
      reason: 220-US4 owns D-063;229 appends the approved bounded successor before221 and222. Reconcile the next unused decision at dispatch.
    open_questions: []
```

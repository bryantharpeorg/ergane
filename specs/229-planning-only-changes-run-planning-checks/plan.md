# Plan: Planning-only changes run planning checks

## Declared target and observed problem

Refinement checkout: `/home/admin/ergane-ops/0.7/worktrees/229-affected-trio-recovery`,
based on protected `ergane-buildout` at
`d4c8555a37e483adc6989e8a83f87be8c9b69ea5`. The factory target remains
`/home/admin/code/ergane-roadmap-target`. Active `ergane.yaml` keeps the full
local `uv run pytest -q` gate, its 1800-second limit, standards and output-first
verification. This story changes only the hosted planning exception.

The current reuse source is the third-stop archive in the final section below.
Earlier saved trees are historical recovery evidence. The affected unselected
trio control must pass before the rest of the quick checkpoint or broad tests.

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
- `tests/test_185_required_ci_headroom.py:29` — `_protected_workflow_surface` currently requires exactly four serial steps; only that incompatible equality is superseded, not its timeout or trigger protections.
- `tests/test_220_shadow_workflow.py:40` — `_required_job` repeats the exact-step equality; `_shadow_policy` preserves the dormant job graph and permissions.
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

## First-return recovery: prove the real input before the expensive gate

This clarifies existing US1-S1/S2/S3/S4/S5 and FR-001/003/004/005/006. The
first returned candidate reported 98 focused and 8,091 full tests passing, yet
its unchanged router SHA-256
`ada0f279838ff2f11c4a4321867ecfa1b4de88d4ceff519ba881103251b2fa04`
failed the real declarations and approved stale input. The Operator stopped
that run; its returned bytes and bounded executable probes are retained under
`/home/admin/ergane-ops/0.7/229-independent-review/`. No criterion, task, story
number, scope, gate, model or output ceiling changes in this recovery.

The source symbols in that return were `_validate_release`,
`_run_planning_validation`, `_reconcile_corpus`, `_event_identity` and
`_route_report`. Reuse validated existing work when recovering; replace its
incorrect checks rather than adding a second validator or a generic engine.
The immutable returned tree is `f4048663ace13878d1926781bf375af68d851ed5`,
preserved in the read-only Operator review snapshot
`/home/admin/ergane-ops/0.7/229-independent-review/attempt1-returned`; its
`attempt1-returned-snapshot.json` manifest in the parent directory pins all
eight file hashes and the exact base. The implementer may reuse the seven
implementation/test/documentation files from that snapshot, then correct and
verify them. Keep the current protected planning inputs; regenerate the
evidence artifact against this recovery's actual base and candidate. Neither
old passing tests nor the rejected evidence confer acceptance. Any eventual
official salvage/archive used as the source must match these pinned bytes.
The roughly 86-KiB return leaves little room: keep compact fixtures/evidence and
recheck the actual assembled patch at 98,304 bytes. Preserve every compatible
old control and the required two-route workflow.

### Required first checkpoint: a real positive and independent corruptions

Before any unfiltered suite or expensive independent pipeline, execute the
actual command from the proposed workflow against a disposable Git history
containing the committed release declaration shape and its real trios. A valid
plan-only edit with its exact DAG hash update must pass for raw PR merge,
merge-group and protected-push events. The PR must have distinct source and
synthetic tested commits. Preserve the actual fields and scheduling layouts;
a two-story toy with invented metadata is insufficient to prove this boundary.
Use existing pure parsing/derivation and compact shared fixtures to keep these
controls bounded. Record this checkpoint's commands, identities, positive and
negative verdicts, and observed duration before proceeding to the full gate.
A negative must start from the passing positive, change one relevant input,
and assert its specific refusal; unrelated baseline errors cannot satisfy it.

Concrete protected input at this refinement has 14 feature areas, 42 selected
stories, 163 scenarios and 248 task rows. It preserves 30 accepted stories and
12 remaining stories while 33 stories are physically landed. Read the actual
`release-packages.json`, DAG `admission`, `runtime_holds` and source documents;
physical landing and acceptance are separate facts. Do not rewrite these files
to fit a broken checker or manufacture acceptance by summing `state: landed`.
Parse actual criteria with `factory.verify.criteria.parse_spec` (also used by
`factory/spec/layers.py`) and derive task-aware nodes with the existing library.
Reconcile per-epic and aggregate scenario/task counts from actual documents,
not from story cardinality or placeholder values. Require complete trio hashes
and unique package/epic/story identity before reducing them into maps.

Validate the actual schedule shapes: per-epic `schedules`, top-level
`schedules`, `schedule_matrix` with keys such as `1x2` and `2x2`, and
`remaining_schedule_matrix`. The first dimension is the epic capacity; the
second is each epic's story capacity. Global groups use story labels such as
`198-US1`; local rows use node IDs such as `us1`. Check each projection's own
membership, duplicates, predecessor order and capacity. Complete schedules
cover the selected 42 once; remaining schedules cover the declared remaining
12, including the three physically landed 220 stories whose acceptance is
held. Include declared cross-epic dependencies as well as pass/merge edges.
These are structural checks, not a forecast or an acceptance authority.

### Independently reproduced defects to refuse

1. **A valid real declaration was rejected.** A newline-only 229 plan edit
   with a correctly recomputed DAG `trio_sha256.plan.md` passed the supported
   trio validator and derivation but the returned CLI exited 2. Its release
   checker compared scenarios to `None`, tasks to story count, accepted to
   physical landings, and treated every `1xN`/`2xN` matrix key as malformed.
   This exact valid shape must pass before the negative mutations are credited.
2. **A changed existing trio is not dangling.** The same real positive was
   also refused because 227 and 221 reference the changed-but-present 229
   directory. `_reconcile_corpus` marked any dependency in `affected` as
   dangling without checking existence. Preserve valid present references;
   refuse genuinely missing/incomplete trios and unreconciled deletions, and
   execute an actual corpus cycle check. Add distinct present, missing and
   cyclic controls rather than accepting an always-red corpus baseline.
3. **A referenced trio requires release reconciliation even when the DAG file
   is untouched.** A newline-only edit to 222's plan left its declared DAG hash
   stale, yet the actual returned CLI selected planning and exited 0 with no
   release check. Select release reconciliation from actual package/DAG
   references to affected trios as well as from changed release paths. The
   unchanged-DAG stale-hash mutation must specifically refuse after a matching
   hash positive passes; never repair the declaration silently in the checker.
4. **Caller SHA agreement is not proof of the checkout.** With a clean actual
   Git HEAD containing an additional `factory/review_probe_marker.txt`, a raw
   push event and all CLI SHA arguments naming an older available planning
   commit still exited 0 and omitted the actual code path. Bind the available
   event identities to the repository's actual `HEAD` commit and tree; comparing
   two supplied SHA trees only proves the arguments agree. Execute this stale
   actual-checkout negative for the rendered command and all relevant event
   shapes; uncertain identity must execute the full fallback, with its result
   propagated. Preserve legitimate native/push source-checkout equality and PR
   source-tested distinction.
5. **The job-level skip must be refused.** Keep the required job always
   created/executed. Independently mutate `jobs.test.if` to false as well as
   step-level conditions, masked exits, missing/replaced commands and removed
   fallback. Run the actual compatible policy functions on the mutation, not
   just an ad-hoc equality assertion written inside the negative test.

Keep the already-declared bounded router/workflow integrity controls in the
planning route, alongside validation of the changed real content. Keep their
execution finite: a route test must not recursively start its own full test
file. Use explicit recording-child fixtures or a separate bounded check phase;
do not introduce a production flag or ambient environment bypass that can omit
the required checks. The exception
must never collect or run the full runtime suite. Record selected commands,
actual child exit statuses and durations for both planning and full fallback;
the first return wrote its full-route report before the child ran with an empty
`checks` list. Final evidence must show the actual outcome and retain failure
propagation, candidate/tree/event identity, advisories and skipped semantic
judgment. Use a bounded recording child fixture for fallback failure controls,
not repeated full suites. Current permissions, event triggers, locked setup,
timeout and dormant shadow content remain protected.

Only after these real positives and independent negatives pass: checksum-verified
actionlint, preserved/new focused controls, frozen-base output/hygiene, unchanged
full factory gate and independent pipeline, then final output/actionlint checks
and compact truthful evidence. The Operator replays these boundaries against
the exact returned bytes before any landing credit. Hosted timing still needs
a genuine planning-only follow-up after protected implementation.

## Stopped recovery: the quick checkpoint governs when full tests may start

The September30 recovery on protected `4d615b67` was stopped through the
supported node control while its unchanged draft was running unfiltered pytest.
It was not a completed return. Its real-release positive passed, and count,
round-order and stale-hash negatives refused, but other independent controls
still passed invalid declarations. No implementation PR or acceptance resulted.
This remains the same US1, scenarios, FR-001–006 and tasks; every full gate,
judge, 98,304-byte ceiling and release boundary remains in force.

The supported stop archived commit
`eecc53124ef32c06e0a168fd6648664db77fb1cc`, tree
`53bf27bae458dafb8d1acb62f49ad4438c36e436`, with parent `4d615b67`, locally and
on origin at
`refs/heads/archive/factory/229-planning-only-changes-run-planning-checks/us1/eecc53124ef3`.
For this next recovery, reuse its seven implementation/test/documentation files
instead of the older seven-file seed above. Their exact bytes are also under
`/home/admin/ergane-ops/0.7/229-recovery-independent-review/prestop-draft-64903bdf8b13/source`;
`manifest.json` and `terminal-proof.json` in that parent pin their hashes and
the clean stop. The router hash is
`64903bdf8b13bdbdeb86439be6c0bdaa0ef12d618f902b5a23c4218edf455d32`.
Keep the new protected planning inputs; regenerate the eighth evidence file.
The archive is a reuse source, not verified or accepted code.

Two private, committed-history probes retain the passing real corpus and its
one-input corruptions:
`/home/admin/ergane-ops/0.7/229-recovery-independent-review/provisional-cli-64903bdf8b13-9ab34d46/proof.json`
and
`/home/admin/ergane-ops/0.7/229-recovery-independent-review/provisional-boundaries-64903bdf8b13/proof.json`.
Use them as factual counterexamples and fixture guides, not as a substitute
for committed controls of the corrected command. They invoke the unchanged
rendered route with an external recording child; attempted unfiltered fallback
returns controlled94, so no full suite is needed to prove route selection.

Before any unfiltered suite or independent pipeline, pass the real positive
and every relevant negative below with the proposed workflow's actual command.
Record the checkpoint's candidate, commands, verdicts and elapsed time. A
known failure or an unexecuted control keeps that checkpoint incomplete; a
passing subset never grants permission to start full tests.

- **A full local clone hides a hosted fallback.** The required checkout still
  had Actions' default depth1. In an otherwise valid, clean real planning push,
  the base was absent and the actual router selected literal full pytest.
  Arrange sufficient history in the real required workflow, using the supported
  checkout/fetch path. Prove it from shallow PR/native/push fixtures; preserve
  the separate PR source and tested merge. Keep honest full fallback when a
  needed commit truly cannot be obtained. Update only the incompatible checkout
  equality in 185/220 policies, retaining their other setup and job protections.
- **A count is not a schedule proof.** Clearing `schedule_matrix` passed;
  placing all198 nodes in its local `schedules["1"]` first row also passed.
  Require the supported projections to exist, and check each one's complete
  unique membership, own capacity and predecessor ordering. Include local and
  cross-epic dependencies; do not satisfy ordering by visiting groups in the
  same round one after another. Preserve the real valid comparison capacities
  and the12 remaining stories, including220's acceptance holds.
- **Calling derivation is not reconciling its result.** Adding
  `"missing-epic"` to198's declared DAG `dependencies` passed, because only
  local node edges were checked. Reconcile declared epic dependencies with the
  existing corpus and operational dependencies, and compare declared node
  identities and pass/merge edges with actual task-aware derivation. Refuse
  missing or changed graph identity even when aggregate counts still agree.
  Validate every affected trio with the supported validator, including one
  outside the current package selection; a DAG-only edit still requires the
  relevant source/graph reconciliation. Never rewrite inputs to fit the checker.
- **The check phase must actually execute.** The stopped planning command only
  listed validation names; it executed none of the bounded router/workflow
  integrity tests. Keep a finite real phase, as already required above. A
  separate mandatory workflow phase can avoid recursive router self-tests;
  preserve executable controls of that phase and its failure propagation.
  No production flag or environment bypass may omit it. Prove a deliberately
  failed or missing integrity phase refuses before a passing content check.
- **A policy must exercise its own mutation.** The actual185 policy refused
  `jobs.test.if: false`, but220's actual `_required_job` accepted it. Exercise
  both actual policy functions on the same passing baseline and job/step skip,
  removed-command and masked-exit mutations. Reject condition presence even
  when YAML parses it as boolean false; retain all dormant shadow checks.
- **A Git marker or unrelated baseline error proves nothing.** Ask Git for
  the fixture root and candidate, and start negatives from the passing real
  baseline. Private clones may use `--no-tags` to avoid Channel B's forbidden
  legacy v1 tags; preserve the hook. Keep probes isolated from shared-host
  residue and preserve before/after path identities instead of deleting other
  qualification clones. Inspect actual assertion evidence separately from a
  timeout or observation failure; neither supplies a routing verdict.

Only after this checkpoint passes, run actionlint, the preserved/new focused
controls, output/hygiene preflight and the unchanged expensive gates in the
order already declared. A later failure is repaired and its affected controls
replayed before another full run; do not repeat an unchanged failing candidate.

## Refinement Record

```yaml
version: 1
reviewed_revision: 4d615b670e5bed43f5e5e6183bf5130000ebe3c6
stories:
  US1:
    tests:
    - path: tests/test_229_planning_only_ci.py
      status: new
      disposition: add
      assertion: Real Git histories, raw PR/native/push events and rendered commands prove a passing actual release-declaration positive before independent hash/count/schedule/corpus/actual-HEAD/job-skip corruptions; preserve complete paths, fallback outcomes and every compatible existing control.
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


## Third-stop recovery: a corpus entry is not a validated trio

This is the same US1, US1-S1–S5, FR-001–006 and task set. The third recovery
was stopped through the supported control while its unchanged draft had begun
broad pytest. It is terminal KILLED, with no verification or implementation PR.
The real release positive and count, round, hash, matrix, capacity, declared
edge, derived node identity and both job-skip refusals passed independently.
Those are a passing subset, not a completed checkpoint.

The remaining reproduced failure is in the actual rendered workflow route:
adding only `specs/997-private-incomplete-trio/spec.md`, with ready frontmatter
and no plan or tasks, returned planning PASS/exit0. The supported `validate_spec`
on that same directory returned FAIL. Package/DAG counts and hashes remained
valid, and the negative preserved the passing candidate's Git parent identity.
The proof is
`/home/admin/ergane-ops/0.7/229-recovery-independent-review/provisional-additional-62fb3486f279-parent-bound/proof.json`.
The complete review and clean stop are
`/home/admin/ergane-ops/0.7/229-recovery-independent-review/third-attempt-quick-review.json`
and
`/home/admin/ergane-ops/0.7/229-recovery-independent-review/prestop-draft-62fb3486f279/terminal-proof.json`.

**A corpus entry is not trio proof.** In the stopped `_validate_release`, the
call to `_validate_trio` sits inside the selected DAG epic loop. The added
unselected directory enters `entries` through its frontmatter, so the later
`spec_dir in entries` and corpus-reference checks pass without invoking its
supported validator. `_affected_spec_dirs` already identifies the directory;
the validation placement loses it. Validate every affected directory directly
with the supported validator before selected-release metadata handling. Task-
aware derivation and complete/malformed trio checks govern outside the selected
14 as well. Keep package-specific counts/hashes/node reconciliation conditional
on actual package membership; do not invent DAG metadata for unselected trios,
add them to the release, or repair this by collecting the runtime suite.

Prove this control first: a supported-validator PASS complete unselected trio
must pass the actual route, then missing plan/tasks, malformed complete content
and a relevant deletion must specifically refuse. Also reproduce the new
incomplete-directory case above against the corrected command. Keep real roots,
actual library calls and one-input corruptions. Then pass every other required
real-corpus/event/workflow refusal before development collection, unfiltered
pytest or the independent pipeline. The separate mandatory integrity step is
allowed, but its actual removal, failure, skip and masked exit must refuse;
listing a check or reusing an old proof is not executing it.

**A refusal still needs its execution evidence.** The same stopped bytes wrote
failed planning reports without the available checked tree, elapsed duration
or return code; an identity-unavailable fallback wrote the actual child status
and duration but omitted the supplied event name. FR-006 applies to failure as
well as success. Preserve known event/checkout identity, distinguish unavailable
base/source/path information explicitly, and record actual selected/failed
checks, status and duration on each exit path. Do not replace executed checks
with an empty `planned_checks` list. These omissions and their exact reports
are retained in `third-attempt-quick-review.json` above. Use recording-child
failure controls to prove the reports and exit propagation without another full
suite. Keep the mandatory workflow integrity phase's actual command and outcome
in the final execution evidence.

**Keep event identity valid while testing content.** Early private mutations
appended a second commit while their push `before` still named the older base;
the stopped router took identity fallback before it reached the malformed
release input. Those outcomes do not prove content refusals. The amended
candidate controls preserved the original base parent, passed the real
positive, and obtained specific count/order/hash refusals. Their fixture guide
is
`/home/admin/ergane-ops/0.7/229-recovery-independent-review/provisional-cli-parent-bound-62fb3486f279-27899301/proof.json`.
Use real provider fields and actual Git relationships for each event. Retain
legitimate native/push source-checkout equality and one-parent native groups;
PR source and tested merge remain distinct. A timeout or unrelated refusal
cannot satisfy a negative, and old immutable probes must not be reported as a
fresh pass of changed code.

**Reuse the current seven files; keep the declared eight Writes.** The supported
archive is commit `5a32a6e16d1a3302d63184c7581fe6f9c8718990`, tree
`1f83c255116fa64dd0b1adb88a6fbd517c5c633d`, parent `d4c8555a`, retained
locally and on origin at
`refs/heads/archive/factory/229-planning-only-changes-run-planning-checks/us1/5a32a6e16d1a`.
The current router hash is
`62fb3486f279970b423e250cf1c633196584ab40afc11ef8a00d0feffb52916d`.
Reuse only the seven implementation/test/documentation files named in
`/home/admin/ergane-ops/0.7/229-recovery-independent-review/prestop-draft-62fb3486f279/manifest.json`,
also copied under that directory's `source/`. This supersedes the older f404
and eecc reuse advice. Preserve all current protected planning inputs and
`.gitignore`; regenerate the approved eighth evidence file truthfully.
The archive also changed `.gitignore` to ignore `/.cache/`: that ninth path is
outside the declared Writes and must not be carried into this recovery. Put
fixture/cache/report output in provider temp or existing ignored scratch,
without a production bypass or a weaker dirty-input check.

The seven-file seed diff is 77,462 bytes against its exact base; the stopped
nine-file archive was 80,537 bytes. These are measured source sizes, not a new
budget or evidence of acceptance. Share compact real fixtures and retain all
compatible controls. Keep the unchanged 98,304-byte refusal, full gate, judge,
independent pipeline, checksum-verified actionlint and final hygiene checks.

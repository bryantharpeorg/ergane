# Plan: Hosted shadow execution preserves job identity

## Declared target and current evidence

Refinement target: `/home/admin/ergane-ops/0.7/worktrees/229-attestation-227-bindings`;
specs root: its `specs` directory. This isolated Operator checkout is based on
accepted `ergane-buildout` at `7b9317f7ce5722e6841684f1e12eff51afd2a440`;
the eventual factory target remains `/home/admin/code/ergane-roadmap-target`.
`ergane.yaml` declares `uv run pytest -q`, its 1800-second local limit, the
constitution and output-first verification. The legacy `factory.yaml` also
exists as a v1 compatibility manifest with the same gate, standards and landing
branch; it does not carry the active v2 timeout/output policy. Standards and
historical D-062/D-063 remain unchanged. Accepted D-064 preserves the
bounded planning-only exception in the required `test` job; this correction
retains that complete job and its full fallback.

Inspected interfaces (symbols govern over line hints):

- `scripts/ci_evidence/record_serial.py:109` — `_parse_args` separates identity options from pytest arguments.
- `scripts/ci_evidence/aggregate.py:128` — `_validate_manifest` closes the current v1 shape.
- `scripts/ci_evidence/aggregate.py:219` — `_validate_result` compares worker identity with manifest expectations.
- `scripts/ci_evidence/aggregate.py:355` — `_validate_record` independently rechecks raw worker evidence.
- `scripts/ci_evidence/partition.py:274` — `collect_inventory` supplies fresh policy-bound collection.
- `tests/test_220_partition_execution.py:182` — `_lab` creates an actual disposable recorder/partition fixture.
- `tests/test_220_aggregate_evidence.py:69` — `_run_partitions` records a complete aggregate positive control.
- `.github/workflows/test.yml` owns the real serial, timing, plan, worker and manifest commands.

Private Operator replay on this exact workflow observed serial exit 4 and
worker exit 2 for `GitHub Actions 1000000808`: unquoted words became pytest or
CLI arguments. Quoting only the serial runner produced exit 0. Two distinct
runner workers each verified successfully, while aggregation rejected their
identity against its own different runner. All 20 existing shadow/serial policy
tests still passed because they did not execute these command boundaries.
Native run 36485717202's required pytest step lasted 2471 seconds; the dormant
shadow serial command declares 1800 seconds. This is measured deadline risk,
not a claimed observed shadow timeout. Reproduce the controls in committed
tests; private files or a future hosted run are not implementer prerequisites.

## US1 recovery evidence and workflow-validity boundary

PR715 candidate `2a8831401c674f74f2a74fe40f04b7d85c271e82` passed the
factory gate and judge, then Actions run 36517034165 failed at startup with
zero jobs and no check runs. Actionlint v1.7.12 independently reproduced seven
invalid job-level expressions: four checkout-step outputs and three runner
expressions. Job-level `env` cannot access the `steps` or `runner` contexts.
The original candidate remains preserved. The Operator ended its landing poll
through the supported kill control and confirmed the terminal execution before
this refinement. Resume the same unlanded US1 on the normal implementer route.

Preserve the candidate's implementation, provider metadata, per-job identity,
deadlines and negative controls. Move `SHADOW_CHECKOUT_SHA` and `SHADOW_RUNNER`
out of job-level `env`. Bind both in step-level `env` on `serial-control.record`,
`partition.worker` and `shadow-result.aggregate`; bind the checkout value on
`collect.timings` and `collect.plan`. Remove the now-empty `collect.env` key.
Retain the metadata step's `GH_TOKEN` binding and every job value whose context
is valid. Keep quoted shell expansions and the real rendered-command controls.

The previous test helper read only a step's command, then injected checkout and
runner values by hand. It substituted expressions without their YAML scope,
so its positive control could pass for a workflow GitHub could not instantiate.
Inspect the selected step document and its environment placement, or add an
equivalent workflow-context validator. Add a committed negative control that
rejects any `steps.*` or `runner.*` expression in job-level `env`, while accepting
the same contexts on their consuming steps. Observe it fail on the original
PR715 placement and pass on the correction. Independently mutate each binding
back to job scope and require refusal; preserve the complete executable positive
control and every existing negative control.

Use checksum-verified actionlint v1.7.12 on the actual workflow before the
expensive suite and again before return. The Operator verified the official
Linux arm64 archive SHA-256
`325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6`;
obtain the matching official release artifact in disposable tooling when the
binary is absent, without adding a repository dependency or changing gates.
Run `actionlint -shellcheck= -pyflakes= .github/workflows/test.yml` to check
workflow contexts without requiring those optional analyzers. Record version,
checksum, exact command and exit result. Then run the focused controls below,
the exact output/hygiene preflight, the unchanged full gate and independent
pipeline, followed by the output preflight and actionlint again before return.
Unsuccessful startup with no check runs is retained as failed evidence.

## US1 second recovery evidence and live provider boundary

Fresh attempt `01a0ecfb-878a-7dbd-8d8a-362f572bf785` returned committed
candidate `4f946a54d04ee7c96e4f90da0da0f63f9e5b3135`. Actionlint passed, the
declared gate passed 8,078 tests, and the judge passed all four scenarios. An
independent query against completed Actions run 36521176569 then disproved the
candidate's provider fixture before it could land. `gh run view --json jobs`
returned direct job names such as `test`, `serial-control` and `collect`, not
the candidate's invented `test / serial-control` form, and reported
`runnerName: null` for the successful hosted job. The attempt-specific REST
jobs endpoint returned the same direct name plus usable `runner_name`,
`run_attempt` and `head_sha`. The candidate would therefore refuse real hosted
metadata despite its green local controls. The Operator checksum-preserved the
candidate, both provider responses and the verification row, killed the epic,
closed PR717 with auto-merge disabled, and confirmed an empty floor.

Preserve the candidate's valid workflow-context placement, quoted commands,
v2 manifest semantics, per-job aggregate checks, deadlines and negative
controls. Replace only the false provider interface and the tests that modeled
it. Export the attempt-specific REST jobs response with the existing `gh api`,
job token and read-only permissions. Use the current repository, run id and run
attempt in the endpoint. Request bounded pages explicitly and assemble them as
one valid JSON document; require the flattened job count to equal the provider's
declared total, with no duplicate names or silently dropped page. Do not use
`gh run view`'s nullable `runnerName` as the runner source.

The offline assembler consumes a sanitized fixture in the exact REST shape and
field spelling: direct `name`, `conclusion`, `runner_name`, `run_attempt` and
`head_sha` values, plus pagination/count evidence. Expected dependency names
are `serial-control`, `collect` and the explicitly named active matrix jobs,
without a workflow-name prefix. Require every expected dependency exactly once,
successful, on the exact attempt and source head, with a nonempty runner name.
Ignore unrelated jobs only after the full response has passed completeness and
closed-field validation. Prove that the prior prefixed-name fixture and the
prior `gh run view` projection fail, then independently mutate snake/camel-case
runner fields, pagination count, head, attempt, conclusion, name, duplication
and absence. The positive control must execute the actual metadata step command
or an exact captured argv/projection boundary; a Python dictionary invented by
the test is not provider evidence. Keep raw responses and credentials outside
the judged patch.

## US1 third recovery evidence and source-head boundary

Fresh attempt `01a0ee18-bdc3-772d-bd11-496a630685b8` returned committed
candidate `1695621f371d4dd773af71c7239237ebb43eb5bd`. Actionlint passed, all
74 focused controls passed, the unchanged gate passed 8,078 tests, output
preflight passed, and the judge passed all four scenarios. Independent replay
against the real PR718 head run 36590577465 then disproved one remaining
identity comparison before the candidate could land. Actions checked out the
synthetic pull-request merge commit
`5d88fbe8d84707410053b77796465265756c2aec`, while the same run's attempt-jobs
REST response reported each job's `head_sha` as source head
`599744d241486d0a3aa0969ccba8cbb161a02839`. The candidate required those REST
values to equal `SHADOW_CHECKOUT_SHA`, so its own production assembler rejected
the real response as a stale checkout. The Operator checksum-preserved the
candidate, provider response, checkout log and executable failure; killed the
epic; closed PR719 with auto-merge disabled; cancelled its check; reset the
factory; archived exact candidate `1695621f371d`; and confirmed the protected
head unchanged and the floor empty.

Preserve every valid correction in that candidate: workflow-context placement,
quoted commands, attempt-specific REST export, direct job names, snake-case
fields, complete pagination, v2 manifest semantics, per-job runner attribution,
deadlines, actionlint checks and all existing negative controls. Correct only
the conflated revision identities and the tests that allowed them to be equal.
Export `SHADOW_SOURCE_HEAD` from the run's source revision and require every
provider job `head_sha` to equal it. Keep `SHADOW_CHECKOUT_SHA` separately bound
to the revision actually checked out and recorded in worker evidence,
artifacts, results and aggregation identity. Neither value may be derived from
the other, silently substituted for it or collapsed into a single field.

Freeze the observed PR718 pair above as a distinct-value production control.
Execute the actual metadata projection and offline assembler with the provider
rows bound to `599744d241486d0a3aa0969ccba8cbb161a02839` and the independent
checkout identity bound to `5d88fbe8d84707410053b77796465265756c2aec`;
require the complete positive path to retain each value in its own domain.
Independently mutate provider `head_sha` to the checkout SHA while the distinct
source field remains unchanged, swap the two bindings, delete either field or
route the source argument through the checkout variable, and supply a stale
source head; every mutation must refuse while the exact distinct pair passes.
Preserve a separate negative control for stale checkout evidence so source
validation cannot weaken the existing artifact/result/raw-record checkout
checks. This proves two explicit identity domains and their bindings. It does
not impose global inequality on their runtime values.

## US1 fourth recovery evidence and equal-value event boundary

Fresh attempt `01a0eea1-fcb5-7a17-8dfc-9d11ac661955` produced archived
candidate `d647dfc3fd9032e89e16613b925df0aa108f4c02` from exact accepted base
`cc1bbcdf18947b71f7c384e50d851cb95bc68c73`. Before factory verification, an
independent review found that its assembler refused whenever `source_head ==
checkout_sha`. Exact executable replay returned `ShadowManifestError: metadata
collapses checkout and source head identities`. The Operator preserved the
dirty and committed candidate plus real provider responses, stopped its local
full suite through the supported kill, and confirmed terminal epic/node
`KILLED`, no PR, unchanged protected head and an empty floor. No gate or judge
result is claimed for this stopped attempt.

The global inequality is false for two retained workflow events. Real native
merge-group run 36596074753 checked out
`09f519e582895bf03c7b892539dfd546c0e1407b`, and every attempt-jobs REST row
reported that same value as `head_sha`. Protected push run 36601193516 reports
the same equality. In both events the workflow's explicit source and checkout
fields are semantically distinct but legitimately carry the same commit. The
candidate would therefore make the shadow fail on merge-group and push whenever
qualification is enabled, violating preserved event-trigger behavior.

Preserve the candidate's correct provider-to-source comparison and every prior
control. Remove only the value-inequality refusal and any test that treats equal
values alone as field collapse. Add real-semantics positive controls for
`merge_group` and protected `push`, with both explicit fields present and equal,
and retain the PR718 distinct-value positive control. Prove field separation
structurally and executably: `SHADOW_SOURCE_HEAD` remains bound to the event
source expression, `SHADOW_CHECKOUT_SHA` remains bound to checkout output, and
the actual assembler receives `--source-head "$SHADOW_SOURCE_HEAD"` plus
`--checkout-sha "$SHADOW_CHECKOUT_SHA"`. Independently mutate either variable,
argument or closed identity field away; require refusal even in a fixture where
equality could otherwise mask the misbinding. Provider rows still compare only
with the explicit source field, while artifacts/results/raw records still
compare only with the explicit checkout field.

## US1 recovery: prove source bindings when event values are equal

The returned candidate archived at
`17b2063bbbe1786d631c5edce99e6fa282ab8630` passed its factory gate and judge,
but independent replay reproduced two omissions in controls already required
by this plan. Its `_workflow_context_policy` in
`tests/test_227_hosted_shadow_execution.py` checks only whether job-level
environment entries use invalid `steps` or `runner` contexts. It does not
prove the source/checkout bindings on the consuming steps or the assembler's
argument tokens. The preserved return and both counterexamples are recorded in
`/home/admin/ergane-ops/0.7/227-recovery-20260929/successor-review-01a0ef03-proof.json`.

**Trap — equal values conceal a wrong binding.** Preserve the explicit source
and checkout domains. Validate the actual YAML and parsed command tokens before
provider expressions are substituted with fixture values. On
`serial-control.record`, `partition.worker` and `shadow-result.aggregate`,
`SHADOW_SOURCE_HEAD` must retain the event-source expression
`${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha || github.event.after }}`;
`SHADOW_CHECKOUT_SHA` must retain `${{ steps.checkout.outputs.commit }}`.
The real offline assembler must receive the source through
`--source-head "$SHADOW_SOURCE_HEAD"` and the checkout through
`--checkout-sha "$SHADOW_CHECKOUT_SHA"`. Quoted metadata remains literal data.

Add committed independent mutations of each consuming step's source binding
to the checkout-output expression. Separately replace the assembler's source
argument token with `"$SHADOW_CHECKOUT_SHA"`, keeping the checkout argument and
both explicit fields present. Run these controls with valid equal-value event
fixtures so equality cannot hide the substitution. The untouched fixture must
pass; each mutation must be rejected specifically for its binding, without
counting an unrelated fixture, provider, content or deadline failure as proof.
Demonstrate that the added refusal assertions fail against the archived control
and pass after the correction. Preserve the missing, stale, swapped and forged
field controls already declared here.

Retain these distinct real event cases through the actual rendered command
and complete artifact-flow boundary:

| Event | Explicit source | Explicit checkout | Expected result |
| --- | --- | --- | --- |
| PR718 | `599744d241486d0a3aa0969ccba8cbb161a02839` | `5d88fbe8d84707410053b77796465265756c2aec` | Complete positive flow; provider rows bind to source and recorded evidence binds to checkout. |
| Native merge-group36596074753 | `09f519e582895bf03c7b892539dfd546c0e1407b` | `09f519e582895bf03c7b892539dfd546c0e1407b` | Complete positive flow with both independently bound fields present. |
| Protected push36601193516 | `09f519e582895bf03c7b892539dfd546c0e1407b` | `09f519e582895bf03c7b892539dfd546c0e1407b` | Complete positive flow using the push event's source field. |

Use the already-declared exact attempt-jobs REST shape, direct job names and
snake-case provider fields. Keep a complete real serial/collection/partition/
aggregation positive. Structural binding controls supplement that execution;
they do not replace it. Run the bounded positive and negative controls and
checksum-verified actionlint before the full declared gate.

**Trap — archive reuse can undo accepted229.** The archived workflow's required
`test` job has the old four-step direct-pytest form. Replacing the current
workflow with that file would discard229's full-history checkout, mandatory
routing-integrity step and final planning/full routing command. Start from the
actual accepted229 workflow. Preserve its entire required `jobs.test` mapping,
triggers, permissions and deadline while merging the approved dormant shadow
job correction. Preserve the router, its integrity tests and current185 policy
byte-for-byte. In `tests/test_220_shadow_workflow.py`, retain the accepted
required-job policy and its planning-route protections while incorporating the
227 shadow assertions. An obsolete exact-four-step assertion must not return.

The six production/test/documentation files from the archive remain a recovery
source, with their preserved hashes as provenance. The workflow and220 policy
need the merge described above; they are not whole-file replacements. Regenerate
the seventh declared evidence artifact from the new attempt's actual results.
Keep the same US1 scenarios, existing tasks, seven output paths and98,304-byte
refusal. Run the current229 routing-integrity tests alongside the already
declared focused227/220/185 controls, then preserve the exact output preflight,
full gate, independent pipeline and final checks. No shadow activation or pilot
authority is added.

## US1: one end-to-end integration repair

Preserve the existing recorder and worker semantics. Quote metadata safely at
the workflow boundary; preferably provide it via step environment and quoted
expansion so content remains data, including shell metacharacters. Execute the
actual workflow commands in tests, not reconstructed equivalent Python calls.
Use the accepted fixture helpers and a small repository with four nonempty
module groups. Substitute only explicit provider context, temporary paths,
the interpreter/uv launcher and bounded test durations. Keep real recorder,
collection, planner, worker and aggregator entry points, the workflow's inline
timing/manifest logic, and artifact transfer between distinct job staging
directories. Keep the declared checkout path stable, as on standard hosted
jobs; configuration digests intentionally bind that path. Relocating a checkout
or changing collection semantics is outside this correction.

For runner attribution, extend the aggregate manifest with an explicit new
version carrying each partition's expected runner. Preserve supported v1
same-runner behavior and its negative controls; never reinterpret old evidence
as the new format. The aggregate's own runner remains separate. Both result
and raw-record verification use the per-job expectation in the new format.
Retain bounded parsing, closed fields, independent phase/seal checks and every
existing run/attempt/revision/assignment comparison.

Build those expectations from the current Actions run attempt's independently
exported job metadata, not from worker packets/results or filenames. Give each
matrix job an unambiguous fixed name tied to its partition index; use the
existing GitHub CLI and job token for read-only current-attempt job metadata,
without adding token scopes, secrets or workflow permissions. Exact run/attempt
identity, complete pages, expected job names, successful conclusions and usable
runner names are required; absent, duplicate, stale, truncated or unavailable
metadata refuses. A small `scripts/ci_evidence/shadow_manifest.py` may own this
bounded offline assembly and be called by the workflow. It consumes exported
metadata and does not become a generic remote collector. Freeze metadata in
tests and vary worker artifacts independently, including mutually agreeing
forgeries that conflict with provider expectations. Full metadata and logs stay
outside the judged patch; no credential values or environment dumps.

Set an explicit hosted serial child limit of 3300 seconds within the unchanged
3600-second whole-job limit, leaving five minutes for setup/teardown/upload.
Keep partition bounds and failure semantics intact; a worker's existing 1800
seconds is not a full-suite serial limit and is not raised speculatively.
Assert the real configured relationship and use a scaled child-timeout control
to prove termination/evidence without sleeping for 30–60 minutes. Preserve
`ergane.yaml`'s local 1800-second test gate byte-for-byte.

**Writes**: `.github/workflows/test.yml`,
`scripts/ci_evidence/aggregate.py`,
`scripts/ci_evidence/shadow_manifest.py`,
`tests/test_227_hosted_shadow_execution.py`,
`tests/test_220_shadow_workflow.py`,
`docs/ci/hosted-qualification.md`,
`specs/227-hosted-shadow-execution-preserves-job-identity/artifacts/us1-evidence.md`.

Existing shadow assertions may gain checks for metadata assembly or the revised
step list only; keep their opt-in, deadline, trigger, locked-setup, selection,
phase-order, failure and fanout controls. Existing aggregate, worker, recorder
and serial-policy tests are preserved unchanged unless the Operator approves
a specifically demonstrated incompatible assertion. No decision-log writer is
needed: this corrects implementation under D-063, not its policy. Spec 220 owns
the prior files and lands first; 221 and 222 remain downstream through the
explicit 227 prerequisite. No concurrent workflow integration writer is allowed.

**Sizing assessment**: this is one independently testable workflow integration
path, not a new planner, recorder, execution engine or pilot. Expect roughly
10–25 KiB of implementation and focused tests plus a short evidence artifact,
using existing fixture helpers. Revisit decomposition if independent work or
substantial growth appears. The 98,304-byte refusal is an emergency bound, not
a budget; do not prune required controls or raise it. Full logs remain outside
the assembled diff. Before the complete suite and again immediately before
return, run `uv run ergane check output` with this attempt's exact frozen base,
`--write-scope worktree --diff-size-limit 98304 --json`; raw git bytes are not
the factory measurement.

**Development checks**:
`uv run pytest -q tests/test_227_hosted_shadow_execution.py tests/test_220_shadow_workflow.py tests/test_220_aggregate_evidence.py tests/test_220_partition_execution.py tests/test_185_required_ci_headroom.py tests/test_229_planning_only_ci.py`;
then the literal declared gate and independent pipeline. Compact evidence names
the exact revision, commands, positive/negative outcomes and artifact hashes.

## Named traps and capability evidence

- **Workflow context scope precedes shell execution**: job-level environment cannot consume step outputs or runner context. A harness that injects these values manually can hide an invalid workflow. Validate the actual YAML scope, prove both reverse-placement mutations fail, and run actionlint before the full suite and again before return.
- **A provider mock can certify an interface GitHub never emitted**: `gh run view` job names and `runnerName` are not the attempt-jobs REST contract. Freeze the exact REST field spelling and direct job-name shape, exercise the real CLI projection boundary, prove all pages are present, and mutation-test the rejected prefixed/camel-case shape from candidate `4f946a54`.
- **Field separation is not value inequality**: a pull-request run has distinct source and synthetic checkout SHAs, while merge-group and push legitimately give the two explicit fields the same commit. Freeze both real shapes. Prove bindings by field/argument mutations, never by globally refusing equal values.
- **A green policy test can miss the command** (memory c42042d6-409a-4d08-b244-de4b52a6ee80): run the actual YAML-sourced commands with realistic distinct runner names; structure-only assertions cannot replace executable controls.
- **An expectation copied from the claimant proves nothing**: build expected job/runner mapping from frozen current-attempt provider metadata; alter both result and raw packet while keeping that independent source unchanged and require refusal.
- **Same runner class is not the same runner instance**: preserve per-job names; neither substitute the aggregator's name nor delete identity checks to make a positive test pass.
- **Local and hosted deadlines differ**: preserve the local 1800-second gate, the hosted 60-minute job and child cleanup headroom as distinct boundaries; do not classify a timeout as a successful qualification.
- **Timeout can mask assertion failure** (memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): retain earlier failures and the terminal timeout separately.
- **Shared-host residue is not fixture output** (memory 3157c0b3-9356-4999-ae27-ff968c118f87): use explicit disposable roots and before/after path identities; never scan or delete unrelated temporary state.
- **A fixture is not client follow-through**: refinement instructions are available; private recorder/worker replay executed; the corrective implementation and real hosted trial have not executed. The validator's structural result is neither dispatch authority nor hosted qualification.

## Refinement Record

```yaml
version: 1
reviewed_revision: 7b9317f7ce5722e6841684f1e12eff51afd2a440
stories:
  US1:
    tests:
    - path: tests/test_227_hosted_shadow_execution.py
      status: new
      disposition: add
      assertion: Execute real rendered workflow commands and complete artifact flow with distinct space-containing runners; independently prove exact arguments, per-job attribution, complete parity, timeout behavior and refusals for corrupted commands, forged identity, unavailable metadata or incomplete evidence. Reject steps/runner expressions in job-level env, accept their consuming step-level placement, and prove both reverse-placement mutations fail. Exercise an exact attempt-jobs REST CLI projection with direct job names, snake-case runner_name, per-job run_attempt/head_sha and complete pagination; prove the rejected gh-run-view/prefixed fixture from candidate4f946a54 fails without weakening executable controls. Freeze a real pull-request run whose source head and synthetic checkout differ; require provider head_sha to bind only to SHADOW_SOURCE_HEAD and preserve SHADOW_CHECKOUT_SHA for checkout/artifact/result/raw-record identity. Also freeze real merge-group and push shapes where both explicit fields legitimately have the same value; those positives must pass. Prove missing, stale, swapped and misrouted fields or arguments fail without globally rejecting equality. Validate actual consuming-step YAML expressions and parsed assembler argument tokens before fixture-value substitution; independently replace each serial-control.record, partition.worker and shadow-result.aggregate source binding with checkout output, then separately replace the assembler source argument with the checkout variable while retaining both explicit fields. Valid equal-value fixtures pass, and each mutation refuses specifically for its binding. Preserve accepted229 jobs.test unchanged while merging the archive.
      decision: specs/227-hosted-shadow-execution-preserves-job-identity/spec.md US1
    - path: tests/test_220_shadow_workflow.py
      status: existing
      disposition: replace
      assertion: Update only dormant shadow integration step/name assertions for the approved correction; retain accepted229 required-job and planning-route policy byte-for-byte while preserving every existing opt-in, deadline, selection, failure, trigger, phase-order and four-worker control.
      decision: Explicit Operator approval on 2026-09-28 for 227-US1 under unchanged docs/decisions.md D-063.
    - path: tests/test_220_aggregate_evidence.py
      status: existing
      disposition: preserve
      assertion: Legacy same-runner complete evidence passes and all malformed, stale, foreign, duplicate, phase, seal, process and job-conclusion refusals remain.
      decision: Preserve accepted220-US3 under specs/220-hosted-partitions-prove-complete-execution/spec.md US3.
    - path: tests/test_220_partition_execution.py
      status: existing
      disposition: preserve
      assertion: Exact assignment, raw phases, real termination, duplicate-execution and serial parity controls remain unchanged.
      decision: Preserve accepted220-US2 under specs/220-hosted-partitions-prove-complete-execution/spec.md US2.
    - path: tests/test_185_required_ci_headroom.py
      status: existing
      disposition: preserve
      assertion: Preserve the accepted229 policy byte-for-byte; the required test retains its complete planning/full route, locked setup and 60-minute deadline; job/step skips, missing/masked routing and shortened or missing deadlines refuse.
      decision: Preserve historical D-063 with its approved D-064 planning exception and specs/185-a-required-ci-gate-has-release-headroom/spec.md policy.
    - path: tests/test_229_planning_only_ci.py
      status: existing
      disposition: preserve
      assertion: Preserve accepted229 actual Git/event/workflow routing-integrity controls byte-for-byte; all proven planning positives, refusal controls and full fallback remain.
      decision: Preserve accepted specs/229-planning-only-changes-run-planning-checks/spec.md US1 and docs/decisions.md D-064.
    preserved_behavior:
    - Accepted229 required jobs.test mapping, full fallback, event triggers, locked setup, 60-minute hosted deadline and local 1800-second gate remain authoritative.
    - Default-disabled shadow, four-worker envelope, complete selection, bounds, negative controls and old manifest semantics remain intact.
    - Landed220 identities, evidence and decisions are immutable; no activation or release authority is inferred.
    checks:
      development:
      - actionlint -shellcheck= -pyflakes= .github/workflows/test.yml
      - uv run pytest -q tests/test_227_hosted_shadow_execution.py tests/test_220_shadow_workflow.py tests/test_220_aggregate_evidence.py tests/test_220_partition_execution.py tests/test_185_required_ci_headroom.py tests/test_229_planning_only_ci.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator proves exact-head/native checks, landed content and independent replay before attestation; real hosted qualification and any pilot remain separately approved.
    writes:
    - .github/workflows/test.yml
    - scripts/ci_evidence/aggregate.py
    - scripts/ci_evidence/shadow_manifest.py
    - tests/test_227_hosted_shadow_execution.py
    - tests/test_220_shadow_workflow.py
    - docs/ci/hosted-qualification.md
    - specs/227-hosted-shadow-execution-preserves-job-identity/artifacts/us1-evidence.md
    shared_writes:
    - path: .github/workflows/test.yml
      other_spec: 220-hosted-partitions-prove-complete-execution
      other_story: US4
      disposition: merge_order
      reason: Whole-spec220 landing precedes227;227 is the only corrective workflow integration writer before221 and222.
    - path: scripts/ci_evidence/aggregate.py
      other_spec: 220-hosted-partitions-prove-complete-execution
      other_story: US3
      disposition: merge_order
      reason: Whole-spec220 landing precedes227; preserve its legacy contract and independent negative controls.
    - path: .github/workflows/test.yml
      other_spec: 229-planning-only-changes-run-planning-checks
      other_story: US1
      disposition: merge_order
      reason: Accepted229 lands first; preserve its entire required jobs.test mapping, triggers, permissions and deadline while merging only227 dormant shadow corrections.
    - path: tests/test_220_shadow_workflow.py
      other_spec: 229-planning-only-changes-run-planning-checks
      other_story: US1
      disposition: merge_order
      reason: Preserve accepted229 required-job assertions and planning protections while incorporating227 shadow integration controls; never restore the obsolete four-step policy.
    open_questions: []
```

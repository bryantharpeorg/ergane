---
state: landed
depends_on_landed:
- 219-validator-optimization-preserves-fresh-evidence
- 220-hosted-partitions-prove-complete-execution
- 224-delivery-accounting-preserves-timing-and-cost
- 227-hosted-shadow-execution-preserves-job-identity
- 229-planning-only-changes-run-planning-checks
- 228-pr-test-routing-recognizes-bounded-changes
---

# CI-D — Protected pilot and activation preparation

## Authority and evidence boundaries

`state: ready` records planning readiness for this trio. Selection in the
approved release graph and dispatch remain separate Operator decisions.
Read [the shared contracts](../../docs/ci-q07-refinement-2026-09-22/contracts.md)
and the story's plan before implementation. The selected and deferred scope is recorded in the release manifest;
the user-approved September 26 continuation requires protected planning landing
and fresh Operator dispatch before implementation.

Implementer acceptance is demonstrated by committed code/tests and bounded artifacts.
Future PR, native merge-group, landed-tree and release evidence is collected by the
Operator after the node returns. Never require a future landing as a pre-PR judge
scenario. Historical accepted evidence and landed identities are immutable.

## User Scenarios & Testing

### User Story 1 - A pilot decision uses matched complete delivery and cost evidence (Priority: P1)

As an Operator, I receive a hold unless the actual landing cohort meets all three rollout thresholds.

**Independent Test**: Evaluate frozen baseline/candidate cohort fixtures at threshold boundaries, missing-data cases, overlapping rebuilds and zero completions using the 218 accounting output.

**Exclusions**: No online activation, statistical guarantee or dependency on full-release 199/217.

**Acceptance Scenarios**:

1. **Given** at least five pre-matched baseline/candidate successful observations with like-for-like boundaries, **When** the committed evaluator tests calculate rollout, **Then** median candidate PR-open-to-merged_at is at most 900 seconds, median complete delivery elapsed is at most 0.70 times baseline, and runner-minutes per merged PR is at most 1.20 times baseline; equality passes and any exceeded or unavailable threshold holds.
2. **Given** retries, failures, rebuilds, push work or shared merge groups in the predeclared cohort, **When** cost evaluation runs, **Then** all cohort work is charged once, unsuccessful work is retained, one-time qualification is separate and incomplete push cost prevents a completed decision.
3. **Given** fewer than five valid matched pairs, mixed timing boundaries, stale revisions, zero merges or omitted failed work, **When** the evaluator fixtures run, **Then** the result is HOLD with exact coverage reasons and no invented ratio.
4. **Given** shadow timings or a claimed 30–40 minute estimate, **When** the evidence-kind tests evaluate them, **Then** shadow evidence permits only correctness/plausibility assessment and cannot prove actual landing improvement or waive a failed threshold.

### User Story 2 - A protected activation and rollback change can be reviewed without executing it (Priority: P1)

As an Operator, I can approve exact candidate and rollback patches after correctness proof, while ordinary implementation landing keeps serial protection.

**Independent Test**: Generate inert activation/rollback patches from pinned workflow bytes; apply only in disposable test copies and inspect required-context behavior for all event types.

**Exclusions**: No live workflow edit, ruleset write, dispatch, secret or new required check.

**Acceptance Scenarios**:

1. **Given** a pinned accepted CI-C workflow, accepted 219-US4 lane policy and correctness packet, **When** the committed patch-builder tests prepare activation, **Then** an inert hash-bound patch makes test independently select, collect and aggregate the exact routine-plus-live and required targeted PR/merge-group envelope; ambiguous identity or routing adds all extended work, both push branches retain full serial verification, and no live file or rule is changed.
2. **Given** missing approval, changed baseline hash or absent correctness/plausibility evidence, **When** the preparation fixtures are evaluated, **Then** the change is not execution-authorized, drift refuses and the current serial gate remains the retained configuration.
3. **Given** an activated disposable workflow and failures in any dependency, **When** the replacement policy tests inspect it, **Then** test cannot report success from skipped/cancelled/missing work, all four workers finish before aggregation, and no PR cancellation rule can cancel a current merge-group run.
4. **Given** a candidate activation patch and its prior revision, **When** rollback tests apply the inverse on disposable files, **Then** the exact prior protected serial workflow and its policy assertions are restored without changing required context, merge queue, local gate or publication workflows.

### User Story 3 - The pilot has bounded authority and a failure containment procedure (Priority: P1)

As an Operator, I can run a separately approved real protected trial and know when to stop and restore serial verification.

**Independent Test**: Rehearse the runbook and evidence transitions with an offline paired-change repository fixture and packet validator, including all refusal and rollback branches.

**Exclusions**: No real pilot in the implementation acceptance criteria; no automatic authority renewal, release action or escalation answer.

**Acceptance Scenarios**:

1. **Given** the committed pilot protocol and a simulated approval packet, **When** the preflight tests evaluate authority, **Then** exact target, base/candidate/rollback hashes, cohort, protection snapshot, observation limit and expiry are required; missing or stale approval refuses.
2. **Given** two individually passing changes that fail when combined, **When** the committed integration fixture evaluates the speculative merge, **Then** the combined failure is detected and a PR-head result cannot substitute for merge-group evidence.
3. **Given** false-green aggregate, coverage loss, wrong revision, missing collector or queue response exceeding 60 minutes, **When** failure-containment fixtures execute, **Then** the protocol stops new pilot admission, preserves all evidence and requires a normal protected rollback; it never bypasses or re-enqueues unchanged failed work automatically.
4. **Given** the predeclared bounded observation window ends, **When** the committed protocol/evaluator tests run, **Then** unmet thresholds or missing evidence end the pilot with HOLD and restoration required; a complete passing packet requests an explicit keep-active decision without promoting, tagging or publishing.

## Functional Requirements

- **FR-001**: The implementation MUST require at least five matched actual landing observations and all three thresholds: median PR-open-to-merged_at at most 900 seconds, at least 30 percent median complete-delivery improvement, and at most 1.20 times runner-minute cost per merged PR.
- **FR-002**: Freeze cohort/matching rules before measurement, preserve all outcomes and count retry/rebuild/push work; qualification-only work MUST be separate.
- **FR-003**: Deliver inert reviewable activation and rollback patches tied to exact workflow/policy hashes; landing this story MUST NOT start the pilot or activate hosted gating.
- **FR-004**: The implementation MUST keep test the sole required context, consume accepted 219-US4 selection without changing its policy, independently prove the complete selected PR/native merge-group execution envelope and policy-bound deselections, retain full serial buildout/main pushes and local gates, and fail closed under all dependency failures. Routine admission is unconditional; unknown identity or routing MUST include all extended work. Routine admission alone MUST NOT satisfy exact-candidate complete-regression qualification.
- **FR-005**: The implementation MUST require separate Operator approval for exact protected target/window/cohort before any real PR/merge-group pilot or activation; prepare all authority fields and stop conditions in advance.
- **FR-006**: The implementation MUST contain safety failures immediately, end an unsuccessful or expired pilot, preserve evidence and restore prior verification through normal protection; no retry of unchanged failed work is automatic.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
US2:
  depends_on: []
  implements:
  - FR-003
  - FR-004
US3:
  depends_on: []
  implements:
  - FR-005
  - FR-006
  depends_on_merged:
  - US1
  - US2
```

## Performance completion requirement

A completed 0.7 speed improvement requires qualified concurrent PR and native
merge-group verification retained under explicit authority, with all three measured
thresholds above satisfied. Optimized serial, shadow-only, inert preparation and
fixture PASS are HOLD for that completion claim. The 900-second threshold is an
actual-pilot median, not an individual test timeout or a promise about every PR.

## Post-return qualification and dispatch holds

Correctness qualification and plausible benefit precede a separately approved real pilot. These stories only prepare and test inert changes. The exact protected target, hashes, window, cohort and stop/rollback terms must be approved before applying activation. Keep-active approval follows measured thresholds.

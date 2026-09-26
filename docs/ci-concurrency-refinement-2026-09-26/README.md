# Concurrent verification refinement

This is a local review candidate on `codex/ci-concurrency-refinement`, based on
accepted buildout `b1081f20b832cfbc5a46824c31aba7fd53330846`. It changes specs and
planning documents only. It does not adopt a live release graph, dispatch work,
refresh a worker, activate CI, answer an escalation or publish a release.

The user requested faster verified landings, authorized coordinated refinement,
and clarified that a follow-up agent should work only on the performance amendment.
The resulting scope is one new story in an existing spec: **219-US3**. The proposed
selection is 12 specs / 39 stories / 150 scenarios / 226 tasks. The prior 38-story
admission and its authorization boundaries are retained in the manifest history.
Accepted progress remains a dated 25-story snapshot, not a new attestation.

## Changes and ownership

| Owner | Change | Preserved boundary |
| --- | --- | --- |
| 219-US3 | Reuse the landed US2 driver; bound library-process reuse, expose isolated corpus-member cases, preserve real CLI comparisons and record the longest batch. | US1/US2 fingerprints and task slices are unchanged. US3 waits for accepted US2 and receives its own tasks and evidence. |
| 220 | Build generic partitioning against accepted 218 independently of 219; permit explicitly proved member-case grouping and prevent nested parallel pools. | Complete coverage, independent event identity, phase evidence and the unchanged required serial gate during shadow qualification. |
| 221 | Evaluate three performance/cost thresholds. US1 evaluator and US2 inert patch builder may run together; US3 joins both. | Accepted 219/220/224, native speculative-merge verification, bounded separately authorized pilot and protected rollback. |
| 222 | Require active concurrent PR/merge-group verification, accepted measured benefit and retention authority for final qualification. | Full source/package proof, serial push/local verification and separate release authority. Serial fallback retains safety evidence but leaves qualification HOLD. |

The sole workflow/decision-log writer in 220 remains US4. Its shared log write is
ordered before 222-US3. The accounting repair in 224 retains its existing prerequisite;
221 cannot consume its older incorrect accounting output.

## Completion criteria

All three must pass on the same predeclared cohort, with at least five matched
successful baseline/candidate pairs and failed/cancelled/retried work retained:

1. Candidate median GitHub PR `created_at` to `merged_at` is at most **900 seconds**.
2. Candidate median complete-delivery elapsed is at most **0.70 × baseline**.
3. All recurring hosted runner-minutes per merged PR are at most **1.20 × baseline**.

PR opening, authoritative implementation return and verification-start proxy remain
distinct clocks. Missing evidence holds. Equality passes. Cost includes PR, merge-group,
rebuild, retry and resulting push work; one-time qualification is reported separately.
These are actual pilot acceptance criteria, not stopwatch assertions in ordinary pytest
or promises about every PR. Fixtures test arithmetic and refusal behavior only.

Active verification uses at most four hosted execution workers per workflow run.
Collection/aggregation remain outside that worker phase. Each hosted partition uses one
internal parity execution worker. Native queue settings and the factory's two-epic,
two-story capacity remain unchanged.

## Why US3 is separate

Factory delta derivation operates on story identities and fingerprints; task checkboxes
do not tell it to skip the first half of a story. Expanding US2 would risk another attempt
against its entire contract, including a near-limit existing diff. US3 instead owns only
the execution improvement, measured as a patch from the actual US2 landing.

The real `fingerprint_for`, `derive_delta`, task slicer and refinement-record checker
were exercised with a **conditional fixture baseline** in which US1/US2 are satisfied.
Both fingerprints and both task slices remain unchanged; the result contains **only
US3**, with its predecessors satisfied and no record refusals. This is a proof of the
planned transition, not a claim that US2 has landed or a dispatch instruction.

PR688 was still open at the final source-state read during refinement. Current
verification keeps its original compiled contract. Before future dispatch the sole
Operator must reconcile actual landing evidence, refresh the predecessor API/test
references and derive the real delta against `ergane-buildout`. The predecessor parity
test is absent from this accepted base and is therefore not falsely labelled an existing
test in US3's record. After US2 lands, its concrete existing/replace reference and
preserved assertion mapping must be added before US3 compiles.

## Validation and limitations

The repository's real CLI validator and task-aware deriver ran against explicit target
and corpus roots. All 12 selected specs returned exit 0 and derived successfully.
The four refined trios have **no findings, information entries, judge-evidence warnings
or inferred contention edges**. Accepted 223 retains six historical anchor advisories;
its landed trio was preserved. The validator's explicit semantic-review skip is retained
in every applicable report; structural PASS is not semantic or release approval.

The source/task/ownership review confirms the new 220 dependency uses only the accepted
218 interface, 221-US1/US2 have disjoint writes, US3's shared paths follow US2's explicit
merge edge, and cross-spec shared writes remain ordered. Every rendered schedule was
checked independently for prerequisites, coverage, duplicate work and both capacity caps.

At unchanged capacity, the remaining equal-duration planning schedule drops from
**11 to 9 rounds**, despite adding US3. The complete historical-plus-future model drops
from 24 to 21 rounds. These models do not forecast wall time or establish optimality.

Exact reports and conditional delta evidence are retained locally under
`.cache/ci-concurrency-refinement-20260926/`. The release DAG JSON embeds commands,
trio/report hashes, findings and skipped states. The reproducible validation command is:

```sh
uv run ergane spec validate "$SPEC_DIR" \
  --target-repo "$TARGET_REPO" --specs-root "$SPECS_ROOT" --json
```

The recorded run used the existing environment's Python to invoke the same
`factory.cli.main` entry point with bytecode writes disabled; its exact argv is in the
reports. No full test suite, benchmark or runtime operation was launched for refinement.

## Review inputs

- [Spec 219](../../specs/219-validator-optimization-preserves-fresh-evidence/spec.md)
- [Spec 220](../../specs/220-hosted-partitions-prove-complete-execution/spec.md)
- [Spec 221](../../specs/221-protected-ci-pilot-measures-real-landing/spec.md)
- [Spec 222](../../specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md)
- [Proposed release DAG](../operator-release-2026-09-19/release-dag.md)
- [Shared contracts](../ci-q07-refinement-2026-09-22/contracts.md)
- [Proposed future decisions](../ci-q07-refinement-2026-09-22/decision-proposals.md)

The immutable decision log, constitution, production code, tests, active workflow,
runtime settings and live Operator ledger are unchanged. These local changes are ready
for review and reconciliation with the current Operator before any future adoption.

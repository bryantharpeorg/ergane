# Concurrent verification refinement

This is the user-approved planning adoption on `codex/ci-concurrency-refinement`,
reconciled against accepted US2 buildout `d13dedf47aecbdb7707d4b650ccbfe4c5556e9ad`.
The sole Operator received the continuation and automatic-dispatch authorization
on September 26. Protected landing adopts this planning graph; the separate fresh
preflight and dispatch follow it. This patch changes specs and planning documents
only: no worker refresh, CI activation, escalation answer or release publication.

The user requested faster verified landings, authorized coordinated refinement,
and clarified that a follow-up agent should work only on the performance amendment.
The resulting scope is one new story in an existing spec: **219-US3**. The proposed
selection is 12 specs / 39 stories / 150 scenarios / 226 tasks. The prior 38-story
admission and its authorization boundaries are retained in the manifest history.
The Operator proved US2's exact source, local gate/judge, hosted head and native
checks, actual landing and supported landed-story scan. Accepted progress is now
26 stories, leaving 13 in the adopted selection; 219 is not yet attested.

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

PR688 was still open during the original research review. The Operator subsequently
accepted its exact native landing `d13dedf47aecbdb7707d4b650ccbfe4c5556e9ad`
and preserved the planning draft before integrating that source. US3's Refinement
Record now includes the actual existing/replace parity test, concrete driver symbols
and preserved assertion mapping. The two current traps for complete judge-prompt
size and shallow checkouts with an already-present baseline object were added from
the observed US2 rescue. The real US3-only delta and both supported preflight loaders
must pass at the accepted planning landing before automatic dispatch; the original
conditional fixture is not a substitute.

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

At the original 25-accepted-story snapshot, refinement changed the remaining
equal-duration model from **11 to 9 rounds**, despite adding US3. The complete
historical-plus-future model changed from 24 to 21 rounds. The current remaining
schedule removes the now-accepted US2 and covers 13 stories; it still has 9 rounds
at 2-by-2 capacity. These models do not forecast wall time or establish optimality.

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

The final Operator review reran all 12 validators and CLI derivers and independently
checked all 12 schedule variants after accepted US2 and the concrete US3 reference
refresh. Its exact report is
`/home/admin/ergane-ops/0.7/219-us3-planning-final-review.json`; current trio/report
hashes replace only the generated current validation fields in the DAG. Original
research reports and prior admission history remain retained.

## Review inputs

- [Spec 219](../../specs/219-validator-optimization-preserves-fresh-evidence/spec.md)
- [Spec 220](../../specs/220-hosted-partitions-prove-complete-execution/spec.md)
- [Spec 221](../../specs/221-protected-ci-pilot-measures-real-landing/spec.md)
- [Spec 222](../../specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md)
- [Proposed release DAG](../operator-release-2026-09-19/release-dag.md)
- [Shared contracts](../ci-q07-refinement-2026-09-22/contracts.md)
- [Proposed future decisions](../ci-q07-refinement-2026-09-22/decision-proposals.md)

The immutable decision log, constitution, production code, tests, active workflow and
runtime settings are unchanged by this planning patch. The Operator checkpoint and
private progress ledger separately record the actual US2 acceptance and ownership;
only protected planning landing admits US3 to the accepted source. Separate pilot,
retention, service and release authority boundaries remain intact.

## Post-US3 US4 planning proposal

The preceding sections record the dated US3-only adoption and remain historical
provenance. US3 has since been accepted at
`339c9dcd93b01a2edbf11b3f41072ec964584786`; the live ledger now records 27 of the
approved 39 stories. The separate original US4 draft remains untouched.

Under the user's deferred planning instruction, the Operator repeated exact-
revision collection and two serial six-module timing runs, reconciled the 219
selector with 221 activation preparation and 222 complete-regression consumption,
and regenerated a **proposed**, not admitted, 40-story DAG. Fresh counts are 154
scenarios and 232 tasks, with 27 accepted and 13 proposed remaining stories. The
2-by-2 model is 22 complete-history rounds and nine remaining rounds; it is not
an ETA. The 39-story admission and all earlier scope/deferred history survive.

Both timing executions passed all 244 cases; raw seals, phase events, artifacts,
identity and unchanged source/refs were checked independently. The exact 209-
member corpus family took 433.371/434.054 seconds while the eight other parity
controls took 46.273/45.740 seconds and stay routine. The full-profile, three
legacy real-corpus and shared-image families have their measured rationale in
the 219 plan. The full collection of 7,781 IDs is collection evidence only, with
the execution recorder's failed/unsealed non-execution state retained. Nothing
here establishes a full gate, hosted benefit or a release result.

All 12 real validators and all 12 schedule variants pass their applicable
structural checks; accepted 223's six historical anchor advisories and explicit
semantic-review/legacy-absence skips remain. The actual task-path audit has no
unordered overlap; 221-US1/US2 are disjoint, 220/222 decision-log writers stay
ordered, and the new 219-US4 metadata write follows US3's merge edge. Full
evidence is referenced from the separate proposed release DAG.

No source code, test behavior, active workflow, scope admission, runtime route or
worker changes accompany this planning proposal. The US4-only planning derivation
report proves exactly T019–T024 against actual accepted US1-US3 facts, with their
fingerprints and task slices unchanged. It emits no execution graph or dispatch
input. Final review added function-level image markers and a blanket-marker
negative control to preserve admission-by-default. Reconciliation of PR694's
accepted 128KiB amendment and any intervening landing remains required. 219
attestation and therefore 224 remain held pending the US4 boundary. Sol trial
activation, concurrent dispatch, hosted pilot/retention and release actions keep
their existing independent holds and approval requirements.

## September 27 US4 adoption approval

The dated proposal above remains historical. The user has now explicitly approved
US4 adoption, coordinated 219/221/222 planning landing, and automatic US4-only
dispatch once protected planning acceptance, dedicated-factory Sol/xhigh
qualification and the safe supported worker boundary pass. A fresh US4-only
delta is required at that boundary; no executable graph or dispatch is created
by this review. The landed selection remains 39 stories until planning acceptance.

This admission is reconciled against accepted `c26e98fb9340945a6326f8cb003fc5f75ccab744`,
including PR694's 128KiB per-ID amendment. All 12 real validators and all 12
schedule audits passed. Accepted 223 now has seven anchor advisories, exactly
matching its fresh accepted-base report; its immutable trio was not edited.
The current proof is
`/home/admin/ergane-ops/0.7/219-us4-admission-review-7pmowlx_/review.json`.

The original detached US4 draft remains byte-identical. This planning admission
changes no implementation, test behavior, active workflow, credentials or live
worker. 219 attestation waits for accepted US4; the existing concurrent-dispatch,
hosted pilot/retention and release boundaries remain independent.

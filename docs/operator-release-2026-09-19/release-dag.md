# Ergane 0.7 selected release DAG

Status: **admitted**. The approved smaller 0.7 selection remains 12 specs / 38 stories / 146 scenarios / 220 tasks. Seven completed specs contribute 24 accepted stories, and accepted 219-US1 brings the total to 25; corrective 224 plus the unlanded parts of 219–222 contribute 13 remaining stories. The original corrective 27-spec/65-story history is preserved, and new planning spec 225 is assigned directly to 0.8, bringing that deferred ledger to 23 specs/46 stories without expanding 0.7.

Default capacity remains two active epics and two stories per epic. The complete selected graph has 24 equal-duration planning rounds and a dependency-only lower bound of 24. Accepted stories are shown for provenance and are not redispatched.

```mermaid
flowchart TD
  E198["198: Coherent refinement and testing<br/>3 stories"]
  E201["201: Runtime and readiness foundations<br/>4 stories"]
  E195["195: Actual builder and scorer readiness<br/>6 stories"]
  E202["202: Batch records and quiet observation<br/>3 stories"]
  E205["205: Context storage and Hindsight<br/>4 stories"]
  E218["218: CI-A — Complete delivery and profiling evidence<br/>3 stories"]
  E223["223: Corrective — Delta preflight preserves complete refinement coverage<br/>1 stories"]
  E219["219: CI-B — Measured validator optimization<br/>2 stories"]
  E224["224: Corrective — Delivery accounting preserves timing and cost<br/>1 stories"]
  E220["220: CI-C — Hosted correctness qualification<br/>4 stories"]
  E221["221: CI-D — Protected pilot and activation preparation<br/>3 stories"]
  E222["222: Q-0.7 — Bounded smaller-release qualification<br/>4 stories"]
  E198 --> E195
  E201 --> E195
  E201 --> E202
  E201 --> E205
  E195 --> E218
  E205 --> E218
  E198 --> E223
  E218 --> E219
  E223 --> E219
  E219 --> E224
  E219 --> E220
  E220 --> E221
  E224 --> E221
  E202 --> E222
  E221 --> E222
```

Redundant transitive arrows are omitted only from the drawing. Every declared dependency remains in JSON and scheduling.

| Spec | State | Stories | Local rounds at 2 | Starts after |
| --- | --- | ---: | ---: | --- |
| [198: Coherent refinement and testing](../../specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/spec.md) | landed | 3 | 2 | Independent root |
| [201: Runtime and readiness foundations](../../specs/201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md) | landed | 4 | 3 | Independent root |
| [195: Actual builder and scorer readiness](../../specs/195-a-launch-proves-its-runtime-policy-and-capabilities/spec.md) | landed | 6 | 6 | 198, 201 |
| [202: Batch records and quiet observation](../../specs/202-batch-records-and-quiet-observation-have-durable-identity/spec.md) | landed | 3 | 2 | 201 |
| [205: Context storage and Hindsight](../../specs/205-operator-context-and-memory-retain-scope-and-provenance/spec.md) | landed | 4 | 4 | 201 |
| [218: CI-A — Complete delivery and profiling evidence](../../specs/218-ci-evidence-measures-complete-delivery/spec.md) | landed | 3 | 3 | 195, 205 |
| [223: Corrective — Delta preflight preserves complete refinement coverage](../../specs/223-delta-preflight-preserves-complete-refinement-coverage/spec.md) | landed | 1 | 1 | 198 |
| [219: CI-B — Measured validator optimization](../../specs/219-validator-optimization-preserves-fresh-evidence/spec.md) | ready | 2 | 2 | 218, 223 |
| [224: Corrective — Delivery accounting preserves timing and cost](../../specs/224-delivery-accounting-preserves-timing-and-cost/spec.md) | ready | 1 | 1 | 219 |
| [220: CI-C — Hosted correctness qualification](../../specs/220-hosted-partitions-prove-complete-execution/spec.md) | ready | 4 | 4 | 219 |
| [221: CI-D — Protected pilot and activation preparation](../../specs/221-protected-ci-pilot-measures-real-landing/spec.md) | ready | 3 | 3 | 220, 224 |
| [222: Q-0.7 — Bounded smaller-release qualification](../../specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md) | ready | 4 | 3 | 202, 221 |

## Dispatch and approval holds

- Corrective 223 is complete and attested; its historical release-order edge to 219 remains recorded.
- 219-US1 is accepted; only US2 remains in the approved recovery.
- Specs 220-222 and corrective 224 remain held until 219 recovery completes and is attested.
- Corrective 224 must land and be attested before 221 consumes timing or cost evidence; 220 may proceed under existing limits.
- 220 implementation does not authorize an authentic hosted shadow-correctness window.
- 221 implementation lands inert preparation only; a real protected pilot is separately approved.
- 222 qualification does not set release identity or authorize promotion, tagging, or publication.

The JSON artifact contains exact trio hashes, validator/deriver results, complete schedules, and the preserved admission boundary.

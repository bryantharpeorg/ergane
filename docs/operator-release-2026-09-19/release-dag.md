# Ergane 0.7 selected concurrency refinement DAG

Status: **user-approved planning adoption through protected landing**. Same 12 specs / 39 stories (one new 219-US3); 150 scenarios / 226 tasks. Existing scope history, accepted evidence and 0.8 deferrals remain intact. Accepted US2 at `d13dedf47aecbdb7707d4b650ccbfe4c5556e9ad` brings progress to 26 stories, leaving 13; 219 attestation remains held for US3. US1/US2 fingerprints are preserved and only new US3 owns the execution improvement.

At unchanged capacity 2 epics × 2 stories, the graph has 21 equal-duration total planning rounds (historically 24), and 9 remaining rounds after accepted US2. The original refinement compared 11 versus 9 remaining rounds at its dated 25-story snapshot. These are dependency models, not elapsed-time claims or optimal schedules.

```mermaid
flowchart TD
  E198["198: Coherent refinement and testing<br/>3 stories"]
  E201["201: Runtime and readiness foundations<br/>4 stories"]
  E195["195: Actual builder and scorer readiness<br/>6 stories"]
  E202["202: Batch records and quiet observation<br/>3 stories"]
  E205["205: Context storage and Hindsight<br/>4 stories"]
  E218["218: CI-A — Complete delivery and profiling evidence<br/>3 stories"]
  E223["223: Corrective — Delta preflight preserves complete refinement coverage<br/>1 stories"]
  E219["219: CI-B — Measured validator optimization<br/>3 stories"]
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
  E218 --> E220
  E220 --> E221
  E224 --> E221
  E202 --> E222
  E221 --> E222
```

Redundant transitive arrows are omitted from this drawing only. Full dependencies and actual derived story graphs remain in JSON. 221-US1 and US2 may run together; US3 waits for both.

| Spec | State | Stories | Local rounds at 2 | Starts after |
| --- | --- | ---: | ---: | --- |
| [198: Coherent refinement and testing](../../specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/spec.md) | landed | 3 | 2 | Independent root |
| [201: Runtime and readiness foundations](../../specs/201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md) | landed | 4 | 3 | Independent root |
| [195: Actual builder and scorer readiness](../../specs/195-a-launch-proves-its-runtime-policy-and-capabilities/spec.md) | landed | 6 | 6 | 198, 201 |
| [202: Batch records and quiet observation](../../specs/202-batch-records-and-quiet-observation-have-durable-identity/spec.md) | landed | 3 | 2 | 201 |
| [205: Context storage and Hindsight](../../specs/205-operator-context-and-memory-retain-scope-and-provenance/spec.md) | landed | 4 | 4 | 201 |
| [218: CI-A — Complete delivery and profiling evidence](../../specs/218-ci-evidence-measures-complete-delivery/spec.md) | landed | 3 | 3 | 195, 205 |
| [223: Corrective — Delta preflight preserves complete refinement coverage](../../specs/223-delta-preflight-preserves-complete-refinement-coverage/spec.md) | landed | 1 | 1 | 198 |
| [219: CI-B — Measured validator optimization](../../specs/219-validator-optimization-preserves-fresh-evidence/spec.md) | ready | 3 | 3 | 218, 223 |
| [224: Corrective — Delivery accounting preserves timing and cost](../../specs/224-delivery-accounting-preserves-timing-and-cost/spec.md) | ready | 1 | 1 | 219 |
| [220: CI-C — Hosted correctness qualification](../../specs/220-hosted-partitions-prove-complete-execution/spec.md) | ready | 4 | 4 | 218 |
| [221: CI-D — Protected pilot and activation preparation](../../specs/221-protected-ci-pilot-measures-real-landing/spec.md) | ready | 3 | 2 | 220, 224 |
| [222: Q-0.7 — Bounded smaller-release qualification](../../specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md) | ready | 4 | 3 | 202, 221 |

## Adoption and release boundaries

- The user adopted this continuation; protected planning landing precedes fresh US3-only preflight and automatic dispatch. No compiled attempt, active verification, runtime capacity or restricted operational authority changes in this patch.
- 219-US1/US2 fingerprints and task slices remain unchanged. New US3 follows the accepted US2 landing; a fresh delta must select only US3 with its predecessors satisfied.
- After adoption, 220 can consume accepted 218 independently of 219; the two-active-epic/two-story ceilings and sole Operator scheduling remain.
- 224 retains its accepted-219 prerequisite. 221 joins accepted 219, 220 and 224; disjoint 221-US1/US2 precede their US3 integration.
- Hosted shadow, protected pilot, keep-active and rollback application retain their separate authority boundaries.
- Final 222 qualification requires active concurrent PR/merge-group checks, median PR-to-merge <=900 seconds, complete-delivery ratio <=0.70, cost ratio <=1.20 and retention authority.
- Release identity, promotion, tagging, publication and deferred 225 remain unchanged.

Original research reports remain in `.cache/ci-concurrency-refinement-20260926` in the refinement checkout. The final Operator validator/deriver and schedule report is `/home/admin/ergane-ops/0.7/219-us3-planning-final-review.json`; JSON embeds the current commands, hashes, findings and explicit skipped semantic-review states. Six historical anchor advisories in accepted 223 remain recorded rather than rewriting that landed trio.

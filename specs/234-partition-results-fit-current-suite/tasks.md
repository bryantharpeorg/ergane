# Tasks: complete bounded partition-result publication

## Phase 1: User Story 1 - Publish and verify complete evidence at present suite scale

- [ ] T001 [US1-S1] Add the failing scalable control in `tests/test_234_partition_result_capacity.py`: real disposable suite, serial reference and worker result larger than 2,354,293 bytes; preserve the pre-repair refusal as actual evidence.
- [ ] T002 [US1-S1] [US1-S3] Set only the worker-result publication bound to 8 MiB; prove compatibility with unchanged consumer and cumulative input bounds.
- [ ] T003 [US1-S2] Verify the actual published result using the real consumer and independently expected identities, collection, raw phases, outcomes and millisecond duration units; prove wrong-source and missing-test refusals.
- [ ] T004 [US1-S3] Exercise the publisher at its byte bound and one byte above, retaining malformed and consumer-oversized refusal; distinguish byte-level publisher checks from valid evidence acceptance.
- [ ] T005 [US1-S4] Execute real failed and interrupted child recordings above the old result limit; preserve actual non-success exits, raw evidence and absence of complete seals; prove aggregate refusal.
- [ ] T006 [US1-S5] Prove identical publication is idempotent, different bytes cannot replace existing evidence, and refused writes create no acceptable partial result.
- [ ] T007 [US1-S6] Record compact actual command, source, byte-count, hash, exit and negative-control output in the declared artifact; keep raw large evidence outside the judged diff.
- [ ] T008 [US1-S6] Run exact output/hygiene checks before the unchanged complete gate and again before return; preserve independent judgment, source/native/protected verification and every approval boundary.

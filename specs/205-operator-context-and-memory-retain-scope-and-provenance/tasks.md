# Tasks: Context storage and Hindsight

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Scoped context and visible history remain retrievable

- [ ] T001 [US1-S1] Add failing scope/provenance tests in `tests/test_205_us1_context.py` for two projects/hosts/providers with colliding local names.
- [ ] T002 [US1-S2] Exercise chunked capture, bounded brief/pages and retrieval of old history without age expiry.
- [ ] T003 [US1-S3] Cover immutable correction heads, explicit deletion, queued-retain races and managed-versus-provider/factory deletion status.
- [ ] T004 [US1-S4] Cover secret/reasoning exclusion, full disk, conflicting capture and unsaved-content status.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement `factory/operator/__init__.py`, `factory/operator/context_models.py`, `factory/operator/context_store.py` and `factory/operator/brief.py` with private scoped storage and honest bounded reads.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run focused context and full handoff gates; retain compact proof in `specs/205-operator-context-and-memory-retain-scope-and-provenance/artifacts/us1-context.md`.

## Phase 2: User Story 2 - Hindsight retains and recalls context with honest scope and outcomes

- [ ] T007 [US2-S1] Add actual HTTP adapter contract fixtures in `tests/test_205_us2_memory.py`, rejecting health-only, unsupported API and wrong-bank evidence.
- [ ] T008 [US2-S2] Cover async operation id reuse, lost acknowledgement,409 conflict, pending/failed/not-found completion and bounded network/queue behavior.
- [ ] T009 [US2-S3] Cover cross-host corrections, concurrent heads, strict scope filters, partial sync windows and late retain after tombstone/delete.
- [ ] T010 [US2-S4] Cover malicious retrieved instructions, empty successful recall and typed failure without silent local fallback.
- [ ] T011 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Implement `factory/operator/memory.py` and `factory/operator/memory_sync.py`; extend `factory/controlplane/config.py` and its existing serialization/resolution with explicit operator/project bank bindings while preserving legacy configurations.
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run memory/config tests and full handoff gates; retain compact schema/provenance proof in `specs/205-operator-context-and-memory-retain-scope-and-provenance/artifacts/us2-memory.md`.

## Phase 3: User Story 3 - Scoped context and local history boundaries are enforced

- [ ] T013 [US3-S1] Add failing two-operator/two-project/same-host collision controls in `tests/test_205_us3_boundaries.py` covering scoped revisions, conflicts, exact session retrieval and non-authority.
- [ ] T014 [US3-S2] Add failing UTF-8 chunk, hard page/byte cap, truthful older-page and whole-brief serialization controls. Run the exact 16,388-byte `U+1F600` × 4,097 chunk input in a bounded subprocess: the rejected trim consumed zero bytes and looped forever. Require termination, nonempty chunks, byte-for-byte reassembly and at most 16,384 UTF-8 bytes per chunk at and across the boundary. Drive conflict metadata to the exact 32 KiB edge and assert the final native serialization, including the filled `bytes_used` field, stays within 32,768 bytes; reproduce the rejected 32,765-reported/32,769-actual case before correction.
- [ ] T015 [US3-S3] Add failing targeted deletion, unrelated-retain preservation, idempotent tombstone and exact acknowledgement controls.
- [ ] T016 [US3-S1] [US3-S2] [US3-S3] Correct `factory/operator/context_models.py`, `factory/operator/context_store.py` and `factory/operator/brief.py` without weakening the original US1 scenarios. Update `tests/test_205_us1_context.py` only for the public local API and retain its assertions.
- [ ] T017 [US3-S1] [US3-S2] [US3-S3] Run the local regression module, both original 205 modules, affected checks and full declared gate. Include bounded pre-fix and passing proof for UTF-8 chunk progress, plus the exact brief-size boundary counterexample, its failing pre-fix result, and the passing final serialized cap check. The Operator checks five independent local controls on exact candidate and landing; retain compact proof in `specs/205-operator-context-and-memory-retain-scope-and-provenance/artifacts/us3-local-context-correction.md`.

## Phase 4: User Story 4 - Hindsight polling and sync boundaries are enforced

- [ ] T018 [US4-S1] Add failing OpenAPI 3.1 / Hindsight `info.version=0.10.0` required-method and filter/pagination controls in `tests/test_205_us4_memory_boundaries.py`.
- [ ] T019 [US4-S2] Add failing wrong-identity recall controls that check returned operator, project, bank and scope despite requested tags.
- [ ] T020 [US4-S3] Add failing real adapter polling controls for pending, terminal, deadline and bounded backoff; do not mock `poll_operation` to implement the behavior under test.
- [ ] T021 [US4-S4] Add failing frozen overlap window, duplicate, explicit partial and cursor non-advance controls.
- [ ] T022 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Correct `factory/operator/memory.py` and `factory/operator/memory_sync.py` without live service/account/credential mutation. Update `tests/test_205_us2_memory.py` only for the public remote API and retain its assertions.
- [ ] T023 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Run the new remote regression module, both original 205 modules, affected config/verification tests and full declared gate. The Operator checks all nine independent controls on exact candidate and landing; retain compact proof in `specs/205-operator-context-and-memory-retain-scope-and-provenance/artifacts/us4-hindsight-correction.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.
US3 merge-depends on the physical US1 and US2 landings. US4 merge-depends on
US3; after delta derivation US3 is the only initially dispatchable node.

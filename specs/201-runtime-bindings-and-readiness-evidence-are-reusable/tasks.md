# Tasks: Runtime and readiness foundations

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Inspection reports the bindings a host actually uses

- [ ] T001 [US1-S1] Add failing explicit-host/cwd and modern/legacy override fixtures in `tests/test_201_us1_runtime_bindings.py`.
- [ ] T002 [US1-S2] Cover absent, legacy-only and competing runtime directories, including an explicit absent `ERGANE_ROOT` while both `.ergane` and `.factory` exist; assert the selected path/source and unavailable reason agree, plus filesystem identity before/after reads and unchanged creating-wrapper behavior.
- [ ] T003 [US1-S3] Compare each projected store with its actual reader/writer resolver, including independent overrides and the active duplicate CLI binding.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] Add `factory/supervision/runtime_bindings.py` and narrowly factor non-creating selection in `factory/workgraph/worktree.py`; reuse actual existing store selectors/constants without moving data or changing precedence.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] Run focused resolver tests and complete handoff gates; retain exact bounded output and filesystem controls in `specs/201-runtime-bindings-and-readiness-evidence-are-reusable/artifacts/us1-bindings.md`.

## Phase 2: User Story 2 - Each receipt has precise identity and durable provenance

- [ ] T006 [US2-S1] Add schema/scope/identity/unavailable tests in `tests/test_201_us2_receipt.py`, including incomplete and unsupported-version receipts.
- [ ] T007 [US2-S2] Cover exact duplicate, conflicting duplicate, changed delivery and colliding target-local ids using a temporary existing launch journal.
- [ ] T008 [US2-S3] [US2-S4] Cover old database reads, additive recording, size/redaction limits, policy provenance and estimated-versus-resolved diff bounds.
- [ ] T009 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Add `factory/supervision/readiness_receipt.py`, additive persistence in `factory/attestation/journal.py` and narrowly needed exports in `factory/attestation/__init__.py`; no writable initialization on read.
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run focused receipt/journal tests and complete handoff gates; capture exact compact evidence in `specs/201-runtime-bindings-and-readiness-evidence-are-reusable/artifacts/us2-receipts.md`.

## Phase 3: User Story 4 - Receipt readback enforces the closed receipt contract

- [ ] T011 [US4-S1] Add a valid version-1 round-trip fixture in `tests/test_201_us4_receipt_readback.py`; exercise dictionary decode, JSON decode, the idempotent duplicate-record return and read-only store loading while proving canonical bytes and journal bytes remain unchanged.
- [ ] T012 [US4-S1] Add table-driven mutations for unknown keys at every receipt-owned mapping level, missing fields, wrong container/scalar types, unsupported scope/status/role/schema and duplicate check ids; require one bounded `ReceiptValidationError` before a receipt escapes.
- [ ] T013 [US4-S3] Inject secret-bearing or oversized text, inconsistent unavailable values and otherwise invalid nested records through direct and journal-backed read paths; assert deterministic typed refusal with no rewrite, deletion, partial result or credential content in evidence.
- [ ] T014 [US4-S1] [US4-S2] [US4-S3] Close each receipt-owned decode mapping in `factory/supervision/readiness_receipt.py`, construct the typed value and pass it through the shared complete validator; change `factory/attestation/journal.py` only where its existing public contract needs a bounded typed read failure.
- [ ] T015 [US4-S1] [US4-S2] [US4-S3] Run focused decode/journal tests plus complete handoff gates; retain mutation coverage, valid round-trip identity and before/after journal evidence in `specs/201-runtime-bindings-and-readiness-evidence-are-reusable/artifacts/us4-receipt-readback.md`.

## Phase 4: User Story 3 - Static readiness is reused without becoming stale authority

- [ ] T016 [US3-S1] Add valid/default/invalid readiness-manifest cases in `tests/test_201_us3_readiness_checks.py`, including booleans, unknown fields, duplicate tools and unsafe names.
- [ ] T017 [US3-S2] [US3-S4] Add role/runner/model, missing tool, unqualified account, differently deployed worker and empty-floor cases with network/provider/mutation fakes that fail if invoked.
- [ ] T018 [US3-S3] Add controlled-clock cache cases for each invalidator, zero TTL, unavailable identity, bounded eviction and uncached owner/admission checks.
- [ ] T019 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Implement `factory/supervision/readiness_checks.py` and optional parser/types in `factory/verify/factory_yaml.py` and `factory/verify/models.py`; retain existing role restrictions and parser compatibility.
- [ ] T020 [US3-S1] [US3-S2] Document the additive grammar in `specs/002-verification-gating/contracts/factory-yaml.md` and add bounded examples under `docs/operator-readiness.md`; do not enable new fields in the active repository manifest before the worker upgrade.
- [ ] T021 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Run focused parser/checker/cache tests and complete handoff gates; record cache counts and zero-provider-call controls in `specs/201-runtime-bindings-and-readiness-evidence-are-reusable/artifacts/us3-checks.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

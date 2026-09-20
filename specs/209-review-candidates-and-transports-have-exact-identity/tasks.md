# Tasks: Review candidate and delivery foundations

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Pending review retains the exact candidate and its evidence

- [ ] T001 [US1-S1] Add failing retained-candidate/binding cases in `tests/test_209_us1_review_binding.py`, including useful untracked output, exact role/criteria identity and missing reachable bytes.
- [ ] T002 [US1-S2] Add temporary-store legacy-row, duplicate/conflict, cross-target and read-only missing-table cases.
- [ ] T003 [US1-S3] Add unchanged, changed, expired, missing-environment and long-but-valid evidence cases, including post-gate writes and artifact identity.
- [ ] T004 [US1-S4] Add snapshot failure/lost-ref controls and assert no working-index/branch mutation or destructive cleanup.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement the closed binding/freshness contract in `factory/verify/review.py`, retained candidate operations in `factory/verify/review_snapshot.py` and additive lifecycle storage in `factory/verify/store.py`; preserve existing verification rows and PASS/FAIL constraint.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run focused snapshot/store tests and all handoff gates; capture exact proof in `specs/209-review-candidates-and-transports-have-exact-identity/artifacts/us1-binding.md`.

## Phase 2: User Story 2 - One transport delivery cannot multiply into hidden retries

- [ ] T007 [US2-S1] Add fake-HTTP single-delivery and retained legacy-retry call-count cases in `tests/test_209_us2_single_delivery.py`.
- [ ] T008 [US2-S2] Add qualification/exchange/cleanup deadline and uncertain-process-fence cases using the existing subscription scorer test seams.
- [ ] T009 [US2-S3] [US2-S4] Cover malformed/contradicted verdicts, standing findings, exhausted ambiguity and exact invocation/usage attribution without fallback.
- [ ] T010 [US2-S1] [US2-S3] [US2-S4] Add explicit single-delivery options through `factory/verify/judge.py`, preserving parser semantics and legacy defaults.
- [ ] T011 [US2-S2] Extend bounded delivery accounting in `factory/verify/codex_judge.py`, preserving actual tool isolation and process-group cleanup.
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run focused judge/scorer tests and all handoff gates; capture exact call counts and cleanup controls in `specs/209-review-candidates-and-transports-have-exact-identity/artifacts/us2-deliveries.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

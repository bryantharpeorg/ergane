# Tasks: Delivery accounting preserves timing and complete cohort cost

## Phase 1: User Story 1 - A delivery comparison includes its real endpoints and every recurring job

- [ ] T001 [US1-S1] Add failing literal timeline controls in `tests/test_224_delivery_accounting_boundaries.py` through both actual importer and shipped CLI: 09:55 return, 10:00 verification start, 10:30 verification finish, 12:00 merge must yield 125/120 minutes; absent return stays unknown and wrong-source/attempt or contradictory endpoints cannot supply it.
- [ ] T002 [US1-S2] Add failing complete recurring-cost controls through both entry points: 9 PR job minutes plus 10 completed-push minutes cost 19 once; preserve shared groups, retries, failed work, exact duplicate references and separate one-time qualification costs.
- [ ] T003 [US1-S3] Add missing-job/page/attempt/revision/push/cutoff controls, zero-merge and undefined-cost controls; require named gaps and unavailable comparisons rather than fabricated zero costs or dropped work.
- [ ] T004 [US1-S4] Commit the complete literal importer/CLI matrix with independent arithmetic, explicit disposable input/output paths and before/after input hashes; preserve unrelated existing 218 controls while correcting only demonstrated wrong assertions.
- [ ] T005 [US1-S1] Repair authoritative return correlation and proxy endpoints within `scripts/ci_evidence/delivery.py`; preserve distinct PR and recognition intervals and the existing report/CLI contract.
- [ ] T006 [US1-S2] Repair complete push-job inclusion and exact-once recurring attribution within the existing importer; preserve incomplete evidence, shared allocation, unsuccessful work and qualification separation.
- [ ] T007 [US1-S3] Reconcile unknown, contradictory and insufficient evidence consistently through importer and CLI without changing historical 218 evidence, adding collectors or weakening readiness.
- [ ] T008 [US1-S4] Run focused and full declared gates, inspect four-path ownership and total diff size, and write exact bounded evidence to `specs/224-delivery-accounting-preserves-timing-and-cost/artifacts/us1-evidence.md`; future exact-head, native-group and landed qualification remain Operator work.

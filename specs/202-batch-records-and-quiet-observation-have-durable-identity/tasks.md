# Tasks: Batch records and quiet observation

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - An approved batch has exact durable scope

- [ ] T001 [US1-S1] Add failing explicit scope, optional deadline and approved revision tests in `tests/test_202_us1_batch_policy.py`.
- [ ] T002 [US1-S2] Cover request deduplication, conflicting amendments and membership-versus-authority generation.
- [ ] T003 [US1-S3] [US1-S4] Cover paginated history, read-without-create, gaps, oversized payloads, traversal, cross-host scope and untrusted authority text.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement versioned models/projections in `factory/supervision/batch_models.py` and `factory/supervision/batch_store.py`, using 195's actual runtime bindings.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run focused tests and all handoff gates; retain bounded real results in `specs/202-batch-records-and-quiet-observation-have-durable-identity/artifacts/us1-policy.md`.

## Phase 2: User Story 2 - Continuation effects have one durable intent and outcome

- [ ] T006 [US2-S1] Add intent-before-effect and actual temporary journal tests in `tests/test_202_us2_action_journal.py`.
- [ ] T007 [US2-S2] Cover each crash/acknowledgement boundary, in-doubt effect and provider/client restart with exact call counts.
- [ ] T008 [US2-S3] [US2-S4] Cover stale/wrong-target requests, conflicting identity, observation/store failure and retained evidence.
- [ ] T009 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Add `factory/supervision/action_journal.py` and `factory/supervision/actions.py`, extending `factory/attestation/journal.py` additively; prove the closed action mechanism with a fake consumer and enable no future recovery action.
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run journal/caller tests and all handoff gates; capture exact ordering and negative controls in `specs/202-batch-records-and-quiet-observation-have-durable-identity/artifacts/us2-journal.md`.

## Phase 3: User Story 3 - Unchanged waiting stays quiet

- [ ] T011 [US3-S1] Add a 138-minute controlled-clock quiet trace through the real consumer in `tests/test_202_us3_quiet_watch.py`, with model/notifier fakes that fail on unchanged calls.
- [ ] T012 [US3-S2] [US3-S3] Cover changed urgency/decisions, duplicate events, lost/rotated sources, pagination and byte/time bounds.
- [ ] T013 [US3-S4] Cover delivery failure/unknown acknowledgement and no available operator provider; retain deterministic observations and exact notification identities.
- [ ] T014 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Implement `factory/supervision/watch.py` and `factory/supervision/watch_activities.py`; use bounded existing read surfaces and additive cursor persistence in `factory/attestation/journal.py`.
- [ ] T015 [US3-S1] [US3-S3] Add the shared supervision reconciliation setting to `factory/verify/factory_yaml.py` and `factory/verify/models.py`, preserving 195 parser additions and validating invalid/default/nondefault values.
- [ ] T016 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Run consumer/parser tests and all handoff gates; record counts and bounds in `specs/202-batch-records-and-quiet-observation-have-durable-identity/artifacts/us3-watch.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

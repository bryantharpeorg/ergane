# Tasks: CI-A — Complete delivery and profiling evidence

## Phase 1: User Story 1 - A serial run retains every phase and its actual identity

- [ ] T001 [US1-S1] Add a failing test in `tests/test_218_serial_evidence.py` for scenario 1: ordered collection and setup/call/teardown results, phase durations, final process status and complete summary are retained without changing test selection or exit status.
- [ ] T002 [US1-S2] Add a failing test in `tests/test_218_serial_evidence.py` for scenario 2: the packet is explicitly incomplete or failed and cannot become green because passing call reports exist.
- [ ] T003 [US1-S3] Add a failing test in `tests/test_218_serial_evidence.py` for scenario 3: the schema binds actual checkout SHA, source head, event SHA, workflow/run/attempt/job identity and tool versions separately and refuses conflicting identity.
- [ ] T004 [US1-S4] Add a failing test in `tests/test_218_serial_evidence.py` for scenario 4: partial output lacks a completion seal, secrets are excluded and bounded summaries reference hashed full artifacts rather than silently truncating required outcomes.
- [ ] T005 [US1-S1] Implement the bounded US1 contract in `scripts/ci_evidence/pytest_record.py`, `scripts/ci_evidence/record_serial.py`; follow the plan ownership and authority exclusions.
- [ ] T006 [US1-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/218-ci-evidence-measures-complete-delivery/artifacts/us1-evidence.md`; future Operator qualification remains post-return.

## Phase 2: User Story 2 - Delivery and hosted cost are reconstructed without dropping failed work

- [ ] T007 [US2-S1] Add a failing test in `tests/test_218_delivery_accounting.py` for scenario 1: implementation-return to merged_at is distinct from verification-start proxy, PR-to-merge and factory recognition delay; unknown intervals remain unknown.
- [ ] T008 [US2-S2] Add a failing test in `tests/test_218_delivery_accounting.py` for scenario 2: elapsed time uses endpoints or interval unions, every actual job attempt including startup and collector time counts once, and shared group work is allocated once over the declared cohort.
- [ ] T009 [US2-S3] Add a failing test in `tests/test_218_delivery_accounting.py` for scenario 3: the cohort remains incomplete with named gaps and no zero-filled cost or successful comparison.
- [ ] T010 [US2-S4] Add a failing test in `tests/test_218_delivery_accounting.py` for scenario 4: cost per merged PR is undefined at zero merges, unsuccessful work stays counted, and one-time qualification is reported separately from rollout cost.
- [ ] T011 [US2-S1] Implement the bounded US2 contract in `scripts/ci_evidence/delivery.py`; follow the plan ownership and authority exclusions.
- [ ] T012 [US2-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/218-ci-evidence-measures-complete-delivery/artifacts/us2-evidence.md`; future Operator qualification remains post-return.

## Phase 3: User Story 3 - A reproducible profile names waste before an optimization is chosen

- [ ] T013 [US3-S1] Add a failing test in `tests/test_218_profile_validator.py` for scenario 1: counts and cumulative time identify read_roadmap and _check_frontmatter work, actual corpus size and full command/revision/environment identity without treating log timestamp gaps as test durations.
- [ ] T014 [US3-S2] Add a failing test in `tests/test_218_profile_validator.py` for scenario 2: enumeration remains fresh, every member is included and raw-read versus YAML-parse costs remain separate.
- [ ] T015 [US3-S3] Add a failing test in `tests/test_218_profile_validator.py` for scenario 3: sample counts, all outcomes, median, range, queue effects, unknown intervals and one-time cost are visible with immutable source hashes.
- [ ] T016 [US3-S4] Add a failing test in `tests/test_218_profile_validator.py` for scenario 4: the report names evidence still required and cannot claim measured savings from fixtures or the 30–40 minute target.
- [ ] T017 [US3-S1] Implement the bounded US3 contract in `scripts/ci_evidence/profile_validator.py`, `docs/ci/measurement.md`; follow the plan ownership and authority exclusions.
- [ ] T018 [US3-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/218-ci-evidence-measures-complete-delivery/artifacts/us3-evidence.md`; future Operator qualification remains post-return.

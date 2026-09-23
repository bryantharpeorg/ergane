# Tasks: CI-B — Measured validator optimization

## Phase 1: User Story 1 - Measured validator waste is removed without reusing a stale answer

- [ ] T001 [US1-S1] Add a failing test in `tests/test_219_validator_freshness.py` for scenario 1: the evidence names the hotspot, measured old/new work and unchanged public results, with a narrower repeatable improvement and no invented overall latency guarantee.
- [ ] T002 [US1-S2] Add a failing test in `tests/test_219_validator_freshness.py` for scenario 2: it reads the current corpus and reports the same ordered errors as a fresh uncached reference rather than trusting path/mtime or a previous verdict.
- [ ] T003 [US1-S3] Add a failing test in `tests/test_219_validator_freshness.py` for scenario 3: all affected layers observe the change, exception attribution and error order remain identical, and expected and actual computations share no cached verdict.
- [ ] T004 [US1-S4] Add a failing test in `tests/test_219_validator_freshness.py` for scenario 4: one caller cannot mutate another result, bounded reuse cannot leak across roots or parsing semantics, and failure behavior is unchanged.
- [ ] T005 [US1-S1] Implement the bounded US1 contract in `factory/roadmap/models.py`, `factory/spec/layers.py`; follow the plan ownership and authority exclusions.
- [ ] T006 [US1-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us1-evidence.md`; future Operator qualification remains post-return.

## Phase 2: User Story 2 - The complete validator corpus proves semantic parity and actual benefit

- [ ] T007 [US2-S1] Add a failing test in `tests/test_219_validator_parity.py` for scenario 1: refusals, advisories, information, skipped, checked order, findings, judge evidence and CLI stdout/stderr/exit status agree under equivalent isolated inputs.
- [ ] T008 [US2-S2] Add a failing test in `tests/test_219_validator_parity.py` for scenario 2: each comparison fails for the intended mismatch instead of comparing two views of one cached object.
- [ ] T009 [US2-S3] Add a failing test in `tests/test_219_validator_parity.py` for scenario 3: read and parse counts, time distributions and variance show the selected redundant work reduced without claiming the later 30 percent delivery target already passed.
- [ ] T010 [US2-S4] Add a failing test in `tests/test_219_validator_parity.py` for scenario 4: the optimization is held and earlier assertion failures remain visible alongside timeout or contention evidence.
- [ ] T011 [US2-S1] Implement the bounded US2 contract in `scripts/ci_evidence/compare_validator.py`, `docs/ci/validator-qualification.md`; follow the plan ownership and authority exclusions.
- [ ] T012 [US2-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us2-evidence.md`; future Operator qualification remains post-return.

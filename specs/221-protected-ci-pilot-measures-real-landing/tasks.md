# Tasks: CI-D — Protected pilot and activation preparation

## Phase 1: User Story 1 - A pilot decision uses matched complete delivery and cost evidence

- [ ] T001 [US1-S1] Add a failing test in `tests/test_221_pilot_decision.py` for scenario 1: median candidate PR-open-to-merged_at is at most 900 seconds, complete-delivery median ratio is at most 0.70 and all-work runner-minute ratio is at most 1.20; test 899/900/901 seconds, ratio boundaries, and either one passing while another fails; unavailable evidence holds.
- [ ] T002 [US1-S2] Add a failing test in `tests/test_221_pilot_decision.py` for scenario 2: all cohort work is charged once, unsuccessful work is retained, one-time qualification is separate and incomplete push cost prevents a completed decision.
- [ ] T003 [US1-S3] Add a failing test in `tests/test_221_pilot_decision.py` for scenario 3: the result is HOLD with exact coverage reasons and no invented ratio.
- [ ] T004 [US1-S4] Add a failing test in `tests/test_221_pilot_decision.py` for scenario 4: shadow evidence permits only correctness/plausibility assessment and cannot prove actual landing improvement or waive a failed threshold.
- [ ] T005 [US1-S1] Implement the bounded US1 contract in `scripts/ci_evidence/evaluate_pilot.py`; follow the plan ownership and authority exclusions.
- [ ] T006 [US1-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/221-protected-ci-pilot-measures-real-landing/artifacts/us1-evidence.md`; future Operator qualification remains post-return.

## Phase 2: User Story 2 - A protected activation and rollback change can be reviewed without executing it

- [ ] T007 [US2-S1] Add a failing test in `tests/test_221_activation_patch.py` for scenario 1: an inert hash-bound patch consumes accepted 219-US4 selection and independently proves the exact routine-plus-live and targeted PR/merge-group envelope, policy-bound deselections and fallback to all extended work on ambiguous identity or routing. Prove exact event checkout/base/head availability, default routine inclusion for new tests and refusal of post-filtered or foreign inventories. Both push branches retain full serial verification; no live file or rule changes.
- [ ] T008 [US2-S2] Add a failing test in `tests/test_221_activation_patch.py` for scenario 2: the change is not execution-authorized, drift refuses and the current serial gate remains the retained configuration.
- [ ] T009 [US2-S3] Add a failing test in `tests/test_221_activation_patch.py` for scenario 3: test cannot report success from skipped/cancelled/missing work, all four workers finish before aggregation, and no PR cancellation rule can cancel a current merge-group run.
- [ ] T010 [US2-S4] Add a failing test in `tests/test_221_activation_patch.py` for scenario 4: the exact prior protected serial workflow and its policy assertions are restored without changing required context, merge queue, local gate or publication workflows.
- [ ] T011 [US2-S1] Implement the bounded US2 contract in `scripts/ci_evidence/prepare_activation.py`, `docs/ci/activation-template.yml`, `docs/ci/activation-policy.md`; follow the plan ownership and authority exclusions.
- [ ] T012 [US2-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/221-protected-ci-pilot-measures-real-landing/artifacts/us2-evidence.md`; future Operator qualification remains post-return.

## Phase 3: User Story 3 - The pilot has bounded authority and a failure containment procedure

- [ ] T013 [US3-S1] Add a failing test in `tests/test_221_pilot_protocol.py` for scenario 1: exact target, base/candidate/rollback hashes, cohort, protection snapshot, observation limit and expiry are required; missing or stale approval refuses.
- [ ] T014 [US3-S2] Add a failing test in `tests/test_221_pilot_protocol.py` for scenario 2: the combined failure is detected and a PR-head result cannot substitute for merge-group evidence.
- [ ] T015 [US3-S3] Add a failing test in `tests/test_221_pilot_protocol.py` for scenario 3: the protocol stops new pilot admission, preserves all evidence and requires a normal protected rollback; it never bypasses or re-enqueues unchanged failed work automatically.
- [ ] T016 [US3-S4] Add a failing test in `tests/test_221_pilot_protocol.py` for scenario 4: unmet thresholds or missing evidence end the pilot with HOLD and restoration required; a complete passing packet requests an explicit keep-active decision without promoting, tagging or publishing.
- [ ] T017 [US3-S1] Implement the bounded US3 contract in `docs/ci/pilot-runbook.md`, `scripts/ci_evidence/pilot_preflight.py`; follow the plan ownership and authority exclusions.
- [ ] T018 [US3-S4] Run focused controls and the complete declared handoff gate, review failures and diff size, and write exact bounded evidence to `specs/221-protected-ci-pilot-measures-real-landing/artifacts/us3-evidence.md`; future Operator qualification remains post-return.

# Tasks: Progress rules and uncertainty clock

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Progress evidence stays bounded and honest

- [ ] T001 [US1-S1] Add real124 journal/cursor consumer cases in `tests/test_207_us1_projection.py` for all six evidence kinds and exact source provenance.
- [ ] T002 [US1-S2] [US1-S3] Cover heartbeat/output without progress, stale/wrong-target/generation events and duplicate/reordered delivery without counter resets.
- [ ] T003 [US1-S4] Add maximum-state/byte/operation bounds, retention gaps, unknown schema and raw-secret/reasoning exclusion controls.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement `factory/supervision/progress_models.py` and `factory/supervision/progress_projection.py`; add only closed structural classifications to `factory/events/codex.py` and `factory/events/claude.py`.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run projection/capture checks and full handoff gates; retain compact proof in `specs/207-progress-evidence-distinguishes-loops-from-legitimate-waits/artifacts/us1-projection.md`.

## Phase 2: User Story 2 - Known loops and failures are recognized with counterexamples

- [ ] T006 [US2-S1] Add versioned no-op, completed-result and answered-factual-question loop fixtures (including changed-source and missing-delivery controls) in `tests/fixtures/operator_progress/rules/` and exercise them through the real projection in `tests/test_207_us2_detection.py`; label synthetic provenance.
- [ ] T007 [US2-S2] Add authoritative unexpected-exit/impossible-wait cases and normal-stop, never-started, provider-outage and lost-acknowledgement controls.
- [ ] T008 [US2-S3] Cover quiet reasoning, long tests/CI, expected repetition, provider backoff, pending decisions/dependencies and incomplete source coverage.
- [ ] T009 [US2-S4] Assert one changed assessment, zero unchanged interpretation/alert work and no reset from output, partial progress or renamed symptoms.
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Implement versioned evidence predicates and bounded cause/incident output in `factory/supervision/progress_rules.py`, without control effects.
- [ ] T011 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run the corpus and full handoff gates; retain compact positive/negative proof in `specs/207-progress-evidence-distinguishes-loops-from-legitimate-waits/artifacts/us2-rules.md`.

## Phase 3: User Story 3 - Quiet uncertainty asks at the shared operation limit

- [ ] T012 [US3-S1] [US3-S2] Add real common-parser/clock cases in `tests/test_207_us3_uncertainty.py` for30-minute operation deadline,600-second default, nondefault value and invalid/boolean config.
- [ ] T013 [US3-S3] Cover host restart, provider switch, heartbeat, file rotation, clock skew and unusable inner deadline without interval reset.
- [ ] T014 [US3-S4] Cover duplicate due delivery, operation-timeout race, trusted resolution and unchanged post-alert checks without termination.
- [ ] T015 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Implement `factory/supervision/uncertainty.py`; add the common field to `factory/verify/factory_yaml.py` and `factory/verify/models.py`, exposing its effective value/source through `factory/supervision/readiness_checks.py` and `factory/supervision/readiness_receipt.py`.
- [ ] T016 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Run focused parser/time-skipping tests and full handoff gates; retain compact proof in `specs/207-progress-evidence-distinguishes-loops-from-legitimate-waits/artifacts/us3-clock.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

# Tasks: Combined qualification and pilot evaluation

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 2 - Known failure cases are proved through actual release boundaries

- [ ] T001 [US2-S1] Define candidate/caller-bound result fixtures and missing/unsupported/conflicting-case refusals in `tests/test_199_us2_matrix.py` and unique `tests/fixtures/operator_qualification/matrix/` files.
- [ ] T002 [US2-S2] Exercise actual qualified event/detector/supervisor callers for loop, completed-process polling, long quiet work and incomplete telemetry with fake providers; label synthetic versus source-derived cases.
- [ ] T003 [US2-S3] Exercise actual hold/action consumers for memory-plus-provider, review-plus-deadline, recovery-plus-resume and explicit-stop races; inspect physical effects, preservation, route and exact decision identity.
- [ ] T004 [US2-S4] Add independent negative controls that break one observable detector, approval, fence or quality outcome at a time and prove the evaluator holds despite favorable metrics.
- [ ] T005 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Implement the fixed catalogue and result checker in `factory/operator_qualification/catalogue.py` and `factory/operator_qualification/matrix.py`; name actual landed APIs and retain prerequisite tests instead of duplicating feature mechanisms.
- [ ] T006 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run the matrix and complete handoff gates; retain compact attributable proof in `specs/199-the-operator-release-proves-less-waste-with-the-same-quality/artifacts/us2-matrix.md`.

## Phase 2: User Story 3 - Pilot and client evidence determines an honest go or hold result

- [ ] T007 [US3-S1] Add frozen-cohort, complete-outcome, repeated-case, duplicate-delivery, conflicting classification and unclassified-interruption cases in `tests/test_199_us3_evaluation.py`.
- [ ] T008 [US3-S2] Cover required decisions, timing and holds so suppressed/missed decisions cannot improve the result; add immutable failed-packet successor cases.
- [ ] T009 [US3-S3] Add both official-client/version/host matrices and ordinary phone/desktop page evidence cases under `tests/fixtures/operator_qualification/pilot/`; reject help output, fake-protocol results and wrong-candidate proof as live qualification.
- [ ] T010 [US3-S4] Add candidate-bound gate/independent approval/merge-group/release/required-human-evidence and preservation/route negative controls; retain all190 private-pilot behavior unchanged.
- [ ] T011 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Implement pure deterministic evaluation in `factory/operator_qualification/evaluate.py` with stable PASSED/HELD reasons, coverage and no runtime or release effects.
- [ ] T012 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Run focused qualification tests and full handoff gates; retain compact proof plus the later authorized live-pilot checklist in `specs/199-the-operator-release-proves-less-waste-with-the-same-quality/artifacts/us3-evaluation.md`; do not fabricate or execute that pilot.

## Phase 3: User Story 4 - One installed command renders a reviewable immutable packet

- [ ] T013 [US4-S1] Add real CLI JSON/Markdown agreement and forbidden-effect tests in `tests/test_199_us4_command.py`.
- [ ] T014 [US4-S2] Cover exact duplicate output, conflicting output, crash boundaries and owned-temp cleanup without overwriting source evidence.
- [ ] T015 [US4-S3] Cover malformed/oversized JSON, traversal/symlink escape, devices, control characters, secret-bearing errors and input command text without execution.
- [ ] T016 [US4-S4] Exercise built-wheel and rebuilt-sdist installations outside the checkout with complete and held packet fixtures and no live services.
- [ ] T017 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Implement `factory/operator_qualification/report.py` and `factory/cli/nouns/qualification.py`; document bounds, held exits, provenance limits and evidence-versus-authority in `docs/cli/qualification.md`.
- [ ] T018 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Run installed-command/accounting regression tests and full handoff gates; retain exact compact reports in `specs/199-the-operator-release-proves-less-waste-with-the-same-quality/artifacts/us4-command.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

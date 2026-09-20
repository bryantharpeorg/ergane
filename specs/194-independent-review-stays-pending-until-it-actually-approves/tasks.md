# Tasks: Pending review in all factory callers

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 3 - A normal attempt waits for review without rebuilding or blocking unrelated work

- [ ] T001 [US3-S1] Add actual interpreter outage/no-builder-retry/no-landing cases in `tests/test_194_us3_pending_workflow.py`.
- [ ] T002 [US3-S2] Exercise deterministic time through the fifteen-minute boundary, duplicate outage, restart, held decision and provider recovery without reply; prove no fresh quiet window.
- [ ] T003 [US3-S3] Exercise capacity one with an independent node, all nodes waiting, simultaneous review resumption and current subscription-owner limits; assert no busy loop or broad pause.
- [ ] T004 [US3-S4] Add same-candidate recovery to actual PASS, retained gate reuse and standing-finding rework controls.
- [ ] T005 [US3-S5] Add stale/duplicate/wrong-target/late outcome and revoked-authority cases with no competing scorer or unauthorized landing; distinguish explicit batch stop (safe scorer stop/preservation) from deadline drain (admitted review continuation, existing reply requirement).
- [ ] T006 [US3-S1] [US3-S2] [US3-S4] Wire the new-policy continuation through actual `_verify`, `_judge`, `_score` and `_run_node` in `factory/workgraph/workflow.py`; use one transport owner and 196's canonical hold interface.
- [ ] T007 [US3-S1] [US3-S3] [US3-S5] Add the nonterminal pending-review state in `factory/workgraph/models.py`, scheduler wake/admission and completed-producer teardown handling in `factory/workgraph/workflow.py`; preserve actual execution capacity and existing fences.
- [ ] T008 [US3-S1] [US3-S2] [US3-S4] [US3-S5] Carry single-delivery and binding fields through `factory/activities/verify_activities.py`; reuse the already registered verification activity names, preserving 195 readiness receipts and recorded identity.
- [ ] T009 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] Run actual workflow, worker-registration, ownership and replay tests plus all handoff gates; retain exact state/call/capacity evidence in `specs/194-independent-review-stays-pending-until-it-actually-approves/artifacts/us3-workflow.md`.

## Phase 2: User Story 4 - External completion and landing recovery obey the same review lifecycle

- [ ] T010 [US4-S1] Add actual external-completion outage/resume cases in `tests/test_194_us4_other_callers.py`, proving unchanged human provenance and no duplicate implementation record.
- [ ] T011 [US4-S2] Add landing-recovery pending/resume cases proving no extra builder, recovery count, queue insertion or premature failure.
- [ ] T012 [US4-S3] [US4-S4] Cover actual verdict, invalidated evidence, deterministic failure, restart, cancellation and uncertain cleanup through both callers.
- [ ] T013 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Integrate the shared continuation into `_apply_external_completion_if_present`, `_recovery_attempt` and `_run_recovery` in `factory/workgraph/workflow.py`; preserve one history update and completed-key teardown before long waits.
- [ ] T014 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Run actual caller/landing/ownership tests and all handoff gates; record exact counter/provenance/preservation evidence in `specs/194-independent-review-stays-pending-until-it-actually-approves/artifacts/us4-callers.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

# Tasks: Recovery integration and activation

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 7 - Integrated recovery obeys the same policy through restart and release

- [ ] T001 [US7-S1] Add actual joined workflows/owners in `tests/test_196_us7_integration.py` for both roles and loop/crash/wedge, including fake typed review consumer without depending on194.
- [ ] T002 [US7-S2] Exercise memory/provider, recovery/fresh-approval, review/deadline and stop/replacement races with current authority, independent holds and consumed grants.
- [ ] T003 [US7-S3] [US7-S4] Cover old/new replay, disable-new-automation rollback and exact-candidate negative-evidence/quality obligations.
- [ ] T004 [US7-S1] [US7-S2] [US7-S3] Implement `factory/activities/recovery_activities.py`; register consumers in `factory/supervision/host_workflow.py`, `factory/supervision/admission.py`, `factory/supervision/continuation.py` and `factory/worker.py` using current typed effect/hold interfaces.
- [ ] T005 [US7-S1] [US7-S2] [US7-S3] [US7-S4] Reconcile batch/operator status, `docs/cli/operator.md`, `docs/agents/workflow.md` and `docs/agents/capabilities.md` with actual supported recovery/decision authority; retain frozen builder/judge and publication boundaries.
- [ ] T006 [US7-S1] [US7-S2] [US7-S3] [US7-S4] Run integrated/replay checks and full handoff gates; retain compact proof and199 qualification references in `specs/196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome/artifacts/us7-integration.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

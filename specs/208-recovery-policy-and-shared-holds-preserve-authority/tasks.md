# Tasks: Recovery policy and shared holds

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Deterministic recovery policy preserves cause history and authority

- [ ] T001 [US1-S1] Add initially failing deterministic authority/action tests in `tests/test_208_us1_policy.py`, including reserved service/install/credential/product/discard requests and malformed proposals.
- [ ] T002 [US1-S2] [US1-S3] Cover two failed actions per proven cause, renamed symptoms, distinct-cause history, provider/run/batch changes and exact blocked-step completion.
- [ ] T003 [US1-S4] Cover confirmed non-start, unknown effect, successful restart still observing, failed remedy and repeated failure evidence without duplicate charge.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement `factory/supervision/recovery_models.py`, `factory/supervision/recovery_policy.py` and `factory/supervision/recovery_store.py` with bounded immutable evidence and stable approved-work identity.
- [ ] T005 [US1-S1] Apply the exact reviewed prospective IV/VI wording to `.specify/memory/constitution.md` and append a new entry to `docs/decisions.md`, preserving prior entries byte-for-byte and all unrelated standards.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run policy/history/standards checks and full handoff gates; retain compact proof in `specs/208-recovery-policy-and-shared-holds-preserve-authority/artifacts/us1-policy.md`.

## Phase 2: User Story 2 - New hold policies preserve work and settle one exact decision

- [ ] T007 [US2-S1] Add actual guarded-store/workflow hold cases in `tests/test_208_us2_holds.py` for exact consumer identity, offered actions and persistence before delivery.
- [ ] T008 [US2-S2] Cover undelivered/prolonged new-policy holds and legacy expiry/default replay, including continue-as-new state.
- [ ] T009 [US2-S3] [US2-S4] Cover competing/stale/wrong-target replies, lost settlement acknowledgement, explicit stop, deadline drain, fresh approval and independent holds.
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Implement `factory/escalation/holds.py`; extend `factory/escalation/workflow.py`, `factory/escalation/client.py`, `factory/verify/models.py`, `factory/verify/store.py` and `factory/activities/notify_activities.py` additively without coercing new choices through old enums.
- [ ] T011 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run actual store/workflow/legacy replay and full handoff gates; retain compact proof in `specs/208-recovery-policy-and-shared-holds-preserve-authority/artifacts/us2-holds.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

# Tasks: Provider switching and outage continuity

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 2 - One fenced switch restores the same authorized work

- [ ] T001 [US2-S1] Add real192 owner/162 journal failover cases in `tests/test_197_us2_switch.py`, counting physical native launches and exact restored context.
- [ ] T002 [US2-S2] Cover unproved stop, prior successful effect with lost acknowledgement, unknown new launch and owner restart without competing execution.
- [ ] T003 [US2-S3] [US2-S4] Assert preserved holds/counts/grants/authority, refused builder/judge routes, sticky fallback and explicit/new-session re-selection.
- [ ] T004 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Implement `factory/operator/provider_transition.py` and its `factory/operator/session_owner.py` binding through existing journal/brief/receipt services.
- [ ] T005 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run actual transition/owner and full handoff gates; retain compact crash/fence proof in `specs/197-an-operator-session-survives-a-subscription-outage-without-paid-fallback/artifacts/us2-switch.md`.

## Phase 2: User Story 3 - All-provider outage stays quiet and resumes only current authority

- [ ] T006 [US3-S1] Add actual host/time-skipping cases in `tests/test_197_us3_outage.py` for many unchanged checks, one logical notice and zero model probes.
- [ ] T007 [US3-S2] Cover confirmed recovery and explicit retry eligibility with current authority, old-execution fence and detached authorized task.
- [ ] T008 [US3-S3] Exercise actual memory pause plus generic review/recovery blocked reasons, explicit stop and deadline admission controls without implicit reply.
- [ ] T009 [US3-S4] Cover restart, alternating status, stale reset, duplicate transition delivery and bounded per-provider backoff.
- [ ] T010 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Implement `factory/activities/operator_provider_activities.py`, durable availability integration in `factory/supervision/host_workflow.py` and actual `factory/worker.py` registration/timeouts.
- [ ] T011 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Run host/replay/outage and full handoff gates; retain compact proof in `specs/197-an-operator-session-survives-a-subscription-outage-without-paid-fallback/artifacts/us3-outage.md`.

## Phase 3: User Story 4 - Installed controls expose provider state and actual outcomes

- [ ] T012 [US4-S1] Add real CLI/shared-LAN projection tests in `tests/test_197_us4_controls.py`, proving accurate provider/age/hold/outcome and no effects on read.
- [ ] T013 [US4-S2] Cover explicit switch identity/revision/idempotency, refused factory roles and uncertain versus confirmed outcome.
- [ ] T014 [US4-S3] [US4-S4] Add legacy config/history, unsupported native version, protected-profile and built-wheel/rebuilt-sdist cases; distinguish fake proof from required later account/runtime qualification.
- [ ] T015 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Extend `factory/cli/nouns/operator.py` and shared status projection; document actual policy/bindings in `docs/cli/operator.md` and `docs/agents/capabilities.md`.
- [ ] T016 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Run installed controls and full handoff gates; retain compact proof and later real-client checklist in `specs/197-an-operator-session-survives-a-subscription-outage-without-paid-fallback/artifacts/us4-controls.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

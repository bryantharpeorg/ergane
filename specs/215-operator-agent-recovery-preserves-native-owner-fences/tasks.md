# Tasks: Preserved Operator-agent recovery

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Operator-agent recovery uses the actual native owner

- [ ] T001 [US1-S1] Add actual192 native-owner recovery cases in `tests/test_215_us1_operator_recovery.py` for both qualified provider fixtures.
- [ ] T002 [US1-S2] Cover detached authorized work, exact PID/start/session generation and refusal to control unrelated native clients.
- [ ] T003 [US1-S3] [US1-S4] Exercise197 transition races, memory/other holds, uncertain effects, child preservation and blocked-step accounting without restart-as-reset.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement `factory/operator/recovery.py` and the existing `factory/operator/session_owner.py` binding through shared journal/policy, without changing factory workflow files owned by 210-US1.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run actual owner/pause/provider checks and full handoff gates; retain compact proof in `specs/215-operator-agent-recovery-preserves-native-owner-fences/artifacts/us1-operator.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

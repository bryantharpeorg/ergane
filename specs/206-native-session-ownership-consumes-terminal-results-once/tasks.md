# Tasks: Native owner and terminal results

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - The host owns the native session independently of its terminal

- [ ] T001 [US1-S1] Add real owner/disposable-PTY launch tests in `tests/test_206_us1_owner.py`, including intent-before-spawn and duplicate registration.
- [ ] T002 [US1-S2] [US1-S3] Exercise detached authorized work, continuous PTY drain, reconnect, input-writer contention, bounded queues, uncertain input acknowledgement and native redraw without replaying keystrokes.
- [ ] T003 [US1-S4] [US1-S5] Cover owner/host restart, reused PID/start token, unknown old execution, scoped stop, preserved artifacts and unaffected unrelated processes.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Implement `factory/operator/session_models.py`, `factory/operator/session_owner.py`, `factory/operator/transport.py` and `factory/operator/providers/__init__.py`; accept explicit scope objects so this slice does not depend on unlandedUS2 configuration code.
- [ ] T005 [US1-S1] [US1-S3] [US1-S4] [US1-S5] Add `factory/cli/nouns/operator.py` and register the host service/activity boundary through `factory/supervision/host_workflow.py`, `factory/supervision/action_journal.py` and `factory/worker.py`; preserve one scheduler and actual effect receipts.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Run owner/transport/workflow tests and full handoff gates; retain compact process-fence proof in `specs/206-native-session-ownership-consumes-terminal-results-once/artifacts/us1-owner.md`.

## Phase 2: User Story 2 - An owned completed operation is consumed once

- [ ] T007 [US2-S1] Add initially failing actual owned-session continuation cases in `tests/test_206_us2_terminal_once.py`, counting physical waits and accepted continuations.
- [ ] T008 [US2-S2] Cover duplicate terminal delivery, reused handle/generation and crash after continuation success before receipt persistence.
- [ ] T009 [US2-S3] [US2-S4] Cover lost terminal notification reconciled from actual owner state, retained failure/timeout evidence and native item without control capability; preserve the correct outer-adapter wait fixture.
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Implement `factory/supervision/operation_results.py`, additive consumption receipts in `factory/supervision/action_journal.py`, and the actual192 `factory/operator/session_owner.py` continuation binding.
- [ ] T011 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run focused owner/adapter tests and full handoff gates; retain compact proof in `specs/206-native-session-ownership-consumes-terminal-results-once/artifacts/us2-terminal-once.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

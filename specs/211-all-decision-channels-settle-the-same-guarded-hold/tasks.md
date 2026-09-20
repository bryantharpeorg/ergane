# Tasks: Guarded decisions across channels

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Telegram, CLI and LAN show one actionable question and its outcome

- [ ] T001 [US1-S1] Add actual brief/bridge tests in `tests/test_211_us1_decisions.py` with fake Telegram and exact preserved-work/evidence/choice references.
- [ ] T002 [US1-S2] Cover unchanged quiet holds, failed-delivery retry, material urgency change and one logical decision identity.
- [ ] T003 [US1-S3] [US1-S4] Cover duplicate/lost-ack replies and outcomes, callback size, authenticated sender, stale/wrong-target generation and unoffered actions through real guarded service.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Extend `factory/notify/service.py`, `factory/notify/messages.py`, `factory/cli/nouns/answer.py`, `factory/cli/nouns/escalations.py` and `factory/operator_web/server.py` to use 208-US2's shared decision contract; channel code never executes recovery itself.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run actual bridge/CLI/LAN/legacy message checks and full handoff gates; retain compact proof in `specs/211-all-decision-channels-settle-the-same-guarded-hold/artifacts/us1-decisions.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

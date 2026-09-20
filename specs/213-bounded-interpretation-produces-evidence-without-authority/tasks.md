# Tasks: Bounded evidence interpretation

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Bounded interpretation produces evidence without granting authority

- [ ] T001 [US1-S1] Add actual owned delegate/activity cases in `tests/test_213_us1_interpretation.py`, verifying source/role/request attribution, read-only scope and no effect authority.
- [ ] T002 [US1-S2] Cover unchanged evidence, duplicate delivery, lost launch/result acknowledgement and actual child reconciliation without another turn.
- [ ] T003 [US1-S3] Cover malformed/oversized output, unavailable/stale/conflicting citations, unsupported effects and the input/output/time bounds.
- [ ] T004 [US1-S4] Cover memory/provider holds, stop, unrelated owner, cleanup uncertainty and builder/judge/paid-route refusal through192/208/212's real runner, hold and eligibility boundaries;196-US7 later proves composition with197's outage owner.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement `factory/supervision/interpretation.py` and `factory/activities/operator_interpretation.py` over192's owned read-only child API,212's role-qualified provider and162's stable effect journal;196-US7 owns worker/host registration.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run actual runner/activity/authority checks and full handoff gates; retain compact proof in `specs/213-bounded-interpretation-produces-evidence-without-authority/artifacts/us1-interpretation.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

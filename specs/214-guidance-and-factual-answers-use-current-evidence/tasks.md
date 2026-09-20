# Tasks: Guidance grants and factual answers

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - One extra coding attempt carries genuinely new failure guidance

- [ ] T001 [US1-S1] Add real ladder→assembled prompt→builder launch cases in `tests/test_214_us1_guidance.py`, verifying one new coding attempt and no forged human reply.
- [ ] T002 [US1-S2] Cover repeated/paraphrased guidance, stale/wrong-target failure, unsupported factual claims, changed acceptance and missing relevance/novelty proof.
- [ ] T003 [US1-S3] [US1-S4] Cover consumed credit across new run/batch/provider identities, extra later context, hold/revocation and unknown physical launch.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement `factory/supervision/guidance_grant.py`, typed grant input in `factory/verify/ladder.py`, records/caller integration in `factory/workgraph/models.py` and `factory/workgraph/workflow.py`, and actual guidance inclusion in `factory/workgraph/prompt.py`.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run ladder/prompt/history/launch checks and full handoff gates; retain compact proof in `specs/214-guidance-and-factual-answers-use-current-evidence/artifacts/us1-guidance.md`.

## Phase 2: User Story 2 - Clear factual questions are answered without interrupting the human

- [ ] T006 [US2-S1] Add actual marker→record→interpretation→settlement→next-prompt cases in `tests/test_214_us2_factual_answers.py`, proving current citations, no initial human page and explicit agent provenance.
- [ ] T007 [US2-S2] Cover conflicting/stale/missing evidence, invented facts, product choices, increased authority and prompt injection, with the exact unresolved human fallback.
- [ ] T008 [US2-S3] Cover duplicate/lost-ack settlement, competing human reply, wrong target, fresh mandate, stop and host restart without another physical attempt.
- [ ] T009 [US2-S4] Cover repeated unchanged answered questions through193's qualified rule and 210-US1 recovery, two-failure hold, changed questions/sources, missing delivery proof and true blocked-step completion.
- [ ] T010 [US2-S5] Cover actual new-policy affected-work parking/capacity, independent holds, existing pending/ferried questions, old pause/eight-hour expiry replay and exhausted-ladder/grant accounting.
- [ ] T011 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] Implement `factory/supervision/factual_answers.py`; extend `factory/escalation/question.py`, `factory/verify/models.py`, `factory/verify/store.py` and `factory/activities/notify_activities.py` with versioned pre-delivery persistence, guarded factual settlement and distinct answer origin.
- [ ] T012 [US2-S1] [US2-S3] [US2-S4] [US2-S5] Integrate actual next-attempt accounting, recurrence handoff and labelled factual evidence in `factory/workgraph/models.py`, `factory/workgraph/workflow.py` and `factory/workgraph/prompt.py`, preserving human replies, frozen routes and gates.
- [ ] T013 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] Run actual question/ladder/prompt/recovery/replay and full handoff checks; retain compact proof in `specs/214-guidance-and-factual-answers-use-current-evidence/artifacts/us2-factual-answers.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

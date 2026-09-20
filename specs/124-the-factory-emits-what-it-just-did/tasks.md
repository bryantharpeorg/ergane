# Tasks: Workflow events and isolated webhooks

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 4 - Actual factory transitions reach the live journal before completion

- [ ] T001 [US4-S1] Add real workflow lifecycle cases in `tests/test_124_us4_workflow_events.py`, comparing emitted events with independent status/launch/verification/landing facts before epic termination.
- [ ] T002 [US4-S2] Cover early refusal, cancellation, replay, redelivery, worker restart and actual physical-start versus dispatch distinction.
- [ ] T003 [US4-S3] [US4-S4] Cover journal failure/overflow, bounded flush shutdown, all live/export flag combinations and old-history replay; exercise supervisor cursor-gap reconciliation without model calls.
- [ ] T004 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Implement bounded deterministic buffering in `factory/events/workflow_capture.py` and the owning `factory/workgraph/workflow.py` calls; add idempotent `factory/activities/event_activities.py` storage activity.
- [ ] T005 [US4-S3] [US4-S4] Register new activities in `factory/worker.py` and integrate wake hints/cursors in `factory/supervision/watch.py`; preserve authoritative reconciliation and legacy bundle output.
- [ ] T006 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Run focused replay/workflow/bundle tests and full handoff gates; retain compact proof in `specs/124-the-factory-emits-what-it-just-did/artifacts/us4-workflow.md`.

## Phase 2: User Story 3 - A declared webhook receives events without controlling the attempt

- [ ] T007 [US3-S1] Add actual delivery activity/temporary HTTP endpoint cases in `tests/test_124_us3_webhooks.py`, matching stable event/listener identity and absent-registry zero traffic.
- [ ] T008 [US3-S2] Cover lost acknowledgements, restart, duplicate physical delivery, bounded retry/exhaustion and continued delivery of later events.
- [ ] T009 [US3-S3] Run blocked/flooding peers alongside an actual disposable attempt and heartbeat; prove bounded concurrency/bytes/backlog, no attempt/rung loss and isolated listener failures.
- [ ] T010 [US3-S4] [US3-S5] Cover fake permission/PASS responses, credential-bearing endpoints/errors, registry revisions, secret rotation, command-field refusal and explicit replay versus read/status behavior.
- [ ] T011 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Implement `factory/events/webhook.py` and `factory/events/delivery.py` using the existing journal schema and one durable retry owner; add delivery activity to `factory/activities/event_activities.py`.
- [ ] T012 [US3-S1] [US3-S3] [US3-S5] Integrate the bounded events poller in `factory/worker.py`, host delivery wakeups in `factory/supervision/host_workflow.py`, and receipts/status/explicit replay in `factory/cli/nouns/events.py` and `docs/cli/events.md`.
- [ ] T013 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] Run focused delivery/config/installed-CLI and full handoff gates; retain compact isolation, latency and replay evidence in `specs/124-the-factory-emits-what-it-just-did/artifacts/us3-webhooks.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

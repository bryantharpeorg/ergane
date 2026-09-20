# Tasks: Review controls and final activation

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Operator controls and new-policy activation preserve the hold

- [ ] T001 [US1-S1] Add actual status/attestation text and JSON readback cases in `tests/test_216_us1_review_controls.py`, with exact pending decision and no read mutations.
- [ ] T002 [US1-S2] Add valid, duplicate, wrong-target, stale-generation, ordinary-epic-resume and D40 fresh-batch-approval cases through 196's real guarded reply integration; include hold rebinding, closed-epic continuation, crash/ack loss, `keep_held`, late PASS and unchanged-input evidence, with external channels faked.
- [ ] T003 [US1-S3] [US1-S4] Add new-dispatch strict policy, old-history replay, worker mismatch, rollback and delivery-failure controls across both backends and all three callers.
- [ ] T004 [US1-S3] Add the common manifest review fields in `factory/verify/factory_yaml.py` and `factory/verify/models.py`; validate defaults, malformed input and declared gate validity without a switch that silently disables required review.
- [ ] T005 [US1-S1] [US1-S2] Extend existing query/status and reply-facing code in `factory/cli/nouns/build.py`, `factory/cli/nouns/attestation.py`, `factory/attestation/archive.py` and the workflow's shared status types; preserve default formats and one canonical decision service.
- [ ] T006 [US1-S2] [US1-S3] [US1-S4] Complete versioned activation and reply handling in `factory/workgraph/workflow.py`, with any required new evidence-activity registration in `factory/worker.py` and new policy snapshots in both build and `factory/activities/roadmap_activities.py` dispatch paths; require 195/196 capabilities and preserve historical payload absence.
- [ ] T007 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Document operator behavior in `docs/cli/build.md` and `docs/pending-review.md`, including fifteen-minute pause, unchanged-input reuse, exact replies and worker upgrade order.
- [ ] T008 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run CLI/parser/decision/interpreter/replay suites and all handoff gates; capture exact combined-policy evidence in `specs/216-review-controls-and-activation-preserve-retained-holds/artifacts/us1-controls.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

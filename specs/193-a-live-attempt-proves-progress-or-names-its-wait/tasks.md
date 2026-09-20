# Tasks: Live progress consumers

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 5 - Both agent roles expose actionable evidence through real consumers

- [ ] T001 [US5-S1] Add actual factory and interactive operator-agent lifecycle→watch integration cases in `tests/test_193_us5_consumers.py`, using owned disposable processes and fake native providers.
- [ ] T002 [US5-S2] Cover detector/storage failures and malicious source evidence while asserting heartbeat, salvage, gates and unrelated work stay intact.
- [ ] T003 [US5-S3] [US5-S4] Assert CLI/LAN projection agreement, typed authority-free handoff, explicit unsupported capabilities and old/new workflow replay behavior.
- [ ] T004 [US5-S1] [US5-S2] [US5-S3] [US5-S4] Add `factory/activities/progress_activities.py`; wire `factory/supervision/watch.py`, `factory/supervision/host_workflow.py` and `factory/worker.py` to persist changed assessments and clock state with bounded activity calls.
- [ ] T005 [US5-S1] [US5-S2] [US5-S3] [US5-S4] Integrate actual `factory/workgraph/adapter.py`, `factory/workgraph/workflow.py` and `factory/operator/session_owner.py` observation callbacks plus existing batch/status/LAN projections; preserve each owner's control boundary.
- [ ] T006 [US5-S1] [US5-S2] [US5-S3] [US5-S4] Run actual consumer/replay/status checks and full handoff gates; retain compact proof and supported-client qualification requirements in `specs/193-a-live-attempt-proves-progress-or-names-its-wait/artifacts/us5-consumers.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

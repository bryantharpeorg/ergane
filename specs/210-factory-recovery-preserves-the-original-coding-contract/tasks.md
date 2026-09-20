# Tasks: Preserved factory-agent recovery

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Factory-agent recovery preserves work and the original coding contract

- [ ] T001 [US1-S1] Add actual workflow/activity/adapter/worktree cases in `tests/test_210_us1_factory_recovery.py`, proving physical invocation lineage, frozen route/deadline and tracked/untracked preservation.
- [ ] T002 [US1-S2] Cover failed salvage, uncertain old stop, lost launch acknowledgement and no competing process/cleanup.
- [ ] T003 [US1-S3] [US1-S4] Cover recurrent cause, remedy failure, confirmed temporary non-start, one300-second startup clock and once-only charging.
- [ ] T004 [US1-S5] Exercise unrelated eligible work, explicit stop racing replacement and admitted-only deadline drain at actual workflow callers.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Implement `factory/supervision/factory_recovery.py` and versioned handoff in `factory/workgraph/workflow.py`, `factory/workgraph/models.py`, `factory/workgraph/adapter.py` and `factory/activities/agent_activities.py`; extend `factory/workgraph/worktree.py` only where preservation evidence requires it.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Run recovery/worktree/usage/workflow checks and full handoff gates; retain compact preservation/fence proof in `specs/210-factory-recovery-preserves-the-original-coding-contract/artifacts/us1-factory.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

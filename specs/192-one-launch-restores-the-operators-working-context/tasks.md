# Tasks: Native bindings, memory pause and delegation

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 4 - Codex launches with current context and exact native identity

- [ ] T001 [US4-S1] Add actual binding/brief fixtures in `tests/test_192_us4_codex.py`, including fresh versus unavailable factory facts and untrusted remembered text.
- [ ] T002 [US4-S2] Cover native start/exact resume identity, project/host mismatch, no global-last selection and no app-server takeover of another TUI.
- [ ] T003 [US4-S3] Cover public user/assistant messages, intermediate visible messages, hook/transcript deduplication, compaction, delayed flush, interruption and rotation with bounded parser work.
- [ ] T004 [US4-S4] Cover unknown transcript/hook version, untrusted hooks, failed native control and paused input; never bypass hook trust or mutate shared login.
- [ ] T005 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Implement `factory/operator/providers/codex.py`, `factory/operator/codex_history.py` and `factory/operator/hooks/codex.py` against 206-US1's fixed provider protocol, without shared-module writes that race US5.
- [ ] T006 [US4-S1] [US4-S2] [US4-S3] [US4-S4] Run Codex binding/capture and full handoff gates; retain compact fixture proof and real-version qualification matrix in `specs/192-one-launch-restores-the-operators-working-context/artifacts/us4-codex.md`.

## Phase 2: User Story 5 - Claude provides the same contract through its actual native binding

- [ ] T007 [US5-S1] Add actual native Claude binding cases in `tests/test_192_us5_claude.py`, keeping interactive launch distinct from print-mode protocols.
- [ ] T008 [US5-S2] Cover provider-specific prompt/session ids, delayed transcript flush, duplicate hooks, public message capture and Stop/background-work distinction.
- [ ] T009 [US5-S3] Exercise detach/reattach/owned-stop and preserved artifacts without importing unrelated user hooks.
- [ ] T010 [US5-S4] Cover unsupported settings/history/control version, pending pause, wrong-provider identity and no paid credential substitution.
- [ ] T011 [US5-S1] [US5-S2] [US5-S3] [US5-S4] Implement `factory/operator/providers/claude.py`, `factory/operator/claude_history.py` and `factory/operator/hooks/claude.py` against 206-US1's fixed protocol, without writes to US4's provider files.
- [ ] T012 [US5-S1] [US5-S2] [US5-S3] [US5-S4] Run Claude binding/capture and full handoff gates; retain compact fixture proof and real-version matrix in `specs/192-one-launch-restores-the-operators-working-context/artifacts/us5-claude.md`.

## Phase 3: User Story 6 - Memory failure pauses the work and offers a grounded decision

- [ ] T013 [US6-S1] Add actual memory→owner→report cases in `tests/test_192_us6_memory_pause.py` for distinct current tasks and evidence-based recommendations.
- [ ] T014 [US6-S2] Cover in-flight and delegated work, new prompt/tool refusal, preserved edits and uncertain external effects.
- [ ] T015 [US6-S3] Cover service recovery, restart, reattach and provider replacement without clearing the pause; assert unrelated approved factory work/urgent decisions continue.
- [ ] T016 [US6-S4] Cover exact offered choices, authority/revision checks, once-only replies and scoped reduced-context continuation.
- [ ] T017 [US6-S1] [US6-S2] [US6-S3] [US6-S4] Implement `factory/operator/pause.py`; integrate `factory/operator/session_owner.py`, both provider guard modules, `factory/cli/nouns/operator.py` and `factory/supervision/host_workflow.py`, exposing one typed consumer for196's later decision transport.
- [ ] T018 [US6-S1] [US6-S2] [US6-S3] [US6-S4] Run actual pause/owner/hold cases and full handoff gates; retain compact proof in `specs/192-one-launch-restores-the-operators-working-context/artifacts/us6-pause.md`.

## Phase 4: User Story 7 - Delegation carries bounded research authority and returns evidence

- [ ] T019 [US7-S1] Add actual child-task service tests in `tests/test_192_us7_delegation.py` for scoped research/refinement/review and qualified non-production execution.
- [ ] T020 [US7-S2] Cover attributable artifacts, unresolved intent, duplicate completion and crash before result acknowledgement.
- [ ] T021 [US7-S3] Exercise actual read-only/isolated planning boundaries, conflicting edits and refused production/dispatch/publication effects.
- [ ] T022 [US7-S4] Cover parent pause/stop inheritance, detached authorized continuation, child crash and work preservation.
- [ ] T023 [US7-S1] [US7-S2] [US7-S3] [US7-S4] Implement `factory/operator/delegation.py`, `factory/operator/delegate_runner.py` and the existing operator noun/host-service bindings with bounded task/credential concurrency and no factory production grant.
- [ ] T024 [US7-S1] [US7-S2] [US7-S3] [US7-S4] Run actual isolation/delegation and full handoff gates; retain compact proof in `specs/192-one-launch-restores-the-operators-working-context/artifacts/us7-delegation.md`.

## Phase 5: User Story 8 - Installed local and remote clients receive one coherent contract

- [ ] T025 [US8-S1] Add built-wheel/rebuilt-sdist/outside-checkout tests in `tests/test_192_us8_delivery.py`, including settings/authentication/trust collisions and owned teardown.
- [ ] T026 [US8-S2] Exercise explicit fake-SSH host identity, disconnect/reconnect, remote runtime binding, host-key failure and hostile arguments without shell injection or local-path assumptions.
- [ ] T027 [US8-S3] [US8-S4] Cover real capability evidence versus missing bindings, accepted role terminology and the complete replacement of conflicting157-facing memory/delegation guidance.
- [ ] T028 [US8-S1] [US8-S3] [US8-S4] Author `.agents/skills/operator-agent/SKILL.md` and bounded reference/setup payloads plus portable compatibility entry; register in `factory/cli/skills.py` and `pyproject.toml` through existing collision-safe inventory/install paths.
- [ ] T029 [US8-S2] [US8-S3] [US8-S4] Complete remote transport in `factory/operator/transport.py`; document actual commands/bindings and later196/197 integration in `docs/cli/operator.md`, `docs/agents/workflow.md` and `docs/agents/capabilities.md`; preserve immutable historical decisions.
- [ ] T030 [US8-S1] [US8-S2] [US8-S3] [US8-S4] Run packaging/config/remote tests and full handoff gates; retain compact proof and later real-host/client qualification checklist in `specs/192-one-launch-restores-the-operators-working-context/artifacts/us8-delivery.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

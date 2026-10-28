# Tasks: An agent can build what its gates build

## Phase 1: User Story 1 - The dispatch pins the caches the agent boundary will carry

- [ ] T001 [US1-S1] [US1-S3] [US1-S5] Write the failing controls first in `tests/test_261_us1_caches_pinned_at_dispatch.py`: scenario 1's `read_loop_config` result, scenario 3's `script.attempts` read, and scenario 5's legacy-payload decode. Run them on your unchanged base and paste the failing reading into `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us1-evidence.md`.
- [ ] T002 [US1-S1] [US1-S6] Add `load_boundary_caches` beside `load_packet_policy` in `factory/verify/factory_yaml.py`, and `caches` on `ReadLoopConfigResult`, filled in `read_loop_config`'s existing `try` in `factory/activities/roadmap_activities.py`.
- [ ] T003 [US1-S2] [US1-S5] [US1-S6] Add `caches` to `EpicInput` in `factory/workgraph/workflow.py`, and thread it from the roadmap's child `EpicInput` in `factory/roadmap/workflow.py` and from `_start_epic` in `factory/cli/nouns/build.py`.
- [ ] T004 [US1-S3] [US1-S4] [US1-S5] Add `caches` to `AttemptContext` in `factory/workgraph/models.py`, and set `caches=request.caches` in both `AttemptContext` constructions in `factory/workgraph/workflow.py`.
- [ ] T005 [US1-S2] [US1-S4] [US1-S6] Add scenario 2's two dispatch paths, scenario 4's rewritten-manifest retry and scenario 6's no-caches control to `tests/test_261_us1_caches_pinned_at_dispatch.py`.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] Run US1's development set, with every named existing file unedited, and paste the passing run into `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us1-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 2: User Story 2 - The agent boundary mounts the pinned caches as the gate boundary does

- [ ] T007 [US2-S1] [US2-S2] [US2-S5] Write the failing controls first in `tests/test_261_us2_agent_boundary_carries_caches.py`: scenario 1's argv binds, scenario 2's agent-versus-gate reduction, and scenario 5's recording-backend invocation. Run them on your base and paste the failing reading into `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us2-evidence.md`.
- [ ] T008 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] In `factory/workgraph/adapter.py`, add `caches` to `AgentInvocation`, set it from `context.caches` in both `_invocation` constructions, construct `BwrapGateExecutor(caches=invocation.caches)` in `BwrapBackend._build_argv`, and replace the "No declared caches are passed" comment. Change nothing else.
- [ ] T009 [US2-S3] [US2-S4] [US2-S6] Add scenario 3's whole-argv equality, scenario 4's absent-directory case and scenario 6's real launch, under the `BWRAP_PRESENT` skip guard, to `tests/test_261_us2_agent_boundary_carries_caches.py`.
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] Run US2's development set, with every named existing file unedited, and paste the passing run, including scenario 6's PASS or its named skip, into `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us2-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 3: User Story 3 - A toolchain link through /etc/alternatives resolves in both boundaries

- [ ] T011 [US3-S1] [US3-S4] [US3-S5] Write the failing controls first in `tests/test_261_us3_alternatives_resolve.py`: scenario 1's `system_tree_argv` entry, scenario 4's two-boundary agreement, and scenario 5's real `readlink -e /usr/bin/cc` in the gate boundary. Run them on your base and paste the failing reading into `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us3-evidence.md`. On the factory host the gate half prints nothing and exits non-zero.
- [ ] T012 [US3-S1] [US3-S2] [US3-S3] [US3-S4] In `system_tree_argv` in `factory/verify/toolchain.py`, append the one read-only `/etc/alternatives` bind when the supplied root has that directory, behind a named constant, with the docstring paragraph the plan requires.
- [ ] T013 [US3-S2] [US3-S3] [US3-S5] Add scenario 2's per-layout token lists, scenario 3's regular-file case and scenario 5's agent half, under skip guards naming each missing precondition, to `tests/test_261_us3_alternatives_resolve.py`.
- [ ] T014 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] Run US3's development set, with every named existing file unedited, and paste the passing run, including scenario 5's PASS or its named skip, into `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us3-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

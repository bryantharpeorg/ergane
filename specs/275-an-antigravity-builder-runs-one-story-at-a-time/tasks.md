# Tasks: An Antigravity builder runs one story at a time

Each phase is one story's slice. A slice names only the files its own story
writes, because 069's inference reads these slices to find shared files. The
development commands are in `plan.md`, under each story's Refinement Record
entry. Do not run `ergane` at any point (plan trap 13). Nothing here may launch
the real `agy`, a real bus proxy or a real keyring (plan trap 14).

## Phase 1: User Story 1 - A persona can name the Antigravity runner

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] Write the failing tests first, in `tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py`. Run them on your unchanged base, and paste the failure into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us1-evidence.md`.
- [ ] T002 [US1-S1] [US1-S2] [US1-S3] [US1-S4] In `factory/config.py`:
  - add `ANTIGRAVITY_AGENT`, `ANTIGRAVITY_EXECUTABLE`, `ANTIGRAVITY_BUS_PROXY` and `ANTIGRAVITY_EFFORTS` beside `CLAUDE_CODE_EFFORTS`;
  - add the three Antigravity refusals to `_build_persona`;
  - accept `antigravity` in the effort rule, keeping every existing message byte for byte.

  Spell no enforcement word outside a docstring (plan trap 1).
- [ ] T003 [US1-S5] [US1-S6] [US1-S7] [US1-S8] In `factory/workgraph/adapter.py`:
  - add `AntigravityAdapter` above `_ADAPTERS` and register it there, with only `run_attempt` public (plan trap 11);
  - add the defaulted `keyring` field to `CredentialStage`, and let a keyring stage pass the subscription path check;
  - keep the Claude token out of an Antigravity attempt's environment.

  Do not name any method `_current_evidence` (plan trap 4).
- [ ] T004 [US1-S1] Write `docs/antigravity-builder.md` as the plan's US1 design describes. Do not edit `personas.example.yaml` (plan trap 9).
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] Assert every scenario in `tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py`. Assert the refusal texts and the argv exactly.
- [ ] T006 [US1-S7] Run US1's development command from the plan, with the existing modules it names unedited. Paste the passing run into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us1-evidence.md`, and say which suites prove the Codex and Claude Code personas unchanged (plan trap 15). Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 2: User Story 2 - An Antigravity attempt runs and leaves its evidence

- [ ] T007 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] [US2-S7] Write the stand-in CLI `tests/stub_agy.py`, then the failing tests in `tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py`. Drive the real adapter and shared policy on the host backend. Paste the failure into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us2-evidence.md`.
- [ ] T008 [US2-S1] [US2-S2] [US2-S3] In `factory/workgraph/adapter.py`:
  - give `AntigravityAdapter` and `CodexAdapter` the three raw-file names;
  - make `_finish_raw_files`, `_rotate_raw_files` and `_open_invocation` read the names from the CLI, defaulting to Codex's;
  - set Antigravity's output policy to `SEPARATE`;
  - deliver the prompt as one stream-json line;
  - write the result's `response` to `stdout.log`.

  A Codex archive must come out byte for byte as before. Read events by splitting bytes, never `readline` (plan traps 2 and 3).
- [ ] T009 [US2-S4] [US2-S5] In `factory/workgraph/adapter.py`, add Antigravity's `_turn_happened` and `_result_unsuccessful`. Turn a `COMPLETED` termination into `AGENT_ERROR` when the result is not `SUCCESS`, in the one place the policy already holds the termination. Read no exit code anywhere new, and add no `Termination` member (plan traps 2 and 12).
- [ ] T010 [US2-S6] In `factory/activities/agent_activities.py`, make `_classify_auth_failure` scan the adapter's own stderr file name, defaulting to Codex's.
- [ ] T011 [US2-S7] In `factory/usage/runner.py`, add `_antigravity` and the Antigravity branch of `archive_execution_usage`, as the plan's US2 design states. Import nothing new at module level (plan trap 6).
- [ ] T012 [US2-S3] In `factory/attestation/archive.py`, keep Antigravity raw files out of packets, the way Codex raw files are kept out.
- [ ] T013 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] [US2-S6] [US2-S7] [US2-S8] Assert every scenario in `tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py`, including the prompt over 131,072 bytes and the exit-0 `ERROR` result. Run US2's development command from the plan, with the existing modules it names unedited. Paste the passing run into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us2-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 3: User Story 3 - The sandbox reaches the keyring and nothing else on the bus

- [ ] T014 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] [US3-S6] Write the failing tests first, in `tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py`. The stand-in proxy is a script you write into `tmp_path`; it binds no real bus (plan trap 14). Paste the failure into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us3-evidence.md`.
- [ ] T015 [US3-S1] [US3-S2] [US3-S3] [US3-S6] Create `factory/workgraph/session_bus.py`, with its module docstring naming 275 and D-089, as the plan's US3 design states. Start the proxy in the attempt's own folder, with the bare socket name (plan trap 7). Never name `returncode`, `communicate` or `check_returncode` in it (plan trap 2).
- [ ] T016 [US3-S1] [US3-S4] [US3-S5] In `factory/workgraph/adapter.py`:
  - add the defaulted `session_bus` field to `AgentInvocation`;
  - bind it read-only in `BwrapBackend._build_argv` only when it is set, with no `--setenv` (plan trap 8);
  - open the proxy in `_open_invocation` only for an Antigravity attempt on the bwrap backend, turning a proxy failure into an adapter failure before `agy` starts.
- [ ] T017 [US3-S1] [US3-S2] [US3-S3] [US3-S4] [US3-S5] [US3-S6] Assert every scenario in `tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py`, including the exact proxy argv and the unchanged bwrap argv for Claude Code and Codex. Run US3's development command from the plan, with the existing modules it names unedited. Paste the passing run into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us3-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 4: User Story 5 - Readiness knows Antigravity is installed and logged in

- [ ] T018 [US5-S1] [US5-S2] [US5-S3] [US5-S4] [US5-S5] Write the failing tests first, in `tests/test_275_us5_readiness_knows_antigravity.py`. Use recorded `agy usage` envelopes and a stand-in executable in `tmp_path`. Paste the failure into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us5-evidence.md`.
- [ ] T019 [US5-S1] [US5-S2] Create `factory/supervision/antigravity.py`, with its module docstring naming 275 and D-089, as the plan's US5 design states, including `read_antigravity_limits`, `used_up_bucket` and `read_agy_version`. Give every field a default.
- [ ] T020 [US5-S3] [US5-S4] [US5-S5] In `factory/supervision/worker_readiness.py`, name `agy` and the bus proxy in `required_tools` for an Antigravity runner. Add the Antigravity builder check, which runs nothing for a graph without that runner.
- [ ] T021 [US5-S1] [US5-S2] [US5-S3] [US5-S4] [US5-S5] Assert every scenario in `tests/test_275_us5_readiness_knows_antigravity.py`. Run US5's development command from the plan, with the existing modules it names unedited. Paste the passing run into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us5-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

## Phase 5: User Story 4 - One Antigravity attempt at a time, and none on a used-up limit

- [ ] T022 [US4-S1] [US4-S2] [US4-S3] [US4-S4] [US4-S5] [US4-S6] [US4-S7] [US4-S8] [US4-S9] Write the failing tests first, in `tests/test_275_us4_one_antigravity_attempt_at_a_time.py`. Run the lease against a temporary state home, and drive the epic workflow with the two lease activities stubbed by name. Paste the failure into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us4-evidence.md`.
- [ ] T023 [US4-S1] [US4-S2] [US4-S3] [US4-S4] [US4-S5] Create `factory/workgraph/antigravity_lease.py`, with its module docstring naming 275 and D-089, as the plan's US4 design states. Give every payload field a default (plan trap 5). Never name `returncode`, `communicate` or `check_returncode` in it (plan trap 2).
- [ ] T024 [US4-S6] [US4-S7] [US4-S8] [US4-S9] In `factory/workgraph/workflow.py`, add `_acquire_antigravity_lease` and `_release_antigravity_lease`, and use them at both places the Codex owner is admitted. Consult `antigravity-lease-v1` only for an Antigravity persona (plan trap 10). Spell no enforcement word outside a docstring (plan trap 1).
- [ ] T025 [US4-S1] [US4-S4] In `factory/worker.py`, register both activities right after the Codex owner activities.
- [ ] T026 [US4-S1] [US4-S2] [US4-S3] [US4-S4] [US4-S5] [US4-S6] [US4-S7] [US4-S8] [US4-S9] Assert every scenario in `tests/test_275_us4_one_antigravity_attempt_at_a_time.py`, including the kill during each wait and the Codex node that runs while an Antigravity node waits. Run US4's development command from the plan, with the existing modules it names unedited. Paste the passing run into `specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us4-evidence.md`. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

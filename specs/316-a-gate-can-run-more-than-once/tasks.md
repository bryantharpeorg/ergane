# Tasks: A gate can run more than once

Two stories. Each story's development command is in `plan.md`, in its Refinement
Record entry. It carries the temp-folder recipe (plan trap 15). Run that command and
not the whole suite: the factory runs the declared gates after you stop (plan trap 14).
Do not run `ergane`, `claude` or `codex`, not even with `--help`. Do not edit
`docs/decisions.md`, `.specify/memory/constitution.md`, this repository's
`ergane.yaml` or another spec (plan traps 5 and 16).

## Phase 1: User Story 1 - A declared gate runs more than once, and its result says so

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] [US1-S10] [US1-S11] Write the failing tests first, in `tests/test_316_us1_a_gate_runs_as_often_as_declared.py`, as `plan.md` gives them, with one fixture that runs each manifest down both parser paths (plan traps 1 and 11). Run the development command on your unchanged base with `--tb=line`, and paste its summary and the failing test ids into `specs/316-a-gate-can-run-more-than-once/artifacts/us1-evidence.md`.
- [ ] T002 [US1-S6] [US1-S7] (FR-001) (FR-002) In `factory/verify/factory_yaml.py`, register `runs` for v2 only, add the three constants and `_read_runs`, and call it from `parse_factory_config`. In `factory/verify/models.py`, add `runs` to `FactoryConfig`. Add `"runs"` at the end of the list in `tests/test_120_rewrite_carries_forward.py` and change nothing else in that module (plan traps 2, 3 and 4).
- [ ] T003 [US1-S2] [US1-S11] (FR-006) Add `runs` and `runs_disagreed` to `GateResult` in `factory/verify/models.py`, and write and read them in `factory/verify/store.py` with defaults for an old row (plan trap 8).
- [ ] T004 [US1-S1] [US1-S5] (FR-003) (FR-007) In `factory/verify/gates.py`, carry the count from `_interpret_candidate` through `_AcceptedConfig` and `run_gates` into `_run_gate_list`, and read it in `_run_gate_list_from_config`. A gate with no entry gets 1 (plan trap 1).
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S10] (FR-004) (FR-005) In `factory/verify/gates.py`, add the loop and call it inside the one slot `_run_watched` takes, report the first run that did not pass, count only the runs that started, and keep one pair of snapshots and one artifact capture around all runs (plan trap 7).
- [ ] T006 [US1-S8] [US1-S9] (FR-005) In `factory/verify/gates.py`, make `_gate_slot_wait` leave room for every run, and stop between runs when the activity was cancelled (plan trap 6).
- [ ] T007 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] [US1-S10] [US1-S11] Run the development command until it is green. Add its short `pytest -q` summary and `git status --short` to `specs/316-a-gate-can-run-more-than-once/artifacts/us1-evidence.md`, about 4 KB in all, and stop.

## Phase 2: User Story 2 - A disagreement is shown to the next builder and to the operator

- [ ] T008 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Write the failing tests first, in `tests/test_316_us2_a_disagreement_is_shown.py`, and change `test_the_repeated_gate_example_catches_a_check_that_fails_its_second_run` in `tests/test_setup_guide_examples.py`, as `plan.md` gives them (plan trap 12). Run the development command with `--tb=line`, and paste its summary and the failing test ids into `specs/316-a-gate-can-run-more-than-once/artifacts/us2-evidence.md`.
- [ ] T009 [US2-S1] [US2-S2] [US2-S3] (FR-009) Add the `runs_note` property to `GateResult` in `factory/verify/models.py`, and show it in `_gate_line` in `factory/notify/messages.py` and in `_why_failing_gate` in `factory/cli/nouns/build.py` when it is not empty (plan trap 10).
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] (FR-008) In `factory/workgraph/prompt.py`, add one paragraph to `_attempt_block` for a gate whose runs disagreed. It states facts and gives no order. In `_evidence_section`, add the existing advice also when a gate's runs disagreed (plan trap 9).
- [ ] T011 [US2-S4] (FR-010) Rewrite the section "A gate that may be flaky" in `docs/getting-started.md` around `runs:`, as `plan.md` gives it, and add the half sentence to item 4 of §6 in `docs/architecture.md`.
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run the development command until it is green. Add its short `pytest -q` summary and `git status --short` to `specs/316-a-gate-can-run-more-than-once/artifacts/us2-evidence.md`, about 4 KB in all, and stop.

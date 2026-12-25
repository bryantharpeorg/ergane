# Tasks: An automatic turn retries a story once

One story. Its development command is in `plan.md`, in the Refinement Record. Do not run
`ergane`, `temporal`, `claude` or `codex` at any point (plan trap 11). The story ends at
its development command, and the factory runs the declared gates after you stop.

## Phase 1: User Story 1 - A turn gives a story one RETRY and then leaves it to Bryan

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] [US1-S10] Write the failing tests first in `tests/test_320_us1_a_turn_retries_a_story_once.py`, one per scenario and named after it, with scenarios 5 and 6 parametrized over every row of the plan's tables "Still pressed" and "Left to Bryan", on the rig of `tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py` (plan traps 1, 2, 9, 10 and 12). Run them on your unchanged base with `--tb=line`, and paste only the summary and the failing test ids into `specs/320-a-turn-retries-a-story-once/artifacts/us1-evidence.md`. Say which already pass on the base.
- [ ] T002 [US1-S1] [US1-S2] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] (FR-001, FR-002, FR-003, FR-005, FR-006) In `operator/act.py`, add the helper `plan.md` describes, and ask it in `floor_action` (plan traps 1, 2, 3, 4 and 8).
- [ ] T003 [US1-S3] [US1-S5] [US1-S6] [US1-S8] (FR-004) In the same file, ask it in `defer` (plan trap 5).
- [ ] T004 [US1-S10] (FR-007) In `operator/turn.md`, add the text `plan.md` gives (plan trap 6).
- [ ] T005 [US1-S10] (FR-007) In `operator/README.md`, add the paragraph `plan.md` gives (plan traps 6 and 7).
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] [US1-S10] Run the development command. Paste the `pytest -q` summary and `git status --short` into `specs/320-a-turn-retries-a-story-once/artifacts/us1-evidence.md`, keeping the file to about 3 KB. Then stop.

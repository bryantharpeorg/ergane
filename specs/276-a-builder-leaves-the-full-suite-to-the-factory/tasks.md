# Tasks: A builder leaves the full suite to the factory

Each phase is one story's slice. A slice names only the files its own story
writes. The development commands are in `plan.md`, under each story's
Refinement Record entry. Do not run `ergane` at any point (plan trap 6). This
spec follows its own rule: each story ends at its development command, and the
factory runs the declared gates after you stop.

## Phase 1: User Story 1 - The builder stops after its development checks

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Write the failing tests first, in `tests/test_276_us1_the_builder_stops_after_its_development_checks.py`. Assemble prompts with `build_attempt_prompt`, with and without an output check command, and with a task slice that says to run the declared gates. Before editing anything, record the outer loop and gate boundary sections' current bytes as the test's expected values. Run the tests on your unchanged base, and paste the failure into `specs/276-a-builder-leaves-the-full-suite-to-the-factory/artifacts/us1-evidence.md`.
- [ ] T002 [US1-S1] [US1-S2] In `factory/workgraph/prompt.py`, replace step 3 of `_INNER_LOOP` with the exact text in the plan's US1 design. Change no other line of the section (plan trap 2).
- [ ] T003 [US1-S3] In `factory/workgraph/prompt.py`, replace the first sentence of `_OUTPUT_PREFLIGHT` with the exact text in the plan's US1 design.
- [ ] T004 [US1-S5] Replace exactly three assertions:
  - two in `tests/test_prompt.py`;
  - one in `tests/test_198_us1_testing_brief.py`, together with that test's new name.

  Use the plan's US1 design. Keep every other assertion (plan trap 3).
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Assert every scenario in `tests/test_276_us1_the_builder_stops_after_its_development_checks.py`. Then run US1's development command from the plan, with the modules it names that this story does not write left unedited. Paste the passing run into `specs/276-a-builder-leaves-the-full-suite-to-the-factory/artifacts/us1-evidence.md`, and say which suites prove the outer loop unchanged (plan trap 8). Then stop. The factory runs the declared gates on your worktree.

## Phase 2: User Story 2 - Refinement and scaffolds end a story at its development command

- [ ] T006 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] Write the failing tests first, in `tests/test_276_us2_scaffolds_end_at_the_development_command.py`:
  - call `scaffold_spec` with and without findings, and with `demonstration=True`;
  - before editing anything, record the demonstration scaffold's current bytes as the expected value (plan trap 4);
  - read the skill's text from `.agents/skills/refine-spec/SKILL.md`.

  Paste the failure into `specs/276-a-builder-leaves-the-full-suite-to-the-factory/artifacts/us2-evidence.md`.
- [ ] T007 [US2-S1] [US2-S2] [US2-S3] In `factory/doctor/scaffold.py`:
  - add the module constant `_VERIFICATION_TASK` and use it for both verification lines;
  - change the findings scaffold's implementation line, as the plan's US2 design states.

  Leave the demonstration path as it is.
- [ ] T008 [US2-S4] In `.agents/skills/refine-spec/SKILL.md`, replace the `checks.handoff` bullet with the exact text in the plan's US2 design. Change nothing else in the skill (plan trap 7).
- [ ] T009 [US2-S1] [US2-S2] [US2-S3] [US2-S4] [US2-S5] Assert every scenario in `tests/test_276_us2_scaffolds_end_at_the_development_command.py`, including that `check_refinement_record` still refuses a `checks.handoff` other than `declared_gates` (plan trap 5). Then run US2's development command from the plan, with the existing modules it names left unedited. Paste the passing run into `specs/276-a-builder-leaves-the-full-suite-to-the-factory/artifacts/us2-evidence.md`. Then stop. The factory runs the declared gates on your worktree.

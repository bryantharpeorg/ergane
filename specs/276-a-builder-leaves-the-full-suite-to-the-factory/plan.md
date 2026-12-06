# Plan: A builder leaves the full suite to the factory

## Reviewed source

Reviewed at `82be64499c7de147334a9907684a842895f52a9f`, the head of #942 (spec
275 at state: ready), on top of `a291a655` on `ergane-buildout`. Spec 275's
stories touch none of the files below. Recheck every anchor by symbol at your
assignment base; the line numbers are hints.

**Prompt (US1)**
- `_INNER_LOOP` (`factory/workgraph/prompt.py:196`). Its step 3 tells the builder to "run the complete declared handoff gates when the slice is ready". 198 FR-001 put it there.
- `_OUTER_LOOP` (`factory/workgraph/prompt.py:218`): unchanged.
- `_GATE_BOUNDARY` (`factory/workgraph/prompt.py:266`): unchanged.
- `_OUTPUT_PREFLIGHT` (`factory/workgraph/prompt.py:289`). It says to run the output check "before the complete declared handoff gates, and run it again immediately before return".
- `factory/workgraph/prompt.py:566` — `build_attempt_prompt`
- `tests/test_prompt.py:410` — `test_exact_output_preflight_is_optional_and_precedes_handoff_context`, which asserts "before the complete declared handoff gates" at line 423
- `tests/test_prompt.py:434` — `test_inner_loop_is_stated_as_advisory_fast_feedback`, which asserts "complete declared handoff gates" at line 444
- `tests/test_198_us1_testing_brief.py:77` — `test_inner_loop_advises_focused_checks_and_complete_handoff_gates`, which asserts "complete declared handoff gates" at line 83

**Scaffold and skill (US2)**
- `factory/doctor/scaffold.py:33` — `scaffold_spec`
- `factory/doctor/scaffold.py:268` — `_build_tasks_md_from_slots`. Its verification line is at line 283, inside `if not demonstration:`.
- `factory/doctor/scaffold.py:423` — `_build_tasks_md`, the findings scaffold. Its implementation line is at line 435, and its verification line at line 437.
- `.agents/skills/refine-spec/SKILL.md:51` — the `## Separate checks by boundary` section. Its `checks.handoff` bullet is at lines 57–58.
- `factory/spec/refinement.py:267` — the `checks.handoff` rule: unchanged.
- `tests/test_198_us3_refinement_delivery.py:264` — `test_local_templates_reconcile_with_canonical_guidance`: unchanged.

Nothing in `tests/` pins the scaffold's verification line or the skill's
`checks.handoff` bullet. The only copies of "Final gate command passes green"
under `tests/` are four prompt-assembly fixtures, which are inputs and stay as
they are.

## Dispatch

Build both stories on GLM 5.4 (`glm54-implementer`), the same way as 275, with
`~/ergane-ops/operator/dispatch-275-glm.sh` as the template. The two stories
share no file, so they run side by side at cap 2. This epic runs under the old
prompt: the change reaches builders only after the worker is deployed at the
landing commit.

## US1 design

In `_INNER_LOOP`, replace step 3 with exactly:

```text
3. Read the plan's check and checkpoint contract before editing. Use focused
   development checks while editing, and run the story's development command
   when the slice is ready. Do not run the complete declared gates yourself:
   the factory runs them on your worktree as soon as you stop, and a failure
   comes back to your next attempt with its tail. A task that tells you to run
   the declared gates is satisfied by that run.
```

In `_OUTPUT_PREFLIGHT`, replace its first sentence with exactly:

```text
Run the factory's exact read-only output-size and hygiene check once your
development command passes, and run it again immediately before return:
```

Change nothing else in `prompt.py`. Steps 1, 2, 4, 5 and 6, the two
"fast feedback" sentences, `_OUTER_LOOP` and `_GATE_BOUNDARY` keep every
byte.

**The three replaced assertions.** Change only these lines, and keep every
other assertion in each test:
- In `tests/test_prompt.py`, line 423 becomes `assert "once your development command passes" in normalized`.
- In `tests/test_prompt.py`, line 444 becomes `assert "the factory runs them on your worktree as soon as you stop" in inner`.
- In `tests/test_198_us1_testing_brief.py`:
  - line 83 becomes `assert "do not run the complete declared gates yourself" in inner_loop`;
  - rename the test to `test_inner_loop_advises_focused_checks_and_leaves_handoff_gates_to_the_factory`.

## US2 design

In `factory/doctor/scaffold.py`:
- Both verification lines, at 283 and 437, become exactly `- [ ] Development command passes green; the factory runs the declared gates after you stop.` Put the text in one module constant, `_VERIFICATION_TASK`, and use it in both places.
- The findings scaffold's implementation line, at 435, becomes ``f"- [ ] T{idx:03d} Implement the fix for `{finding.key}` and run its focused tests."``
- The demonstration scaffold writes no verification section, as before.

In `.agents/skills/refine-spec/SKILL.md`, replace the `checks.handoff` bullet
with exactly:

```text
- `checks.handoff` is the literal `declared_gates`: the gates the factory runs
  on the worktree after the builder stops. No development subset is the
  handoff boundary. No task tells the builder to run the declared gates; a
  story's last task runs `checks.development`.
```

Change nothing else in the skill, its references or its fixtures.

## Follow-up: the pull request's run

Refinement found these facts at `82be6449`. The follow-up spec should start
from them.

**CI side**
- `test.yml` must equal `docs/ci/activation-template.yml`. `COMPARISON_CONTRACTS` freezes a sha256 of the whole workflow (`scripts/ci_evidence/prepare_activation.py:236`). `tests/test_237_combined_pipeline.py`, `tests/test_239_serial_comparison.py`, `tests/test_233_activation_stage_regression.py` and the template helpers of 185, 220, 229 and 230 pin its job list, triggers and route table.
- `check_dependencies` allows the routes `active`, `full_pytest` and `planning_checks` only (`scripts/ci_evidence/prepare_activation.py:889`). `planning_checks` is how `test` passes with `collect`, `worker` and `full` skipped.
- On `pull_request`, `planning_only._event_identity` sets `tested` to GitHub's merge commit and `checked_tree` to that commit's tree. No step computes `<head sha>^{tree}`.
- The workflow has `contents: read` and `actions: write` only, and passes no token.

**Factory side**
- `run_gates` returns `GateResult`s that carry no tree. `snapshot_tree` throws its tree id away after computing `worktree_writes`.
- `AttemptGitEvidence.verified_commit` holds the post-gate tree, behind `patched("attempt-git-evidence")`, but it never reaches the landing.
- `salvage` commits with `add -A`. Nothing asserts that the pushed head's tree equals the gated tree.
- A free rebase (`_reenqueue` after `sync_landing_branch`) pushes a merge commit that no gate ran on. A posted status must name a tree, so that head gets no match.
- `Forge` has no method to post a status. Forge-native words are allowed only in `gh.py`, `github_forge.py`, `wiring.py` and `models.py` (`tests/test_forge_sweep.py`).

## Named traps

1. **Enforcement words.** `tests/test_final_sweep.py` refuses "cap", "budget",
   "quota", "throttle", "breach", "enforce", "exceed" and "overspend", with
   their inflections, in identifiers and strings under `factory/`. Docstrings
   are exempt. The texts above use none of them. Keep it that way.
2. **Exact text.** The new prompt and scaffold strings are given in full above.
   Paste them as given. The replaced assertions and the new tests match them
   byte for byte after whitespace collapse.
3. **Three assertions, not three tests.** `tests/test_prompt.py` and
   `tests/test_198_us1_testing_brief.py` each keep every other assertion,
   including "focused development checks", "rerun relevant checks", "full gate"
   absent and "after every task" absent.
4. **The demonstration scaffold is pinned elsewhere.** `scaffold_spec(...,
   demonstration=True)` must produce the same bytes as before.
5. **The handoff rule stays.** Do not touch `factory/spec/refinement.py`.
   `checks.handoff: declared_gates` still means the declared gates. Only who
   runs them, and when, is described differently.
6. **You are not given the factory's CLI (D-081).** Do not run `ergane`.
   `scaffold_spec` is a function. Call it.
7. **No other spec's files.** Do not edit any `specs/*/tasks.md` but this
   spec's own evidence, and no skill fixture.
8. **The judge sees only the diff (D-037).** Prove every preserved behaviour
   by running the unedited suites, and paste that run into the evidence.

## Refinement Record

```yaml
version: 1
reviewed_revision: 82be64499c7de147334a9907684a842895f52a9f
stories:
  US1:
    tests:
    - path: tests/test_276_us1_the_builder_stops_after_its_development_checks.py
      status: new
      disposition: add
      assertion: Every assembled prompt's inner loop advises focused development checks and the story's development command, says the factory runs the complete declared gates on the worktree as soon as the builder stops, says a task asking for them is satisfied by that run, and never tells the builder to run them; the output preflight says to run the check once the development command passes and again immediately before return; the outer loop and gate boundary sections are byte-for-byte what they were.
      decision: spec.md FR-001 to FR-004; docs/decisions.md D-090
    - path: tests/test_prompt.py
      status: existing
      disposition: replace
      assertion: The two assertions on "complete declared handoff gates" at lines 423 and 444 become the US1 texts; every other assertion in the module is unchanged.
      decision: docs/decisions.md D-090
    - path: tests/test_198_us1_testing_brief.py
      status: existing
      disposition: replace
      assertion: The inner-loop test asserts "do not run the complete declared gates yourself" in place of "complete declared handoff gates", under its new name; every other assertion is unchanged.
      decision: docs/decisions.md D-090
    - path: tests/test_269_us1_prompt_names_no_factory_cli.py
      status: existing
      disposition: preserve
      assertion: The prompt still names no factory CLI, and the output preflight section appears only with a command.
      decision: docs/decisions.md D-081
    - path: tests/test_prompt_assembly.py
      status: existing
      disposition: preserve
      assertion: Prompt assembly over the fixture trios is unchanged.
      decision: spec.md FR-004
    - path: tests/test_workgraph_sweep.py
      status: existing
      disposition: preserve
      assertion: The workgraph component's sweeps hold.
      decision: spec.md FR-004
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - The outer loop, the gate boundary section and every verification step after the builder stops are byte-for-byte unchanged.
    - The output preflight still runs before stopping and again immediately before return.
    checks:
      development:
      - uv run pytest -q tests/test_276_us1_the_builder_stops_after_its_development_checks.py tests/test_prompt.py tests/test_198_us1_testing_brief.py tests/test_269_us1_prompt_names_no_factory_cli.py tests/test_prompt_assembly.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; builders see the new prompt once the worker runs the landing commit, on Bryan''s word.'
    writes:
    - factory/workgraph/prompt.py
    - tests/test_prompt.py
    - tests/test_198_us1_testing_brief.py
    - tests/test_276_us1_the_builder_stops_after_its_development_checks.py
    - specs/276-a-builder-leaves-the-full-suite-to-the-factory/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_276_us2_scaffolds_end_at_the_development_command.py
      status: new
      disposition: add
      assertion: scaffold_spec writes the new verification line, with and without findings, and the findings scaffold's implementation lines say to run their focused tests; "Final gate command passes green" and "run the gate command" appear nowhere; the demonstration scaffold's bytes are unchanged; the refine-spec skill's checks.handoff bullet is the new text; check_refinement_record still refuses a handoff other than declared_gates.
      decision: spec.md FR-005 to FR-007; docs/decisions.md D-090
    - path: tests/test_doctor_scaffold.py
      status: existing
      disposition: preserve
      assertion: The scaffold's structure, numbering and sentinels are unchanged.
      decision: spec.md FR-005
    - path: tests/test_ergane_scaffold.py
      status: existing
      disposition: preserve
      assertion: The scaffold's trio shape is unchanged.
      decision: spec.md FR-005
    - path: tests/test_ergane_spec_new.py
      status: existing
      disposition: preserve
      assertion: spec new still writes and validates its skeleton.
      decision: spec.md FR-005
    - path: tests/test_089_spec_new_fixes.py
      status: existing
      disposition: preserve
      assertion: spec new still carries declared fixes.
      decision: spec.md FR-005
    - path: tests/test_slice_coverage.py
      status: existing
      disposition: preserve
      assertion: A verification phase with no story key is still read as a convention.
      decision: spec.md FR-005
    - path: tests/test_198_us3_refinement_delivery.py
      status: existing
      disposition: preserve
      assertion: The refine-spec skill still packages, installs and reconciles with the local templates.
      decision: spec.md FR-006
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A demonstration scaffold is byte-for-byte unchanged.
    - The refinement record still requires checks.handoff to be the literal declared_gates.
    checks:
      development:
      - uv run pytest -q tests/test_276_us2_scaffolds_end_at_the_development_command.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; reinstall the personal refine-spec copy with ergane skills install after landing.'
    writes:
    - factory/doctor/scaffold.py
    - .agents/skills/refine-spec/SKILL.md
    - tests/test_276_us2_scaffolds_end_at_the_development_command.py
    - specs/276-a-builder-leaves-the-full-suite-to-the-factory/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```

# 276 US2 evidence: scaffolds and refinement end at the development command

All runs were made in this story's worktree on branch
`factory/276-a-builder-leaves-the-full-suite-to-the-factory/us2`, at base
`be2bdf68da2d336204fd3194dc85dbd005e6661b`. The factory's CLI was not run.

## Recorded before any edit (T006)

`git diff --quiet <base> -- factory/doctor/scaffold.py` exited 0, then
`scaffold_spec(slug="276-demo", title="A demonstration of the scaffold",
anchor="factory/a.py:10 - a_sym", demonstration=True)` was called and the
sha256 of its three texts joined with NUL printed:

```console
$ git diff --quiet be2bdf68da2d336204fd3194dc85dbd005e6661b -- factory/doctor/scaffold.py && echo SCAFFOLD_AT_BASE
SCAFFOLD_AT_BASE
b6ed84b6439a51eff9d457359c337fbc4e0503cd5aed3fb4bf3608e617e5d972
```

That digest is `DEMONSTRATION_AT_BASE` in the test module.

## 1. Red run on the unchanged base (T006)

The first two runs of the new module failed on its own fixtures, not on the
behaviour under test: the fixture target was not a git repository, so
`reviewed_revision` did not resolve, and the findings fixture passed its
severity as a string. Both were corrected before this run was recorded.
The last failure line below is shortened to 260 characters.

```console
$ uv run pytest -q tests/test_276_us2_scaffolds_end_at_the_development_command.py --tb=line
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_new_spec_without_findings_ends_at_the_development_command FAILED [  8%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_new_spec_with_fixes_ends_at_the_development_command[None] FAILED [ 16%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_new_spec_with_fixes_ends_at_the_development_command[fixes1] FAILED [ 25%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_findings_scaffold_ends_at_the_development_command FAILED [ 33%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_demonstration_scaffold_is_byte_for_byte_what_it_was PASSED [ 41%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_skill_says_the_factory_runs_the_handoff_gates FAILED [ 50%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_record_with_the_literal_handoff_is_not_refused PASSED [ 58%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_record_still_refuses_a_handoff_other_than_declared_gates[uv run pytest -q tests/] PASSED [ 66%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_record_still_refuses_a_handoff_other_than_declared_gates[] PASSED [ 75%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_record_still_refuses_a_handoff_other_than_declared_gates[DECLARED_GATES] PASSED [ 83%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_record_still_refuses_an_independent_other_than_declared_pipeline[uv run pytest -q] PASSED [ 91%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_record_still_refuses_an_independent_other_than_declared_pipeline[] PASSED [100%]
tests/test_276_us2_scaffolds_end_at_the_development_command.py:69: AssertionError: assert 'Final gate ...passes green' not in '# Tasks: 27...asses green.'
tests/test_276_us2_scaffolds_end_at_the_development_command.py:69: AssertionError: assert 'Final gate ...passes green' not in '# Tasks: 27...asses green.'
tests/test_276_us2_scaffolds_end_at_the_development_command.py:69: AssertionError: assert 'Final gate ...passes green' not in '# Tasks: 27...asses green.'
tests/test_276_us2_scaffolds_end_at_the_development_command.py:69: AssertionError: assert 'Final gate ...passes green' not in '# Tasks: fr...ses green.\n'
tests/test_276_us2_scaffolds_end_at_the_development_command.py:117: assert "- `checks.handoff` is the literal `declared_gates`: the gates the factory runs on the worktree after the builder stops. No development subset is the handoff boundary. No task tells the builder to run the declared gates; a story's last task runs `checks.development`." in ...
========================= 5 failed, 7 passed in 0.13s ========================
```

The seven that pass at the base are the preserved behaviour: the
demonstration scaffold's digest, and the refinement record's two literals.
`factory/spec/refinement.py` was not edited; `git diff <base> -- factory/spec/refinement.py`
is empty.

## 2. Green run (T009)

The development command from the plan, with its seven existing modules
unedited (`git diff <base> -- tests/test_doctor_scaffold.py
tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py
tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py`
is empty):

```console
$ uv run pytest -q tests/test_276_us2_scaffolds_end_at_the_development_command.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
======================= 927 passed, 1 warning in 15.57s ========================
```

The warning is `tests/test_slice_coverage.py` reading a legacy `factory.yaml`.

## 3. What proves each scenario

| Scenario | Test in `tests/test_276_us2_scaffolds_end_at_the_development_command.py` |
| --- | --- |
| US2-S1 | `test_new_spec_without_findings_ends_at_the_development_command`, `test_new_spec_with_fixes_ends_at_the_development_command` |
| US2-S2 | `test_findings_scaffold_ends_at_the_development_command` |
| US2-S3 | `test_demonstration_scaffold_is_byte_for_byte_what_it_was` |
| US2-S4 | `test_skill_says_the_factory_runs_the_handoff_gates` |
| US2-S5 | `test_record_with_the_literal_handoff_is_not_refused`, `test_record_still_refuses_a_handoff_other_than_declared_gates`, `test_record_still_refuses_an_independent_other_than_declared_pipeline` |

Four other modules read the scaffold or the skill and are outside the
development command; they pass after the change:

```console
$ uv run pytest -q tests/test_272_us1_edges_name_what_they_carry.py tests/test_ergane_spec.py tests/test_ergane_install_closing_step.py tests/test_prompt_assembly.py
======================== 104 passed, 1 warning in 2.26s ========================
```

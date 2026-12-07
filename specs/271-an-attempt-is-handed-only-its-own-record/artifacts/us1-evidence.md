# US1 evidence: an attempt carries only its own story's record

Output pasted from the runs, not described. `ergane` was not run at any point
(plan trap 8); S6 and S7 are the offline check's proof, as pytest output.

## 1. The control, failing on the unchanged base (T001)

`tests/test_271_us1_story_record_only.py` written first, run at base
`e8caf73` where `story_record_only` and `factory.workgraph.story_record` do not
exist yet:

```
$ uv run pytest -q tests/test_271_us1_story_record_only.py
collecting ... collected 0 items / 1 error
ImportError while importing test module 'tests/test_271_us1_story_record_only.py'.
tests/test_271_us1_story_record_only.py:20: in <module>
    from factory.workgraph.prompt import (
E   ImportError: cannot import name '_PLAN_PREAMBLE_STORY_RECORD' from 'factory.workgraph.prompt'
ERROR tests/test_271_us1_story_record_only.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.13s ===============================

$ uv run python -c "import factory.workgraph.story_record"
ModuleNotFoundError: No module named 'factory.workgraph.story_record'
```

## 2. The development command, passing (T007)

The command from `plan.md`, run unedited against the finished change. No file
under `tests/` other than the new module was touched, so the nine existing
modules ran exactly as they stood at base (FR-004, FR-006):

```
$ uv run pytest -q tests/test_271_us1_story_record_only.py tests/test_prompt.py \
    tests/test_prompt_assembly.py tests/test_269_us1_prompt_names_no_factory_cli.py \
    tests/test_238_complete_review_input.py tests/test_198_us2_refinement_record.py \
    tests/test_198_us3_refinement_delivery.py tests/test_101_prompt_states_the_rule.py \
    tests/test_118_standards_per_attempt.py tests/test_final_sweep.py
====================== 1068 passed, 2 warnings in 20.95s =======================
```

Per module, from the same run's `-vv` listing:

```
test_271_us1_story_record_only            23 passed   (new)
test_prompt                               39 passed   (golden assembly, default path)
test_prompt_assembly                      11 passed   (offline check)
test_269_us1_prompt_names_no_factory_cli   8 passed   (both workflow sites, ceiling marker)
test_238_complete_review_input            56 passed   (production attempt path harness)
test_198_us2_refinement_record            43 passed   (_extract_record's moved scan, every message)
test_198_us3_refinement_delivery          11 passed
test_101_prompt_states_the_rule            5 passed
test_118_standards_per_attempt             7 passed
test_final_sweep                         865 passed   (no enforcement word under factory/)
```

## 3. Beyond the suite

- **Mutations the new module kills** (each applied alone, run, then reverted;
  all five turned the module red): falling back to the whole record on a
  refusal (5 failures: S4 x4, S6); `assembly_findings` not passing
  `story_record_only=True`; the recovery site omitting the keyword; rejoining
  the cut with `"\n".join` instead of splicing `splitlines(keepends=True)`; the
  narrowed preamble not swapped in.
- **The real workflow sandbox.** A scratch copy of `tests/test_interpreter.py`
  (not committed) with a two-story record in its `PLAN_TEXT` ran the production
  `EpicWorkflow` under Temporal's sandboxed runner, a fresh history reporting
  the marker present. The agent's prompt held `tests: [one]` and the D-084
  preamble and no `tests: [two]`, so `yaml.safe_load` runs inside workflow code.
- **Corpus (S7).** 34 plans under `specs/` carry a record: 73 story narrowings,
  57 of which remove at least one entry; the widest record has 5 stories.

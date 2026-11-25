# US2 evidence

Test-first, on the unchanged implementation:

```text
$ uv run pytest -q tests/test_272_us2_width_is_stated.py
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us2/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us2
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 0 items / 1 error

==================================== ERRORS ====================================
____________ ERROR collecting tests/test_272_us2_width_is_stated.py ____________
ImportError while importing test module '/home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us2/tests/test_272_us2_width_is_stated.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/usr/lib/python3.14/importlib/__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_272_us2_width_is_stated.py:19: in <module>
    from factory.workgraph.shape import (
E   ModuleNotFoundError: No module named 'factory.workgraph.shape'
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
=========================== short test summary info ============================
ERROR tests/test_272_us2_width_is_stated.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.18s ===============================
```

Development run (bounded excerpts pasted from the complete log in `.cache/us2/development.log`):

```text
$ uv run pytest -q tests/test_272_us2_width_is_stated.py tests/test_133_us1_typed_report_and_golden_captures.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us9_verb_renders_the_composition.py tests/test_prompt_assembly.py tests/test_slice_coverage.py tests/test_ergane_spec.py tests/test_status_shows_the_dials_in_force.py tests/test_258_us2_status_names_the_queue_state.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_status_names_the_agent_that_is_working.py tests/test_ergane_status.py tests/test_attempt_reports_persona_and_model.py tests/test_final_sweep.py
tests/test_272_us2_width_is_stated.py::test_s1_and_s9_known_shapes_and_fan_out PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s2_width_is_an_antichain_not_a_depth_or_height_level PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s2_seeded_dags_agree_with_exhaustive_antichains PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s3_longest_chain_ties_use_declaration_order_at_every_step PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_empty_singleton_rounding_and_cycle_refusal PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s10_four_declared_stories_suggest_a_contract_per_file_in_path_order PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s11_three_stories_parallel_stories_inference_and_universal_documents_do_not_hint PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s4_validate_keeps_shape_separate_from_findings_and_after_information PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s5_no_shape_when_derivation_fails PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s6_derive_states_shape_after_inference_on_stderr_and_json_is_quiet PASSED [  0%]
tests/test_272_us2_width_is_stated.py::test_s10_validation_prints_hint_even_with_other_refusals PASSED [  1%]
tests/test_272_us2_width_is_stated.py::test_s7_old_status_bytes_and_new_status_shape_in_document_order PASSED [  1%]
tests/test_272_us2_width_is_stated.py::test_s8_rerun_token_follows_queue_without_changing_zero[0] PASSED [  1%]
tests/test_272_us2_width_is_stated.py::test_s8_rerun_token_follows_queue_without_changing_zero[1] PASSED [  1%]
tests/test_272_us2_width_is_stated.py::test_s8_rerun_token_follows_queue_without_changing_zero[2] PASSED [  1%]
tests/test_272_us2_width_is_stated.py::test_own_spec_shape_is_printed_by_the_validation_renderer PASSED [  1%]
====================== 1044 passed, 2 warnings in 17.51s =======================
```

All modules mentioning `render_status` were also run, including the remaining build-status callers and the skill-status namesake:

```text
$ uv run pytest -q $(rg -l '\brender_status\b' tests --glob '*.py')
======================= 205 passed, 1 warning in 12.30s ========================
```

No existing status exact-output assertion needed changing: those documents do not yet carry both edge keys. The new hand-built status documents cover both keys, partial presence, old bytes, queue placement and reruns 0, 1 and 2. The four validate goldens were edited by hand; their only additions are the shape line/object. The two pinned JSON lists gain only `shape`.

This spec’s own directory, through `validate_spec` and the real validation renderer, as pytest output:

```text
$ uv run pytest -q -s tests/test_272_us2_width_is_stated.py::test_own_spec_shape_is_printed_by_the_validation_renderer
tests/test_272_us2_width_is_stated.py::test_own_spec_shape_is_printed_by_the_validation_renderer /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us2/specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/spec.md: shape — 5 stories, width 3, longest chain 2 (US1 → US3), fan-out 2.5
PASSED
========================= 1 passed, 1 warning in 0.41s =========================
```

D-081: no factory CLI was run, including no output-check CLI. The factory performs its native output/hygiene measurement; raw git diff size is only an estimate. No sibling-story code or spec trio was edited.

The unchanged declared handoff gate, on implementation checkpoint `5088fc5` (complete raw records remain under the ignored `.cache/` directory):

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-cd7a0e73be784badad01f2afb73db433
{"status": "PASS", "errors": []}
```

The aggregate audited all 9,605 inventory items. The final commit adds only this gate evidence; implementation and tests are unchanged from the tested checkpoint. The independent pipeline, judge and protected landing remain the factory’s handoff.


Landing rejection investigation (attempt 2)

CI run `45566566974`, `worker-1`, artifact `15001796271` contains the actual
failure below. The other seven workers passed. `test` refused its failed
worker dependency; its missing aggregate artifact was a consequence.
`tests/test_codex_judge.py` is unchanged from the frozen base `9c0ecf4`.

```text
_______________ test_scoring_reaps_its_own_descendants[timeout] ________________
>                   if stat.read_text().split(")", 1)[1].split()[0] == "Z":
                       ^^^^^^^^^^^^^^^^
tests/test_codex_judge.py:297:
E           ProcessLookupError: [Errno 3] No such process
/usr/lib/python3.12/pathlib.py:1030: ProcessLookupError
FAILED tests/test_codex_judge.py::test_scoring_reaps_its_own_descendants[timeout] - ProcessLookupError: [Errno 3] No such process
====== 1 failed, 956 passed, 1 skipped, 3 warnings in 1096.67s (0:18:16) =======
```

Fresh checks before any repair (logs under `.cache/us2/rejection/`):

```text
$ uv run pytest -q tests/test_codex_judge.py::test_scoring_reaps_its_own_descendants
============================== 3 passed in 0.64s ===============================
$ uv run pytest -q tests/test_272_us2_width_is_stated.py tests/test_133_us1_typed_report_and_golden_captures.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us9_verb_renders_the_composition.py tests/test_prompt_assembly.py tests/test_slice_coverage.py tests/test_ergane_spec.py tests/test_status_shows_the_dials_in_force.py tests/test_258_us2_status_names_the_queue_state.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_status_names_the_agent_that_is_working.py tests/test_ergane_status.py tests/test_attempt_reports_persona_and_model.py tests/test_final_sweep.py
======================= 1044 passed, 1 warning in 16.88s =======================
```

The `/proc` poll catches `FileNotFoundError` but not `ProcessLookupError` when
the same recorded child vanishes during the read. A narrow test-only repair
requires permission to write outside US2's declared files; the question was
sent through `$ATTEMPT_ARCHIVE/question`.


A disposable diagnostic under the ignored `.cache/us2/rejection/` directory
calls the unchanged failing test with synthetic judge boundaries and injects
`ProcessLookupError(errno.ESRCH, 'No such process')` only for its own recorded
child's `/proc` path. It reproduces the same failure deterministically, without
starting any child or changing the test or product implementation:

```text
$ uv run pytest -q -o asyncio_mode=auto .cache/us2/rejection/test_proc_read_race.py
>       await scorer.test_scoring_reaps_its_own_descendants('timeout', tmp_path, monkeypatch)
tests/test_codex_judge.py:297: in test_scoring_reaps_its_own_descendants
    if stat.read_text().split(")", 1)[1].split()[0] == "Z":
>           raise ProcessLookupError(errno.ESRCH, 'No such process')
E           ProcessLookupError: [Errno 3] No such process
FAILED .cache/us2/rejection/test_proc_read_race.py::test_recorded_child_disappearing_during_read_is_an_ended_child
============================== 1 failed in 0.21s ===============================
```

All status renderers and the spec's own shape were also checked afresh:

```text
$ uv run pytest -q $(rg -l '\brender_status\b' tests --glob '*.py')
======================= 205 passed, 1 warning in 12.00s ========================
$ uv run pytest -q -s tests/test_272_us2_width_is_stated.py::test_own_spec_shape_is_printed_by_the_validation_renderer
tests/test_272_us2_width_is_stated.py::test_own_spec_shape_is_printed_by_the_validation_renderer /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us2/specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/spec.md: shape — 5 stories, width 3, longest chain 2 (US1 → US3), fan-out 2.5
========================= 1 passed, 1 warning in 0.42s =========================
```

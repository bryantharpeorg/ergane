# US1 evidence

The initial S1–S4 tests ran before any production changes, on base
`9c0ecf4f8538094f94d7a68b229970251ebde048`. The new fields were absent and
`consumes` was rejected as an unknown key. Trailing whitespace in pasted
output is stripped; raw logs retain it under `.cache/us1/`.

```console
$ uv run pytest -q --tb=short tests/test_272_us1_edges_name_what_they_carry.py
Using CPython 3.14.4 interpreter at: /usr/bin/python3
Creating virtual environment at: .venv
   Building ergane-cli @ file:///home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us1
      Built ergane-cli @ file:///home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us1
warning: Failed to hardlink files; falling back to full copy. This may lead to degraded performance.
         If the cache and target directories are on different filesystems, hardlinking may not be supported.
         If this is intentional, set `export UV_LINK_MODE=copy` or use `--link-mode=copy` to suppress this warning.
Installed 20 packages in 51ms
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 7 items

tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[False] FAILED [ 14%]
tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[True] FAILED [ 28%]
tests/test_272_us1_edges_name_what_they_carry.py::test_s2_named_merge_edge_compiles_and_lowercases_consumes[None] FAILED [ 42%]
tests/test_272_us1_edges_name_what_they_carry.py::test_s2_named_merge_edge_compiles_and_lowercases_consumes[# Tasks: Short Links\n\n## Phase 1: User Story 1 - Save a link\n\n- [ ] T100 [US1] write the store in `factory/x.py::Widget`\n\n] FAILED [ 57%]
tests/test_272_us1_edges_name_what_they_carry.py::test_s3_unnamed_merge_edge_names_both_ways_out FAILED [ 71%]
tests/test_272_us1_edges_name_what_they_carry.py::test_s4_pass_edge_puts_no_code_in_the_base[{}] FAILED [ 85%]
tests/test_272_us1_edges_name_what_they_carry.py::test_s4_pass_edge_puts_no_code_in_the_base[{US1: ['factory/x.py::Widget']}] FAILED [100%]

=================================== FAILURES ===================================
_______ test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[False] ________
tests/test_272_us1_edges_name_what_they_carry.py:69: in test_s1_every_legacy_spec_keeps_its_grammar_and_defaults
    assert all(item.consumes == {} and item.kind is None for item in graph.nodes)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_272_us1_edges_name_what_they_carry.py:69: in <genexpr>
    assert all(item.consumes == {} and item.kind is None for item in graph.nodes)
               ^^^^^^^^^^^^^
E   AttributeError: 'WorkNode' object has no attribute 'consumes'
________ test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[True] ________
tests/test_272_us1_edges_name_what_they_carry.py:69: in test_s1_every_legacy_spec_keeps_its_grammar_and_defaults
    assert all(item.consumes == {} and item.kind is None for item in graph.nodes)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_272_us1_edges_name_what_they_carry.py:69: in <genexpr>
    assert all(item.consumes == {} and item.kind is None for item in graph.nodes)
               ^^^^^^^^^^^^^
E   AttributeError: 'WorkNode' object has no attribute 'consumes'
_______ test_s2_named_merge_edge_compiles_and_lowercases_consumes[None] ________
tests/test_272_us1_edges_name_what_they_carry.py:74: in test_s2_named_merge_edge_compiles_and_lowercases_consumes
    graph = derive(opted_in(US2="depends_on: []\n  depends_on_merged: [US1]\n"
tests/test_272_us1_edges_name_what_they_carry.py:36: in derive
    return derive_workgraph(respecified(block), tasks_text=tasks_text, **IDENTITY)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
factory/workgraph/derive.py:169: in derive_workgraph
    declarations = _declarations(spec_text)
                   ^^^^^^^^^^^^^^^^^^^^^^^^
factory/workgraph/derive.py:302: in _declarations
    rejections.raise_if_any()
factory/workgraph/derive.py:139: in raise_if_any
    raise DerivationError(self.collected)
E   factory.workgraph.derive.DerivationError: the `## Work Graph` section does not compile (3 declarations rejected):
E     - US1: [unknown_key] declaration carries unknown key(s) 'consumes'; the grammar is 'depends_on', 'implements', 'timeout', 'depends_on_merged', 'persona', 'concurrent_with'
E     - US2: [unknown_key] declaration carries unknown key(s) 'consumes'; the grammar is 'depends_on', 'implements', 'timeout', 'depends_on_merged', 'persona', 'concurrent_with'
E     - US3: [unknown_key] declaration carries unknown key(s) 'consumes'; the grammar is 'depends_on', 'implements', 'timeout', 'depends_on_merged', 'persona', 'concurrent_with'
_ test_s2_named_merge_edge_compiles_and_lowercases_consumes[# Tasks: Short Links\n\n## Phase 1: User Story 1 - Save a link\n\n- [ ] T100 [US1] write the store in `factory/x.py::Widget`\n\n] _
tests/test_272_us1_edges_name_what_they_carry.py:74: in test_s2_named_merge_edge_compiles_and_lowercases_consumes
    graph = derive(opted_in(US2="depends_on: []\n  depends_on_merged: [US1]\n"
tests/test_272_us1_edges_name_what_they_carry.py:36: in derive
    return derive_workgraph(respecified(block), tasks_text=tasks_text, **IDENTITY)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
factory/workgraph/derive.py:169: in derive_workgraph
    declarations = _declarations(spec_text)
                   ^^^^^^^^^^^^^^^^^^^^^^^^
factory/workgraph/derive.py:302: in _declarations
    rejections.raise_if_any()
factory/workgraph/derive.py:139: in raise_if_any
    raise DerivationError(self.collected)
E   factory.workgraph.derive.DerivationError: the `## Work Graph` section does not compile (3 declarations rejected):
E     - US1: [unknown_key] declaration carries unknown key(s) 'consumes'; the grammar is 'depends_on', 'implements', 'timeout', 'depends_on_merged', 'persona', 'concurrent_with'
E     - US2: [unknown_key] declaration carries unknown key(s) 'consumes'; the grammar is 'depends_on', 'implements', 'timeout', 'depends_on_merged', 'persona', 'concurrent_with'
E     - US3: [unknown_key] declaration carries unknown key(s) 'consumes'; the grammar is 'depends_on', 'implements', 'timeout', 'depends_on_merged', 'persona', 'concurrent_with'
________________ test_s3_unnamed_merge_edge_names_both_ways_out ________________
tests/test_272_us1_edges_name_what_they_carry.py:84: in test_s3_unnamed_merge_edge_names_both_ways_out
    message = refused(opted_in(US2="depends_on: []\n  depends_on_merged: [US1]\n"
tests/test_272_us1_edges_name_what_they_carry.py:42: in refused
    assert [(item.rule, item.story) for item in caught.value.rejections] == pairs
E   AssertionError: assert [('unknown_ke..._key', 'US3')] == [('edge_unnamed', 'US2')]
E
E     At index 0 diff: ('unknown_key', 'US1') != ('edge_unnamed', 'US2')
E     Left contains 2 more items, first extra item: ('unknown_key', 'US2')
E
E     Full diff:
E       [
E           (...
E
E     ...Full output truncated (13 lines hidden), use '-vv' to show
________________ test_s4_pass_edge_puts_no_code_in_the_base[{}] ________________
tests/test_272_us1_edges_name_what_they_carry.py:96: in test_s4_pass_edge_puts_no_code_in_the_base
    message = refused(opted_in(US2=f"depends_on: [US1]\n  consumes: {consumes}"), pairs)
              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_272_us1_edges_name_what_they_carry.py:42: in refused
    assert [(item.rule, item.story) for item in caught.value.rejections] == pairs
E   AssertionError: assert [('unknown_ke..._key', 'US3')] == [('pass_edge', 'US2')]
E
E     At index 0 diff: ('unknown_key', 'US1') != ('pass_edge', 'US2')
E     Left contains 2 more items, first extra item: ('unknown_key', 'US2')
E
E     Full diff:
E       [
E           (...
E
E     ...Full output truncated (13 lines hidden), use '-vv' to show
_ test_s4_pass_edge_puts_no_code_in_the_base[{US1: ['factory/x.py::Widget']}] __
tests/test_272_us1_edges_name_what_they_carry.py:96: in test_s4_pass_edge_puts_no_code_in_the_base
    message = refused(opted_in(US2=f"depends_on: [US1]\n  consumes: {consumes}"), pairs)
              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_272_us1_edges_name_what_they_carry.py:42: in refused
    assert [(item.rule, item.story) for item in caught.value.rejections] == pairs
E   AssertionError: assert [('unknown_ke..._key', 'US3')] == [('pass_edge'...umes', 'US2')]
E
E     At index 0 diff: ('unknown_key', 'US1') != ('pass_edge', 'US2')
E     Left contains one more item: ('unknown_key', 'US3')
E
E     Full diff:
E       [
E           (...
E
E     ...Full output truncated (17 lines hidden), use '-vv' to show
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.38s call     tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[True]
0.26s call     tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[False]
0.11s setup    tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[False]

(17 durations < 0.005s hidden.  Use -vv to show these durations.)
=========================== short test summary info ============================
FAILED tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[False]
FAILED tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[True]
FAILED tests/test_272_us1_edges_name_what_they_carry.py::test_s2_named_merge_edge_compiles_and_lowercases_consumes[None]
FAILED tests/test_272_us1_edges_name_what_they_carry.py::test_s2_named_merge_edge_compiles_and_lowercases_consumes[# Tasks: Short Links\n\n## Phase 1: User Story 1 - Save a link\n\n- [ ] T100 [US1] write the store in `factory/x.py::Widget`\n\n]
FAILED tests/test_272_us1_edges_name_what_they_carry.py::test_s3_unnamed_merge_edge_names_both_ways_out
FAILED tests/test_272_us1_edges_name_what_they_carry.py::test_s4_pass_edge_puts_no_code_in_the_base[{}]
FAILED tests/test_272_us1_edges_name_what_they_carry.py::test_s4_pass_edge_puts_no_code_in_the_base[{US1: ['factory/x.py::Widget']}]
============================== 7 failed in 0.84s ===============================
```

## Development verification

Verbatim session start and summary, with per-test progress omitted. The full log
is kept outside the patch in `.cache/us1/development.log`.

```console
$ uv run pytest -q tests/test_272_us1_edges_name_what_they_carry.py tests/test_derive.py tests/test_colliding_slices_are_ordered.py tests/test_delta.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_slice_coverage.py tests/test_133_us4_corpus_parity.py tests/test_final_sweep.py
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 1017 items

[per-test progress and warning details omitted]
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
23.59s call     tests/test_133_us4_corpus_parity.py::test_both_faces_agree_over_every_corpus_spec
3.01s call     tests/test_final_sweep.py::test_no_failure_path_renders_the_master_key[a_ledger_that_cannot_be_written]
3.01s call     tests/test_final_sweep.py::test_no_failure_path_renders_the_master_key[a_dispatch_that_dropped_a_dimension]
2.08s call     tests/test_final_sweep.py::test_a_runaway_attempt_is_treated_exactly_like_a_cheap_one
1.05s call     tests/test_final_sweep.py::test_the_master_key_reaches_no_byte_the_component_persists
0.49s call     tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[True]
0.26s call     tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[False]
0.05s call     tests/test_133_us4_corpus_parity.py::test_the_comparator_refuses_a_corrupted_report
0.03s call     tests/test_final_sweep.py::test_no_decision_in_the_component_asks_how_much_was_spent[factory/workgraph/workflow.py]
0.03s call     tests/test_final_sweep.py::test_the_component_cannot_even_spell_a_cap[factory/workgraph/workflow.py]
0.03s call     tests/test_133_us4_corpus_parity.py::test_the_cli_face_is_driven_in_process
0.02s setup    tests/test_272_us1_edges_name_what_they_carry.py::test_s1_every_legacy_spec_keeps_its_grammar_and_defaults[False]
0.02s call     tests/test_final_sweep.py::test_no_decision_in_the_component_asks_how_much_was_spent[factory/cli/skills.py]
0.02s call     tests/test_colliding_slices_are_ordered.py::test_the_reason_survives_into_the_compiled_artifact
0.02s call     tests/test_final_sweep.py::test_the_component_imports_only_the_approved_roster[factory/workgraph/workflow.py]
0.02s call     tests/test_final_sweep.py::test_no_decision_in_the_component_asks_how_much_was_spent[factory/cli/nouns/build.py]
0.01s call     tests/test_final_sweep.py::test_the_component_cannot_even_spell_a_cap[factory/cli/nouns/build.py]
0.01s call     tests/test_slice_coverage.py::test_a_well_formed_trio_reports_slice_coverage_checked_and_silent
0.01s call     tests/test_final_sweep.py::test_no_decision_in_the_component_asks_how_much_was_spent[factory/workgraph/prompt.py]
0.01s call     tests/test_final_sweep.py::test_no_decision_in_the_component_asks_how_much_was_spent[factory/verify/factory_yaml.py]
====================== 1017 passed, 5 warnings in 36.04s =======================
```

The existing suites were left unedited: `test_derive.py` proves the legacy
shape and cross rules; `test_colliding_slices_are_ordered.py` proves contention
inference, waivers and cycle refusal; `test_delta.py` proves remainder derivation.
The two scaffold suites, slice coverage, corpus parity and final sweep also pass
unchanged. The new S1 sweep uses the deriver's own block reader, checks at least
200 non-opted-in specs both with and without tasks, and checks default fields
on every graph that compiles.

No factory CLI was invoked, including for output measurement (D-081). The
factory performs its own native output check. No dependency was added.
The cited symbols resolved in the named files; implementation followed symbols,
not the plan's historical line hints.

## Declared handoff gate

The unchanged `ergane.yaml` test gate ran on checkpoint `09e343d`, with no
source edits during the run. All four executors exited successfully and the
complete 9,632-test inventory was audited. The only subsequent edit is this
evidence append. The factory's independent pipeline, judgment and protected
landing remain separate.

```console
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-e12cd9201ce24855bf8524cd3389139f
{"status": "PASS", "errors": []}
```

Full gate records remain outside the patch at the directory printed above.

## Landing rejection investigation

The required `test` check in run `45562098807` reports a failed worker
dependency. The underlying failure is in worker 3, job `139028555260`:
https://github.com/bryantharpeorg/ergane/actions/runs/45562098807/job/139028555260

Downloaded its uploaded artifact `14999390366` through the GitHub connector.
The raw artifact is retained outside the patch under
`.cache/us1/landing-rejection/worker-3/`. These excerpts are pasted from
`record/artifacts/child-output.txt`:

```console
tests/test_272_us1_edges_name_what_they_carry.py ....................... [ 38%]
..............................                                           [ 40%]
tests/test_subscription_judge_workflow.py ......F                        [ 96%]
```

```console
tests/test_subscription_judge_workflow.py:133: AssertionError
```

```console
FAILED tests/test_subscription_judge_workflow.py::test_epic_kill_reaches_and_reaps_an_in_flight_subscription_scorer[delayed-result] - AssertionError: subscription scorer survived epic kill for 1.385s
assert 1.3848940919999677 < 1.25
====== 1 failed, 1316 passed, 8 skipped, 12 warnings in 620.98s (0:10:20) ======
```

All 53 US1 tests passed in that hosted worker. Its sole failure was the
subscription scorer cancellation deadline. The failing test, scorer transport,
verification activity and workflow are unchanged from the assigned base:

```console
$ git diff --exit-code 9c0ecf4 -- tests/test_subscription_judge_workflow.py factory/verify/codex_judge.py factory/workgraph/workflow.py factory/activities/verify_activities.py
```

That command exited 0 with no output. A focused local run on the unchanged
rejected source also passed; this does not resolve or invalidate the hosted
failure:

```console
$ uv run pytest -q tests/test_subscription_judge_workflow.py
======================== 7 passed, 5 warnings in 6.52s =========================
```

US1's complete development command was rerun on the same source, with all
existing suites still unedited. Full output is in
`.cache/us1/landing-rejection/development.log`; the pasted summary is:

```console
$ uv run pytest -q tests/test_272_us1_edges_name_what_they_carry.py tests/test_derive.py tests/test_colliding_slices_are_ordered.py tests/test_delta.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_slice_coverage.py tests/test_133_us4_corpus_parity.py tests/test_final_sweep.py
====================== 1017 passed, 5 warnings in 35.93s =======================
```

No US1 defect has been identified that explains the scorer cancellation
failure. A repair to that test or its cancellation path lies outside the seven
US1 write paths. The hosted rejection remains unresolved and requires an
Operator scope decision. This recovery changes only this evidence artifact;
the previous declared-gate result above remains the earlier run, not a fresh
hosted acceptance. `ATTEMPT_ARCHIVE` is unavailable in this recovery process,
so the blocking question is returned through the final-message marker.

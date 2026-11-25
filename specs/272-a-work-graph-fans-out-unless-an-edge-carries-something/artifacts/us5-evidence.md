# US5 evidence

Initial S1–S4 tests on the unchanged production code, before T039.

```text
$ uv run pytest -o addopts= -q tests/test_272_us5_contract_files_are_frozen.py --tb=short
FFFFFFFFFFFFFFFFF                                                        [100%]
=================================== FAILURES ===================================
____________ test_every_descendant_gets_all_consumed_contract_paths ____________
tests/test_272_us5_contract_files_are_frozen.py:33: in test_every_descendant_gets_all_consumed_contract_paths
    from factory.workgraph.contract import frozen_contract_files
E   ModuleNotFoundError: No module named 'factory.workgraph.contract'
_____ test_paths_consumed_by_other_stories_and_first_declared_contract_win _____
tests/test_272_us5_contract_files_are_frozen.py:46: in test_paths_consumed_by_other_stories_and_first_declared_contract_win
    from factory.workgraph.contract import frozen_contract_files
E   ModuleNotFoundError: No module named 'factory.workgraph.contract'
_____________ test_graphs_without_a_contract_freeze_nothing[False] _____________
tests/test_272_us5_contract_files_are_frozen.py:70: in test_graphs_without_a_contract_freeze_nothing
    from factory.workgraph.contract import frozen_contract_files
E   ModuleNotFoundError: No module named 'factory.workgraph.contract'
_____________ test_graphs_without_a_contract_freeze_nothing[True] ______________
tests/test_272_us5_contract_files_are_frozen.py:70: in test_graphs_without_a_contract_freeze_nothing
    from factory.workgraph.contract import frozen_contract_files
E   ModuleNotFoundError: No module named 'factory.workgraph.contract'
_________ test_diff_scopes_refuse_a_changed_frozen_path[edit-worktree] _________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
___________ test_diff_scopes_refuse_a_changed_frozen_path[edit-docs] ___________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
________ test_diff_scopes_refuse_a_changed_frozen_path[delete-worktree] ________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
__________ test_diff_scopes_refuse_a_changed_frozen_path[delete-docs] __________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
________ test_diff_scopes_refuse_a_changed_frozen_path[rename-worktree] ________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
__________ test_diff_scopes_refuse_a_changed_frozen_path[rename-docs] __________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
________ test_diff_scopes_refuse_a_changed_frozen_path[commit-worktree] ________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
__________ test_diff_scopes_refuse_a_changed_frozen_path[commit-docs] __________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
______ test_diff_scopes_refuse_a_changed_frozen_path[untracked-worktree] _______
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
________ test_diff_scopes_refuse_a_changed_frozen_path[untracked-docs] _________
tests/test_272_us5_contract_files_are_frozen.py:110: in test_diff_scopes_refuse_a_changed_frozen_path
    frozen_result = check_output(scratch_tree, scope, base_ref=base, frozen_files=frozen)
                    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
_______________ test_other_files_and_read_scopes_are_unaffected ________________
tests/test_272_us5_contract_files_are_frozen.py:119: in test_other_files_and_read_scopes_are_unaffected
    assert check_output(scratch_tree, "worktree", frozen_files=FROZEN).passed
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: check_output() got an unexpected keyword argument 'frozen_files'
___________ test_prompt_lists_sorted_files_between_slice_and_landing ___________
tests/test_272_us5_contract_files_are_frozen.py:128: in test_prompt_lists_sorted_files_between_slice_and_landing
    prompt = build(frozen_files={"factory/y.py": "US2", "factory/x.py": "US1"},
tests/test_prompt.py:230: in build
    return build_attempt_prompt(**kwargs)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: build_attempt_prompt() got an unexpected keyword argument 'frozen_files'
____________ test_no_frozen_files_preserves_the_exact_prompt_bytes _____________
tests/test_272_us5_contract_files_are_frozen.py:149: in test_no_frozen_files_preserves_the_exact_prompt_bytes
    assert build(frozen_files=None).encode() == original.encode()
           ^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_prompt.py:230: in build
    return build_attempt_prompt(**kwargs)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
E   TypeError: build_attempt_prompt() got an unexpected keyword argument 'frozen_files'
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
=========================== short test summary info ============================
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_every_descendant_gets_all_consumed_contract_paths
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_paths_consumed_by_other_stories_and_first_declared_contract_win
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_graphs_without_a_contract_freeze_nothing[False]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_graphs_without_a_contract_freeze_nothing[True]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[edit-worktree]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[edit-docs]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[delete-worktree]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[delete-docs]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[rename-worktree]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[rename-docs]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[commit-worktree]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[commit-docs]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[untracked-worktree]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[untracked-docs]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_other_files_and_read_scopes_are_unaffected
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_prompt_lists_sorted_files_between_slice_and_landing
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_no_frozen_files_preserves_the_exact_prompt_bytes
17 failed in 0.26s
```

Development run, including the unchanged suites named by the plan. Selected output is pasted below; full logs remain outside the patch. The ScriptedWorld subclass adds a request reader only; the shared harness is unchanged. Both activity branches run the real output reader, including the admitted complete-input fixture. Replay records an actual input without the new key and restores the current constructors before replay; the current contract graph is replayed too. No patch marker was added.

```text
$ uv run pytest -q tests/test_272_us5_contract_files_are_frozen.py tests/test_diffcheck.py tests/test_prompt_assembly.py tests/test_operator_question.py tests/test_interpreter.py tests/test_temporal_payload_shape.py tests/test_258_us1_ejection_is_noticed.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
tests/test_272_us5_contract_files_are_frozen.py::test_every_descendant_gets_all_consumed_contract_paths PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_paths_consumed_by_other_stories_and_first_declared_contract_win PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_graphs_without_a_contract_freeze_nothing[False] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_graphs_without_a_contract_freeze_nothing[True] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[edit-worktree] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[edit-docs] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[delete-worktree] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[delete-docs] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[rename-worktree] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[rename-docs] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[commit-worktree] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[commit-docs] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[untracked-worktree] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_diff_scopes_refuse_a_changed_frozen_path[untracked-docs] PASSED [  0%]
tests/test_272_us5_contract_files_are_frozen.py::test_other_files_and_read_scopes_are_unaffected PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_prompt_lists_sorted_files_between_slice_and_landing PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_no_frozen_files_preserves_the_exact_prompt_bytes PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_retry_quotes_the_actual_frozen_file_refusal PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_one_violation_per_changed_path_and_exact_path_matching PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_dispatch_and_recovery_send_the_same_frozen_files[False] PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_dispatch_and_recovery_send_the_same_frozen_files[True] PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_activity_passes_frozen_files_to_both_output_readers PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_old_output_input_decodes_to_an_independent_empty_mapping PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_histories_replay_on_both_sides_of_the_new_field[True] PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_histories_replay_on_both_sides_of_the_new_field[False] PASSED [  1%]
tests/test_272_us5_contract_files_are_frozen.py::test_activity_passes_frozen_files_to_both_output_readers
=============================== warnings summary ===============================
tests/test_272_us5_contract_files_are_frozen.py::test_activity_passes_frozen_files_to_both_output_readers
  /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us5/factory/verify/diffcheck.py:334: DeprecationWarning: ERGANE_ROOT and FACTORY_ROOT are both set; ERGANE_ROOT wins ('/tmp/pytest-ergane-ijpugb75/test_activity_passes_frozen_fi0/operator/runtime' vs '/tmp/pytest-ergane-ijpugb75/session-factory-root')
    override = resolve_env_path(ERGANE_ROOT_ENV, FACTORY_ROOT_ENV, default="")

tests/test_prompt_assembly.py::test_a_well_formed_trio_reports_prompt_assembly_checked_and_no_finding
  /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us5/factory/verify/factory_yaml.py:1412: DeprecationWarning: factory.yaml is ignored in favor of ergane.yaml
    _warn_legacy_once(

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
12.06s call     tests/test_interpreter.py::test_a_heartbeat_timeout_delivers_its_snapshot_to_teardown
12.06s call     tests/test_interpreter.py::test_a_dead_agent_is_still_detected_under_a_derived_heartbeat_timeout
5.33s call     tests/test_interpreter.py::test_an_attempts_history_cost_does_not_grow_with_its_duration
5.33s call     tests/test_interpreter.py::test_an_attempts_history_has_no_timer_and_no_poll_activity
5.21s setup    tests/test_workgraph_sweep.py::test_no_epic_ever_dispatches_a_node_with_an_unmet_dependency
5.08s call     tests/test_interpreter.py::test_kill_with_n_in_flight_salvages_every_one_before_terminating
5.06s call     tests/test_interpreter.py::test_a_kill_delivers_a_snapshot_to_teardown
5.06s call     tests/test_interpreter.py::test_kill_cancels_the_attempt_salvages_and_kills_every_node
4.29s call     tests/test_interpreter.py::test_elapsed_time_tracks_the_slowest_node_not_the_sum
3.01s call     tests/test_final_sweep.py::test_no_failure_path_renders_the_master_key[a_ledger_that_cannot_be_written]
3.01s call     tests/test_final_sweep.py::test_no_failure_path_renders_the_master_key[a_dispatch_that_dropped_a_dimension]
2.08s call     tests/test_final_sweep.py::test_a_runaway_attempt_is_treated_exactly_like_a_cheap_one
1.58s call     tests/test_interpreter.py::test_pause_with_n_in_flight_starts_nothing_new_and_lets_all_finish
1.44s call     tests/test_workgraph_sweep.py::test_no_epic_ever_dispatches_a_node_with_an_unmet_dependency
1.31s call     tests/test_interpreter.py::test_no_node_is_dispatched_with_an_unmet_dependency_under_fan_out
1.10s call     tests/test_interpreter.py::test_a_slot_is_refilled_the_moment_a_node_reaches_terminal
1.07s call     tests/test_interpreter.py::test_sdk_eviction_during_attempt_emits_no_teardown_or_unraisable
1.05s call     tests/test_final_sweep.py::test_the_master_key_reaches_no_byte_the_component_persists
0.95s call     tests/test_interpreter.py::test_signal_gate_fails_loudly_when_declared_set_is_never_reached
0.80s call     tests/test_interpreter.py::test_concurrent_landings_survive_replay
================= 1402 passed, 2 warnings in 107.61s (0:01:47) =================
```

No factory CLI was run. The native factory output/hygiene measurement is left to the factory under D-081; the raw git diff is only an estimate. No dependency or manifest change is needed.

The first declared gate found three failures in the unchanged interpreter-subclass suite. It was cancelled through the driver's SIGINT handler after diagnosing the new reader's failure on nested node mappings; it is not a complete passing run. Selected raw output:

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
  File "/home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us5/.cache/parallel-22e932dbab234bcb92ce183b657f91c4/worker-1/checkout/factory/workgraph/workflow.py", line 2730, in _run_node
    frozen_files=frozen_contract_files(request.graph, node.id),
                 ~~~~~~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us5/.cache/parallel-22e932dbab234bcb92ce183b657f91c4/worker-1/checkout/factory/workgraph/contract.py", line 14, in frozen_contract_files
    nodes = {node.id: node for node in graph.nodes}
             ^^^^^^^
AttributeError: 'dict' object has no attribute 'id'
FAILED tests/test_interpreter_us1.py::test_unhandled_exception_leaves_other_nodes_untouched
FAILED tests/test_interpreter_us1.py::test_unhandled_exception_during_pause_drains_cleanly
FAILED tests/test_interpreter_us1.py::test_no_op_when_no_unhandled_exceptions
3 failed, 2701 passed, 2 skipped, 15 warnings in 847.59s (0:14:07)
```

A regression test for that payload shape, before the compatibility fix:

```text
$ uv run pytest -o addopts= -q tests/test_272_us5_contract_files_are_frozen.py -k payload_mappings --tb=short
FF                                                                       [100%]
=================================== FAILURES ===================================
___ test_nodes_reconstructed_as_payload_mappings_keep_the_same_freeze[False] ___
tests/test_272_us5_contract_files_are_frozen.py:114: in test_nodes_reconstructed_as_payload_mappings_keep_the_same_freeze
    assert frozen_contract_files(restored, node.id) == frozen_contract_files(graph, node.id)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
factory/workgraph/contract.py:14: in frozen_contract_files
    nodes = {node.id: node for node in graph.nodes}
             ^^^^^^^
E   AttributeError: 'dict' object has no attribute 'id'
___ test_nodes_reconstructed_as_payload_mappings_keep_the_same_freeze[True] ____
tests/test_272_us5_contract_files_are_frozen.py:114: in test_nodes_reconstructed_as_payload_mappings_keep_the_same_freeze
    assert frozen_contract_files(restored, node.id) == frozen_contract_files(graph, node.id)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
factory/workgraph/contract.py:14: in frozen_contract_files
    nodes = {node.id: node for node in graph.nodes}
             ^^^^^^^
E   AttributeError: 'dict' object has no attribute 'id'
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
=========================== short test summary info ============================
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_nodes_reconstructed_as_payload_mappings_keep_the_same_freeze[False]
FAILED tests/test_272_us5_contract_files_are_frozen.py::test_nodes_reconstructed_as_payload_mappings_keep_the_same_freeze[True]
2 failed, 25 deselected in 0.12s
```

The reader now reconstructs nested mappings with WorkNode's existing defaults. The old interpreter tests are unchanged. Focused confirmation:

```text
$ uv run pytest -o addopts= -q tests/test_272_us5_contract_files_are_frozen.py tests/test_interpreter_us1.py --tb=short
................................                                         [100%]
=============================== warnings summary ===============================
tests/test_272_us5_contract_files_are_frozen.py::test_activity_passes_frozen_files_to_both_output_readers
  /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us5/factory/verify/diffcheck.py:334: DeprecationWarning: ERGANE_ROOT and FACTORY_ROOT are both set; ERGANE_ROOT wins ('/tmp/pytest-ergane-a0urupnd/test_activity_passes_frozen_fi0/operator/runtime' vs '/tmp/pytest-ergane-a0urupnd/session-factory-root')
    override = resolve_env_path(ERGANE_ROOT_ENV, FACTORY_ROOT_ENV, default="")

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
32 passed, 1 warning in 2.72s
```

Final development rerun after the mapping compatibility fix, selected output:

```text
$ uv run pytest -q tests/test_272_us5_contract_files_are_frozen.py tests/test_diffcheck.py tests/test_prompt_assembly.py tests/test_operator_question.py tests/test_interpreter.py tests/test_temporal_payload_shape.py tests/test_258_us1_ejection_is_noticed.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
================= 1404 passed, 2 warnings in 102.49s (0:01:42) =================
```

Final unchanged declared handoff gate, after the compatibility fix:

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-db24c1e7032e40d89060e096029f22ab
{"status": "PASS", "errors": []}
```

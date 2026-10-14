# US1 verification evidence

## Failing controls before the implementation change

Base: `558b7b11de0f09d5b889a9fd58792b3febd3e222`. Only the new tests were
present; `factory/verify/gates.py` was unchanged. Command:

```bash
uv run pytest -q tests/test_259_gate_sees_host_profile.py
```

Exit status: 1. Verbatim excerpts from `.cache/259-us1/red.log` follow.
The full probe export listing below contains no profile declaration.

```text
E       AssertionError: LITELLM_MASTER_KEY=[<unset>]
E         TELEGRAM_BOT_TOKEN=[<unset>]
E         LITELLM_PROXY_URL=[<unset>]
E         PATH=[/home/tharpeboxadmin/code/ergane/.factory/worktrees/259-the-gate-sees-its-hosts-profile/us1/.venv/bin:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/codex-path:/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/252adaaa/tree/.ergane/homes/259-the-gate-sees-its-hosts-profile/us1/.codex/tmp/arg0/codex-arg0swoz72:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/codex-path:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/bin:/home/tharpeboxadmin/.local/bin:/usr/bin]
E         HOME=[/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/252adaaa/tree/.ergane/homes/259-the-gate-sees-its-hosts-profile/us1]
E         PWD=[/tmp/pytest-ergane-jzqij35f/test_subprocess_gate_sees_host0/env-probe-worktree]
E         --- exported environment ---
E         declare -x HOME="/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/252adaaa/tree/.ergane/homes/259-the-gate-sees-its-hosts-profile/us1"
E         declare -x LANG="en_US.UTF-8"
E         declare -x LC_ALL="C.UTF-8"
E         declare -x LC_CTYPE="C.UTF-8"
E         declare -x OLDPWD
E         declare -x PATH="/home/tharpeboxadmin/code/ergane/.factory/worktrees/259-the-gate-sees-its-hosts-profile/us1/.venv/bin:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/codex-path:/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/252adaaa/tree/.ergane/homes/259-the-gate-sees-its-hosts-profile/us1/.codex/tmp/arg0/codex-arg0swoz72:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/codex-path:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/bin:/home/tharpeboxadmin/.local/bin:/usr/bin"
E         declare -x PWD="/tmp/pytest-ergane-jzqij35f/test_subprocess_gate_sees_host0/env-probe-worktree"
E         declare -x SHLVL="1"
E         declare -x TERM="dumb"
E
```

```text
>       assert gate.output_tail.strip() == "local-12 12"
E       AssertionError: assert 'local-4 4' == 'local-12 12'
E         
E         - local-12 12
E         + local-4 4

>       assert SCRUBBED_ENV_ALLOWLIST == EXPECTED_ALLOWLIST
E       AssertionError: assert ('PATH', 'HOM...C_CTYPE', ...) == ('PATH', 'HOM...C_CTYPE', ...)
E         
E         Right contains one more item: 'ERGANE_LOCAL_PROFILE'
E
```

```text
=========================== short test summary info ============================
FAILED tests/test_259_gate_sees_host_profile.py::test_subprocess_gate_sees_host_profile_without_credentials
FAILED tests/test_259_gate_sees_host_profile.py::test_gate_resolves_declared_local_12
FAILED tests/test_259_gate_sees_host_profile.py::test_allowlist_gains_only_the_host_profile
============================== 3 failed in 0.13s ===============================
```

## Passing focused development set

```bash
uv run pytest -q tests/test_259_gate_sees_host_profile.py tests/test_gates.py tests/test_us5_gates.py tests/test_253_local_gate_width.py
```

Exit status: 0. Verbatim output from `.cache/259-us1/development.log`:

```text
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/259-the-gate-sees-its-hosts-profile/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/259-the-gate-sees-its-hosts-profile/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 109 items

tests/test_259_gate_sees_host_profile.py::test_subprocess_gate_sees_host_profile_without_credentials PASSED [  0%]
tests/test_259_gate_sees_host_profile.py::test_gate_resolves_declared_local_12 PASSED [  1%]
tests/test_259_gate_sees_host_profile.py::test_bwrap_gate_sees_host_profile_without_key_in_nested_worktree PASSED [  2%]
tests/test_259_gate_sees_host_profile.py::test_gate_defaults_to_local_4_without_a_nonempty_declaration[unset] PASSED [  3%]
tests/test_259_gate_sees_host_profile.py::test_gate_defaults_to_local_4_without_a_nonempty_declaration[exported-empty] PASSED [  4%]
tests/test_259_gate_sees_host_profile.py::test_unknown_profile_reaches_gate_and_refuses_without_fallback PASSED [  5%]
tests/test_259_gate_sees_host_profile.py::test_allowlist_gains_only_the_host_profile PASSED [  6%]
tests/test_gates.py::test_gates_run_in_the_order_the_manifest_declared PASSED [  7%]
tests/test_gates.py::test_declared_timeouts_win_and_the_rest_default_to_600s PASSED [  8%]
tests/test_gates.py::test_the_default_timeout_is_the_deployment_knob PASSED [  9%]
tests/test_gates.py::test_timeout_overrides_apply_per_gate PASSED        [ 10%]
tests/test_gates.py::test_every_gate_runs_in_the_worktree PASSED         [ 11%]
tests/test_gates.py::test_the_manifest_path_is_independent_of_the_worktree PASSED [ 11%]
tests/test_gates.py::test_commands_are_reported_exactly_as_declared PASSED [ 12%]
tests/test_gates.py::test_execution_outcomes_map_to_gate_statuses[exit-zero-passes] PASSED [ 13%]
tests/test_gates.py::test_execution_outcomes_map_to_gate_statuses[non-zero-fails-with-its-code] PASSED [ 14%]
tests/test_gates.py::test_execution_outcomes_map_to_gate_statuses[signal-death-is-a-failure-not-a-timeout] PASSED [ 15%]
tests/test_gates.py::test_execution_outcomes_map_to_gate_statuses[deadline-is-a-timeout-with-no-code-to-read] PASSED [ 16%]
tests/test_gates.py::test_a_failing_gate_does_not_stop_the_run PASSED    [ 17%]
tests/test_gates.py::test_the_tail_limit_is_32_kib PASSED                [ 18%]
tests/test_gates.py::test_short_output_is_kept_whole PASSED              [ 19%]
tests/test_gates.py::test_the_tail_is_the_end_of_the_output_verbatim PASSED [ 20%]
tests/test_gates.py::test_the_tail_is_measured_in_bytes_and_split_on_a_character_boundary PASSED [ 21%]
tests/test_gates.py::test_a_noisy_failing_gate_keeps_its_last_32_kib PASSED [ 22%]
tests/test_gates.py::test_demo_passing_manifest_runs_every_declared_gate PASSED [ 22%]
tests/test_gates.py::test_demo_failing_gate_reports_its_exit_code_and_both_streams PASSED [ 23%]
tests/test_gates.py::test_demo_hanging_gate_times_out_and_the_next_gate_still_runs PASSED [ 24%]
tests/test_gates.py::test_demo_missing_manifest_is_a_single_config_error PASSED [ 25%]
tests/test_gates.py::test_a_gate_that_ignores_sigterm_is_killed PASSED   [ 26%]
tests/test_gates.py::test_scrubbing_is_an_allowlist PASSED               [ 27%]
tests/test_gates.py::test_scrubbing_defaults_to_the_process_environment PASSED [ 28%]
tests/test_gates.py::test_a_gate_subprocess_never_sees_the_factorys_credentials PASSED [ 29%]
tests/test_gates.py::test_an_unusable_manifest_yields_one_actionable_config_error[missing-manifest] PASSED [ 30%]
tests/test_gates.py::test_an_unusable_manifest_yields_one_actionable_config_error[malformed-manifest] PASSED [ 31%]
tests/test_gates.py::test_an_unusable_manifest_yields_one_actionable_config_error[unknown-gate] PASSED [ 32%]
tests/test_gates.py::test_a_vanished_worktree_is_a_config_error_not_a_crash PASSED [ 33%]
tests/test_gates.py::test_the_default_gate_concurrency_is_one PASSED     [ 33%]
tests/test_gates.py::test_an_uncontended_gate_records_no_contention PASSED [ 34%]
tests/test_gates.py::test_a_gate_passes_alone_and_passes_contended PASSED [ 35%]
tests/test_gates.py::test_a_genuinely_hanging_gate_is_still_detected_under_contention PASSED [ 36%]
tests/test_gates.py::test_a_contended_gate_records_its_contention PASSED [ 37%]
tests/test_gates.py::test_candidate_parse_interpretation_table[exit-0-json-accepted] PASSED [ 38%]
tests/test_gates.py::test_candidate_parse_interpretation_table[rejected-code-with-message] PASSED [ 39%]
tests/test_gates.py::test_candidate_parse_interpretation_table[exit-0-empty-stdout-is-not-acceptance] PASSED [ 40%]
tests/test_gates.py::test_candidate_parse_interpretation_table[exit-2-toml-error-is-cannot-run] PASSED [ 41%]
tests/test_gates.py::test_candidate_parse_interpretation_table[nonzero-crash-is-cannot-run] PASSED [ 42%]
tests/test_gates.py::test_candidate_parse_interpretation_table[timed-out-is-cannot-run] PASSED [ 43%]
tests/test_gates.py::test_candidate_parse_interpretation_table[exit-0-garbage-json-is-cannot-run] PASSED [ 44%]
tests/test_gates.py::test_candidate_parse_interpretation_table[exit-0-empty-gates-is-cannot-run] PASSED [ 44%]
tests/test_gates.py::test_candidate_acceptance_runs_declared_gates_despite_worker_refusing PASSED [ 45%]
tests/test_gates.py::test_candidate_rejection_is_one_config_error_and_runs_nothing PASSED [ 46%]
tests/test_gates.py::test_no_candidate_parser_falls_back_without_invoking_seam PASSED [ 47%]
tests/test_gates.py::test_candidate_cannot_run_falls_back_with_worker_and_reason_in_tail PASSED [ 48%]
tests/test_gates.py::test_candidate_cannot_run_with_good_manifest_runs_todays_gates PASSED [ 49%]
tests/test_gates.py::test_real_candidate_parser_resolves_same_gates_as_worker PASSED [ 50%]
tests/test_us5_gates.py::test_gate_reading_outside_worktree_fails_inside_boundary PASSED [ 51%]
tests/test_us5_gates.py::test_gate_writing_outside_worktree_fails_inside_boundary PASSED [ 52%]
tests/test_us5_gates.py::test_boundary_gate_outcomes_match_host_for_existing_suite PASSED [ 53%]
tests/test_us5_gates.py::test_boundary_gate_failure_matches_host PASSED  [ 54%]
tests/test_us5_gates.py::test_boundary_hanging_gate_times_out_and_kills_children PASSED [ 55%]
tests/test_us5_gates.py::test_bwrap_gate_executor_refuses_when_bwrap_missing PASSED [ 55%]
tests/test_us5_gates.py::test_gate_can_write_in_its_own_nested_worktree_inside_the_boundary PASSED [ 56%]
tests/test_us5_gates.py::test_the_target_repository_is_still_read_only_from_a_nested_worktree PASSED [ 57%]
tests/test_us5_gates.py::test_ordered_binds_puts_containing_paths_first PASSED [ 58%]
tests/test_us5_gates.py::test_a_gate_that_commits_is_not_asked_who_it_is PASSED [ 59%]
tests/test_us5_gates.py::test_the_operators_git_config_is_not_mounted_to_supply_that_identity PASSED [ 60%]
tests/test_us5_gates.py::test_a_gate_can_launch_the_agent_runner_inside_the_boundary SKIPPED [ 61%]
tests/test_253_local_gate_width.py::test_local_declaration_is_reviewed_and_defaults_to_four[None-4] PASSED [ 62%]
tests/test_253_local_gate_width.py::test_local_declaration_is_reviewed_and_defaults_to_four[local-4-4] PASSED [ 63%]
tests/test_253_local_gate_width.py::test_local_declaration_is_reviewed_and_defaults_to_four[local-8-8] PASSED [ 64%]
tests/test_253_local_gate_width.py::test_local_declaration_is_reviewed_and_defaults_to_four[local-12-12] PASSED [ 65%]
tests/test_253_local_gate_width.py::test_foreign_and_unknown_host_declarations_refuse[local-16] PASSED [ 66%]
tests/test_253_local_gate_width.py::test_foreign_and_unknown_host_declarations_refuse[hosted-8] PASSED [ 66%]
tests/test_253_local_gate_width.py::test_foreign_and_unknown_host_declarations_refuse[] PASSED [ 67%]
tests/test_253_local_gate_width.py::test_foreign_and_unknown_host_declarations_refuse[12] PASSED [ 68%]
tests/test_253_local_gate_width.py::test_declared_profile_never_oversubscribes[4] PASSED [ 69%]
tests/test_253_local_gate_width.py::test_declared_profile_never_oversubscribes[8] PASSED [ 70%]
tests/test_253_local_gate_width.py::test_declared_profile_never_oversubscribes[12] PASSED [ 71%]
tests/test_253_local_gate_width.py::test_hosted_history_is_relative_local_fallback_and_local_history_wins PASSED [ 72%]
tests/test_253_local_gate_width.py::test_local_record_requires_matching_inventory_before_preferring_local_history PASSED [ 73%]
tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[False-4] PASSED [ 74%]
tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[False-8] PASSED [ 75%]
tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[False-12] PASSED [ 76%]
tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[True-4] PASSED [ 77%]
tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[True-8] PASSED [ 77%]
tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[True-12] PASSED [ 78%]
tests/test_253_local_gate_width.py::test_bad_declaration_refuses_before_collection_or_execution[local-16-20] PASSED [ 79%]
tests/test_253_local_gate_width.py::test_bad_declaration_refuses_before_collection_or_execution[local-12-8] PASSED [ 80%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[1-4] PASSED [ 81%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[1-8] PASSED [ 82%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[1-12] PASSED [ 83%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[4-4] PASSED [ 84%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[4-8] PASSED [ 85%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[4-12] PASSED [ 86%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[8-4] PASSED [ 87%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[8-8] PASSED [ 88%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[8-12] PASSED [ 88%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[12-4] PASSED [ 89%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[12-8] PASSED [ 90%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[12-12] PASSED [ 91%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[5-4] PASSED [ 92%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[5-8] PASSED [ 93%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[5-12] PASSED [ 94%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[True-4] PASSED [ 95%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[True-8] PASSED [ 96%]
tests/test_253_local_gate_width.py::test_consumer_accepts_only_the_recorded_declared_bound[True-12] PASSED [ 97%]
tests/test_253_local_gate_width.py::test_production_local_plan_uses_hosted_weights_and_reviewed_splits[4] PASSED [ 98%]
tests/test_253_local_gate_width.py::test_production_local_plan_uses_hosted_weights_and_reviewed_splits[8] PASSED [ 99%]
tests/test_253_local_gate_width.py::test_production_local_plan_uses_hosted_weights_and_reviewed_splits[12] PASSED [100%]
================================== live tiers ==================================

live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
6.95s call     tests/test_253_local_gate_width.py::test_production_local_plan_uses_hosted_weights_and_reviewed_splits[4]
5.98s call     tests/test_gates.py::test_a_gate_passes_alone_and_passes_contended
2.60s call     tests/test_253_local_gate_width.py::test_production_local_plan_uses_hosted_weights_and_reviewed_splits[8]
2.59s call     tests/test_253_local_gate_width.py::test_production_local_plan_uses_hosted_weights_and_reviewed_splits[12]
1.52s call     tests/test_gates.py::test_a_gate_that_ignores_sigterm_is_killed
1.04s call     tests/test_us5_gates.py::test_boundary_hanging_gate_times_out_and_kills_children
1.03s call     tests/test_gates.py::test_demo_hanging_gate_times_out_and_the_next_gate_still_runs
1.03s call     tests/test_gates.py::test_a_genuinely_hanging_gate_is_still_detected_under_contention
0.33s call     tests/test_gates.py::test_a_contended_gate_records_its_contention
0.20s call     tests/test_gates.py::test_real_candidate_parser_resolves_same_gates_as_worker
0.19s call     tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[False-8]
0.19s call     tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[True-8]
0.19s call     tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[True-12]
0.19s call     tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[True-4]
0.19s call     tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[False-12]
0.18s call     tests/test_253_local_gate_width.py::test_run_uses_resolved_budget_before_launch[False-4]
0.05s call     tests/test_us5_gates.py::test_boundary_gate_outcomes_match_host_for_existing_suite
0.04s call     tests/test_us5_gates.py::test_boundary_gate_failure_matches_host
0.04s call     tests/test_259_gate_sees_host_profile.py::test_unknown_profile_reaches_gate_and_refuses_without_fallback
0.04s setup    tests/test_259_gate_sees_host_profile.py::test_subprocess_gate_sees_host_profile_without_credentials
======================= 108 passed, 1 skipped in 25.41s ========================
```

The new nested-worktree bwrap scenario ran and passed; it was not skipped.
The three existing regression files were unedited. No post-deployment floor
reading is claimed by this evidence.

## Unchanged declared handoff gate

Tested implementation commit: `f5ee86cc69656e2538d66593543b0f285dfc22b5`.

```bash
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
```

Exit status: 0. Verbatim output from `.cache/259-us1/declared-gate.log`:

```text
parallel gate records: .cache/parallel-b8a9ad35718141bda3f6a3170478132f
{"status": "PASS", "errors": []}
```

The exact output preflight before this gate passed at 26,139 bytes against
the unchanged 98,304-byte limit. Full raw gate records remain under the
ignored `.cache/` path printed above.

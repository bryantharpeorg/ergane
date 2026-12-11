# US2 evidence

The failing control ran before any production edit, against base
`311d7b87db6b929200c834a7acc76de2c4b8ed7c`, with only the new test present.
All databases and hook environments name temporary ops folders.

Command:

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
```

Pasted output (failure excerpt):

```text
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_each_prompt_is_recorded_without_its_text FAILED [100%]
>       assert result.returncode == 0, result.stderr
E       AssertionError: /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us2/.venv/bin/python: can't open file '/home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us2/operator/session-hook.py': [Errno 2] No such file or directory
E       assert 2 == 0
FAILED tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_each_prompt_is_recorded_without_its_text
============================== 1 failed in 0.17s ===============================
```

The factory's output/hygiene check and complete gates are left to the factory;
no factory CLI is invoked by this implementer.

## Development verification

Command:

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_285_us1_rows_keep_their_time_session_and_review.py tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
```

Pasted output excerpts (the first passing case of each new test function,
with the complete development run total; full logs stay outside the patch):

```text
collecting ... collected 488 items
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_each_prompt_is_recorded_without_its_text[script] PASSED [  0%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_only_valid_prompt_ids_are_passed_to_rows[None] PASSED [  0%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_membership_is_checkout_equality_or_a_named_project_hook[checkout-None-True-True-UserPromptSubmit] PASSED [  2%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_invalid_input_or_missing_session_is_silent[not json] PASSED [  6%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_unknown_events_do_not_load_or_write PASSED [  7%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_stop_records_liveness_and_blocks_once_with_exact_reminder[background0-crons0-0] PASSED [  7%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_stop_names_no_work_or_at_most_ten_ids[0] PASSED [  8%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_stop_without_database_creates_nothing PASSED [  8%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_failed_stop_write_still_reminds_and_exits_zero PASSED [  9%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_reconcile_is_bounded_explicit_silent_and_refuses_no_change PASSED [  9%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_session_end_keeps_transcript_and_prompt_reopens_session[prompt_input_exit-prompt_input_exit] PASSED [  9%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_session_verbs_require_session_and_reject_text_and_id_options[prompt] PASSED [ 10%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_invalid_session_arguments_refuse_before_database_creation[prompt-args0] PASSED [ 10%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_session_verbs_refuse_malformed_session_identifiers[-prompt] PASSED [ 12%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_every_new_verb_refuses_path_flags_and_abbreviations_inside_turn[prompt] PASSED [ 14%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_prompt_retention_keeps_unreconciled_and_deletes_only_past_threshold[30-deleted_sessions0-deleted_prompts0] PASSED [ 15%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_other_verbs_do_not_run_retention[seen-args0] PASSED [ 15%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_retention_and_new_prompt_rollback_together_on_database_error PASSED [ 17%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_failed_prompt_main_is_reported_in_context_without_blocking[status] PASSED [ 17%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_real_ten_second_lock_failure_is_reported_without_blocking PASSED [ 17%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_rows_load_failure_reports_reason_and_never_blocks[None] PASSED [ 18%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_git_show_loads_landed_rows_in_the_declared_checkout PASSED [ 18%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_failed_git_show_has_bounded_context PASSED [ 18%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_session_end_failure_is_one_stderr_line_and_exit_one PASSED [ 18%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_unreadable_proc_omits_start_argument PASSED [ 19%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_process_start_reads_boot_and_field_22_or_reports_unavailable PASSED [ 19%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_hook_source_is_standard_library_and_only_rows_main_writes PASSED [ 19%]
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_readme_documents_three_hooks_and_metadata_without_universal_log_claim PASSED [ 19%]
============================= 488 passed in 38.58s =============================
```

The lock test holds `BEGIN IMMEDIATE` on its own temporary database while an
isolated-source hook waits for rows.py's real 10-second lock timeout. The other
failure tests inject an exit status, an exception, and failed file/source loads.
Retention includes the strict 30-day boundary, disabled and changed constants,
and a trigger failure proving deletion and insertion roll back together. No
hooks are installed and no live ops database is opened.

Diff snapshot after implementation, before adding this verification excerpt:

```text
$ git diff --stat 311d7b87db6b929200c834a7acc76de2c4b8ed7c
 operator/README.md                                 |  79 ++-
 operator/rows.py                                   |  89 ++-
 operator/session-hook.py                           | 190 ++++++
 .../artifacts/us2-evidence.md                      |  25 +
 ...5_us2_each_prompt_is_recorded_and_reconciled.py | 640 +++++++++++++++++++++
 5 files changed, 1014 insertions(+), 9 deletions(-)
```

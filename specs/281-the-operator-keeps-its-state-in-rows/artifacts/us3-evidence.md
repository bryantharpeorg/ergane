# US3 evidence

## Failing control, before implementation

Command: `uv run pytest -q tests/test_281_us3_the_brief_reads_rows.py`

```text
collected 1 item

tests/test_281_us3_the_brief_reads_rows.py::test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count FAILED [100%]

=================================== FAILURES ===================================
_____ test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count ______

rig = (<module 'brief_281_us3' from '/home/tharpeboxadmin/code/ergane/.factory/worktrees/281-the-operator-keeps-its-state-in...ator/session-brief.py'>, PosixPath('/tmp/pytest-ergane-gqr54rqa/test_asks_keep_at_least_twelve0/operator/operator.db'))

    def test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count(rig):
        brief, db = rig
        with sqlite3.connect(db) as conn:
            conn.executemany(
                "INSERT INTO asks (ask_id, question, asked_by, asked_at, state) VALUES (?, ?, 'Bryan', ?, ?)",
                [(f"ask-{i:02}", "a long question " * 12, stamp(24 - i), "open") for i in reversed(range(14))]
                + [(f"answered-{i}", "answered", stamp(48), state)
                   for i, state in enumerate(("granted", "declined"))],
            )

>       body = brief.asks_section(db, NOW)
               ^^^^^^^^^^^^^^^^^^
E       AttributeError: module 'brief_281_us3' has no attribute 'asks_section'

tests/test_281_us3_the_brief_reads_rows.py:50: AttributeError
```

```text
=========================== short test summary info ============================
FAILED tests/test_281_us3_the_brief_reads_rows.py::test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count
============================== 1 failed in 0.23s ===============================
```

The plan's citations were resolved by symbol; the base already supplies US1's
`ROWS_SCHEMA` and spec 280's `WAKE_DB`, `wake_daemon` and `MAX_CHARS = 12000`.

## Passing development command

Command: `uv run pytest -q tests/test_281_us3_the_brief_reads_rows.py tests/test_operator_bounds.py`

Output (test results and summary; routine environment and timing blocks omitted):

```text
collecting ... collected 31 items

tests/test_281_us3_the_brief_reads_rows.py::test_asks_keep_at_least_twelve_oldest_open_rows_with_an_exact_count PASSED [  3%]
tests/test_281_us3_the_brief_reads_rows.py::test_main_lists_the_four_sections_after_bounds_and_before_peer_drops PASSED [  6%]
tests/test_281_us3_the_brief_reads_rows.py::test_ages_round_down_at_the_hour_and_two_day_boundaries[0-0 min] PASSED [  9%]
tests/test_281_us3_the_brief_reads_rows.py::test_ages_round_down_at_the_hour_and_two_day_boundaries[59-0 min] PASSED [ 12%]
tests/test_281_us3_the_brief_reads_rows.py::test_ages_round_down_at_the_hour_and_two_day_boundaries[119-1 min] PASSED [ 16%]
tests/test_281_us3_the_brief_reads_rows.py::test_ages_round_down_at_the_hour_and_two_day_boundaries[3599-59 min] PASSED [ 19%]
tests/test_281_us3_the_brief_reads_rows.py::test_ages_round_down_at_the_hour_and_two_day_boundaries[3600-1 h] PASSED [ 22%]
tests/test_281_us3_the_brief_reads_rows.py::test_ages_round_down_at_the_hour_and_two_day_boundaries[172799-47 h] PASSED [ 25%]
tests/test_281_us3_the_brief_reads_rows.py::test_ages_round_down_at_the_hour_and_two_day_boundaries[172800-2 d] PASSED [ 29%]
tests/test_281_us3_the_brief_reads_rows.py::test_ages_round_down_at_the_hour_and_two_day_boundaries[345599-3 d] PASSED [ 32%]
tests/test_281_us3_the_brief_reads_rows.py::test_grants_lead_with_recent_changes_then_count_the_newest_active_rows PASSED [ 35%]
tests/test_281_us3_the_brief_reads_rows.py::test_grant_changes_alone_cannot_displace_the_count_or_break_the_limit PASSED [ 38%]
tests/test_281_us3_the_brief_reads_rows.py::test_queue_keeps_holder_lease_and_past_expiry_before_a_long_condition PASSED [ 41%]
tests/test_281_us3_the_brief_reads_rows.py::test_queue_body_drops_the_latest_expiries_and_rebuilds_the_count PASSED [ 45%]
tests/test_281_us3_the_brief_reads_rows.py::test_queue_cuts_labels_at_170_only_when_labels_alone_are_too_long PASSED [ 48%]
tests/test_281_us3_the_brief_reads_rows.py::test_work_shows_latest_open_rows_with_the_next_step_before_location[3] PASSED [ 51%]
tests/test_281_us3_the_brief_reads_rows.py::test_work_shows_latest_open_rows_with_the_next_step_before_location[8] PASSED [ 54%]
tests/test_281_us3_the_brief_reads_rows.py::test_short_work_line_keeps_the_whole_form PASSED [ 58%]
tests/test_281_us3_the_brief_reads_rows.py::test_before_import_only_asks_fall_back_to_the_packet_and_nothing_is_written[no-database] PASSED [ 61%]
tests/test_281_us3_the_brief_reads_rows.py::test_before_import_only_asks_fall_back_to_the_packet_and_nothing_is_written[no-asks-table] PASSED [ 64%]
tests/test_281_us3_the_brief_reads_rows.py::test_an_existing_empty_asks_table_ends_the_packet_fallback PASSED [ 67%]
tests/test_281_us3_the_brief_reads_rows.py::test_each_reader_defaults_to_wake_db_and_opens_it_read_only[asks_section] PASSED [ 70%]
tests/test_281_us3_the_brief_reads_rows.py::test_each_reader_defaults_to_wake_db_and_opens_it_read_only[grants_section] PASSED [ 74%]
tests/test_281_us3_the_brief_reads_rows.py::test_each_reader_defaults_to_wake_db_and_opens_it_read_only[queue_section] PASSED [ 77%]
tests/test_281_us3_the_brief_reads_rows.py::test_each_reader_defaults_to_wake_db_and_opens_it_read_only[work_section] PASSED [ 80%]
tests/test_281_us3_the_brief_reads_rows.py::test_the_landed_source_can_build_the_sections_without_a_file PASSED [ 83%]
tests/test_281_us3_the_brief_reads_rows.py::test_readme_describes_rows_the_operator_import_and_the_remaining_seat_check PASSED [ 87%]
tests/test_operator_bounds.py::test_the_bounds_parse_with_every_section PASSED [ 90%]
tests/test_operator_bounds.py::test_the_brief_injects_nothing_outside_the_operator_checkout PASSED [ 93%]
tests/test_operator_bounds.py::test_the_landed_copy_run_without_a_file_needs_the_checkout_named PASSED [ 96%]
tests/test_operator_bounds.py::test_the_landed_copy_honours_the_named_checkout PASSED [100%]
```

```text
============================== 31 passed in 1.15s ==============================
```

## Preserved wake behavior

Command: `uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py`

The first run found a worktree permission mismatch, unrelated to the source:

```text
____________ test_the_launcher_is_an_executable_posix_shell_script _____________

    def test_the_launcher_is_an_executable_posix_shell_script():
>       assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755
E       AssertionError: assert 509 == 493
```

Recorded mode and actual worktree mode, before local normalization:

```text
100755 b108b71a5c4fcd1447cf2125f2ff0aa43b256b97 0	operator/wake-current.sh
775 operator/wake-current.sh
```

Restored `0755` with `chmod 0755 operator/wake-current.sh`; no tracked change
to that file results. The entire unchanged module then passed:

```text
collecting ... collected 16 items

tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events PASSED [  6%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first PASSED [ 12%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long PASSED [ 18%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named PASSED [ 25%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_database_says_not_installed_and_creates_nothing PASSED [ 31%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so PASSED [ 37%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed PASSED [ 43%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end PASSED [ 50%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_is_after_floor_and_takes_no_path_from_the_file PASSED [ 56%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes PASSED [ 62%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run PASSED [ 68%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_defaults_to_the_home_paths PASSED [ 75%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_current_version_exits_4_and_names_it_without_running_the_wake PASSED [ 81%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake PASSED [ 87%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script PASSED [ 93%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install PASSED [100%]
```

```text
============================== 16 passed in 0.39s ==============================
```

## Handoff

The dispatched inner-loop instruction leaves the complete declared gates to
the factory after return; they were not run here. The factory's output check,
pipeline, independent judge and protected landing remain its responsibility.
No factory CLI was sought or invoked. `tests/test_operator_bounds.py` and spec
280's test module are unedited; `MAX_CHARS`, `seat` and `wake_daemon` are unchanged.

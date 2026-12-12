# US2 evidence

The first control ran against the unchanged assignment base, before editing the
brief. The same fixture captured `BASE_BRIEF` and `BASE_BOUNDS` in the test module;
`@TMP@` replaces its temporary root. The database held only the home repository's
empty row tables. Live commands were stubbed, and the clock was fixed.

```text
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_repository_membership_and_session_start_title FAILED [100%]
>       payload = json.loads(out)
E           json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)
============================== 1 failed in 0.28s ===============================
```

The base injected nothing for the target checkout. The factory's native output
check is reserved for handoff; no factory CLI was run as a substitute.

The final development run below covers every new test family (one passing
parameter instance per family is pasted) and the required compatibility modules.

```text
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_281_us3_the_brief_reads_rows.py tests/test_operator_bounds.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_repository_membership_and_session_start_title PASSED [  0%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_inactive_repository_refuses_without_live_reads_or_writes[None-0-None] PASSED [  0%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_home_defaults_match_the_pasted_base_even_with_a_misleading_home_row PASSED [  2%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_repo_dir_uses_the_nearest_active_checkout_or_home[target-plate-solver] PASSED [  2%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_repository_reads_and_all_commands_name_their_folder PASSED [  4%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_non_main_repository_tip_includes_the_promotion_branch PASSED [  4%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_bounds_fill_both_names_from_the_environment_before_comparison[None-ergane] PASSED [  5%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_whole_bounds_validation_precedes_comments_home_and_fallback[# ${NOSUCH}\nallowed: observe-unknown placeholder ${NOSUCH}-None-ergane] PASSED [  6%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_invalid_comment_is_unavailable_even_with_home_set[# ${UNKNOWN}\nallowed: observe-unknown placeholder ${UNKNOWN}] PASSED [ 18%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_home_bounds_keep_the_pinned_text_and_compare_filled_copies PASSED [ 18%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_pr_and_spec_done_checks_use_the_repository_but_epics_use_the_host PASSED [ 19%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_sizes_from_any_folder_is_read_only_and_names_the_repository PASSED [ 19%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_slugged_files_keep_both_repositories_apart PASSED [ 19%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_every_fallback_notice_prints_its_own_sizes_command[no-folder-ergane] PASSED [ 19%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_cleanup_fullmatches_only_expired_slugged_or_legacy_brief_files PASSED [ 22%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_run_uses_the_explicit_checkout_and_evaluates_its_env_script PASSED [ 22%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_repository_selection_reads_old_or_missing_stores_without_creating_them PASSED [ 22%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_missing_home_prevents_the_ops_fallback[None-None-ergane] PASSED [ 23%]
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_wake_overflow_all_events_command_names_its_folder[ergane] PASSED [ 25%]
============================= 351 passed in 33.94s =============================
```

One fixture brief: 2,853 characters, 2,853 UTF-8 bytes.
Its first 20 lines, from the same in-process fixture with a fixed clock and
stubbed live reads:

```text
# plate-solver operator brief, 12:00 PM CST Dec 15 (SessionStart: startup)
Built just now from live sources by operator/session-brief.py. Where it disagrees with a compaction summary or the packet, this is newer. If the bounds below are unavailable, treat every action as an ask.

## Operators
There is no seat, so every session in this checkout acts within the bounds below. Queued actions are claimed through rows.py, so two sessions never run one.

## Floor
- Workers (host-wide): ergane-worker@fixture.service running
- ESCALATIONS PENDING (host-wide): 1. Each expires on its own clock.
  - waiting since 2026-12-15T17:00Z
- Running workflows (host-wide): 1; 2 total including escalations
  - WorkGraph building since 2026-12-15T16:00Z
- All running workflows: cd /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us2/.factory-tmp/us2-sample-mp1sbr0p/tools-checkout && eval "$(scripts/ergane-env.sh)" && ~/.temporalio/bin/temporal workflow list --namespace factory --query "ExecutionStatus='Running'"
- main tip on GitHub: 12345678
- Operator checkout: target-branch at deadbeef, 2 uncommitted path(s)

## Wake daemon (dry-run)
No wake recorded in /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us2/.factory-tmp/us2-sample-mp1sbr0p/ops/operator/operator.db yet. Nothing watches the floor until the timer has run once.

## Bounds (operator/bounds.yaml)
```

The implementation checkpoint estimated 70,337 diff bytes, above the preferred
65,536 bytes; work continued under the plan's explicit owner exception (trap 22).
The final raw estimate is 78000 bytes. This is only an estimate; the factory
owns the native output-size and hygiene measurement at handoff.

```text
$ git diff 467712f6236c2ad49bb232d5279f78ca8f68f4e8 --stat
 operator/README.md                                 |   5 +-
 operator/session-brief.py                          | 220 ++++++--
 .../artifacts/us2-evidence.md                      |  88 +++
 ...st_285_us4_the_brief_fits_the_hook_and_warns.py |  33 +-
 ...est_285_us6_unreconciled_sessions_are_listed.py |   3 +-
 ...85_us7_the_whole_brief_prints_with_its_sizes.py |  12 +-
 ...s2_a_repository_brief_reads_its_own_checkout.py | 622 +++++++++++++++++++++
 7 files changed, 917 insertions(+), 66 deletions(-)
```

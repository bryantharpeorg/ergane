# US3 evidence

The unchanged implementation at `512a969a952a93231a6fdaafb68b84f5f2a39518`
was tested first with the new 40-ask control. Every live source was stubbed,
the clock was fixed, and the SQL fixture was in the worktree test folder.

Command:

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us3_every_open_row_has_one_line.py::test_all_forty_open_asks_have_a_line_oldest_first --tb=short
```

Pasted output:

```text
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us3/.venv/bin/python
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us3
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 1 item

tests/test_285_us3_every_open_row_has_one_line.py::test_all_forty_open_asks_have_a_line_oldest_first FAILED [100%]

=================================== FAILURES ===================================
______________ test_all_forty_open_asks_have_a_line_oldest_first _______________
tests/test_285_us3_every_open_row_has_one_line.py:85: in test_all_forty_open_asks_have_a_line_oldest_first
    assert header == "40 open, oldest first."
E   AssertionError: assert '40 open, 12 ...oldest first.' == '40 open, oldest first.'
E
E     - 40 open, oldest first.
E     + 40 open, 12 shown, oldest first.
E     ?         ++++++++++
=========================== short test summary info ============================
FAILED tests/test_285_us3_every_open_row_has_one_line.py::test_all_forty_open_asks_have_a_line_oldest_first
============================== 1 failed in 0.22s ===============================
```

The factory owns the native output/hygiene check; no factory CLI was run.
Only the story's development checks run here, with live sources stubbed.

## Development check

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us3_every_open_row_has_one_line.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_operator_bounds.py
```

Pasted output (all new node ids, collection total and final result; routine
passing node ids and timings from the preserved modules omitted):

```text
collecting ... collected 206 items
tests/test_285_us3_every_open_row_has_one_line.py::test_all_forty_open_asks_have_a_line_oldest_first PASSED [  0%]
tests/test_285_us3_every_open_row_has_one_line.py::test_all_nine_active_grants_have_ages_and_closed_grants_never_show PASSED [  0%]
tests/test_285_us3_every_open_row_has_one_line.py::test_all_eight_open_work_rows_keep_their_line_form_latest_first PASSED [  1%]
tests/test_285_us3_every_open_row_has_one_line.py::test_all_pending_and_claimed_queue_rows_survive_in_expiry_order PASSED [  1%]
tests/test_285_us3_every_open_row_has_one_line.py::test_rows_carry_full_short_and_tiny_views_without_shortening_the_text PASSED [  2%]
tests/test_285_us3_every_open_row_has_one_line.py::test_missing_rows_never_read_the_packet_or_away_log_or_change_a_file[no-database] PASSED [  2%]
tests/test_285_us3_every_open_row_has_one_line.py::test_missing_rows_never_read_the_packet_or_away_log_or_change_a_file[no-asks-table] PASSED [  3%]
tests/test_285_us3_every_open_row_has_one_line.py::test_every_row_section_uses_one_read_only_connection[asks_section] PASSED [  3%]
tests/test_285_us3_every_open_row_has_one_line.py::test_every_row_section_uses_one_read_only_connection[grants_section] PASSED [  4%]
tests/test_285_us3_every_open_row_has_one_line.py::test_every_row_section_uses_one_read_only_connection[queue_section] PASSED [  4%]
tests/test_285_us3_every_open_row_has_one_line.py::test_every_row_section_uses_one_read_only_connection[work_section] PASSED [  5%]
tests/test_285_us3_every_open_row_has_one_line.py::test_main_builds_a_brief_with_rows_stamped_from_the_real_clock PASSED [  5%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[checkout-False-None-True] PASSED [  6%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[checkout-True-None-True] PASSED [  6%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[checkout/operator-True-checkout-True] PASSED [  7%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[worktree-True-checkout-True] PASSED [  7%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[checkout/operator-False-checkout-False] PASSED [  8%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[worktree-False-checkout-False] PASSED [  8%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[worktree-True-None-False] PASSED [  9%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[worktree-True-wrong-False] PASSED [  9%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_requires_the_checkout_or_an_explicit_project_hook[checkout/operator-True-checkout/operator-False] PASSED [ 10%]
tests/test_285_us3_every_open_row_has_one_line.py::test_membership_resolves_paths_and_defaults_to_the_working_directory PASSED [ 10%]
tests/test_285_us3_every_open_row_has_one_line.py::test_floor_counts_every_listed_workflow_and_marks_the_listing_limit[0-0] PASSED [ 11%]
tests/test_285_us3_every_open_row_has_one_line.py::test_floor_counts_every_listed_workflow_and_marks_the_listing_limit[12-15] PASSED [ 11%]
tests/test_285_us3_every_open_row_has_one_line.py::test_floor_counts_every_listed_workflow_and_marks_the_listing_limit[0-1000] PASSED [ 12%]
tests/test_285_us3_every_open_row_has_one_line.py::test_floor_counts_every_listed_workflow_and_marks_the_listing_limit[10-990] PASSED [ 12%]
tests/test_285_us3_every_open_row_has_one_line.py::test_prs_count_all_open_rows_and_mark_the_listing_limit[0] PASSED [ 13%]
tests/test_285_us3_every_open_row_has_one_line.py::test_prs_count_all_open_rows_and_mark_the_listing_limit[20] PASSED [ 13%]
tests/test_285_us3_every_open_row_has_one_line.py::test_prs_count_all_open_rows_and_mark_the_listing_limit[200] PASSED [ 14%]
tests/test_285_us3_every_open_row_has_one_line.py::test_findings_count_all_open_findings_and_give_the_complete_command[False] PASSED [ 14%]
tests/test_285_us3_every_open_row_has_one_line.py::test_findings_count_all_open_findings_and_give_the_complete_command[True] PASSED [ 15%]
tests/test_285_us3_every_open_row_has_one_line.py::test_specs_count_every_state_and_name_the_draft_total_and_command[False] PASSED [ 15%]
tests/test_285_us3_every_open_row_has_one_line.py::test_specs_count_every_state_and_name_the_draft_total_and_command[True] PASSED [ 16%]
tests/test_285_us3_every_open_row_has_one_line.py::test_peer_drops_count_all_recent_matching_files_and_give_the_folder_command[0] PASSED [ 16%]
tests/test_285_us3_every_open_row_has_one_line.py::test_peer_drops_count_all_recent_matching_files_and_give_the_folder_command[12] PASSED [ 16%]
tests/test_285_us3_every_open_row_has_one_line.py::test_source_has_no_packet_fallback_or_away_log_section PASSED [ 17%]
============================= 206 passed in 16.57s =============================
```

## Fixture brief

Built through the source loader and `main()` with the same SQL fixtures as
the tests. All live source functions were stubbed; no live operator state
was opened. The full brief was kept out of the patch.

```text
Brief: 8,566 characters; 40 open asks, 9 active grants, 8 open work rows; fixed clock; live sources stubbed.
First 20 lines:
# Ergane operator brief, 12:00 PM CST Dec 10 (SessionStart: manual)
Built just now from live sources by operator/session-brief.py. Where it disagrees with a compaction summary or the packet, this is newer. If the bounds below are unavailable, treat every action as an ask.

## Operators
There is no seat, so every session in this checkout acts within the bounds below. Queued actions are claimed through rows.py, so two sessions never run one.

## Floor
fixture source

## Wake daemon (dry-run)
fixture source

## Bounds (operator/bounds.yaml)
fixture source

## Open asks
40 open, oldest first.
- ask-00 (2 h old): qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq
- ask-01 (1 h old): qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq
- ask-02 (1 h old): qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq
```

The remaining `MAX_CHARS` cut is unchanged for US4 to replace.

## Change summary

`git diff --stat 512a969a952a93231a6fdaafb68b84f5f2a39518` before adding this summary:

```text
 operator/session-brief.py                          | 193 +++++----
 .../artifacts/us3-evidence.md                      | 124 ++++++
 tests/test_281_us3_the_brief_reads_rows.py         |  93 ++---
 tests/test_282_us2_a_turns_tools_are_closed.py     |   4 +-
 tests/test_285_us3_every_open_row_has_one_line.py  | 448 +++++++++++++++++++++
 5 files changed, 718 insertions(+), 144 deletions(-)
```

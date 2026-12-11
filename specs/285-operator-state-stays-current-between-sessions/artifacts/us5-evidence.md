# US5 evidence

## Failing control on unchanged implementation

Command:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us5_stale_and_done_items_come_first.py
```

Output excerpt:

```text
tests/test_285_us5_stale_and_done_items_come_first.py::test_an_eight_day_ask_is_stale FAILED [100%]
>       assert body.items[0].full.startswith("- old-ask STALE — close or keep (")
E       AssertionError: assert False
E        +      where '- old-ask (8 d old): Question?' = Item(id='old-ask', full='- old-ask (8 d old): Question?', short='- old-ask (8 d old): Question?', tiny='- old-ask', flag='').full
FAILED tests/test_285_us5_stale_and_done_items_come_first.py::test_an_eight_day_ask_is_stale
============================== 1 failed in 0.24s ===============================
```

All sources were stubbed; the clock, database, checkout and both temporary brief
folders were test-owned. No live operator state or factory CLI was used.

## Development check

Command:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us1_rows_keep_their_time_session_and_review.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_282_us2_a_turns_tools_are_closed.py
```

Output excerpts (US5 tests and final total; intervening preserved tests omitted):

```text
collecting ... collected 467 items
tests/test_285_us5_stale_and_done_items_come_first.py::test_an_eight_day_ask_is_stale PASSED [  0%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_thresholds_are_strict_stale_leads_and_ask_override_is_read PASSED [  0%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_kept_until_tomorrow_reappears_after_the_date[ask-asks_section-8] PASSED [  0%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_kept_until_tomorrow_reappears_after_the_date[grant-grants_section-15] PASSED [  0%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_kept_until_tomorrow_reappears_after_the_date[work-work_section-4] PASSED [  1%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[0-ERGANE_BRIEF_STALE_ASK_DAYS-7] PASSED [  1%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[0-ERGANE_BRIEF_STALE_GRANT_DAYS-14] PASSED [  1%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[0-ERGANE_BRIEF_STALE_WORK_DAYS-3] PASSED [  1%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[366-ERGANE_BRIEF_STALE_ASK_DAYS-7] PASSED [  1%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[366-ERGANE_BRIEF_STALE_GRANT_DAYS-14] PASSED [  2%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[366-ERGANE_BRIEF_STALE_WORK_DAYS-3] PASSED [  2%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[1.5-ERGANE_BRIEF_STALE_ASK_DAYS-7] PASSED [  2%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[1.5-ERGANE_BRIEF_STALE_GRANT_DAYS-14] PASSED [  2%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[1.5-ERGANE_BRIEF_STALE_WORK_DAYS-3] PASSED [  2%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[bad-ERGANE_BRIEF_STALE_ASK_DAYS-7] PASSED [  3%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[bad-ERGANE_BRIEF_STALE_GRANT_DAYS-14] PASSED [  3%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_invalid_stale_knobs_are_reported_like_warning_knobs[bad-ERGANE_BRIEF_STALE_WORK_DAYS-3] PASSED [  3%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_each_stale_knob_can_change_its_own_threshold PASSED [  3%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_three_done_forms_lead_before_stale_without_database_writes PASSED [  4%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_killed_and_running_epics_are_not_done_and_running_result_is_never_read PASSED [  4%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_false_checks_leave_the_age_label[{"state":"OPEN"}] PASSED [  4%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_false_checks_leave_the_age_label[{"state":"CLOSED"}] PASSED [  4%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_every_read_error_is_local_and_every_row_is_printed[error0] PASSED [  4%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_every_read_error_is_local_and_every_row_is_printed[error1] PASSED [  5%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_every_read_error_is_local_and_every_row_is_printed[error2] PASSED [  5%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_every_read_error_is_local_and_every_row_is_printed[error3] PASSED [  5%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_done_budget_is_shared_across_sections_and_reads_use_the_remainder PASSED [  5%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_two_hanging_reads_spend_at_most_ten_seconds_and_leave_remaining_checks_unread PASSED [  5%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_twenty_distinct_conditions_per_build_and_cached_duplicates PASSED [  6%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_attention_is_under_title_after_knobs_and_turns_name_no_verbs PASSED [  6%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_short_and_tiny_fit_tiers_preserve_done_and_stale_beside_ids PASSED [  6%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_warning_lists_stale_by_kind_and_truncates_at_whole_ids PASSED [  6%]
tests/test_285_us5_stale_and_done_items_come_first.py::test_schema_1_uses_its_own_times_and_has_no_kept_or_done PASSED [  7%]
============================= 467 passed in 31.45s =============================
```

The hanging-read tests advance a fixed monotonic clock by the timeout given to
the stub: two hangs consume exactly 10 seconds, and a partially spent budget
passes 2 seconds to the last read. All later conditions remain unread. The
completion test compares the database dump, bytes and mtime before and after.
US3 and US4 test modules were left unchanged, as was `pending_due`.

The full declared gates and the native output measurement are left to the
factory. No factory CLI was searched for or invoked.

## Brief excerpt

Built in-process through `main --text`, with the same isolated loader, fixed
clock, temporary schema-2 database and stubbed live sources as the tests. The
database contained an eight-day ask, fifteen-day grant, four-day work row and a
grant whose pull request read returned merged. Output size and first 20 lines:

```text
Brief size: 1310 characters (stdout, including final newline)
# Ergane operator brief, 12:00 PM CST Dec 15 (SessionStart: manual)
Built just now from live sources by operator/session-brief.py. Where it disagrees with a compaction summary or the packet, this is newer. If the bounds below are unavailable, treat every action as an ask.
1 done and 3 stale items lead their sections. They are closed or kept on Bryan's word: rows.py answer, close-grant or close-work closes one; rows.py keep --kind <ask|grant|work> --id <id> --until <UTC time> --note <why> keeps it.

## Operators
There is no seat, so every session in this checkout acts within the bounds below. Queued actions are claimed through rows.py, so two sessions never run one.

## Floor
fixture source

## Wake daemon (dry-run)
fixture source

## Bounds (operator/bounds.yaml)
fixture source

## Open asks
1 open, oldest first.
- ask-old STALE — close or keep (8 d old): Question?

```

## Diff statistics

`git diff --stat 708dfea7a9ec1dc15deb91f19a13a471110f7847`, captured before
appending this final evidence:

```text
 operator/session-brief.py                          | 245 ++++++++++---
 .../artifacts/us5-evidence.md                      |  23 ++
 ...test_285_us5_stale_and_done_items_come_first.py | 392 +++++++++++++++++++++
 3 files changed, 619 insertions(+), 41 deletions(-)
```

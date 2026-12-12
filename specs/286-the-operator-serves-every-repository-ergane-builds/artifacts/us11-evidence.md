# US11 evidence

Failing control on unchanged source at `13521bf6620e8827e73ca96210ccdf77ce5fcbd8`:

```text
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_a_registered_repository_brief_needs_no_ergane_checkout FAILED [100%]
>       assert (code, err) == (0, "")
E       AssertionError: assert (2, 'session-...s required\n') == (0, '')
============================== 1 failed in 0.22s ===============================
```

The control execs source without `__file__`, fixes the clock and intercepts
every live command. All state paths belong to its temporary fixture.
Symbols govern the plan's moved line anchors. No factory output-check CLI
or complete declared gates were run; independent verification owns those.

Development command (full log stays in ignored `.factory-tmp/us11-development.log`):

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py tests/test_operator_bounds.py tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_286_us3_each_repository_sees_its_own_rows.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_286_us4_the_wake_records_each_repository.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_281_us3_the_brief_reads_rows.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
```

Passing output, one representative parameter case for each new test name:

```text
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_a_registered_repository_brief_needs_no_ergane_checkout[--sizes---repo] PASSED [  0%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_the_home_brief_still_refuses_without_a_checkout[home] PASSED [  1%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_only_pr_and_spec_done_conditions_read_the_repository_without_a_checkout PASSED [  1%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_no_checkout_never_uses_its_ambient_default_for_a_command_or_folder PASSED [  1%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_the_home_hook_still_refuses_without_recording[None] PASSED [  2%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_checkout_free_hook_membership_is_resolved_before_loading_rows PASSED [  2%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_prompt_stop_and_end_use_the_same_rows_and_print_the_running_copy[False-False] PASSED [  2%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_every_overflow_notice_names_the_running_copy[written-False-False] PASSED [  3%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_fit_without_main_keeps_the_exact_landed_command_by_default[ergane] PASSED [  6%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_repeated_main_resets_checkout_presence_and_keeps_packaged_home_arguments PASSED [  7%]
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_skill_describes_the_packaged_command_and_explicit_checkout_word_for_word PASSED [  7%]
======================== 581 passed in 74.26s (0:01:14) ========================
```

The 42 new cases cover repository selectors and output modes; preserved home refusals;
checkout-free done reads and folder validation; prompt, Stop and end recording;
all five overflow notice paths under both executable and checkout choices;
the default `HAS_CHECKOUT` contract; and every prescribed skill sentence.
The other 539 cases preserve earlier behaviour; their modules are unedited except
285 US7's explicitly listed skill assertions. No real operator state was used.

Final assembled diff estimate (git only; the factory owns the authoritative measurement):

```text
$ git diff 13521bf6620e8827e73ca96210ccdf77ce5fcbd8 --stat
 operator/session-brief.py                          |  89 +++--
 operator/session-hook.py                           |  21 +-
 operator/skills/ergane-brief/SKILL.md              |  22 +-
 .../artifacts/us11-evidence.md                     |  61 ++++
 ...85_us7_the_whole_brief_prints_with_its_sizes.py |   9 +-
 ...11_the_brief_and_hook_run_without_a_checkout.py | 387 +++++++++++++++++++++
 6 files changed, 542 insertions(+), 47 deletions(-)
$ git diff 13521bf6620e8827e73ca96210ccdf77ce5fcbd8 | wc -c
44023
```

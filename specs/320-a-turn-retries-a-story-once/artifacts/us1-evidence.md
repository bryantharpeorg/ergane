# US1 development evidence

## The tests on the unchanged base

`operator/act.py`, `turn.md` and `README.md` as at `fd912306`, with the final test file:

`uv run pytest -q -p no:cacheprovider --tb=line tests/test_320_us1_a_turn_retries_a_story_once.py`

Module path and failure texts are cut from each line.

```text
FAILED test_us1_s2_a_later_retry_is_refused_and_kill_stays_refused[1]
FAILED test_us1_s2_a_later_retry_is_refused_and_kill_stays_refused[3]
FAILED test_us1_s2_another_repositorys_turn_is_refused_too
FAILED test_us1_s3_the_page_of_scenario_2_is_deferred[1]
FAILED test_us1_s3_the_page_of_scenario_2_is_deferred[3]
FAILED test_us1_s4_epic_317s_first_page_is_pressed_and_the_other_four_are_left[1]
FAILED test_us1_s4_epic_317s_first_page_is_pressed_and_the_other_four_are_left[2]
FAILED test_us1_s4_epic_317s_first_page_is_pressed_and_the_other_four_are_left[3]
FAILED test_us1_s4_epic_317s_first_page_is_pressed_and_the_other_four_are_left[4]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[none]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[failed-retry]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[failed-pause]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[none-pause]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[passed-pause]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[passed-under-ten-minutes]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[passed-then-failed]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[judge-down-then-failed]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[judge-down-empty]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[earlier-run-passed]
FAILED test_us1_s6_every_other_page_is_left_to_bryan[earlier-run-judge-down]
FAILED test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred[fails]
FAILED test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred[not-json]
FAILED test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred[a-list]
FAILED test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred[no-info]
FAILED test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred[null-info]
FAILED test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred[null]
FAILED test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred[no-timestamp]
FAILED test_us1_s8_an_unreadable_start_refuses_the_press_and_is_deferred[no-zone]
FAILED test_us1_s8_a_stored_time_that_is_no_timestamp_refuses_too[escalations-resolved_at]
FAILED test_us1_s8_a_stored_time_that_is_no_timestamp_refuses_too[verification_results-finished_at]
FAILED test_us1_s10_turn_md_leaves_the_page_and_stays_within_6000_characters
FAILED test_us1_s10_readme_states_the_rule_in_its_own_paragraph
======================== 32 failed, 19 passed in 12.55s ========================
```

Already passing on the base: every test of scenarios 1, 5, 7 and 9, and scenario 4's first page.

## The development command, with the change

The command is the plan's `checks.development`, run after the last code and test edit:

```text
======================== 452 passed in 96.14s (0:01:36) ========================
```

`git status --short`, with the code and tests already committed:

```text
?? specs/320-a-turn-retries-a-story-once/artifacts/us1-evidence.md
```

# US2 evidence: a change becomes an event with a class

All runs are against fake sources (plan trap 9). No test calls `temporal`,
`gh`, `git` or `ergane`: US1's recording runner answers every read, and the
store is a SQLite file built with `factory.verify.store`'s own DDL.

## The failing control, on the unchanged base (T008)

`tests/test_280_us2_a_change_becomes_an_event.py` was written first, holding
only `test_a_node_that_becomes_merged_is_a_milestone`. Run with
`operator/wake.py` as US1 landed it (`d13d6c3`):

```
uv run pytest -q tests/test_280_us2_a_change_becomes_an_event.py

>       found = rig[0].classify(base, current, {}, {"epic-1-a": "ergane"}, TAKEN)
                ^^^^^^^^^^^^^^^^^^
E       AttributeError: module 'wake_280_us1' has no attribute 'classify'

tests/test_280_us2_a_change_becomes_an_event.py:39: AttributeError
FAILED tests/test_280_us2_a_change_becomes_an_event.py::test_a_node_that_becomes_merged_is_a_milestone
============================== 1 failed in 0.18s ===============================
```

Two runs before that one failed for the wrong reason, a mistake in the
control itself (it did not take the fixture as an argument). They are not
the control and are not counted.

## The passing run (T012)

```
uv run pytest -q tests/test_280_us2_a_change_becomes_an_event.py

============================== 34 passed in 3.75s ===============================
```

| Scenario | Test |
| --- | --- |
| US2-S1 | `test_a_new_pending_escalation_is_one_deadline`: one `deadline` / `escalation_pending` row that would start a deadline turn, and nothing when the next wake sees it still pending |
| US2-S2 | `test_a_new_question_needs_judgment_and_near_its_expiry_is_a_deadline` (the hour closes at exactly 3600 seconds and at 0; an expiry in another zone is honoured), `test_a_question_near_its_expiry_is_recorded_once` (four wakes inside the hour leave one row) |
| US2-S3 | `test_a_node_that_becomes_merged_is_a_milestone`, `test_a_node_s_new_state_is_an_event_or_noise`, `test_a_new_or_a_vanished_node_is_noise` |
| US2-S4 | `test_the_first_rule_for_an_ended_epic_that_matches_decides` (all four rules, in order, and the nodes' final states), `test_an_epic_that_left_the_running_list_is_read_by_its_run_id`, `test_a_final_status_that_cannot_be_read_ends_the_epic_unreadably`, `test_a_new_run_of_an_epic_is_a_start_and_the_old_run_an_end` |
| US2-S5 | `test_an_epic_that_becomes_paused_needs_judgment_unless_one_of_its_questions_is_pending` |
| US2-S6 | `test_a_moved_landing_tip_is_a_milestone` |
| US2-S7 | `test_only_ergane_s_epics_are_recorded_and_another_repository_s_are_counted`, `test_an_unreadable_checkout_origin_leaves_every_target_unknown`, `test_every_way_of_naming_a_repository_normalizes_to_one`, `test_another_repository_s_question_near_its_expiry_is_counted_not_recorded` |
| US2-S8 | `test_the_same_change_recorded_twice_leaves_one_row` (`event_id` equals the SHA-256 of kind and subject; the row keeps the wake that first recorded it), `test_a_new_run_of_an_epic_is_a_start_and_the_old_run_an_end` |
| US2-S9 | `test_the_first_ok_wake_records_only_what_waits_on_the_operator` |
| FR-003, kept | `test_an_unavailable_wake_classifies_nothing` |

## Control: the tests fail when `classify` is weakened

A passing suite shows little on its own, so `operator/wake.py` was weakened
one way at a time and the module run against each weakened copy (by hand, not
a committed test; the file was restored byte for byte afterwards). Every one
turned tests red:

```
pause with a pending question still gives epic_paused: RED   1 failed, 33 passed
near-expiry window open at 0:                       RED   1 failed, 33 passed
another repository's epics recorded, not counted:   RED   2 failed, 32 passed
first wake also classifies epics:                   RED   9 failed, 25 passed
noise never counted:                                RED   4 failed, 30 passed
event_id ignores the subject:                       RED   2 failed, 32 passed
ended nodes read from the base, not the final:      RED   8 failed, 26 passed
ended rule: a missing execution status is readable:       RED  1 failed, 33 passed
ended rule: a missing final answer is readable:             RED  2 failed, 32 passed
ended rule: KILLED no longer wins over the status:         RED  3 failed, 31 passed
ended rule: COMPLETED/COMPLETED needs judgment, not a milestone: RED 1 failed, 33 passed
```

## US1's test module: three tests fail, and the story cannot fix them

The plan asks for this development command, with US1's module unedited:

```
uv run pytest -q tests/test_280_us2_a_change_becomes_an_event.py tests/test_280_us1_a_wake_records_the_floor.py
```

With the US2 design as the plan gives it, 9 of US1's 12 tests pass and 3 fail:

```
FAILED test_a_wake_records_the_floor
FAILED test_an_unchanged_floor_keeps_the_digest_and_stores_no_snapshot
FAILED test_every_command_is_a_read_and_nothing_else_is_written
```

Each fails on an assertion that the US2 design contradicts, not on a defect
in the code under test:

- `test_a_wake_records_the_floor` (line 171) asserts `SELECT * FROM events`
  is empty, and `test_an_unchanged_floor_keeps_the_digest_and_stores_no_snapshot`
  (line 182) asserts the event count is 0. Their floor holds a pending
  escalation on the first `ok` wake. US2-S9 and US2-S1 require one row for it.
- `test_every_command_is_a_read_and_nothing_else_is_written` (line 354)
  asserts the exact list of commands two wakes run, and it allows no
  `git remote get-url` inside a wake. FR-007 requires each epic's
  `target_repo` to be resolved through `CliSources.remote_url`, which runs
  `git -C <path> remote get-url origin` once for the operator checkout and
  once per distinct `target_repo` in each wake. Each of those is still a read
  the module's own `is_a_read` accepts.

US1's module is outside this story's write scope, so it was left unedited.
An operator question about it is open; see the story's final message.

## What the plan does not record

- **A question of another repository's epic, near its expiry, is counted on
  every wake of its last hour.** It is never recorded, as FR-007 requires, but
  `skipped_other` adds one for it on each wake inside the hour, because
  `classify` is pure and cannot know that an earlier wake already counted it.
- **An epic that left the running list, and that the sources said nothing
  about, ends unreadably.** `classify` treats a missing `ended` entry as a
  final status that could not be read, so a vanished run is never dropped.
- **An ended run is recorded before a run that replaces it.** The plan's
  table does not fix an order between `epic_completed` for `run-1` and
  `epic_started` for `run-2`; this story records the end first.

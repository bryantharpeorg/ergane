# US2 development evidence

Red development command on the unchanged implementation, with `--tb=line`:

```text
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_outage_records_before_one_page_and_renders_the_hold
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_retry_scores_the_same_diff_with_a_new_job_without_rebuilding
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_retry_during_an_outage_pages_again_then_kill_ends_it
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_an_ending_answer_never_lands_or_pages_again[KILL]
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_an_ending_answer_never_lands_or_pages_again[KILL_EPIC]
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_an_ending_answer_never_lands_or_pages_again[STALE_ANSWER]
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_undelivered_retry_waits_while_an_independent_node_lands
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_subscription_outage_holds_without_another_builder[codex]
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_subscription_outage_holds_without_another_builder[claude-code]
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_an_answered_judge_keeps_the_existing_ladder[FAIL]
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_stop_during_unavailable_scoring_never_raises_a_hold
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_stop_closes_the_builder_bracket_while_a_hold_is_paused
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_expiry_notices_name_the_recorded_default_and_the_stale_reply_claims_no_kill
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_compose_only_blocks_unavailable_when_the_caller_requests_it
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_silence_rescores_three_times_then_pauses_until_resume
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_retry_pressed_at_the_cap_still_rescores_and_next_page_keeps_the_cap
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_a_pressed_pause_keeps_the_attempt_for_resume
FAILED tests/test_315_us2_an_unjudged_story_is_held.py::test_resume_during_an_outage_pages_and_pauses_again_without_ending_the_node
============ 18 failed, 434 passed, 2 warnings in 130.23s (0:02:10) ============
```

The absent-field assertion in the FAIL control was corrected before implementation.
The focused red rerun on the unchanged implementation (`--tb=line`) reported:

```text
=================== 17 failed, 3 passed, 1 warning in 15.41s ===================
```

Pause tests disable automatic clock skipping and advance finite intervals: an
untimed hold otherwise lets the test server jump to its ten-year execution timeout.
The factory's output check and complete declared gates are left to handoff;
no factory CLI was run.

Green development command (the plan's full development selection, with its
`TMPDIR` and `--basetemp` recipe):

```text
================= 453 passed, 2 warnings in 121.24s (0:02:01) ==================
```

`git status --short` before the handoff commit:

```text
 M docs/architecture.md
 M docs/subscription-judge.md
 M factory/activities/verify_activities.py
 M factory/notify/messages.py
 M factory/notify/service.py
 M factory/verify/judge.py
 M factory/verify/models.py
 M factory/workgraph/models.py
 M factory/workgraph/workflow.py
 M specs/315-a-story-lands-only-after-its-judge-scores-it/artifacts/us2-evidence.md
 M tests/test_195_us5_scorer_boundary.py
 M tests/test_288_us3_a_subscription_judge_falls_back_loudly.py
 M tests/test_315_us2_an_unjudged_story_is_held.py
 M tests/test_interpreter.py
 M tests/test_subscription_judge_workflow.py
```

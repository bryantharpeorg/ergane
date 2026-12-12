# US1 development evidence

Failing control on unchanged production code, using the prescribed development command.

```text
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/287-a-turn-can-act-and-the-wake-reaps-it/us1/.venv/bin/python
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/287-a-turn-can-act-and-the-wake-reaps-it/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 116 items

tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_a_collected_ordinary_turn_finishes_an_answered_question_with_a_lapsed_lease FAILED [  0%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_fresh_deadline_claims_then_starts_a_bounded_unit PASSED [  1%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_main_records_the_same_wake_then_acts PASSED [  2%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_act_writes_nothing[args0-False] PASSED [  3%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_act_writes_nothing[args1-False] PASSED [  4%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_act_writes_nothing[args2-False] PASSED [  5%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_act_writes_nothing[args3-True] PASSED [  6%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_the_brief_adds_turns_after_counts_under_the_original_title PASSED [  6%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_the_unit_uses_the_declared_command_and_rendered_settings PASSED [  7%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_deadlines_bypass_a_running_ordinary_turn_and_judgment_waits_then_runs PASSED [  8%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_caps_hold_ordinary_but_never_deadlines_and_later_release[6-3590-held: cap 6/h] PASSED [  9%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_caps_hold_ordinary_but_never_deadlines_and_later_release[60-86390-held: cap 60/24h] PASSED [ 10%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed[Current week (all models): 50% used-held: usage 50%] PASSED [ 11%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed[Current week (all models): 73% used-held: usage 73%] PASSED [ 12%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed[Current week (Fable): 1% used-held: usage unreadable] PASSED [ 12%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed[text3-held: usage unreadable] PASSED [ 13%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_successful_usage_read_is_reused_for_the_next_ordinary_turn PASSED [ 14%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_reap_records_handled_results_finishes_claims_and_copies_transcripts[escalation_pending-deadline-RETRY-False] PASSED [ 15%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_reap_records_handled_results_finishes_claims_and_copies_transcripts[question_near_expiry-deadline-answered-False] PASSED [ 16%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_reap_records_handled_results_finishes_claims_and_copies_transcripts[question_new-needs_judgment-None-True] PASSED [ 17%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_reap_records_handled_results_finishes_claims_and_copies_transcripts[node_failed-needs_judgment-None-False] PASSED [ 18%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[None-None-killed] PASSED [ 18%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result1-None-failed] PASSED [ 19%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result2-None-unhandled] PASSED [ 20%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result3-EXPIRED-unhandled] PASSED [ 21%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[not json] PASSED [ 22%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[[]] PASSED [ 23%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[{"type":"result"}] PASSED [ 24%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_starting_unit_gets_five_minutes_and_never_started_does_not_spend_a_retry PASSED [ 25%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_claim_exit_status_controls_starting_and_refusals_leave_no_turn[1-False-None] PASSED [ 25%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_claim_exit_status_controls_starting_and_refusals_leave_no_turn[3-False-held: claim exit 3] PASSED [ 26%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_claim_exit_status_controls_starting_and_refusals_leave_no_turn[5-True-None] PASSED [ 27%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_failed_systemd_launch_records_the_error_and_can_be_retried PASSED [ 28%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_candidates_filter_targets_age_pending_and_finished_or_live_claims PASSED [ 29%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_each_deadline_starts_before_the_oldest_ordinary_candidate PASSED [ 30%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_launcher_selects_act_only_for_nonempty_lanes[None] PASSED [ 31%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_launcher_selects_act_only_for_nonempty_lanes[] PASSED [ 31%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_launcher_selects_act_only_for_nonempty_lanes[deadline,judgment] PASSED [ 32%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_finish_failure_keeps_a_turn_reapable PASSED [ 33%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_default_runner_uses_the_named_checkout_and_fixed_env_wrapper PASSED [ 34%]
tests/test_282_us4_a_queued_action_runs_once.py::test_a_later_epic_completion_makes_the_pending_row_due PASSED [ 35%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_transitions_only_a_past_pending_row_and_logs_once PASSED [ 36%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[pending-False] PASSED [ 37%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[claimed-True] PASSED [ 37%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[done-True] PASSED [ 38%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[failed-True] PASSED [ 39%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[expired-True] PASSED [ 40%]
tests/test_282_us4_a_queued_action_runs_once.py::test_due_queue_claims_and_starts_an_ordinary_turn_with_the_exact_command PASSED [ 41%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_lane_expires_pending_without_starting_a_turn PASSED [ 42%]
tests/test_282_us4_a_queued_action_runs_once.py::test_without_queue_lane_the_brief_labels_due_through_one_read_only_connection PASSED [ 43%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[epic] PASSED [ 43%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[node] PASSED [ 44%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[landing] PASSED [ 45%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[no-event] PASSED [ 46%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-epic] PASSED [ 47%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-node] PASSED [ 48%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[node-wrong-epic] PASSED [ 49%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-node-state] PASSED [ 50%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-epic-status] PASSED [ 50%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-kind] PASSED [ 51%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[older] PASSED [ 52%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[same-epic] PASSED [ 53%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[same-node] PASSED [ 54%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[same-landing] PASSED [ 55%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[unknown] PASSED [ 56%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[extra] PASSED [ 56%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[status] PASSED [ 57%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[missing-node] PASSED [ 58%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[combination] PASSED [ 59%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[integer] PASSED [ 60%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[false] PASSED [ 61%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[string] PASSED [ 62%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[epic-type] PASSED [ 62%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[node-type] PASSED [ 63%]
tests/test_282_us4_a_queued_action_runs_once.py::test_missing_event_tables_leave_the_brief_as_it_was[events] PASSED [ 64%]
tests/test_282_us4_a_queued_action_runs_once.py::test_missing_event_tables_leave_the_brief_as_it_was[wakes] PASSED [ 65%]
tests/test_282_us4_a_queued_action_runs_once.py::test_running_turn_suppresses_only_its_own_due_label PASSED [ 66%]
tests/test_282_us4_a_queued_action_runs_once.py::test_inactive_grants_hold_due_rows_without_claiming[spent] PASSED [ 67%]
tests/test_282_us4_a_queued_action_runs_once.py::test_inactive_grants_hold_due_rows_without_claiming[revoked] PASSED [ 68%]
tests/test_282_us4_a_queued_action_runs_once.py::test_inactive_grants_hold_due_rows_without_claiming[superseded] PASSED [ 68%]
tests/test_282_us4_a_queued_action_runs_once.py::test_requirements_are_read_once_per_wake_and_a_drained_floor_releases_rows PASSED [ 69%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unreadable_requirements_hold_without_claiming[unreadable] PASSED [ 70%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unreadable_requirements_hold_without_claiming[timeout] PASSED [ 71%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unreadable_requirements_hold_without_claiming[oserror] PASSED [ 72%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_requirements_hold_without_reading_or_claiming_and_are_bounded PASSED [ 73%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_lane_caps[6-3590-held: cap 6/h] PASSED [ 74%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_lane_caps[60-86390-held: cap 60/24h] PASSED [ 75%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_usage_ceiling[Current week (all models): 50% used-held: usage 50%] PASSED [ 75%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_usage_ceiling[unknown-held: usage unreadable] PASSED [ 76%]
tests/test_282_us4_a_queued_action_runs_once.py::test_judgment_runs_before_queued_actions_and_queue_starts_count_against_caps PASSED [ 77%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unhandled_queue_turn_retries_once_after_lease_then_fails PASSED [ 78%]
tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[unhandled] PASSED [ 79%]
tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[failed] PASSED [ 80%]
tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[killed] PASSED [ 81%]
tests/test_282_us4_a_queued_action_runs_once.py::test_run_row_finished_claim_is_handled_and_never_finished_twice[done] PASSED [ 81%]
tests/test_282_us4_a_queued_action_runs_once.py::test_run_row_finished_claim_is_handled_and_never_finished_twice[failed] PASSED [ 82%]
tests/test_282_us4_a_queued_action_runs_once.py::test_manual_claims_are_never_retried PASSED [ 83%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expired_claim_is_left_live_until_lease_lapses_then_finished_failed PASSED [ 84%]
tests/test_282_us4_a_queued_action_runs_once.py::test_ran_claim_is_not_due_and_never_started_turns_do_not_spend_retries PASSED [ 85%]
tests/test_282_us4_a_queued_action_runs_once.py::test_long_grant_scope_never_truncates_the_run_row_command PASSED [ 86%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events PASSED [ 87%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first PASSED [ 87%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long PASSED [ 88%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named PASSED [ 89%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_database_says_not_installed_and_creates_nothing PASSED [ 90%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so PASSED [ 91%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed PASSED [ 92%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end PASSED [ 93%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_is_after_floor_and_takes_no_path_from_the_file PASSED [ 93%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes PASSED [ 94%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run PASSED [ 95%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_defaults_to_the_home_paths PASSED [ 96%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_current_version_exits_4_and_names_it_without_running_the_wake PASSED [ 97%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake PASSED [ 98%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script PASSED [ 99%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install PASSED [100%]

=================================== FAILURES ===================================
_ test_a_collected_ordinary_turn_finishes_an_answered_question_with_a_lapsed_lease _

rig = <tests.test_287_us1_the_wake_reaps_a_collected_turn.CollectedRig object at 0x7f644cf85e80>

    def test_a_collected_ordinary_turn_finishes_an_answered_question_with_a_lapsed_lease(rig):
        event = rig.event("question_new", "needs_judgment")
        rig.act(("judgment",))
        turn, = rig.turns()
        assert (turn["lane"], turn["outcome"]) == ("ordinary", "running")
        rig.resolve(event, "ANSWERED")
        rig.stop(turn, {"is_error": False, "session_id": turn["session_id"],
                        "permission_denials": [{} for _ in range(11)]})
        rig.lapse(event)
        claim, = rig.sql("SELECT * FROM claims WHERE event_id=?", (event,))
        assert claim["lease_until"] < stamp(NOW) and claim["outcome"] is None

>       rig.act(lanes=())

tests/test_287_us1_the_wake_reaps_a_collected_turn.py:48:
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:96: in act
    load("turns").act_on(self.db, now, set(lanes), runner=self.runner, ops=self.root,
operator/turns.py:500: in act_on
    turn_wake.reap()
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

self = <operator_282_turns.TurnWake object at 0x7f644cf86e40>

    def reap(self):
        for turn in self.conn.execute("SELECT * FROM turns WHERE outcome IN ('starting', 'running')").fetchall():
            status = self.runner(["systemctl", "--user", "is-active", turn["unit"]], timeout=15)
            if status.returncode not in (0, 3):
>               raise RuntimeError(f"systemctl is-active exit {status.returncode}: {status.stderr.strip()}")
E               RuntimeError: systemctl is-active exit 4:

operator/turns.py:238: RuntimeError
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.53s call     tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_lane_caps[60-86390-held: cap 60/24h]
0.35s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_caps_hold_ordinary_but_never_deadlines_and_later_release[60-86390-held: cap 60/24h]
0.28s call     tests/test_282_us4_a_queued_action_runs_once.py::test_ran_claim_is_not_due_and_never_started_turns_do_not_spend_retries
0.26s call     tests/test_282_us4_a_queued_action_runs_once.py::test_unhandled_queue_turn_retries_once_after_lease_then_fails
0.22s call     tests/test_282_us4_a_queued_action_runs_once.py::test_judgment_runs_before_queued_actions_and_queue_starts_count_against_caps
0.21s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_starting_unit_gets_five_minutes_and_never_started_does_not_spend_a_retry
0.19s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_deadlines_bypass_a_running_ordinary_turn_and_judgment_waits_then_runs
0.17s setup    tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_a_collected_ordinary_turn_finishes_an_answered_question_with_a_lapsed_lease
0.16s call     tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[unhandled]
0.16s call     tests/test_282_us4_a_queued_action_runs_once.py::test_expired_claim_is_left_live_until_lease_lapses_then_finished_failed
0.16s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_candidates_filter_targets_age_pending_and_finished_or_live_claims
0.16s call     tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[killed]
0.16s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_each_deadline_starts_before_the_oldest_ordinary_candidate
0.16s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result1-None-failed]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result2-None-unhandled]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[None-None-killed]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[[]]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[{"type":"result"}]
0.15s call     tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[failed]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result3-EXPIRED-unhandled]
=========================== short test summary info ============================
FAILED tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_a_collected_ordinary_turn_finishes_an_answered_question_with_a_lapsed_lease
======================== 1 failed, 115 passed in 11.20s ========================
```

Passing run using the same development command.

```text
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/287-a-turn-can-act-and-the-wake-reaps-it/us1/.venv/bin/python
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/287-a-turn-can-act-and-the-wake-reaps-it/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 123 items

tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_a_collected_ordinary_turn_finishes_an_answered_question_with_a_lapsed_lease PASSED [  0%]
tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_a_collected_turn_without_a_result_is_killed_regardless_of_stdout[inactive] PASSED [  1%]
tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_a_collected_turn_without_a_result_is_killed_regardless_of_stdout[] PASSED [  2%]
tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_a_collected_turn_without_a_result_is_killed_regardless_of_stdout[active] PASSED [  3%]
tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_a_collected_turn_without_a_result_is_killed_regardless_of_stdout[activating] PASSED [  4%]
tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_an_unknown_starting_unit_older_than_five_minutes_is_never_started PASSED [  4%]
tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_an_is_active_error_preserves_the_turn_and_an_active_unit_is_not_reaped PASSED [  5%]
tests/test_287_us1_the_wake_reaps_a_collected_turn.py::test_the_wake_oneshot_uses_a_start_timeout_and_the_readme_explains_it PASSED [  6%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_fresh_deadline_claims_then_starts_a_bounded_unit PASSED [  7%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_main_records_the_same_wake_then_acts PASSED [  8%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_act_writes_nothing[args0-False] PASSED [  8%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_act_writes_nothing[args1-False] PASSED [  9%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_act_writes_nothing[args2-False] PASSED [ 10%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_act_writes_nothing[args3-True] PASSED [ 11%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_the_brief_adds_turns_after_counts_under_the_original_title PASSED [ 12%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_the_unit_uses_the_declared_command_and_rendered_settings PASSED [ 13%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_deadlines_bypass_a_running_ordinary_turn_and_judgment_waits_then_runs PASSED [ 13%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_caps_hold_ordinary_but_never_deadlines_and_later_release[6-3590-held: cap 6/h] PASSED [ 14%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_caps_hold_ordinary_but_never_deadlines_and_later_release[60-86390-held: cap 60/24h] PASSED [ 15%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed[Current week (all models): 50% used-held: usage 50%] PASSED [ 16%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed[Current week (all models): 73% used-held: usage 73%] PASSED [ 17%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed[Current week (Fable): 1% used-held: usage unreadable] PASSED [ 17%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_usage_ceiling_and_unreadable_readings_are_cached_then_refreshed[text3-held: usage unreadable] PASSED [ 18%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_successful_usage_read_is_reused_for_the_next_ordinary_turn PASSED [ 19%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_reap_records_handled_results_finishes_claims_and_copies_transcripts[escalation_pending-deadline-RETRY-False] PASSED [ 20%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_reap_records_handled_results_finishes_claims_and_copies_transcripts[question_near_expiry-deadline-answered-False] PASSED [ 21%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_reap_records_handled_results_finishes_claims_and_copies_transcripts[question_new-needs_judgment-None-True] PASSED [ 21%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_reap_records_handled_results_finishes_claims_and_copies_transcripts[node_failed-needs_judgment-None-False] PASSED [ 22%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[None-None-killed] PASSED [ 23%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result1-None-failed] PASSED [ 24%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result2-None-unhandled] PASSED [ 25%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result3-EXPIRED-unhandled] PASSED [ 26%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[not json] PASSED [ 26%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[[]] PASSED [ 27%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[{"type":"result"}] PASSED [ 28%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_starting_unit_gets_five_minutes_and_never_started_does_not_spend_a_retry PASSED [ 29%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_claim_exit_status_controls_starting_and_refusals_leave_no_turn[1-False-None] PASSED [ 30%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_claim_exit_status_controls_starting_and_refusals_leave_no_turn[3-False-held: claim exit 3] PASSED [ 30%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_claim_exit_status_controls_starting_and_refusals_leave_no_turn[5-True-None] PASSED [ 31%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_failed_systemd_launch_records_the_error_and_can_be_retried PASSED [ 32%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_candidates_filter_targets_age_pending_and_finished_or_live_claims PASSED [ 33%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_each_deadline_starts_before_the_oldest_ordinary_candidate PASSED [ 34%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_launcher_selects_act_only_for_nonempty_lanes[None] PASSED [ 34%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_launcher_selects_act_only_for_nonempty_lanes[] PASSED [ 35%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_launcher_selects_act_only_for_nonempty_lanes[deadline,judgment] PASSED [ 36%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_finish_failure_keeps_a_turn_reapable PASSED [ 37%]
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_default_runner_uses_the_named_checkout_and_fixed_env_wrapper PASSED [ 38%]
tests/test_282_us4_a_queued_action_runs_once.py::test_a_later_epic_completion_makes_the_pending_row_due PASSED [ 39%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_transitions_only_a_past_pending_row_and_logs_once PASSED [ 39%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[pending-False] PASSED [ 40%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[claimed-True] PASSED [ 41%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[done-True] PASSED [ 42%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[failed-True] PASSED [ 43%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expire_refuses_without_writing[expired-True] PASSED [ 43%]
tests/test_282_us4_a_queued_action_runs_once.py::test_due_queue_claims_and_starts_an_ordinary_turn_with_the_exact_command PASSED [ 44%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_lane_expires_pending_without_starting_a_turn PASSED [ 45%]
tests/test_282_us4_a_queued_action_runs_once.py::test_without_queue_lane_the_brief_labels_due_through_one_read_only_connection PASSED [ 46%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[epic] PASSED [ 47%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[node] PASSED [ 47%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[landing] PASSED [ 48%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[no-event] PASSED [ 49%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-epic] PASSED [ 50%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-node] PASSED [ 51%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[node-wrong-epic] PASSED [ 52%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-node-state] PASSED [ 52%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-epic-status] PASSED [ 53%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[wrong-kind] PASSED [ 54%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[older] PASSED [ 55%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[same-epic] PASSED [ 56%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[same-node] PASSED [ 56%]
tests/test_282_us4_a_queued_action_runs_once.py::test_pending_due_and_the_brief_agree_over_the_same_events[same-landing] PASSED [ 57%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[unknown] PASSED [ 58%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[extra] PASSED [ 59%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[status] PASSED [ 60%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[missing-node] PASSED [ 60%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[combination] PASSED [ 61%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[integer] PASSED [ 62%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[false] PASSED [ 63%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[string] PASSED [ 64%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[epic-type] PASSED [ 65%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_conditions_are_not_due_are_held_and_get_no_brief_label[node-type] PASSED [ 65%]
tests/test_282_us4_a_queued_action_runs_once.py::test_missing_event_tables_leave_the_brief_as_it_was[events] PASSED [ 66%]
tests/test_282_us4_a_queued_action_runs_once.py::test_missing_event_tables_leave_the_brief_as_it_was[wakes] PASSED [ 67%]
tests/test_282_us4_a_queued_action_runs_once.py::test_running_turn_suppresses_only_its_own_due_label PASSED [ 68%]
tests/test_282_us4_a_queued_action_runs_once.py::test_inactive_grants_hold_due_rows_without_claiming[spent] PASSED [ 69%]
tests/test_282_us4_a_queued_action_runs_once.py::test_inactive_grants_hold_due_rows_without_claiming[revoked] PASSED [ 69%]
tests/test_282_us4_a_queued_action_runs_once.py::test_inactive_grants_hold_due_rows_without_claiming[superseded] PASSED [ 70%]
tests/test_282_us4_a_queued_action_runs_once.py::test_requirements_are_read_once_per_wake_and_a_drained_floor_releases_rows PASSED [ 71%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unreadable_requirements_hold_without_claiming[unreadable] PASSED [ 72%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unreadable_requirements_hold_without_claiming[timeout] PASSED [ 73%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unreadable_requirements_hold_without_claiming[oserror] PASSED [ 73%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unknown_requirements_hold_without_reading_or_claiming_and_are_bounded PASSED [ 74%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_lane_caps[6-3590-held: cap 6/h] PASSED [ 75%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_lane_caps[60-86390-held: cap 60/24h] PASSED [ 76%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_usage_ceiling[Current week (all models): 50% used-held: usage 50%] PASSED [ 77%]
tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_usage_ceiling[unknown-held: usage unreadable] PASSED [ 78%]
tests/test_282_us4_a_queued_action_runs_once.py::test_judgment_runs_before_queued_actions_and_queue_starts_count_against_caps PASSED [ 78%]
tests/test_282_us4_a_queued_action_runs_once.py::test_unhandled_queue_turn_retries_once_after_lease_then_fails PASSED [ 79%]
tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[unhandled] PASSED [ 80%]
tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[failed] PASSED [ 81%]
tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[killed] PASSED [ 82%]
tests/test_282_us4_a_queued_action_runs_once.py::test_run_row_finished_claim_is_handled_and_never_finished_twice[done] PASSED [ 82%]
tests/test_282_us4_a_queued_action_runs_once.py::test_run_row_finished_claim_is_handled_and_never_finished_twice[failed] PASSED [ 83%]
tests/test_282_us4_a_queued_action_runs_once.py::test_manual_claims_are_never_retried PASSED [ 84%]
tests/test_282_us4_a_queued_action_runs_once.py::test_expired_claim_is_left_live_until_lease_lapses_then_finished_failed PASSED [ 85%]
tests/test_282_us4_a_queued_action_runs_once.py::test_ran_claim_is_not_due_and_never_started_turns_do_not_spend_retries PASSED [ 86%]
tests/test_282_us4_a_queued_action_runs_once.py::test_long_grant_scope_never_truncates_the_run_row_command PASSED [ 86%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events PASSED [ 87%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first PASSED [ 88%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long PASSED [ 89%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named PASSED [ 90%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_database_says_not_installed_and_creates_nothing PASSED [ 91%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so PASSED [ 91%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed PASSED [ 92%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end PASSED [ 93%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_is_after_floor_and_takes_no_path_from_the_file PASSED [ 94%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes PASSED [ 95%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run PASSED [ 95%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_defaults_to_the_home_paths PASSED [ 96%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_current_version_exits_4_and_names_it_without_running_the_wake PASSED [ 97%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake PASSED [ 98%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script PASSED [ 99%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install PASSED [100%]
================================== live tiers ==================================

live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.35s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_caps_hold_ordinary_but_never_deadlines_and_later_release[60-86390-held: cap 60/24h]
0.26s call     tests/test_282_us4_a_queued_action_runs_once.py::test_queue_uses_the_ordinary_lane_caps[60-86390-held: cap 60/24h]
0.21s call     tests/test_282_us4_a_queued_action_runs_once.py::test_ran_claim_is_not_due_and_never_started_turns_do_not_spend_retries
0.20s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_starting_unit_gets_five_minutes_and_never_started_does_not_spend_a_retry
0.20s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_deadlines_bypass_a_running_ordinary_turn_and_judgment_waits_then_runs
0.18s call     tests/test_282_us4_a_queued_action_runs_once.py::test_unhandled_queue_turn_retries_once_after_lease_then_fails
0.17s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result1-None-failed]
0.16s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_candidates_filter_targets_age_pending_and_finished_or_live_claims
0.16s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result2-None-unhandled]
0.15s call     tests/test_282_us4_a_queued_action_runs_once.py::test_judgment_runs_before_queued_actions_and_queue_starts_count_against_caps
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[result3-EXPIRED-unhandled]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_failed_unhandled_and_killed_turns_retry_once_then_finish_failed[None-None-killed]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_each_deadline_starts_before_the_oldest_ordinary_candidate
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_successful_usage_read_is_reused_for_the_next_ordinary_turn
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[not json]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[[]]
0.15s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_invalid_result_is_killed_and_a_wrong_defer_id_does_not_handle_an_event[{"type":"result"}]
0.14s call     tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_caps_hold_ordinary_but_never_deadlines_and_later_release[6-3590-held: cap 6/h]
0.13s call     tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[unhandled]
0.12s call     tests/test_282_us4_a_queued_action_runs_once.py::test_ran_marker_finishes_a_lost_outcome_even_without_queue_lane[failed]
============================= 123 passed in 9.76s ==============================
```

`git status --short` before the implementation commit:

```text
 M operator/README.md
 M operator/systemd/ergane-operator-wake.service
 M operator/turns.py
 M specs/287-a-turn-can-act-and-the-wake-reaps-it/artifacts/us1-evidence.md
 M tests/test_280_us3_the_brief_shows_the_wake.py
 M tests/test_287_us1_the_wake_reaps_a_collected_turn.py
```

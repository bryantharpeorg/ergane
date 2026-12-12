# US5 evidence

Failing control on unchanged production base `13521bf6620e8827e73ca96210ccdf77ce5fcbd8`:

```text
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us5_turns_run_in_their_repository.py
tests/test_286_us5_turns_run_in_their_repository.py::test_deadline_events_start_only_for_home_and_active_repositories FAILED [100%]
>       assert {turn["claim_id"] for turn in rig.turns()} == {home, active}
E         Extra items in the left set:
E         '8c192b7058ca7313eeb527b04b6e68c103a93fd7ceac8429fec0ea93816d7cb4'
E         '0e6ae7daa1c6d72450b578b8d4726143dd5fd131c527e9f729a2a1c519974ae9'
============================== 1 failed in 0.43s ===============================
```

The closed and absent repositories both launched on that base.

Development command (68 new US5 cases; 399 cases across the eight modules):

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us5_turns_run_in_their_repository.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py tests/test_286_us4_the_wake_records_each_repository.py
```

Raw passing excerpt (one case per listed test):

```text
tests/test_286_us5_turns_run_in_their_repository.py::test_deadline_events_start_only_for_home_and_active_repositories PASSED [  0%]
tests/test_286_us5_turns_run_in_their_repository.py::test_turn_uses_its_repository_and_reaps_its_dot_checkout_after_close PASSED [  0%]
tests/test_286_us5_turns_run_in_their_repository.py::test_unknown_escalation_uses_home_settings_environment_and_prompt PASSED [  0%]
tests/test_286_us5_turns_run_in_their_repository.py::test_settings_substitution_cannot_change_json_structure PASSED [  1%]
tests/test_286_us5_turns_run_in_their_repository.py::test_other_repository_cannot_act_or_read_the_store[argv0] PASSED [  1%]
tests/test_286_us5_turns_run_in_their_repository.py::test_other_repository_defers_and_logs_without_pressing[escalation] PASSED [  2%]
tests/test_286_us5_turns_run_in_their_repository.py::test_home_refuses_a_sql_inserted_foreign_queued_row PASSED [  3%]
tests/test_286_us5_turns_run_in_their_repository.py::test_run_row_rejects_unavailable_bounds_before_running_anything[${NOSUCH}-set-set-unknown placeholder ${NOSUCH}-body] PASSED [  4%]
tests/test_286_us5_turns_run_in_their_repository.py::test_run_row_accepts_filled_ops_placeholder[set] PASSED [  6%]
tests/test_286_us5_turns_run_in_their_repository.py::test_foreign_deadlines_bypass_shared_ordinary_holds_without_usage[running] PASSED [  6%]
tests/test_286_us5_turns_run_in_their_repository.py::test_judgment_switch_does_not_enable_a_foreign_deadline PASSED [  7%]
tests/test_286_us5_turns_run_in_their_repository.py::test_waiting_events_keep_their_candidates_but_not_unlimited_turns[waiting-escalation_pending-deadline-ergane] PASSED [  7%]
tests/test_286_us5_turns_run_in_their_repository.py::test_nonwaiting_facts_still_age_out_without_a_hold PASSED [ 13%]
tests/test_286_us5_turns_run_in_their_repository.py::test_starting_a_turn_reads_no_repository_bounds[ergane] PASSED [ 13%]
tests/test_286_us5_turns_run_in_their_repository.py::test_foreign_queued_turn_uses_its_grants_repository_for_launch_and_reap PASSED [ 14%]
tests/test_286_us5_turns_run_in_their_repository.py::test_both_placeholder_rules_agree_on_values_errors_and_source_order PASSED [ 16%]
tests/test_286_us5_turns_run_in_their_repository.py::test_prompt_adds_the_two_exact_sentences_in_one_paragraph PASSED [ 17%]
======================= 399 passed in 130.45s (0:02:10) ========================
```

Rendered plate-solver settings permission lists, read from the started test turn (paths are temporary fixtures). Only the lists are printed:

```text
settings.json bytes: 5114
turn.md characters with a 128-character tree path: 5579
allow: ["Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/act.py press *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/act.py answer *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/act.py run-row *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/act.py defer *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/act.py status *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/act.py pending *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/act.py show *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py ask *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py work *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py close-work *)", "Read(//home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/.factory-tmp/pytest/base/test_turn_uses_its_repository_0/away-log.md)", "Read(//home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/.factory-tmp/pytest/base/test_turn_uses_its_repository_0/operator/**)", "Read(//home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/.factory-tmp/pytest/base/test_turn_uses_its_repository_0/turns/**)", "Read(//home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/.factory-tmp/pytest/base/test_turn_uses_its_repository_0/plate.solver/**)"]
deny: ["Write", "Edit", "NotebookEdit", "Agent", "Skill", "WebFetch", "WebSearch", "EnterWorktree", "ExitWorktree", "Bash(bash *)", "Bash(sh *)", "Bash(uv *)", "Bash(git *)", "Bash(gh *)", "Bash(temporal *)", "Bash(systemctl *)", "Bash(systemd-run *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py grant *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py close-grant *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py answer *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py import-packet *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py queue *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py claim *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py finish *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py expire *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py repo *)", "Bash(python3 -I /home/tharpeboxadmin/code/ergane/.factory/worktrees/286-the-operator-serves-every-repository-ergane-builds/us5/operator/rows.py close-repo *)"]
```

The two `act_on` passes, `ordinary_hold`, and the independent three-value `turn.md` render are unchanged. No factory CLI or complete declared gates were run; the factory owns the exact output measurement and handoff gates. No real floor or repository state was used.

Assembled change estimate from the frozen base:

```text
$ git diff 13521bf6620e8827e73ca96210ccdf77ce5fcbd8 --stat
 operator/act.py                                    |  58 ++-
 operator/turn-settings.json                        |   8 +-
 operator/turn.md                                   |  10 +
 operator/turns.py                                  |  64 ++-
 .../artifacts/us5-evidence.md                      |  74 +++
 tests/test_282_us2_a_turns_tools_are_closed.py     |  14 +-
 ...est_282_us3_the_wake_runs_turns_in_two_lanes.py |   7 +-
 .../test_286_us5_turns_run_in_their_repository.py  | 498 +++++++++++++++++++++
 8 files changed, 709 insertions(+), 24 deletions(-)
$ git diff 13521bf6620e8827e73ca96210ccdf77ce5fcbd8 | wc -c
55764
```

The byte count is an estimate, below the 65,536-byte preferred size and 98,304-byte refusal ceiling. The factory's native measurement remains authoritative.

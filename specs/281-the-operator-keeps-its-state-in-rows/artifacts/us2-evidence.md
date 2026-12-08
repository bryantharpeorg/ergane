# US2 development evidence

## Failing control, before implementation

Command: `uv run pytest -q tests/test_281_us2_a_queued_action_is_claimed_once.py`

Tool output (failure excerpt):

```text
collected 1 item

tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_records_holder_and_moves_the_queued_row FAILED [100%]

    def test_claim_records_holder_and_moves_the_queued_row(rig, now):
        grant(rig, now)
>       queue(rig, now)

tests/test_281_us2_a_queued_action_is_claimed_once.py:67:

>       assert result == status
E       assert 2 == 0

tests/test_281_us2_a_queued_action_is_claimed_once.py:50: AssertionError
----------------------------- Captured stderr call -----------------------------
usage: pytest [-h]
              {ask,answer,grant,close-grant,work,close-work,import-packet} ...
pytest: error: argument verb: invalid choice: 'queue' (choose from ask, answer, grant, close-grant, work, close-work, import-packet)
=========================== short test summary info ============================
FAILED tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_records_holder_and_moves_the_queued_row
============================== 1 failed in 0.19s ===============================
```

The control records the grant through `main`, then attempts to queue and claim
it through `main`. The first missing verb refuses before a claim can run.

## Claim control after adding queue, before adding claim

Command: `uv run pytest -q tests/test_281_us2_a_queued_action_is_claimed_once.py -k test_claim_records -o addopts=''`

Tool output (failure excerpt):

```text
    def test_claim_records_holder_and_moves_the_queued_row(rig, now):
        grant(rig, now)
        queue(rig, now)
>       call(rig, now, "claim", "--id", "q1", "--lease-min", "30", "--pid", "4242", by="turn A")

>       assert result == status
E       assert 2 == 0

pytest: error: argument verb: invalid choice: 'claim' (choose from ask, answer, grant, close-grant, work, close-work, import-packet, queue)
FAILED tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_records_holder_and_moves_the_queued_row
1 failed, 55 deselected in 0.12s
```

## Passing development command

`uv run pytest -q tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_281_us1_asks_grants_and_work_are_rows.py`

Tool output (selected test lines and complete result count):

```text
collecting ... collected 139 items
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_queue_stores_canonical_json_and_defaults PASSED [  0%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_queue_requires_an_active_grant[revoked] PASSED [ 17%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_queue_refuses_past_expiry_and_duplicate_id PASSED [ 18%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_records_holder_and_moves_the_queued_row PASSED [ 19%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_live_lease_names_the_holder_and_expiry PASSED [ 20%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_lapsed_lease_is_reclaimed_without_or_with_a_gone_pid[None] PASSED [ 20%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_lapsed_lease_is_reclaimed_without_or_with_a_gone_pid[4242] PASSED [ 21%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_lapsed_lease_refuses_a_live_pid_or_a_remote_host[False-4242] PASSED [ 22%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_lapsed_lease_refuses_a_live_pid_or_a_remote_host[True-None] PASSED [ 23%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_and_reclaim_require_an_unexpired_row_and_active_grant[expiry-True] PASSED [ 29%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_and_reclaim_require_an_unexpired_row_and_active_grant[revoked-True] PASSED [ 32%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_new_claim_requires_a_pending_row[claimed] PASSED [ 35%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_rolls_back_if_the_queue_update_fails PASSED [ 38%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_finish_records_the_outcome_and_moves_the_queue[failed-exit 4] PASSED [ 42%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_finish_refuses_a_different_holder_and_missing_claim PASSED [ 43%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_finish_rolls_back_if_queue_update_fails PASSED [ 44%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_wake_event_is_claimed_reclaimed_and_finished_without_changing_other_rows PASSED [ 45%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_unknown_claim_is_refused_with_or_without_the_events_table[False] PASSED [ 46%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_several_simultaneous_claimers_have_exactly_one_winner PASSED [ 47%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_subprocess_reclaims_a_pid_of_a_child_that_was_waited_for[False] PASSED [ 48%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_subprocess_reclaims_a_pid_of_a_child_that_was_waited_for[True] PASSED [ 48%]
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_queue_claim_and_finish_never_run_the_argv_or_evaluate_conditions PASSED [ 49%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_an_ask_is_an_open_row PASSED [ 51%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_isolated_file_and_source_write_equivalent_rows PASSED [ 99%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_two_processes_append_100_whole_lines PASSED [100%]
============================= 139 passed in 2.73s ==============================
```

The US1 test module is unedited. The concurrent test synchronizes four isolated
Python processes before claiming one pending row, checks exit statuses
`[0, 1, 1, 1]`, checks that each loser names the winner and lease, and verifies
one claim row and one appended log line. The subprocess reclaim tests use a
child pid that was started and waited for, with both file and `-c` execution.
All test databases and log paths are temporary; expiries are derived from
the UTC clock passed to `main`.

The complete declared gates and independent pipeline are left to the factory
after return, per the implementer handoff instruction. No factory output-check
CLI was invoked; the native output/hygiene measurement belongs to the factory.

## Retry: restore the launcher's checkout permission

The reported gate failure reproduces without changing the US2 implementation.
The launcher is tracked as executable (`100755`), but its worktree permission
was `0775`. The unchanged spec 280 test requires `0755`.

Command: `uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script -o addopts=''`

Tool output (failure excerpt):

```text
    def test_the_launcher_is_an_executable_posix_shell_script():
>       assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755
E       AssertionError: assert 509 == 493
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script
1 failed in 0.09s
```

Restored the local checkout permission with `chmod 755 operator/wake-current.sh`.
This creates no git diff; the launcher's contents and executable bit, the
spec 280 test, and the US1 test module remain unchanged.

Command: `stat -c '%a %n' operator/wake-current.sh`

```text
755 operator/wake-current.sh
```

Command: `uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py -o addopts=''`

Tool output (result excerpt):

```text
................                                                         [100%]
16 passed in 0.40s
```

Command: `uv run pytest -q tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_281_us1_asks_grants_and_work_are_rows.py`

Tool output (result excerpt):

```text
collecting ... collected 139 items
tests/test_281_us2_a_queued_action_is_claimed_once.py::test_several_simultaneous_claimers_have_exactly_one_winner PASSED [ 47%]
tests/test_281_us1_asks_grants_and_work_are_rows.py::test_two_processes_append_100_whole_lines PASSED [100%]
============================= 139 passed in 2.81s ==============================
```

The complete declared gates remain for the factory to run after return, as
the current implementer handoff instruction requires.

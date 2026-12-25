# US1 evidence

## T001: the new tests on the unchanged `tests/conftest.py`

```
ERGANE_TEST_PHASE_LIMIT_S=5 uv run pytest -q -p no:cacheprovider \
  tests/test_time_skipping_start_retries.py -k us1 --tb=line -rfE
============ 27 failed, 8 passed, 9 deselected in 92.27s (0:01:32) =============
```

Failing ids, from the run's `FAILED` lines, grouped by test (file prefix and
messages cut; parameters of one test joined in the brackets):

```
test_us1_s1_a_hung_try_and_a_failed_one_are_tried_again [time-skipping local]
test_us1_s2_the_last_hung_try_is_a_named_timeout [time-skipping local]
test_us1_s3_the_last_trys_own_failure_is_raised [time-skipping local]
test_us1_s4_a_real_start_on_a_held_port_leaves_no_server [local time-skipping]
test_us1_s5_a_trys_process_is_killed_before_the_second_try [never-returns-time-skipping never-returns-local sdk-words-time-skipping sdk-words-local]
test_us1_s5_a_trys_process_is_killed_when_the_start_ends [other-failure-time-skipping other-failure-local cancelled-time-skipping cancelled-local]
test_us1_s6_no_other_process_is_signalled [time-skipping local]
test_us1_s8_every_try_fits_inside_the_phase_limit
test_us1_s9_a_given_up_trys_download_is_deleted [download_dest_dir-time-skipping download_dest_dir-local TMPDIR-time-skipping TMPDIR-local]
test_us1_s9_a_cancelled_trys_download_is_deleted [download_dest_dir-time-skipping download_dest_dir-local TMPDIR-time-skipping TMPDIR-local]
```

The 8 that already pass there are all of scenario 7
(`test_us1_s7_any_other_failure_is_raised_after_one_try`, 6, and
`test_us1_s7_a_cancelled_start_ends_cancelled_after_one_try`, 2).

## T004: the development command on the changed tree

```
uv run pytest -q -p no:cacheprovider tests/test_time_skipping_start_retries.py \
  tests/test_a_hung_test_fails_by_name.py tests/test_supervision_managed_temporal.py
============================= 58 passed in 27.79s ==============================
```

The code and tests are in a checkpoint commit, so only this file is left:

```
$ git status --short
?? specs/321-a-hung-test-server-start-is-tried-again/artifacts/us1-evidence.md
```

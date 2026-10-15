# US2 verification evidence

Base: `327d6321d44a1b9b6572a92ac8e59f63e9f211d1` (US1 landed).
All forge answers are scripted; no live forge or gh invocation is used.

## Failing controls before implementation (T009)

The two deterministic push-refusal controls pass on the base. All ten new
open/enqueue outage controls fail. Bounded raw excerpts follow; full logs stay
in ignored `.cache/us2-red.log` outside the judged patch.

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[first]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[requeue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[first]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[requeue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_merged_read_ends_an_unconfirmed_enqueue_without_another_request[first]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_merged_read_ends_an_unconfirmed_enqueue_without_another_request[requeue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[first-open]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[first-enqueue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[requeue-open]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[requeue-enqueue]
========================= 10 failed, 2 passed in 2.48s =========================
E       AssertionError: assert <NodeState.KILLED: 'KILLED'> == <NodeState.MERGED: 'MERGED'>
E       ValueError: not enough values to unpack (expected 1, got 0)
E       assert 'error connecting to api.github.com: connection refused (scripted)' in 'CHECKS_FAILED at 2026-10-15T14:37:48Z (failing checks: lint)\nRecovery cycles: 1'
E        +  where 'CHECKS_FAILED at 2026-10-15T14:37:48Z (failing checks: lint)\nRecovery cycles: 1' = SendEscalationInput(workflow_id='46bc2fb49afd', epic_id='demo-loans', node_id='us1', history_summary='CHECKS_FAILED at 2026-10-15T14:37:48Z (failing checks: lint)\nRecovery cycles: 1', choices=[<EscalationChoice.KILL: 'KILL'>, <EscalationChoice.PAUSE_EPIC: 'PAUSE_EPIC'>, <EscalationChoice.KILL_EPIC: 'KILL_EPIC'>], timeout_s=7, escalation_id='46bc2fb49afd', check_evidence=(), default_choice=None, exhausted_bound="ladder exhausted: max_recovery_cycles = 1 — the landing's recovery allowance is spent: the recovery cycle ran and the queue rejected it again. Another cycle buys another rejection of the same tree — grant one only to see it fail again", ref_conflict=None).history_summary
E       AssertionError: assert 'error connecting to api.github.com: connection refused (scripted)\nlast request' in 'CHECKS_FAILED at 2026-10-15T14:37:48Z (failing checks: lint)'
E        +  where 'CHECKS_FAILED at 2026-10-15T14:37:48Z (failing checks: lint)' = SendEscalationInput(workflow_id='0e2a73ae9add', epic_id='demo-loans', node_id='us1', history_summary='CHECKS_FAILED at 2026-10-15T14:37:48Z (failing checks: lint)', choices=[<EscalationChoice.RETRY: 'RETRY'>, <EscalationChoice.KILL: 'KILL'>, <EscalationChoice.PAUSE_EPIC: 'PAUSE_EPIC'>, <EscalationChoice.KILL_EPIC: 'KILL_EPIC'>], timeout_s=7, escalation_id='0e2a73ae9add', check_evidence=(), default_choice=None, exhausted_bound=None, ref_conflict=None).history_summary
```

Additional test-first controls for RETRY and both replay paths, plus the
conflicting unchanged PUSH_FAILED control:

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py tests/test_100_ref_conflict_escalates.py::test_an_ordinary_push_failure_still_retries_and_pages_nobody
tests/test_100_ref_conflict_escalates.py::test_an_ordinary_push_failure_still_retries_and_pages_nobody PASSED
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[first]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[requeue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[first]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[requeue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_merged_read_ends_an_unconfirmed_enqueue_without_another_request[first]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_merged_read_ends_an_unconfirmed_enqueue_without_another_request[requeue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[first-open]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[first-enqueue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[requeue-open]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[requeue-enqueue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_retry_grants_a_new_window_in_place[open]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_retry_grants_a_new_window_in_place[enqueue]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_and_enqueue_histories_replay_on_both_sides_of_patch[open]
FAILED tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_and_enqueue_histories_replay_on_both_sides_of_patch[enqueue]
========================= 14 failed, 3 passed in 3.39s =========================
```

The additional read-before-retry negative control also fails before runtime edits:

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_failed_read_during_unconfirmed_enqueue_never_sends_a_blind_retry
E       AssertionError: assert <NodeState.KILLED: 'KILLED'> == <NodeState.MERGED: 'MERGED'>
E         
E         - MERGED
E         + KILLED
============================== 1 failed in 0.35s ===============================
```

## Unchanged baseline controls

```text
$ uv run pytest -q tests/test_100_ref_conflict_escalates.py tests/test_merge_activities.py tests/test_interpreter.py
======================== 138 passed in 84.62s (0:01:24) ========================
```

The runtime implementation is blocked on an explicit plan/control conflict.
T010 says every open failure except `LANDING_REF_CONFLICT` and
`LANDING_PUSH_REFUSED` enters the outage window. The required unchanged
`test_an_ordinary_push_failure_still_retries_and_pages_nobody` instead asserts
that permanent `PUSH_FAILED` ends after exactly three calls without a page.
The current unchanged control passes, as shown above. D-074 and FR-007 limit
this change to failed forge calls, whereas that error is raised by git push.
The operator question was sent only to `$ATTEMPT_ARCHIVE/question`, with a
bounded wait. No production code, activity taxonomy, existing tests or gate
configuration has been edited. No complete handoff PASS is claimed.

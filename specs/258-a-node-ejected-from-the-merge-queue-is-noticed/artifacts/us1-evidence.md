# US1 evidence

Fresh control at pinned base `6c7711513364c0f6a9066b736df13e7141779aa9`, before production edits. The control used the production open, CLEAN, unarmed, unmerged `gh pr view` shape; the queue removal was invisible to that surface.

`uv run pytest -q -s tests/test_258_us1_ejection_is_noticed.py` (bounded output excerpt):

```text
tests/test_258_us1_ejection_is_noticed.py::test_ejected_landing_is_not_waited_out one second after ejection: None
two hours after enqueue: STALLED
FAILED
E       AssertionError: assert [None, <Queue...D: 'STALLED'>] == [<QueueOutcom...ECKS_FAILED'>]
============================== 1 failed in 0.16s ===============================
```

After implementation, the same control reads the scripted GraphQL removal as well. Fresh output from the same command, including every classification row:

```text
tests/test_258_us1_ejection_is_noticed.py::test_ejected_landing_is_not_waited_out one second after ejection: CHECKS_FAILED
two hours after enqueue: CHECKS_FAILED
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event0-CHECKS_FAILED] failed_checks -> CHECKS_FAILED
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event1-DEQUEUED_BY_HUMAN] manual -> DEQUEUED_BY_HUMAN
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event2-EJECTED_UNKNOWN] merged -> EJECTED_UNKNOWN
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event3-EJECTED_UNKNOWN] failed_checks_new_reason
Verbatim -> EJECTED_UNKNOWN
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event4-EJECTED_UNKNOWN] checks_changed -> EJECTED_UNKNOWN
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event5-None] manually_disabled -> None
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event6-None] closed -> None
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[None-ARM_LOST] no event -> ARM_LOST
PASSED
tests/test_258_us1_ejection_is_noticed.py::test_known_ejection_takes_the_existing_route[failed_checks] failed_checks: MERGED; history=['CHECKS_FAILED', 'MERGED']
tests/test_258_us1_ejection_is_noticed.py::test_known_ejection_takes_the_existing_route[manual] manual: KILLED; history=['DEQUEUED_BY_HUMAN']
tests/test_258_us1_ejection_is_noticed.py::test_unknown_reason_pages_once_verbatim_and_retry_resends[KILL-event0] unknown: page='queue removed this PR: unknown reason\nEXACT'; KILL -> KILLED
tests/test_258_us1_ejection_is_noticed.py::test_unknown_reason_pages_once_verbatim_and_retry_resends[KILL-event1] unknown: page='queue removed this PR: Auto-merge policy: EXACT'; KILL -> KILLED
tests/test_258_us1_ejection_is_noticed.py::test_unknown_reason_pages_once_verbatim_and_retry_resends[RETRY-event0] unknown: page='queue removed this PR: unknown reason\nEXACT'; RETRY -> MERGED
tests/test_258_us1_ejection_is_noticed.py::test_unknown_reason_pages_once_verbatim_and_retry_resends[RETRY-event1] unknown: page='queue removed this PR: Auto-merge policy: EXACT'; RETRY -> MERGED
tests/test_258_us1_ejection_is_noticed.py::test_unknown_reason_pages_once_verbatim_and_retry_resends[None-event0] unknown: page='queue removed this PR: unknown reason\nEXACT'; None -> KILLED
tests/test_258_us1_ejection_is_noticed.py::test_unknown_reason_pages_once_verbatim_and_retry_resends[None-event1] unknown: page='queue removed this PR: Auto-merge policy: EXACT'; None -> KILLED
tests/test_258_us1_ejection_is_noticed.py::test_unknown_reason_pages_once_verbatim_and_retry_resends[KILL_EPIC-event0] unknown: page='queue removed this PR: unknown reason\nEXACT'; KILL_EPIC -> KILLED
tests/test_258_us1_ejection_is_noticed.py::test_unknown_reason_pages_once_verbatim_and_retry_resends[KILL_EPIC-event1] unknown: page='queue removed this PR: Auto-merge policy: EXACT'; KILL_EPIC -> KILLED
tests/test_258_us1_ejection_is_noticed.py::test_lost_arm_uses_one_resend_then_pages_on_recurrence[False] ARM_LOST: 1 resend; second occurrence=False; pages=0
tests/test_258_us1_ejection_is_noticed.py::test_lost_arm_uses_one_resend_then_pages_on_recurrence[True] ARM_LOST: 1 resend; second occurrence=True; pages=1
tests/test_258_us1_ejection_is_noticed.py::test_failed_graphql_read_uses_the_existing_unavailable_window failed queue read: forge unavailable for PR #486 for 8s since 2026-10-15T19:59:43Z: queue observation: GraphQL error or invalid response; no queue outcome
============================== 49 passed in 3.64s ==============================
```

Development command (the plan, unchanged):

```bash
uv run pytest -q tests/test_258_us1_ejection_is_noticed.py tests/test_classify.py tests/test_gh_client.py tests/test_gh_argv_contract.py tests/test_247_maintenance_boundary.py tests/test_landing_poller_failure_is_visible.py tests/test_temporal_payload_shape.py
```

```text
======================= 326 passed, 1 skipped in 14.87s ========================
```

The new tests also replay histories on both sides of `queue-ejection-is-noticed`, round-trip all additive payload fields through the existing Temporal helpers, ignore pre-enqueue events, refuse partial/error queue readings, and preserve positive conflict/check precedence and the queued PR stall window. `QueueOutcome` still has exactly five members.

Permitted fixture-only changes (Bryan, 2026-10-15):

- `tests/test_gh_client.py::test_poll_pr_uses_the_full_json_field_set`: one queued GraphQL response.
- `tests/test_247_maintenance_boundary.py::forge`: match the requiredness query explicitly and append one queued GraphQL response. This supplies `test_terminal_required_check_is_retained_before_stall` (seven conclusions), `test_production_forge_does_not_promote_optional_execution_failure` (three conclusions), and `test_required_observation_argv_is_accepted_by_installed_gh_offline`.
- Call-count/cwd assertions in the two parametrized tests now include the queue read. All behavior assertions remain.

The other four preserved test files are unedited. No edits to the spec trio or hosted timings. Source citations were resolved by symbol at this base; the old line numbers moved.

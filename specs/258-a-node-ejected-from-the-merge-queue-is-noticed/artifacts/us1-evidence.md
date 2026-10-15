# US1 evidence

Unchanged production base: `17148c144fb11588b3d758be0e4fcf72b79ebcc4`.
The failing control used the recorded open/CLEAN/unarmed view shape; before
the additional GraphQL read the removal is invisible to the classifier.

Command: `uv run pytest -q -s tests/test_258_us1_ejection_is_noticed.py`

```text
tests/test_258_us1_ejection_is_noticed.py::test_ejected_landing_is_not_waited_out one second after ejection: None
two hours after enqueue: STALLED
FAILED
E       AssertionError: assert [None, <Queue...D: 'STALLED'>] == [<QueueOutcom...ECKS_FAILED'>]
E         At index 0 diff: None != <QueueOutcome.CHECKS_FAILED: 'CHECKS_FAILED'>
============================== 1 failed in 0.16s ===============================
```


Current US1 tests (including scripted forge reads, all classifier rows, real
interpreter routes, old/new-history replay and Temporal payload round trips):

Command: `uv run pytest -q -s tests/test_258_us1_ejection_is_noticed.py --tb=short`

Selected verbatim output:

```text
tests/test_258_us1_ejection_is_noticed.py::test_ejected_landing_is_not_waited_out one second after ejection: CHECKS_FAILED
two hours after enqueue: CHECKS_FAILED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event0-CHECKS_FAILED] failed_checks -> CHECKS_FAILED
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event1-DEQUEUED_BY_HUMAN] manual -> DEQUEUED_BY_HUMAN
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event2-EJECTED_UNKNOWN] merged -> EJECTED_UNKNOWN
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event3-EJECTED_UNKNOWN] failed_checks_new_reason
Verbatim -> EJECTED_UNKNOWN
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event4-EJECTED_UNKNOWN] checks_changed -> EJECTED_UNKNOWN
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event5-None] manually_disabled -> None
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[event6-None] closed -> None
tests/test_258_us1_ejection_is_noticed.py::test_poll_and_classify_each_reason[None-ARM_LOST] no event -> ARM_LOST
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
tests/test_258_us1_ejection_is_noticed.py::test_failed_graphql_read_uses_the_existing_unavailable_window failed queue read: forge unavailable for PR #486 for 8s since 2026-10-15T18:36:12Z: queue observation: GraphQL error or invalid response; no queue outcome
============================== 47 passed in 3.51s ==============================
```

The full development command from the plan was also run with its existing files
unedited (full logs remain in ignored `.cache/us1-development.log`):

```text
================== 12 failed, 312 passed, 1 skipped in 9.82s ===================
```

All 47 new US1 tests pass. The 12 failures expose a blocking conflict between
FR-001's mandatory new read and the plan's requirement to preserve existing
fixtures unedited. `test_gh_client.py::test_poll_pr_uses_the_full_json_field_set`
scripts an open, unmerged, unarmed PR with only a view answer and rejects the
additional queue read. `test_247_maintenance_boundary.py` scripts that same
unarmed shape with only the required-check GraphQL answer, without queue
fields: seven terminal-check cases, three optional-check cases, and the offline
argv case cannot supply the new queue response. No test or check was weakened.
The operator question requests authorization for minimal fixture/call-count
updates, preserving the behavior assertions, rather than changing FR-001 or
making production code aware of a test runner.

No operator answer arrived within the four-minute ferry window. This is a
blocked checkpoint, not a completed handoff: the declared full gate has not
been run while the mandatory preserved-test contract remains unresolved.

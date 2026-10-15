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


Operator decision, 2026-10-15: permitted only scripted gh responses and
call-count updates in `tests/test_gh_client.py` and
`tests/test_247_maintenance_boundary.py`; all behavior assertions remain intact.
This resumed attempt applies that decision and supersedes the blocked checkpoint.

Fixture changes:
- `test_poll_pr_uses_the_full_json_field_set`: add the mandatory queue GraphQL
  response for its open, unmerged, unarmed view. The view fields are unchanged.
- `test_247_maintenance_boundary.py::forge`: distinguish the existing requiredness
  query from the new queue query in the prefix-matching runner, and add a queued
  `AWAITING_CHECKS` response with no removal events. This preserves the existing
  queued-PR check-execution scenarios, rather than inventing an ejection.
  Consumers: `test_terminal_required_check_is_retained_before_stall` (seven
  conclusions), `test_production_forge_does_not_promote_optional_execution_failure`
  (three conclusions), and `test_required_observation_argv_is_accepted_by_installed_gh_offline`.
  The first two now count three reads instead of two; terminal PRs and failed
  requiredness reads still stop before the queue read.

Before/after command (both files run together):
`uv run pytest -q tests/test_gh_client.py tests/test_247_maintenance_boundary.py`

Before fixture updates on the salvaged implementation:
```text
======================== 12 failed, 41 passed in 2.32s =========================
```

After fixture updates:
```text
============================== 53 passed in 1.35s ==============================
```

Current passing US1 run, with classified outcomes and interpreter routes.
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
tests/test_258_us1_ejection_is_noticed.py::test_failed_graphql_read_uses_the_existing_unavailable_window failed queue read: forge unavailable for PR #486 for 8s since 2026-10-15T18:51:17Z: queue observation: GraphQL error or invalid response; no queue outcome
============================== 47 passed in 3.57s ==============================
```

Development command (the four other preserved files remain unedited):
`uv run pytest -q tests/test_258_us1_ejection_is_noticed.py tests/test_classify.py tests/test_gh_client.py tests/test_gh_argv_contract.py tests/test_247_maintenance_boundary.py tests/test_landing_poller_failure_is_visible.py tests/test_temporal_payload_shape.py`

```text
======================== 324 passed, 1 skipped in 9.55s ========================
```

New Temporal fields round-trip in the US1 test module, with missing-field
controls, leaving `tests/test_temporal_payload_shape.py` unedited. Replay tests
exercise both sides of `queue-ejection-is-noticed`. The queue's null arm still
requires the one membership read; positive membership keeps the existing wait
and stall outcome. Armed, merged and closed views make no queue read.

Full logs are in ignored `.cache/us1-*.log`, outside the judged patch.

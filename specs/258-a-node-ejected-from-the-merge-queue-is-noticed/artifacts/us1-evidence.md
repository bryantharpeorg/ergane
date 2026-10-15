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
tests/test_258_us1_ejection_is_noticed.py::test_failed_graphql_read_uses_the_existing_unavailable_window failed queue read: forge unavailable for PR #486 for 8s since 2026-10-15T19:11:11Z: queue observation: GraphQL error or invalid response; no queue outcome
============================== 49 passed in 3.50s ==============================
```

Current development command, adding the unchanged forge-boundary guard:
`uv run pytest -q tests/test_258_us1_ejection_is_noticed.py tests/test_classify.py tests/test_gh_client.py tests/test_gh_argv_contract.py tests/test_247_maintenance_boundary.py tests/test_landing_poller_failure_is_visible.py tests/test_temporal_payload_shape.py tests/test_forge_landing.py`

```text
======================== 333 passed, 1 skipped in 9.78s ========================
```

New Temporal fields round-trip in the US1 test module, with missing-field
controls, leaving `tests/test_temporal_payload_shape.py` unedited. Replay tests
exercise both sides of `queue-ejection-is-noticed`. Positive queue membership
keeps the existing wait and stall outcome. Armed, merged and closed views make
no queue read. The classifier returns a tagged decision including its evidence;
the workflow keeps its original `classify` import and call signature. Additional
controls preserve positive rejection precedence and its queue evidence.

The unchanged declared gate ran to completion at implementation checkpoint
`27895d9` before the tagged-result correction:
`uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600`

```text
parallel gate records: .cache/parallel-dbdb306a6c324802963c841884243935
{"status": "FAIL", "errors": ["worker 1: failed: ['exit-1', 'call-failed:tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check', 'call-failed:tests/test_forge_landing.py::test_the_epic_workflow_imports_and_calls_exactly_what_it_did']"]}

```

The import-pin failure is corrected and passes unedited in the current
333-test development run above. The other failure is a scope boundary: 251's
extra-spec control asserts an absolute hosted planning maximum of 780 seconds.
The new US1 module has no hosted observation and receives the conservative
unknown-module estimate. No timings were invented, no local result was labelled
hosted, and neither the timing declarations nor the gate limit was changed.

Focused reproduction on the corrected implementation:
`uv run pytest -q tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check`

Selected verbatim output:
```text
>       assert max(plans['hosted']['report']['worker_seconds']) <= 780
E       assert 780.3674799999998 <= 780
E        +  where 780.3674799999998 = max([780.3674799999998, 780.3670000000003, 780.3669999999997, 780.3670000000003, 780.3664799999999, 780.3674559999997, ...])
unchanged live check: 8 passed, 1 deselected in 4.62s
FAILED tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
============================== 1 failed in 16.94s ==============================
```

An operator question was ferried through the attempt archive, asking for an
explicit truthful hosted-timing refresh scope or a separate scheduling repair.
This is a blocked checkpoint, not a completed handoff. The full gate has not
passed; another expensive full run cannot resolve the unchanged planning limit.
Full logs and raw gate records remain in ignored `.cache/`, outside the judged
patch. The spec trio and all preserved tests except the two explicitly approved
fixture files are unedited.

No answer arrived within the four-minute ferry window. The final operator-question marker carries the unresolved scope fork.

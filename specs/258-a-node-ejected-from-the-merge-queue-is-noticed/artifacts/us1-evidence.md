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

Handoff gate, unchanged from `ergane.yaml`:

```bash
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
```

The exact output preflight passed before both complete runs:

```bash
ergane check output . --base-ref 6c7711513364c0f6a9066b736df13e7141779aa9 --write-scope worktree --diff-size-limit 98304
```

```text
output: PASS
has_diff: yes
patch_bytes: 46060
limit_bytes: 98304
```

The first complete run reported one timing-sensitive failure in the unedited `test_failed_read_during_unconfirmed_enqueue_never_sends_a_blind_retry`: the existing five-second outage bound was reached during the three scripted read retries, before the pending observation. Its fixture has no queue reading. Captured output and the full-gate result:

```text
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 5s since 2026-10-15T20:12:13Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T20:12:13Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)
requests: open=1 enqueue=1 poll=3 pages=1
worker-0: 1 failed, 2733 passed, 4 skipped, 22 warnings in 814.11s (0:13:34)
worker-1: 3105 passed, 20 skipped, 10 warnings in 865.87s (0:14:25)
worker-2: 3143 passed, 20 skipped, 12 warnings in 1023.33s (0:17:03)
worker-3: 274 passed, 12 skipped in 76.74s (0:01:16)
parallel gate records: .cache/parallel-89a81f8e4cff48868506d71b073f923f
{"status": "FAIL", "errors": ["worker 0: failed: ['exit-1', 'call-failed:tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_failed_read_during_unconfirmed_enqueue_never_sends_a_blind_retry']"]}
```

The unchanged 256 suites were checked separately on one CPU:

```bash
uv run pytest -q tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py
```

```text
============================== 38 passed in 9.61s ==============================
```

Then the entire unchanged declared gate was repeated. Both complete runs recorded source HEAD `f04db33cc0b8928bff707749d4225642a340a0f1` and source-content SHA-256 `4cc645d101dd61ee2180da16440813a6b30d60aab7a941f41d5b6bff78a941b0`. No code, tests, bounds or assertions changed between them. The repeated full run passed all 9,312 collected cases (9,256 passed, 56 skipped):

```text
worker-0: 2734 passed, 4 skipped, 22 warnings in 813.64s (0:13:33)
worker-1: 3105 passed, 20 skipped, 10 warnings in 864.50s (0:14:24)
worker-2: 3143 passed, 20 skipped, 12 warnings in 1020.01s (0:17:00)
worker-3: 274 passed, 12 skipped in 76.33s (0:01:16)
parallel gate records: .cache/parallel-01d2dab860774e9a96d025d188cd7aaa
{"status": "PASS", "errors": []}
```

Full logs and raw partition evidence remain in the ignored `.cache/` directories named above, outside the judged patch. The only subsequent change is this bounded evidence update; independent verification and protected landing remain the unchanged factory pipeline.

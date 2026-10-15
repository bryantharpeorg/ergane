# US2 verification evidence

Base: `a62f349f3a72f41e6e36b37c78450353860e7af7` (US1 landed).
Only US2 open/enqueue behavior, its defaulted landing field and its tests change.
Citations were resolved by symbol; the US1 page and poll symbols have moved.
All forge responses below are scripted; these tests contact no live forge.
Full logs remain under ignored `.cache/us2/`; bounded verbatim excerpts follow.

## Failing controls before implementation (T009)

The prior attempt's test draft was reviewed and run fresh on this base.

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[first] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)
requests: open=3 enqueue=0 poll=0 pages=0
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[requeue] us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  reason: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)
requests: open=5 enqueue=2 poll=5 pages=0
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[first] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
requests: open=1 enqueue=1 poll=0 pages=0
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[requeue] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable
requests: open=2 enqueue=2 poll=1 pages=1
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_deterministic_push_refusals_keep_their_routes[LANDING_REF_CONFLICT] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: LANDING_REF_CONFLICT: stale origin ref (scripted)
requests: open=1 enqueue=0 poll=0 pages=1
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_deterministic_push_refusals_keep_their_routes[LANDING_PUSH_REFUSED] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: LANDING_PUSH_REFUSED: worktree belongs to another repository (scripted)
requests: open=1 enqueue=0 poll=0 pages=0
========================= 15 failed, 2 passed in 3.28s =========================
```

The first open stops after Temporal's three attempts; the requeue open consumes
recovery instead of exposing an outage window. Rejected enqueues kill or page
immediately. The deterministic push controls already pass.

## Passing story run (T010–T013)

Open retries reuse the idempotent activity on the landing poll interval.
Enqueue refusals keep the landing ENQUEUED and unconfirmed. Every resend follows
a successful nonterminal PR read, including when auto-merge is absent. A MERGED
read ends the ride before another enqueue. Successful polls cannot reset an
unconfirmed enqueue's outage window. RETRY renews that window without recovery.
The bound pages through US1's helper; expiry preserves the latest forge reason.

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[first] us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
requests: open=4 enqueue=1 poll=4 pages=0
us1  PASSED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  forge unavailable since 2026-10-15T16:22:07Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)
open results: [('factory/demo-loans/us1', 486), ('factory/demo-loans/us1', 486), ('factory/demo-loans/us1', 486), ('factory/demo-loans/us1', 486)]
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[requeue] us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable
requests: open=2 enqueue=4 poll=5 pages=0
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  forge unavailable since 2026-10-15T16:22:06Z: error connecting to api.github.com: connection refused (scripted) last request
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_merged_read_ends_an_unconfirmed_enqueue_without_another_request[first] us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
requests: open=1 enqueue=1 poll=1 pages=0
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_merged_read_ends_an_unconfirmed_enqueue_without_another_request[requeue] us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable
requests: open=2 enqueue=2 poll=2 pages=0
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[first-open] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for node us1 (pull request not yet confirmed) for 8s since 2026-10-15T16:22:08Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request  forge unavailable since 2026-10-15T16:22:08Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request
requests: open=9 enqueue=0 poll=0 pages=1
us1  PASSED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  forge unavailable since 2026-10-15T16:22:08Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request
page: forge unavailable for node us1 (pull request not yet confirmed) for 8s since 2026-10-15T16:22:08Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)
last request
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for node us1 (pull request not yet confirmed) for 8s since 2026-10-15T16:22:08Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request  forge unavailable since 2026-10-15T16:22:08Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[first-enqueue] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 5s since 2026-10-15T16:22:06Z: error connecting to api.github.com: connection refused (scripted) last request  forge unavailable since 2026-10-15T16:22:06Z: error connecting to api.github.com: connection refused (scripted) last request
requests: open=1 enqueue=6 poll=5 pages=1
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  forge unavailable since 2026-10-15T16:22:06Z: error connecting to api.github.com: connection refused (scripted) last request
page: forge unavailable for PR #486 for 5s since 2026-10-15T16:22:06Z: error connecting to api.github.com: connection refused (scripted)
last request
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 5s since 2026-10-15T16:22:06Z: error connecting to api.github.com: connection refused (scripted) last request  forge unavailable since 2026-10-15T16:22:06Z: error connecting to api.github.com: connection refused (scripted) last request
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[requeue-open] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T16:22:10Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request  forge unavailable since 2026-10-15T16:22:10Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request
requests: open=10 enqueue=1 poll=1 pages=1
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  forge unavailable since 2026-10-15T16:22:10Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request
page: forge unavailable for PR #486 for 8s since 2026-10-15T16:22:10Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)
last request
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T16:22:10Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request  forge unavailable since 2026-10-15T16:22:10Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted) last request
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_bound_pages_once_and_expiry_keeps_the_forge_reason[requeue-enqueue] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  reason: forge unavailable for PR #486 for 5s since 2026-10-15T16:22:07Z: error connecting to api.github.com: connection refused (scripted) last request  forge unavailable since 2026-10-15T16:22:07Z: error connecting to api.github.com: connection refused (scripted) last request
requests: open=2 enqueue=7 poll=6 pages=1
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  forge unavailable since 2026-10-15T16:22:07Z: error connecting to api.github.com: connection refused (scripted) last request
page: forge unavailable for PR #486 for 5s since 2026-10-15T16:22:07Z: error connecting to api.github.com: connection refused (scripted)
last request
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  reason: forge unavailable for PR #486 for 5s since 2026-10-15T16:22:07Z: error connecting to api.github.com: connection refused (scripted) last request  forge unavailable since 2026-10-15T16:22:07Z: error connecting to api.github.com: connection refused (scripted) last request
replayed open first recovered history
replayed open first legacy history
replayed enqueue first recovered history
replayed enqueue first legacy history
replayed open requeue recovered history
replayed open requeue legacy history
replayed enqueue requeue recovered history
replayed enqueue requeue legacy history
============================== 19 passed in 4.23s ==============================
```

## Preserved behavior and payload checks

The ref-conflict, ownership, activity-idempotency and ordinary PUSH_FAILED
controls remain unedited. The two ride spawn sites, cancellation behavior and
US1 page endings remain covered by the existing tests. First-landing and
requeue histories are generated and replayed with and without the patch;
no recorded-history fixture is committed.

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py tests/test_100_ref_conflict_escalates.py tests/test_merge_activities.py tests/test_interpreter.py
======================== 159 passed in 88.64s (0:01:28) ========================
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_temporal_payload_shape.py
============================= 211 passed in 11.16s =============================
```

## Output preflight before the complete handoff gate

`ergane` is exposed by the project environment, so the check is invoked through
`uv run`; its pinned base, scope and ceiling are unchanged.

```text
$ uv run ergane check output . --base-ref a62f349f3a72f41e6e36b37c78450353860e7af7 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 39336
limit_bytes: 98304
```

## US1 histories that already carry the shared marker

A US1 history can recover a failed poll (recording `forge-failure-is-unknown`),
then fail opening or enqueueing on requeue. The shared marker alone answers
true during replay there and would emit US2's new commands in a US1 history.
Two additional controls reproduce that case by recording US1's read behavior
and its old open/enqueue routes, then restoring and replaying the result.
The first complete gate was explicitly cancelled to add these controls; its
cancelled report is not a passing handoff.

Failing controls before the correction:

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py -k shared_patch
E                   temporalio.workflow._exceptions.NondeterminismError: Workflow activation completion failed: Failure { failure: Some(Failure { message: "[TMPRL1100] Nondeterminism error: Timer machine does not handle this event: HistoryEvent(id: 195, ActivityTaskScheduled)", source: "", stack_trace: "", encoded_attributes: None, cause: None, failure_info: Some(ApplicationFailureInfo(ApplicationFailureInfo { r#type: "", non_retryable: false, details: None, next_retry_delay: None, category: Unspecified })) }), force_cause: NonDeterministicError }
E                   temporalio.workflow._exceptions.NondeterminismError: Workflow activation completion failed: Failure { failure: Some(Failure { message: "[TMPRL1100] Nondeterminism error: Timer machine does not handle this event: HistoryEvent(id: 201, StartChildWorkflowExecutionInitiated)", source: "", stack_trace: "", encoded_attributes: None, cause: None, failure_info: Some(ApplicationFailureInfo(ApplicationFailureInfo { r#type: "", non_retryable: false, details: None, next_retry_delay: None, category: Unspecified })) }), force_cause: NonDeterministicError }
======================= 2 failed, 19 deselected in 0.66s =======================
```

The existing shared patch still guards the retries. An additional US2 marker,
`forge-open-enqueue-failure-is-unknown`, versions only the new mutation-seam
commands, preserving US1 histories even when their shared marker is present.
No activity behavior or US1 polling patch changes.

Passing final development and preservation checks:

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py tests/test_100_ref_conflict_escalates.py tests/test_merge_activities.py tests/test_interpreter.py
replayed US1 history with prior shared marker and open requeue failure
replayed US1 history with prior shared marker and enqueue requeue failure
======================== 161 passed in 89.31s (0:01:29) ========================
$ uv run pytest -q -s tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_temporal_payload_shape.py
============================= 192 passed in 6.97s ==============================
```

## Handoff findings corrected without changing existing tests

The next complete gate recorded two failures before it was cancelled for
correction. The first was the new expiry control observing the *previous*
completed failure from inside an activity whose failure had not yet reached
the workflow. The node's final status already held the latest reason. The
control now asserts the live window's known reason and separately requires
the latest reason in the final field, rendered status and page. The bound,
page count, expiry, cleanup and no-dequeue assertions remain.

The second was the unchanged workflow import fence rejecting the two added
constant imports. Routing now compares their stable wire error-type names;
the imports, activity seam and existing fence test remain unchanged.

Verbatim gate excerpts:

```text
_____ test_bound_pages_once_and_expiry_keeps_the_forge_reason[first-open] ______
E       AssertionError: assert 'error connecting to api.github.com: connection refused (scripted) last request' in 'us1  PASSED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  land... unavailable since 2026-10-15T16:40:16Z: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)'
_________ test_the_epic_workflow_imports_and_calls_exactly_what_it_did _________
E             'LANDING_PUSH_REFUSED'
E             'PUSH_FAILED'
```

Passing checks after these corrections:

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py tests/test_100_ref_conflict_escalates.py tests/test_merge_activities.py tests/test_interpreter.py tests/test_forge_landing.py
======================== 168 passed in 89.44s (0:01:29) ========================
$ uv run pytest -q tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_temporal_payload_shape.py
============================= 192 passed in 7.00s ==============================
```

## Complete unchanged handoff gate: PASS

Tested code checkpoint: `269fd00`. All four executors exited successfully.
The aggregate audited all 9,228 selected tests: 9,172 passed, 56 declared skips,
zero failures, complete ownership/cleanup and no cancellation. No existing
regression test or gate was edited. This final update adds evidence only.

```text
$ uv run ergane check output . --base-ref a62f349f3a72f41e6e36b37c78450353860e7af7 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 46867
limit_bytes: 98304
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-27a8be452e8f478b864c7873b067cef5
{"status": "PASS", "errors": []}
worker-0: 2536 passed, 16 skipped, 28 warnings in 839.37s (0:13:59)
worker-1: 3801 passed, 15 skipped, 11 warnings in 836.67s (0:13:56)
worker-2: 2561 passed, 13 skipped, 6 warnings in 1010.70s (0:16:50)
worker-3: 274 passed, 12 skipped in 76.91s (0:01:16)
```

The required output/hygiene preflight is run again after this evidence-only
checkpoint immediately before return, with the same pinned inputs. Independent
pipeline, judge and protected landing remain outside this node's verdict.

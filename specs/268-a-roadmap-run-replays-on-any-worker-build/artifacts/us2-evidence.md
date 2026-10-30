# US2 evidence

## Unchanged-base failing control (T008)

Production base: `9aca27765c60d10fb507465b7189da17b043c759`.
Only the new S1 test existed when this ran; production code was unchanged.

Command: `uv run pytest -q -s tests/test_268_us2_roadmap_status_degrades.py`
Process exit code: `1`. Captured output:

```text
tests/test_268_us2_roadmap_status_degrades.py::test_closed_refused_run_reports_disposition_and_failure exit code: 1
stdout:
stderr:
ergane: unexpected error ([TMPRL1100] Nondeterminism error: Activity machine does not handle this event: HistoryEvent(id: 67, StartChildWorkflowExecutionInitiated)); re-run with --debug for the traceback

FAILED
```

```text
=========================== short test summary info ============================
FAILED tests/test_268_us2_roadmap_status_degrades.py::test_closed_refused_run_reports_disposition_and_failure
============================== 1 failed in 0.24s ===============================
```

## Passing development check (T010–T012)

Command: `uv run pytest -q tests/test_268_us2_roadmap_status_degrades.py tests/test_roadmap_wedge_visibility.py tests/test_roadmap_schedule_discovery.py tests/test_131_us1_roadmap_status_names_the_spec.py tests/test_final_sweep.py`

Process exit code: `0`. The four existing modules were unedited.
The healthy and wedged fixtures were captured on the same unchanged base
before implementation; the new tests compare both output streams and exit
codes against those bytes, including JSON whitespace and field order.

Selected output (full log is outside the judged patch):

```text
tests/test_268_us2_roadmap_status_degrades.py::test_closed_refused_run_reports_disposition_and_failure PASSED [  0%]
tests/test_268_us2_roadmap_status_degrades.py::test_open_refused_run_names_history_and_terminate_remedy[False] PASSED [  0%]
tests/test_268_us2_roadmap_status_degrades.py::test_open_refused_run_names_history_and_terminate_remedy[True] PASSED [  0%]
tests/test_268_us2_roadmap_status_degrades.py::test_closed_refused_json_has_no_document[3] PASSED [  0%]
tests/test_268_us2_roadmap_status_degrades.py::test_closed_refused_json_has_no_document[2] PASSED [  0%]
tests/test_268_us2_roadmap_status_degrades.py::test_unreadable_close_status_is_unknown[status-is-None-False] PASSED [  0%]
tests/test_268_us2_roadmap_status_degrades.py::test_unreadable_close_status_is_unknown[status-is-None-True] PASSED [  0%]
tests/test_268_us2_roadmap_status_degrades.py::test_unreadable_close_status_is_unknown[describe-runtime-error-False] PASSED [  0%]
tests/test_268_us2_roadmap_status_degrades.py::test_unreadable_close_status_is_unknown[describe-runtime-error-True] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_unreadable_close_status_is_unknown[describe-rpc-error-False] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_unreadable_close_status_is_unknown[describe-rpc-error-True] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_refusal_uses_only_first_line_or_exception_type[multiline-False] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_refusal_uses_only_first_line_or_exception_type[multiline-True] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_refusal_uses_only_first_line_or_exception_type[empty-False] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_refusal_uses_only_first_line_or_exception_type[empty-True] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_refusal_uses_only_first_line_or_exception_type[query-rejected-False] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_refusal_uses_only_first_line_or_exception_type[query-rejected-True] PASSED [  1%]
tests/test_268_us2_roadmap_status_degrades.py::test_healthy_output_is_byte_identical_without_describing_located_run[False] PASSED [  2%]
tests/test_268_us2_roadmap_status_degrades.py::test_healthy_output_is_byte_identical_without_describing_located_run[True] PASSED [  2%]
tests/test_268_us2_roadmap_status_degrades.py::test_wedged_rpc_output_is_byte_identical_without_describing_located_run[False] PASSED [  2%]
tests/test_268_us2_roadmap_status_degrades.py::test_wedged_rpc_output_is_byte_identical_without_describing_located_run[True] PASSED [  2%]
============================= 893 passed in 11.50s =============================
```

## Previous attempt's handoff gate: guard expectation conflict

Command: `uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600`

Process exit code: `1`. Complete gate output:

```text
parallel gate records: .cache/parallel-2d01ac64a5454fa59fb15a7897a380df
{"status": "FAIL", "errors": ["worker 0: failed: ['exit-1', 'call-failed:tests/test_ergane_status.py::test_the_guard_sweep_discovers_every_cli_module_that_awaits_temporal', 'call-failed:tests/test_ergane_status.py::test_no_temporal_call_site_catches_the_transport_failure_alone']"]}
```

Both failures pin the old roadmap query guard in `tests/test_ergane_status.py`,
which is outside US2's declared Writes. Its guard inventory still expects
only `RPCError`, and its transport-only count still expects this command
to be the one remaining query without `QUERY_REFUSED`. The implementation
requires the new refusal arm and the describe-only `Exception` fallback.
The full gate reported no other failures. Those tests were not edited.

An operator question requesting only the two expectation updates was sent
through the attempt archive; its four-minute response window elapsed
without an answer. That attempt returned blocked on the scope decision.

## Operator-approved guard inventory update (2026-10-30)

The Operator authorized changes limited to the three roadmap guard inventory
locations in `tests/test_ergane_status.py`. Two required an update:

- `EXPECTED_GUARDS["factory/cli/roadmap.py"]["roadmap_status_command"]`
  now names `RPCError`, `QUERY_REFUSED`, and `Exception`. The first two guard
  the query; `Exception` guards only the follow-up describe, whose failure
  must produce `unknown` under FR-006. No helper was added.
- `test_no_temporal_call_site_catches_the_transport_failure_alone` now
  requires `transport_alone == []`, with the comment identifying 268-US2's
  removal of the last transport-only query. This tightens SC-002.

The same test's `guards_transport` list is unchanged: no new function naming
`RPCError` or `TRANSPORT_FAILED` was added. No other line in that module changed;
the four preserved development modules remain unedited.

Before the inventory update, command: `uv run pytest -q tests/test_ergane_status.py`
Process exit code: `1`. Selected output:

```text
E               AssertionError: factory/cli/roadmap.py:roadmap_status_command guards something other than [('RPCError',)]: got [('Exception',), ('QUERY_REFUSED',), ('RPCError',)]
E       AssertionError: assert [] == [('factory/cl...'RPCError',))]
FAILED tests/test_ergane_status.py::test_the_guard_sweep_discovers_every_cli_module_that_awaits_temporal
FAILED tests/test_ergane_status.py::test_no_temporal_call_site_catches_the_transport_failure_alone
========================= 2 failed, 43 passed in 2.16s =========================
```

After the inventory update, same command, process exit code: `0`:

```text
======================== 45 passed, 1 warning in 2.15s =========================
```

The warning is the pre-existing invalid escape sequence in
`tests/test_ergane_status.py:161`, outside the authorized changes.

Repeated the complete US2 development command above after the inventory update.
Process exit code: `0`:

```text
============================= 893 passed in 11.54s =============================
```

## Complete gate after the approved guard update

Command: `uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600`
Process exit code: `1`. Complete output:

```text
parallel gate records: .cache/parallel-0f23e5af965c432c89fc02ba03aafcdb
{"status": "FAIL", "errors": ["worker 1: failed: ['exit-1', 'call-failed:tests/test_worker_versioning.py::TestEngagedTheWorkerRegistersItsRevision::test_the_booted_worker_registers_and_can_be_read_back']"]}
```

The sole failure was the unedited registration test's child timing out after
300 seconds despite already printing a report containing the expected worker
registration. All 21 new US2 cases passed in this gate. No test or timeout was
changed. Isolated reproduction command:
`uv run pytest -q tests/test_worker_versioning.py::TestEngagedTheWorkerRegistersItsRevision::test_the_booted_worker_registers_and_can_be_read_back`

Process exit code: `0`. Selected output:

```text
1.40s call     tests/test_worker_versioning.py::TestEngagedTheWorkerRegistersItsRevision::test_the_booted_worker_registers_and_can_be_read_back
0.79s setup    tests/test_worker_versioning.py::TestEngagedTheWorkerRegistersItsRevision::test_the_booted_worker_registers_and_can_be_read_back
0.01s teardown tests/test_worker_versioning.py::TestEngagedTheWorkerRegistersItsRevision::test_the_booted_worker_registers_and_can_be_read_back
============================== 1 passed in 2.26s ===============================
```

## Final unchanged handoff gate

Repeated the same declared command after recording the isolated result, with
no implementation or test changes. Tested revision: `f70b9a4`.
Process exit code: `0`. Complete output:

```text
parallel gate records: .cache/parallel-4502a952c753434d9d177ec49d962e0a
{"status": "PASS", "errors": []}
```

The previously timed-out registration case passed in this full gate as well.
Its raw call outcome:

```text
{'duration_ms': 1516.1385196261108, 'event': 'phase', 'mono_ns': 2695610727784767, 'nodeid': 'tests/test_worker_versioning.py::TestEngagedTheWorkerRegistersItsRevision::test_the_booted_worker_registers_and_can_be_read_back', 'outcome': 'passed', 'phase': 'call'}
```

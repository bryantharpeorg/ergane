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

## Declared handoff gate: blocked by guard expectations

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
without an answer. Return is blocked on that scope decision.

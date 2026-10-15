# US1 gate-slot evidence

Fresh controls on unchanged production base `e3943daf88c3936b77bfbe3bbadeea1c0a0b38d7`.
Only the new controls were present; the limiter and activity were unchanged.
Full logs are retained in ignored `.cache/257/`.

Command: `uv run pytest -q -s tests/test_257_gate_waits_alive.py`

Selected verbatim output (including the failing assertions’ readings):

```text
tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread queued heartbeat count: 0; executed: ['lint', 'test', 'typecheck']
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates gates executed after cancellation: ['lint', 'test', 'typecheck']
FAILED tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread
FAILED tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates
============================== 2 failed in 0.42s ===============================
```

Fresh passing scenario run: `uv run pytest -q tests/test_257_gate_waits_alive.py`.

```text
tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread[gate] PASSED [  6%]
tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread[parser] PASSED [ 12%]
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates[gate] PASSED [ 18%]
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates[parser] PASSED [ 25%]
tests/test_257_gate_waits_alive.py::test_an_uncontended_activity_adds_no_queue_beats[gate] PASSED [ 31%]
tests/test_257_gate_waits_alive.py::test_an_uncontended_activity_adds_no_queue_beats[parser] PASSED [ 37%]
tests/test_257_gate_waits_alive.py::test_an_unfittable_gate_raises_instead_of_returning_a_verdict[already-unfittable-gate] PASSED [ 43%]
tests/test_257_gate_waits_alive.py::test_an_unfittable_gate_raises_instead_of_returning_a_verdict[already-unfittable-parser] PASSED [ 50%]
tests/test_257_gate_waits_alive.py::test_an_unfittable_gate_raises_instead_of_returning_a_verdict[wait-exhausted-gate] PASSED [ 56%]
tests/test_257_gate_waits_alive.py::test_an_unfittable_gate_raises_instead_of_returning_a_verdict[wait-exhausted-parser] PASSED [ 62%]
tests/test_257_gate_waits_alive.py::test_each_gate_gets_its_own_latest_start[gate] PASSED [ 68%]
tests/test_257_gate_waits_alive.py::test_each_gate_gets_its_own_latest_start[parser] PASSED [ 75%]
tests/test_257_gate_waits_alive.py::test_a_slot_won_at_cancellation_or_expiry_is_returned[cancel] PASSED [ 81%]
tests/test_257_gate_waits_alive.py::test_a_slot_won_at_cancellation_or_expiry_is_returned[deadline] PASSED [ 87%]
tests/test_257_gate_waits_alive.py::test_the_error_counts_running_and_preceding_waiters PASSED [ 93%]
tests/test_257_gate_waits_alive.py::test_retry_exhaustion_kills_without_spending_a_ladder_attempt PASSED [100%]
============================== 16 passed in 1.63s ==============================
```

Development command (the three existing test modules are unedited):

`uv run pytest -q tests/test_257_gate_waits_alive.py tests/test_gates.py tests/test_verify_activities.py tests/test_a_gate_that_writes_does_not_pass.py`

Selected verbatim output:

```text
tests/test_gates.py::test_a_genuinely_hanging_gate_is_still_detected_under_contention PASSED [ 31%]
tests/test_gates.py::test_a_contended_gate_records_its_contention PASSED [ 32%]
tests/test_verify_activities.py::test_a_long_gate_suite_heartbeats_as_it_goes PASSED [ 54%]
============================= 154 passed in 14.73s =============================
```

First declared handoff run used the shell’s 1,024-descriptor soft limit.
Partition 1 exhausted descriptors in the existing quiet-watch tests before this
story’s tests. Selected verbatim partition output:

```text
E   sqlite3.OperationalError: unable to open database file
E   OSError: [Errno 24] Too many open files
27 failed, 2612 passed, 11 skipped, 17 warnings, 433 errors in 204.10s (0:03:24)
```

The failed run was interrupted; its final aggregate, not a passing handoff:

```text
parallel gate records: .cache/parallel-ffd00279fb4c414394942c39d1262012
{"status": "FAIL", "errors": ["supervisor cancelled or cancellation evidence absent"]}
```

The quiet-watch test passes alone at either limit. Retry the unchanged declared
command with process-only setup `ulimit -Sn 65536`; no manifest, test,
allocation, timeout or retry setting changes.

The complete second handoff run refused one existing test’s setup: the Temporal
test server selected an occupied port. All 16 US1 cases passed in its partition.
Selected verbatim output:

```text
E       RuntimeError: Failed starting test server: Failed connecting to test server after 5 seconds, last error: Some(TonicTransportError(tonic::transport::Error(Transport, ConnectError(ConnectError("tcp connect error", 127.0.0.1:40029, Os { code: 111, kind: ConnectionRefused, message: "Connection refused" })))))
Caused by: java.io.IOException: Failed to bind to address 0.0.0.0/0.0.0.0:40029
Caused by: io.grpc.netty.shaded.io.netty.channel.unix.Errors$NativeIoException: bind(..) failed: Address already in use
2626 passed, 17 skipped, 8 warnings, 1 error in 984.94s (0:16:24)
parallel gate records: .cache/parallel-dbcc6560d6cf4dda877c837429f56569
{"status": "FAIL", "errors": ["worker 2: failed: ['exit-1', 'setup-failed:tests/test_255_us2_stranded_dependents_say_why.py::test_parked_landing_leaves_its_dependent_pending_without_a_reason']"]}
```

Isolated diagnostic rerun (not a substitute for a complete handoff):
`uv run pytest -q tests/test_255_us2_stranded_dependents_say_why.py::test_parked_landing_leaves_its_dependent_pending_without_a_reason`
with the same descriptor limit.

```text
tests/test_255_us2_stranded_dependents_say_why.py::test_parked_landing_leaves_its_dependent_pending_without_a_reason PASSED [100%]
============================== 1 passed in 0.50s ===============================
```

Fresh complete declared handoff PASS (third invocation). Process setup was
`ulimit -Sn 65536`; the manifest command was unchanged:

`uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600`

Verbatim final driver output:

```text
parallel gate records: .cache/parallel-3e9938fb4bcb49819ad6bf4383676f0c
{"status": "PASS", "errors": []}
```

Verbatim partition summaries (prefixed with the owning worker):

```text
worker-0: 3178 passed, 16 skipped, 21 warnings in 851.00s (0:14:11)
worker-1: 3038 passed, 11 skipped, 16 warnings in 819.78s (0:13:39)
worker-2: 2627 passed, 17 skipped, 8 warnings in 990.14s (0:16:30)
worker-3: 274 passed, 12 skipped in 75.88s (0:01:15)
```

All 16 new cases passed in this complete run, including both acquire paths
and the three-retry KILLED/no-history control. The unchanged existing heartbeat,
hang, contention and write-detection tests also passed. Live tiers remain the
suite’s existing conditional skips. No workflow or gate declarations changed.

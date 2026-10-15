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

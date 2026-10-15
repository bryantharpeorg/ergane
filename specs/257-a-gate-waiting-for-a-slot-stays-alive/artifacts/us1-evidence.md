# US1 evidence

Fresh controls on base `e3943daf88c3936b77bfbe3bbadeea1c0a0b38d7`, before
either production module changed. The activity used `ActivityEnvironment`, a
passing fixture worktree, a held real limiter and a subprocess executor spy.
The test poll interval is 0.02 seconds; the held interval is 0.10 seconds.

Command: `uv run pytest -q -s tests/test_257_gate_waits_alive.py`

```text
collecting ... collected 2 items

tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread queued heartbeat count: 0; executed: ['lint', 'test', 'typecheck']
FAILED
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates gates executed after cancellation: ['lint', 'test', 'typecheck']
FAILED

E       AssertionError: a blocked gate must heartbeat each queue poll
E       assert 0 >= 2
E        +  where 0 = len([])

E       AssertionError: cancelling the activity must also stop its waiting thread
E       assert ['lint', 'test', 'typecheck'] == []

FAILED tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread
FAILED tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates
============================== 2 failed in 0.41s ===============================
```

Passing development run after implementation. Both acquire sites are tested;
the heartbeat, hanging-gate, contention and worktree-write suites are unedited.
The scripted epic pins its persona registry to `personas.example.yaml`.

Command: `uv run pytest -q -s tests/test_257_gate_waits_alive.py tests/test_gates.py tests/test_verify_activities.py tests/test_a_gate_that_writes_does_not_pass.py`

```text
tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread[gate] queued heartbeat count: 5; executed: ['lint', 'test', 'typecheck']
PASSED
tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread[parser] queued heartbeat count: 5; executed: ['lint', 'test', 'typecheck']
PASSED
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates[gate] gates executed after cancellation: []
PASSED
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates[parser] gates executed after cancellation: []
PASSED
tests/test_257_gate_waits_alive.py::test_an_uncontended_activity_adds_no_queue_beats[gate] PASSED
tests/test_257_gate_waits_alive.py::test_an_uncontended_activity_adds_no_queue_beats[parser] PASSED
tests/test_257_gate_waits_alive.py::test_an_unfittable_gate_raises_instead_of_returning_a_verdict[already-unfittable-gate] PASSED
tests/test_257_gate_waits_alive.py::test_an_unfittable_gate_raises_instead_of_returning_a_verdict[already-unfittable-parser] PASSED
tests/test_257_gate_waits_alive.py::test_an_unfittable_gate_raises_instead_of_returning_a_verdict[wait-exhausted-gate] PASSED
tests/test_257_gate_waits_alive.py::test_an_unfittable_gate_raises_instead_of_returning_a_verdict[wait-exhausted-parser] PASSED
tests/test_257_gate_waits_alive.py::test_each_gate_gets_its_own_latest_start[gate] PASSED
tests/test_257_gate_waits_alive.py::test_each_gate_gets_its_own_latest_start[parser] PASSED
tests/test_257_gate_waits_alive.py::test_a_slot_won_at_cancellation_or_expiry_is_returned[cancel] PASSED
tests/test_257_gate_waits_alive.py::test_a_slot_won_at_cancellation_or_expiry_is_returned[deadline] PASSED
tests/test_257_gate_waits_alive.py::test_the_error_counts_running_and_preceding_waiters PASSED
tests/test_257_gate_waits_alive.py::test_retry_exhaustion_kills_without_spending_a_ladder_attempt PASSED
tests/test_gates.py::test_a_genuinely_hanging_gate_is_still_detected_under_contention PASSED
tests/test_gates.py::test_a_contended_gate_records_its_contention PASSED
tests/test_verify_activities.py::test_a_long_gate_suite_heartbeats_as_it_goes PASSED
============================= 154 passed in 14.87s =============================
```

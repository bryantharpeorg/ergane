# US1 gate-slot evidence

Fresh controls on unchanged production base `e3943daf88c3936b77bfbe3bbadeea1c0a0b38d7`.
Only the new controls were present; the limiter and activity were unchanged.
Full logs are retained in ignored `.cache/257/`.

Command: `uv run pytest -q -s tests/test_257_gate_waits_alive.py`

Selected verbatim output (including the failing assertions’ readings):

```text
tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread queued heartbeat count: 0; executed: ['lint', 'test', 'typecheck']
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates gates executed after cancellation: ['lint', 'test', 'typecheck']
        print(f"queued heartbeat count: {len(queued)}; executed: {waiting_run.executed}")
        print(f"gates executed after cancellation: {waiting_run.executed}")
FAILED tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread
FAILED tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates
============================== 2 failed in 0.42s ===============================
```

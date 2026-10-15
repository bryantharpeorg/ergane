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

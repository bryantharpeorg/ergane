# US1 gate-slot evidence

The two controls ran before production changes on base
`f7ae983d8b110d02e33174d95b56b1285f59ab1c`, using the real activity,
fixture worktree, real limiter and a spy delegating to the subprocess executor.
Full logs are outside the judged patch at `/tmp/257-us1-base-controls.log`.

Command: `uv run pytest -q -s tests/test_257_gate_waits_alive.py`

Selected output, pasted verbatim:

```text
queued heartbeat count: 0; executed: ['lint', 'test', 'typecheck']
gates executed after cancellation: ['lint', 'test', 'typecheck']
FAILED tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread
FAILED tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates
============================== 2 failed in 0.41s ===============================
```

The controls assert queue beats and zero execution after cancellation; both
failed on the unchanged production implementation.

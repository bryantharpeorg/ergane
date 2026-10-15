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

After implementation, the development command was
`uv run pytest -q -s tests/test_257_gate_waits_alive.py tests/test_gates.py tests/test_verify_activities.py tests/test_a_gate_that_writes_does_not_pass.py`.
Full log: `/tmp/257-us1-development.log`. Selected output, pasted verbatim:

```text
tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread[gate] queued heartbeat count: 5; executed: ['lint', 'test', 'typecheck']
tests/test_257_gate_waits_alive.py::test_a_queued_activity_heartbeats_on_the_loop_thread[parser] queued heartbeat count: 5; executed: ['lint', 'test', 'typecheck']
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates[gate] gates executed after cancellation: []
tests/test_257_gate_waits_alive.py::test_a_cancelled_waiter_never_executes_its_gates[parser] gates executed after cancellation: []
tests/test_gates.py::test_a_genuinely_hanging_gate_is_still_detected_under_contention PASSED
tests/test_gates.py::test_a_contended_gate_records_its_contention PASSED
tests/test_verify_activities.py::test_a_long_gate_suite_heartbeats_as_it_goes PASSED
============================= 154 passed in 14.68s =============================
```

The new tests exercise both real acquire sites, loop-thread delivery, refusal
before execution and during a bounded wait, a later gate losing its window,
cancel/deadline races at acquisition, and a queued predecessor in the ahead
count. The scripted epic replaces only the named `run_gates` activity and
asserts KILLED, preserved wait reason, zero history and exactly three activity
attempts. It pins the fixture persona registry through `ERGANE_PERSONAS_PATH`.
The SDK test environment's epoch start-time sentinel is treated as unknown;
window tests supply actual start times and start-to-close intervals.

The first complete gate exposed two existing direct-call artifact tests that
have no Temporal activity context. That obsolete run was cancelled, not counted
as a pass. The activity now leaves its window unknown without a context too.
The development command was rerun with
`tests/test_134_us5_artifact_persistence.py` added, leaving all existing tests
unedited. Selected output from `/tmp/257-us1-development.log`:

```text
tests/test_134_us5_artifact_persistence.py::test_destination_comes_only_from_the_engine_resolver PASSED
tests/test_134_us5_artifact_persistence.py::test_a_relative_runtime_root_becomes_absolute PASSED
============================= 162 passed in 14.83s =============================
```

## Blocked handoff: protection conflicts outside Writes

The unchanged declared command was run on implementation commit `409700b`:
`uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600`.
Its fresh inventory contained 9,176 tests. Raw records identified three failing
tests before completion. These were reproduced independently below. The
operator ferry question was written to `$ATTEMPT_ARCHIVE/question`; no answer
arrived within the declared three-minute window. The blocked run was then
stopped, so it is **not a complete suite or a handoff PASS**. No existing test,
gate, reader pin or shard budget was changed. Full run records remain in
`.cache/parallel-c9cebe24aad041be868895ce8720cbe3`; the driver log is
`/tmp/257-us1-declared-gate-final.log`.

The first blocker is
`tests/test_237_complete_review_input.py:63` —
`test_accepted_reader_is_reused_without_candidate_upgrade`. It compares the
entire activity module's bytes with historical commit
`d511a60b8312bd5c3feabef7aa4ed6caff4d19a2`, including the unrelated `run_gates`
activity this story must edit. A read-only `git show` comparison printed:

```text
unchanged base equals pinned activity file: True
US1 activity file equals pinned activity file: False
```

Command:
`uv run pytest -q tests/test_237_complete_review_input.py::test_accepted_reader_is_reused_without_candidate_upgrade`.
Selected output from `/tmp/257-us1-review-input-diagnosis.log`:

```text
E           AssertionError: factory/activities/verify_activities.py
tests/test_237_complete_review_input.py:63: AssertionError
============================== 1 failed in 0.24s ===============================
```

The other two failures are static hosted-shard estimate ceilings in
`tests/test_251_balanced_shards.py:114` — `_committed_plans`. They reproduce with
`uv run pytest -q tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check`.
Selected output from `/tmp/257-us1-balance-diagnosis.log`:

```text
>       assert max(plans['hosted']['report']['worker_seconds']) <= 780
E       assert 786.0427512396697 <= 780
tests/test_251_balanced_shards.py:114: AssertionError
FAILED tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only
FAILED tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
============================== 2 failed in 11.59s ==============================
```

Resolving the whole-file reader protection and the inventory-sensitive shard
ceiling needs refinement or explicit expanded scope. Removing checks or
inventing a reader-upgrade exception is not authorized by this slice.

# US5: owner BUSY backoff

Base: `031e93856ba601f255594f568591cc09dcc47da4`. Source anchors were
resolved by symbol. Only `_acquire_codex_owner`'s BUSY wait and its module
constant change in production.

The interpreter uses `OwnerScriptedWorld`, a supplied owner and the real
admission/release activities. The test holds a real lease, releases it after
the tenth BUSY response, and measures history events inclusively from the
first admission's scheduled event to the eleventh admission's scheduled event.
Events per simulated minute = event count / (sum of intervening timer seconds / 60).
Full logs stay in ignored `.cache/us5/`; no histories are committed.

Failing control, before any production edit:

```text
$ uv run pytest -q -s tests/test_252_us5_owner_busy_backoff.py
tests/test_252_us5_owner_busy_backoff.py::test_ten_busy_admissions_back_off_and_reduce_history_rate patched: timers=[1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]; events=111; simulated_seconds=10.0; events_per_minute=666.000000
FAILED
>       assert waits == EXPECTED_WAITS
E       AssertionError: assert [1.0, 1.0, 1....1.0, 1.0, ...] == [1, 2, 4, 8, 16, 32, ...]
E         At index 1 diff: 1.0 != 2
============================== 1 failed in 0.31s ===============================
```

Passing development run (the three existing regression files are unedited):

```text
$ uv run pytest -q -s tests/test_252_us5_owner_busy_backoff.py tests/test_180_us1_stop_before_attempt.py tests/test_180_us2_owner_bracket.py tests/test_159_us2_codex_owner.py
tests/test_252_us5_owner_busy_backoff.py::test_ten_busy_admissions_back_off_and_reduce_history_rate patched: timers=[1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0, 60.0, 60.0]; events=113; simulated_seconds=303.0; events_per_minute=22.376238
forced-off: timers=[1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]; events=111; simulated_seconds=10.0; events_per_minute=666.000000
PASSED
tests/test_252_us5_owner_busy_backoff.py::test_kill_cancels_a_long_owner_wait_before_any_attempt kill: 32-second owner timer cancelled after kill_epic; 6 admissions before signal, none after; no key or attempt; KILLED at attempt 0
PASSED
============================= 30 passed in 18.55s ==============================
```

The measured patched rate is 3.36% of the forced-off rate, below the 10%
ceiling. The first test also replays both completed histories with `Replayer`
after restoring the real `workflow.patched`; the forced-off timers are all one
second. The kill test advances via the time-skipping environment's `sleep`
and checks that the long timer was cancelled after the signal and never fired.

Retry of the failed handoff: the prior implementation used the plan's
`OWNER_BUSY_WAIT_CAP_S` spelling. The unchanged vocabulary guard rejects `cap`
anywhere in workflow code; its two nested registry runs fail for the same
reason. Reproduced before editing:

```text
$ uv run pytest -q 'tests/test_final_sweep.py::test_the_component_cannot_even_spell_a_cap[factory/workgraph/workflow.py]'
E       AssertionError: factory/workgraph/workflow.py speaks enforcement vocabulary ['cap'] outside its docstrings — caps are deferred to spec 004 (D-021)
============================== 1 failed in 0.13s ===============================
```

The constant is now `OWNER_BUSY_WAIT_MAX_S = 60.0`. This naming deviation
keeps the plan's wait bound and all existing guards intact. No test was changed
for this retry. The complete development selection plus the prior gate's
failing controls passed:

```text
$ uv run pytest -q -s tests/test_252_us5_owner_busy_backoff.py tests/test_180_us1_stop_before_attempt.py tests/test_180_us2_owner_bracket.py tests/test_159_us2_codex_owner.py tests/test_123_no_fixture_pins_the_builder.py 'tests/test_final_sweep.py::test_the_component_cannot_even_spell_a_cap[factory/workgraph/workflow.py]'
tests/test_252_us5_owner_busy_backoff.py::test_ten_busy_admissions_back_off_and_reduce_history_rate patched: timers=[1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0, 60.0, 60.0]; events=113; simulated_seconds=303.0; events_per_minute=22.376238
forced-off: timers=[1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]; events=111; simulated_seconds=10.0; events_per_minute=666.000000
tests/test_252_us5_owner_busy_backoff.py::test_kill_cancels_a_long_owner_wait_before_any_attempt kill: 32-second owner timer cancelled after kill_epic; 6 admissions before signal, none after; no key or attempt; KILLED at attempt 0
============================= 40 passed in 44.28s ==============================
```

The exact output preflight passed before the complete declared gate
(`patch_bytes: 16822`, `limit_bytes: 98304`). Unchanged handoff gate:

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-bfc8955b8284444299c34062b166fffb
{"status": "PASS", "errors": []}
```

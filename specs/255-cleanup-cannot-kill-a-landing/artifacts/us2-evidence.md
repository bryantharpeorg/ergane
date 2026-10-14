# US2 execution evidence

## Failing control before production changes

Base: `0f8366b4b063dfd0deb32f726b2b2fe636393b27` (US1 landed). Only
the new test file was present; the workflow was unchanged. Pasted excerpts
from `.factory-tmp/us2/failing-control.log` (full logs remain ignored):

```sh
uv run pytest -q -s tests/test_255_us2_stranded_dependents_say_why.py
```

```text
collecting ... collected 2 items

tests/test_255_us2_stranded_dependents_say_why.py::test_dequeued_landing_ends_its_unlaunched_dependent dequeued landing: COMPLETED
us1  KILLED   attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  PENDING  attempt 0  factory/demo-loans/us2
us2 dispatched activities: []
FAILED
tests/test_255_us2_stranded_dependents_say_why.py::test_stalled_landing_locks_out_a_merge_chain_transitively stalled landing: COMPLETED
us1  KILLED   attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  PENDING  attempt 0  factory/demo-loans/us2
us3  PENDING  attempt 0  factory/demo-loans/us3
FAILED

============================== 2 failed in 0.72s ===============================
```

## Passing scenarios and replay

The unchanged declared development checks, with status output enabled:

```sh
uv run pytest -q -s tests/test_255_us2_stranded_dependents_say_why.py tests/test_pause_is_not_a_kill.py tests/test_109_us3_halt_mode.py tests/test_interpreter_us1.py tests/test_interpreter.py
```

Pasted excerpts from `.factory-tmp/us2/development-final.log`:

```text
collecting ... collected 123 items

tests/test_255_us2_stranded_dependents_say_why.py::test_dequeued_landing_ends_its_unlaunched_dependent dequeued landing: COMPLETED
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  KILLED  attempt 0  factory/demo-loans/us2  reason: not dispatched: us1 did not merge
us2 dispatched activities: []
replayed: dequeued landing history without activity dispatch
PASSED
tests/test_255_us2_stranded_dependents_say_why.py::test_stalled_landing_locks_out_a_merge_chain_transitively stalled landing: COMPLETED
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  KILLED  attempt 0  factory/demo-loans/us2  reason: not dispatched: us1 did not merge
us3  KILLED  attempt 0  factory/demo-loans/us3  reason: not dispatched: us2 did not merge
PASSED
tests/test_255_us2_stranded_dependents_say_why.py::test_failed_ladder_gives_its_reap_path_dependent_a_reason failed ladder: COMPLETED
us1  KILLED  attempt 4  factory/demo-loans/us1  persona debugger  model ollama-cloud/glm-5.3  base 999999999999  landing head unavailable
us2  KILLED  attempt 0  factory/demo-loans/us2  reason: not dispatched: us1 did not verify
PASSED
tests/test_255_us2_stranded_dependents_say_why.py::test_lock_out_names_only_dead_edges_in_declaration_order PASSED
tests/test_255_us2_stranded_dependents_say_why.py::test_waiting_and_merged_nodes_have_no_terminal_reason[halted] halt-after-pass: COMPLETED
us1  PASSED   attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  PENDING  attempt 0  factory/demo-loans/us2
PASSED
tests/test_255_us2_stranded_dependents_say_why.py::test_waiting_and_merged_nodes_have_no_terminal_reason[all-merged] all merged: COMPLETED
us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  MERGED  attempt 1  factory/demo-loans/us2  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
PASSED
tests/test_255_us2_stranded_dependents_say_why.py::test_parked_landing_leaves_its_dependent_pending_without_a_reason parked landing after resume: COMPLETED
us1  WAITING_OPERATOR  attempt 2  factory/demo-loans/us1  persona implementer  model implementer-alias  base c0ffee  landing head unavailable
us2  PENDING           attempt 0  factory/demo-loans/us2
PASSED

======================= 123 passed in 100.08s (0:01:40) ========================
```

The new controls assert both attempt-0 dependents and empty activity
sequences, exact status reasons after a JSON round trip, the transitive
merge chain, and the reap-time verification lock-out. The mixed-edge
control asserts every dead-edge phrase in declaration order while
excluding parked, still-waiting and merged dependencies. Halted and
parked dependents stay PENDING without reasons; ordinary merges carry
no reasons. The dequeued history is generated and replayed in-process
with `Replayer`; no recorded history is committed. The four existing
regression files above were unedited.

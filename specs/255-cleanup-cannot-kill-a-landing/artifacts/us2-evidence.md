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

# US1 execution evidence

## Failing control before production changes

Base: `702451e5f8077bf70a095747d0156b2b005880e2`. Only the new test
was present; `factory/workgraph/workflow.py` was unchanged. Bounded excerpts
below are pasted from `.cache/us1-before.log` (full logs remain ignored).

Command:

```sh
uv run pytest -q -s tests/test_255_us1_merge_survives_cleanup.py
```

```text
collecting ... collected 1 item

tests/test_255_us1_merge_survives_cleanup.py::test_confirmed_merge_survives_cleanup_failure persistent cleanup refusal:
us1  KILLED   attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: landing poll stopped for PR #486: WORKTREE_FAILED: fatal: '/srv/factory/worktrees/us1' is not a working tree; registered to another clone; remove it from the owning clone
us2  PENDING  attempt 0  factory/demo-loans/us2
us1 landing history: ['MERGED']
us1 removal attempts: 3
FAILED

>       assert status.nodes["us1"].state == NodeState.MERGED
E       AssertionError: assert <NodeState.KILLED: 'KILLED'> == <NodeState.MERGED: 'MERGED'>
E
E         - MERGED
E         + KILLED

FAILED tests/test_255_us1_merge_survives_cleanup.py::test_confirmed_merge_survives_cleanup_failure
============================== 1 failed in 1.48s ===============================
```

## Passing scenarios and replay controls

Command:

```sh
uv run pytest -q -s tests/test_255_us1_merge_survives_cleanup.py
```

Pasted excerpts from `.cache/us1-after.log`:

```text
collecting ... collected 8 items

tests/test_255_us1_merge_survives_cleanup.py::test_confirmed_merge_survives_cleanup_failure persistent cleanup refusal:
us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  housekeeping: worktree cleanup after merge failed: WORKTREE_FAILED: fatal: '/srv/factory/worktrees/us1' is not a working tree; registered to another clone; remove it from the owning clone
us2  MERGED  attempt 1  factory/demo-loans/us2  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us1 landing history: ['MERGED']
us1 removal attempts: 3
PASSED
tests/test_255_us1_merge_survives_cleanup.py::test_recovered_and_ordinary_cleanup_leave_no_report[transient] cleanup control: [True, False]
us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  MERGED  attempt 1  factory/demo-loans/us2  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
PASSED
tests/test_255_us1_merge_survives_cleanup.py::test_recovered_and_ordinary_cleanup_leave_no_report[ordinary] cleanup control: [False]
us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  MERGED  attempt 1  factory/demo-loans/us2  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
PASSED
tests/test_255_us1_merge_survives_cleanup.py::test_removal_finishes_before_the_merge_is_recorded PASSED
tests/test_255_us1_merge_survives_cleanup.py::test_stopping_a_recorded_merge_preserves_its_terminal_facts[None] PASSED
tests/test_255_us1_merge_survives_cleanup.py::test_stopping_a_recorded_merge_preserves_its_terminal_facts[earlier housekeeping] PASSED
tests/test_255_us1_merge_survives_cleanup.py::test_cleanup_failure_histories_replay[new-history] replayed: new history (us1 MERGED)
PASSED
tests/test_255_us1_merge_survives_cleanup.py::test_cleanup_failure_histories_replay[pre-fix-history] replayed: pre-fix history (us1 KILLED)
PASSED

============================== 8 passed in 2.18s ===============================
```

The tests assert the merge commit and timestamp in the workflow's exported
record, the real retry budget, no terminal reason, one us1 PR and enqueue, one
us2 dispatch and a COMPLETED epic. The blocked-removal control queries while
removal is running and asserts that neither MERGED nor epic completion has
been exposed. Both replay histories are generated in-process and replayed with
the real patch function restored; no history fixture is committed.

## Declared development checks

Command (the three existing files were unedited):

```sh
uv run pytest -q tests/test_255_us1_merge_survives_cleanup.py tests/test_landing_poller_failure_is_visible.py tests/test_127_us1_reason_survives_housekeeping.py tests/test_interpreter.py
```

Pasted final result from `.cache/us1-development.log`:

```text
======================= 117 passed in 100.05s (0:01:40) ========================
```

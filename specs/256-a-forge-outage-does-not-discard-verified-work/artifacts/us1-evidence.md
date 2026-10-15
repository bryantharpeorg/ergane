# US1 fresh verification evidence

Base: `ba3eb6fc6c69247feae8edadadf3f05ad8f41710`.
All forge replies are scripted; no live forge is called.

## Failing control, before production changes

```text
$ uv run pytest -q -s tests/test_256_us1_landing_rides_out_a_forge_outage.py
us1 reads: 3
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: landing poll stopped for PR #486: error connecting to api.github.com: connection refused (scripted)
us2  KILLED  attempt 0  factory/demo-loans/us2  reason: not dispatched: us1 did not merge
E       AssertionError: assert <NodeState.KILLED: 'KILLED'> == <NodeState.MERGED: 'MERGED'>
E
E         - MERGED
E         + KILLED
============================== 1 failed in 1.23s ===============================
```

The dependent is KILLED at attempt 0 with `not dispatched: us1 did not merge`,
rather than the older PENDING reading requested by T001: the assignment base
already includes 255's dead-edge lockout (plan trap 18).

## Dial and status negative controls

```text
$ uv run pytest -q tests/test_landing_dials_reach_the_epic.py -k 'nothing_set or impossible_dial'
E       AttributeError: 'LandingConfig' object has no attribute 'forge_unavailable_after_s'
================== 1 failed, 6 passed, 15 deselected in 0.16s ==================
```

The status-defaults control also exposes the missing expected-map entry (the
implementation must print the sixth dial, as the flag table declares):

```text
$ uv run pytest -q tests/test_status_shows_the_dials_in_force.py -k 'running_defaults'
E             Left contains 1 more item:
E             {'--forge-unavailable-after-s': ('1800', 'default')}
======================= 1 failed, 4 deselected in 0.35s ========================
```

## Passing development run

The one-line status-defaults map extension is the code portion of `e9b9fc4`,
explicitly offered as a starting point in this assignment. Historical evidence
from that attempt was not reused.

```text
$ uv run pytest -q -s tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_landing_dials_reach_the_epic.py tests/test_temporal_payload_shape.py tests/test_interpreter.py
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_a_merge_during_an_outage_unlocks_its_dependent_once us1 reads: 4
us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  MERGED  attempt 1  factory/demo-loans/us2  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
PASSED
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_status_shows_the_continuous_window_and_latest_reason_then_clears us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  forge unavailable since 2026-10-15T12:15:07Z: error connecting to api.github.com: connection refused (scripted) last observation
us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
PASSED
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_an_outage_past_the_bound_pages_once_and_ends_with_its_reason[KILL-True] page: forge unavailable for PR #486 for 8s since 2026-10-15T12:15:08Z: error connecting to api.github.com: connection refused (scripted)
choices: RETRY, KILL, PAUSE_EPIC, KILL_EPIC; timeout_s=7
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T12:15:08Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T12:15:08Z: error connecting to api.github.com: connection refused (scripted)
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T12:15:08Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T12:15:08Z: error connecting to api.github.com: connection refused (scripted)
us2  KILLED  attempt 0  factory/demo-loans/us2  reason: not dispatched: us1 did not merge
PASSED
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_the_default_bound_is_reached_at_1800_workflow_seconds page: forge unavailable for PR #486 for 1827s since 2026-10-15T12:16:08Z: error connecting to api.github.com: connection refused (scripted)
choices: RETRY, KILL, PAUSE_EPIC, KILL_EPIC; timeout_s=7
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 1827s since 2026-10-15T12:16:08Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T12:16:08Z: error connecting to api.github.com: connection refused (scripted)
PASSED
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_outage_and_pre_change_histories_replay_without_nondeterminism[outage-recovered] replayed recovered history without nondeterminism
PASSED
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_outage_and_pre_change_histories_replay_without_nondeterminism[pre-fix] replayed pre-fix history without nondeterminism
PASSED
======================== 311 passed in 90.16s (0:01:30) ========================
```

```text
$ uv run pytest -q tests/test_status_shows_the_dials_in_force.py
============================== 5 passed in 1.08s ===============================
```

The four mandated kill, fail-once, spawn-site and concurrent-node controls
are unchanged from the pinned base (source compared) and passed in this run.
Both replay histories were generated fresh in memory and replayed with
`Replayer`; no recorded history is committed. Full logs stay in `.cache/us1/`.

## Complete declared handoff gate

Tested source: `6809c438d4e5a36137bf8fccf0bf061284944c1b`. The remaining
handoff commit adds only this evidence. The command is unchanged; `local-8`
is the operator's declared allocation from the re-dispatch plan. The inherited
open-file limit was 65,536. No shared test infrastructure was edited.

Exact output preflight, before the complete gate:

```text
$ ergane check output . --base-ref ba3eb6fc6c69247feae8edadadf3f05ad8f41710 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 50232
limit_bytes: 98304
```

```text
$ ERGANE_LOCAL_PROFILE=local-8 uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-844fca422540418fb3bffedb6ae1af43
{"status": "PASS", "errors": []}
```

The aggregate accounts for all 9,175 collected tests: 9119 passed, 56 skipped.
All eight independently observed worker exit codes were 0. Executor span was
674.76 seconds. Full raw records remain under the ignored gate-record path above;
no recorded workflow history or full gate log is added to the judged patch.

Aggregate extraction from `aggregate.json` (test call outcome, or setup outcome
for a test skipped before its call):

```text
Audited test outcomes: {'passed': 9119, 'skipped': 56}
```

## Retry after the independent factory gate failure

The factory's separate gate at `.cache/parallel-4b8f5dd68e9f4edd9173a5e1c190e972`
failed in the restored stage of an unchanged CI fixture. Its retained child
output identifies the underlying assertion:

```text
tests/test_227_hosted_shadow_execution.py::test_actual_rendered_workflow_commands_complete_with_space_runners
>           assert len(entry["nodeids"]) == 2
E           AssertionError: assert 1 == 2
E            +  where 1 = len(['test_group3_1.py::test_group3_1'])
tests/test_227_hosted_shadow_execution.py:720: AssertionError
```

No shared test infrastructure, manifest, or US1 runtime code was changed for
this retry. The isolated failing parent test was rerun first:

```text
$ uv run pytest -q tests/test_237_combined_pipeline.py::test_successor_active_and_restored_execute_all_original_stage_ids
tests/test_237_combined_pipeline.py::test_successor_active_and_restored_execute_all_original_stage_ids PASSED [100%]
======================== 1 passed in 255.21s (0:04:15) =========================
```

AST comparison against the pinned base also confirmed all four mandated
kill, fail-once, spawn-site, and concurrent-node controls remain unchanged.

Fresh focused verification on the unchanged US1 implementation:

```text
$ uv run pytest -q -s tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_landing_dials_reach_the_epic.py tests/test_temporal_payload_shape.py tests/test_interpreter.py
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  forge unavailable since 2026-10-15T12:47:02Z: error connecting to api.github.com: connection refused (scripted) last observation
page: forge unavailable for PR #486 for 8s since 2026-10-15T12:47:02Z: error connecting to api.github.com: connection refused (scripted)
choices: RETRY, KILL, PAUSE_EPIC, KILL_EPIC; timeout_s=7
replayed recovered history without nondeterminism
replayed pre-fix history without nondeterminism
======================== 311 passed in 90.15s (0:01:30) ========================
```

Fresh complete gate (all eight observed worker exits 0; executor span
673.80 seconds). The tested runtime is unchanged from `d49e46b`; this retry
only updates evidence. The operator-declared `local-8` allocation and the
65,536 open-file limit were retained.

```text
$ ergane check output . --base-ref ba3eb6fc6c69247feae8edadadf3f05ad8f41710 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 53779
limit_bytes: 98304
$ ERGANE_LOCAL_PROFILE=local-8 uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-ba0f15edbf3144648771fcae8d1410b3
{"status": "PASS", "errors": []}
Audited test outcomes: {'passed': 9119, 'skipped': 56}
```

The aggregate covers all 9,175 collected tests. Full raw logs stay under
the ignored gate-record directory; no test, gate, or acceptance criterion
was weakened.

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

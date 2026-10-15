# US1 runtime evidence

Failing control on the unchanged assignment base. 255 now locks out the dependent, as plan trap 18 requires; it is KILLED at attempt 0 rather than the historical PENDING reading.

```text
uv run pytest -q -s tests/test_256_us1_landing_rides_out_a_forge_outage.py
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_a_merge_during_an_outage_unlocks_its_dependent_once us1 reads: 3
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: landing poll stopped for PR #486: error connecting to api.github.com: connection refused (scripted)
us2  KILLED  attempt 0  factory/demo-loans/us2  reason: not dispatched: us1 did not merge
FAILED
1 failed in 1.14s
```

The teardown negative control also exposed why terminal publication must follow packet finalization for a ride. With a one-second workflow delay in finalization, before that ordering fix:

```text
uv run pytest -q tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_kill_epic_finishes_this_rides_teardown_before_cancelling_rides
>       assert status.epic_state == EpicState.KILLED
E       AssertionError: assert <EpicState.CO...: 'COMPLETED'> == <EpicState.KILLED: 'KILLED'>
============================== 1 failed in 0.51s ===============================
```

Passing development run (full logs kept outside the judged patch):

```text
uv run pytest -q -s tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_landing_dials_reach_the_epic.py tests/test_temporal_payload_shape.py tests/test_interpreter.py
======================== 310 passed in 89.75s (0:01:29) ========================
```

Recovery and dependent dispatch:

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_a_merge_during_an_outage_unlocks_its_dependent_once us1 reads: 4
us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
us2  MERGED  attempt 1  factory/demo-loans/us2  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
PASSED
```

Unavailable status and successful clear:

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_status_shows_the_continuous_window_and_latest_reason_then_clears us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  forge unavailable since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted) last observation
us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
PASSED
```

Bound reached, KILL:

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_an_outage_past_the_bound_pages_once_and_ends_with_its_reason[KILL-True] page: forge unavailable for PR #486 for 8s since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)
choices: RETRY, KILL, PAUSE_EPIC, KILL_EPIC; timeout_s=7
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)
us2  KILLED  attempt 0  factory/demo-loans/us2  reason: not dispatched: us1 did not merge
PASSED
```

Bound reached, expiry:

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_an_outage_past_the_bound_pages_once_and_ends_with_its_reason[None-True] page: forge unavailable for PR #486 for 8s since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)
choices: RETRY, KILL, PAUSE_EPIC, KILL_EPIC; timeout_s=7
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)
us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)
us2  KILLED  attempt 0  factory/demo-loans/us2  reason: not dispatched: us1 did not merge
PASSED
```

RETRY in place:

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_retry_keeps_the_same_pr_and_enqueue_then_observes_the_merge page: forge unavailable for PR #486 for 8s since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)
choices: RETRY, KILL, PAUSE_EPIC, KILL_EPIC; timeout_s=7
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 8s since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T02:49:13Z: error connecting to api.github.com: connection refused (scripted)
PASSED
```

Default exercised with time skipping:

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_the_default_bound_is_reached_at_1800_workflow_seconds page: forge unavailable for PR #486 for 1827s since 2026-10-15T02:50:13Z: error connecting to api.github.com: connection refused (scripted)
choices: RETRY, KILL, PAUSE_EPIC, KILL_EPIC; timeout_s=7
us1  ENQUEUED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: forge unavailable for PR #486 for 1827s since 2026-10-15T02:50:13Z: error connecting to api.github.com: connection refused (scripted)  forge unavailable since 2026-10-15T02:50:13Z: error connecting to api.github.com: connection refused (scripted)
PASSED
```

Replay, new history:

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_outage_and_pre_change_histories_replay_without_nondeterminism[outage-recovered] replayed recovered history without nondeterminism
PASSED
```

Replay, pre-fix history with only forge-failure-is-unknown forced off:

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_outage_and_pre_change_histories_replay_without_nondeterminism[pre-fix] replayed pre-fix history without nondeterminism
PASSED
```

The same passing run includes the three replaced stopped-poller tests (classifier failures, including a recovered forge failure at the second spawn site) and the four unedited kill, fail-once, spawn-site and concurrent-node controls. It also exercises undelivered pages, refused stale store outcomes, a fresh RETRY bound, PAUSE_EPIC, KILL_EPIC with yielding teardown, a transient failure without any unavailable note, and the required-check observation/execution distinction. No test calls a live forge or gh.

The first complete declared gate found an existing status-defaults control whose
expected table still listed only five dials. Its existing five assertions are
preserved and the new default is added literally. This additional test-file
update is required by US1's dial, with no change to the gate command.

```text
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
{"status": "FAIL", "errors": ["worker 0: failed: ['exit-1', 'call-failed:tests/test_status_shows_the_dials_in_force.py::test_an_epic_running_defaults_shows_every_dial_as_defaulted']"]}
E             Omitting 5 identical items, use -vv to show
E             Left contains 1 more item:
E             {'--forge-unavailable-after-s': ('1800', 'default')}
```

```text
uv run pytest -q tests/test_status_shows_the_dials_in_force.py tests/test_landing_dials_reach_the_epic.py tests/test_256_us1_landing_rides_out_a_forge_outage.py
============================== 43 passed in 5.51s ==============================
```

The second complete run passed the updated status control but encountered a
Temporal test-server setup port collision, before the roadmap test body. The
fixture and gate are unchanged; the isolated rerun passed.

```text
{"status": "FAIL", "errors": ["worker 2: failed: ['exit-1', 'setup-failed:tests/test_roadmap_scheduler.py::test_an_aligned_worker_dispatches_and_the_tree_seam_is_the_answer']"]}
Caused by: io.grpc.netty.shaded.io.netty.channel.unix.Errors$NativeIoException: bind(..) failed: Address already in use
uv run pytest -q tests/test_roadmap_scheduler.py::test_an_aligned_worker_dispatches_and_the_tree_seam_is_the_answer
============================== 1 passed in 0.38s ===============================
```

Recovery verification, 2026-10-15, against the inherited implementation at
`02975b22a9e5a6a9142fc8c8f7dc698ff7e15bbe`:

```text
uv run pytest -q tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_landing_dials_reach_the_epic.py tests/test_temporal_payload_shape.py tests/test_interpreter.py
======================== 310 passed in 90.56s (0:01:30) ========================

ergane check output . --base-ref e3943daf88c3936b77bfbe3bbadeea1c0a0b38d7 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 52545
limit_bytes: 98304

uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-3d93cf23b8064c669d5bcf5656097124
{"status": "PASS", "errors": []}
```

The fresh gate used its unchanged default `local-4` profile and audited all
9,174 collected tests. Raw partition summaries:

```text
2342 passed, 14 skipped, 22 warnings in 835.07s (0:13:55)
3698 passed, 9 skipped, 18 warnings in 851.25s (0:14:11)
2804 passed, 21 skipped, 7 warnings in 1007.68s (0:16:47)
274 passed, 12 skipped in 76.05s (0:01:16)
```

The supplied failed external run used `local-12`. Its retained raw worker-8
output identifies descriptor exhaustion; worker 11 failed the existing
sandbox signal assertion. That assertion also failed in this attempt's isolated
diagnostic, then passed inside the complete gate above. These observations do
not establish a repair to the twelve-worker environment. The gate, adapter and
sandbox tests were not edited.

```text
INTERNALERROR> OSError: [Errno 24] Too many open files: '/usr/lib/python3.14/tracemalloc.py'

uv run pytest -q tests/test_us4_boundary.py::test_hanging_agent_is_killed_at_deadline_with_no_survivors
E       AssertionError: SIGTERM not delivered; signals=[]
============================== 1 failed in 3.13s ===============================
```

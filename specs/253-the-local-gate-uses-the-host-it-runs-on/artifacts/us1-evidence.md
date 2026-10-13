# US1 evidence — local profiles, production planning and measured handoff

## Operator clarification

The Operator explicitly directed scenario 1 to be evaluated at `local-12`, with
`ideal = max(total concurrent-lane weight / concurrent lanes, largest indivisible group weight)`.
The exclusive coupled group's reserved executor and weight are excluded from
both the concurrent lane count and total. The same calculation is reported for
`local-4` and `local-8` below. The 15% limit is unchanged, and
`test_233_activation_stage_regression` remains a whole module in every profile.
This reading came from the Operator's answer to the previous attempt's question.

## Production local planner

This output comes from `partition.collect_inventory`, `timing_history.scheduling_record`,
`partition.build_plan` and `partition.validate_plan` at the measured candidate.
All committed observations retain their original provenance. No local observation
matches this inventory; one hosted observation supplies relative module and
per-test costs without rescaling. Predictions remain hints labelled
`acceptance: not-evidence-of-current-pass`.

`test_219_validator_parity` and `test_237_combined_pipeline` are split per test
locally and on hosted runners. The 233 module's indivisible weight is 738.709
relative seconds. Lane 11 is exclusively reserved at `local-12` and runs after
the concurrent wave. Pasted production planning output:

```json
{
  "source_head": "91b21c4833aea97b6064f437b50be66fb7208493",
  "source_sha256": "54ed352e35c42ada29a8ae7dd48d0dadd79d4665bb3799b0391ea7b07421da84",
  "inventory_sha256": "9b721e0d1623a3a028b038b48d2c1d50f38c096d2799add024800b9c2ffaa6ec",
  "acceptance": "not-evidence-of-current-pass",
  "weight_source": "hosted-relative-fallback",
  "matched_local_observations": 0,
  "fallback_observations": 1,
  "profiles": [
    {
      "profile": "local-4",
      "collected_tests": 9084,
      "assigned_tests": 9084,
      "unique_assigned_tests": 9084,
      "validation_errors": [],
      "predicted_lane_seconds": [
        1928.8963333333315,
        1928.8965734618907,
        1928.8969067952246,
        118.00500000000001
      ],
      "concurrent_lanes": 3,
      "exclusive_lane_indices": [
        3
      ],
      "concurrent_equal_share": 1928.8966045301488,
      "largest_indivisible_group": 738.7090000000001,
      "ideal": 1928.8966045301488,
      "largest_concurrent_lane": 1928.8969067952246,
      "largest_to_ideal": 1.0000001567036176
    },
    {
      "profile": "local-8",
      "collected_tests": 9084,
      "assigned_tests": 9084,
      "unique_assigned_tests": 9084,
      "validation_errors": [],
      "predicted_lane_seconds": [
        826.6705555555557,
        826.6699999999998,
        826.669573461891,
        826.669555555556,
        826.6700000000002,
        826.6703512396693,
        826.6697777777774,
        118.00500000000001
      ],
      "concurrent_lanes": 7,
      "exclusive_lane_indices": [
        7
      ],
      "concurrent_equal_share": 826.6699733700642,
      "largest_indivisible_group": 738.7090000000001,
      "ideal": 826.6699733700642,
      "largest_concurrent_lane": 826.6705555555557,
      "largest_to_ideal": 1.000000704253826
    },
    {
      "profile": "local-12",
      "collected_tests": 9084,
      "assigned_tests": 9084,
      "unique_assigned_tests": 9084,
      "validation_errors": [],
      "predicted_lane_seconds": [
        738.7090000000001,
        576.786,
        496.7989999999998,
        496.7990000000002,
        496.79900000000004,
        496.7990000000002,
        496.79990679522496,
        496.7996666666664,
        496.79977777777793,
        496.7995555555557,
        496.79990679522507,
        118.00500000000001
      ],
      "concurrent_lanes": 11,
      "exclusive_lane_indices": [
        11
      ],
      "concurrent_equal_share": 526.0627103264046,
      "largest_indivisible_group": 738.7090000000001,
      "ideal": 738.7090000000001,
      "largest_concurrent_lane": 738.7090000000001,
      "largest_to_ideal": 1.0
    }
  ]
}
```

## Test-first and development checks

The previous attempt wrote the US1 controls before implementation. Its failing
output is retained here, together with the separate stale-local-history control:

```text
======================== 32 failed, 7 passed in 12.15s =========================
FAILED tests/test_253_local_gate_width.py::test_local_record_requires_matching_inventory_before_preferring_local_history
============================== 1 failed in 0.13s ===============================
```

The production balance control initially used equal share alone and failed at
`local-12`; the Operator's answer above resolves that interpretation. The final
control checks the unchanged 15% limit at all three reviewed widths, with
exactly-once assignments and exclusive-group exclusion.

Development command:

```text
uv run pytest -q tests/test_253_local_gate_width.py tests/test_237_parallel_gate.py tests/test_237_hosted_profiles.py tests/test_251_balanced_shards.py tests/test_220_partition_inventory.py tests/test_220_partition_execution.py
```

Pasted final development output:

```text
======================= 177 passed in 177.49s (0:02:57) ========================
```

## Candidate runtime and unchanged declared handoff

The manifest's declared test command was run from this worktree, with only
the host's local profile declaration added to the environment:

```text
ERGANE_LOCAL_PROFILE=local-12 uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
```

The successful full run supplies both the candidate measurement and declared handoff check.
The gate command, D-071 deadline, hosted profile and required-context name have
not changed. The host reports 20 usable CPUs; the declaration chooses 12 rather
than deriving width from that count. All workers share the recorded 12-CPU set.
The exclusive worker's start is after every concurrent worker's finish.

The measurement wrapper sampled `/proc/meminfo` once a second for the entire
command, including collection and aggregation. Used host memory is
`MemTotal - MemAvailable`, in bytes; this includes unrelated host work. The
wrapper was armed to terminate and request an Operator decision above
80,000,000,000 bytes. The pasted measured peak stayed below that threshold.
`total_wall_seconds` is the wrapper's monotonic elapsed time around the complete
unchanged command, rather than a prediction or sum of worker times.

Pasted supervisor resource/identity and per-worker fields, aggregate outcome,
and wrapper wall/memory counters follow. The complete source-file and assignment
lists, raw events and command logs remain at the recorded ignored scratch path;
`assigned_tests` is the length of each supervisor assignment list.

```json
{
  "command": "uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600",
  "ERGANE_LOCAL_PROFILE": "local-12",
  "source_head": "91b21c4833aea97b6064f437b50be66fb7208493",
  "source_sha256": "54ed352e35c42ada29a8ae7dd48d0dadd79d4665bb3799b0391ea7b07421da84",
  "run_id": "d14e01b328fd40babddc0c052fb5c767",
  "schema": "ergane.parallel-gate/1",
  "maximum_workers": 12,
  "cpu_budget": [
    0,
    1,
    2,
    3,
    4,
    5,
    6,
    7,
    8,
    9,
    10,
    11
  ],
  "cancelled": false,
  "workers": [
    {
      "index": 0,
      "pid": 120386,
      "exit_code": 0,
      "started": 1235585.760365031,
      "finished": 1236050.237368719,
      "duration_s": 464.477004759945,
      "exclusive": false,
      "assigned_tests": 33
    },
    {
      "index": 1,
      "pid": 120394,
      "exit_code": 0,
      "started": 1235586.082098624,
      "finished": 1236034.277740546,
      "duration_s": 448.1956438899506,
      "exclusive": false,
      "assigned_tests": 1
    },
    {
      "index": 2,
      "pid": 120402,
      "exit_code": 0,
      "started": 1235586.396965932,
      "finished": 1235872.416747423,
      "duration_s": 286.01979569881223,
      "exclusive": false,
      "assigned_tests": 774
    },
    {
      "index": 3,
      "pid": 120412,
      "exit_code": 0,
      "started": 1235586.776225491,
      "finished": 1235966.858717941,
      "duration_s": 380.0825140019879,
      "exclusive": false,
      "assigned_tests": 705
    },
    {
      "index": 4,
      "pid": 120420,
      "exit_code": 0,
      "started": 1235587.167108667,
      "finished": 1235974.744296854,
      "duration_s": 387.5772058509756,
      "exclusive": false,
      "assigned_tests": 1037
    },
    {
      "index": 5,
      "pid": 120439,
      "exit_code": 0,
      "started": 1235587.569209041,
      "finished": 1235926.204544383,
      "duration_s": 338.63534996588714,
      "exclusive": false,
      "assigned_tests": 913
    },
    {
      "index": 6,
      "pid": 120480,
      "exit_code": 0,
      "started": 1235587.991256665,
      "finished": 1235982.849633822,
      "duration_s": 394.8583928369917,
      "exclusive": false,
      "assigned_tests": 976
    },
    {
      "index": 7,
      "pid": 120536,
      "exit_code": 0,
      "started": 1235588.386655298,
      "finished": 1235875.072932224,
      "duration_s": 286.68629183783196,
      "exclusive": false,
      "assigned_tests": 759
    },
    {
      "index": 8,
      "pid": 120598,
      "exit_code": 0,
      "started": 1235588.807526965,
      "finished": 1235926.40596819,
      "duration_s": 337.59845565701835,
      "exclusive": false,
      "assigned_tests": 1748
    },
    {
      "index": 9,
      "pid": 120608,
      "exit_code": 0,
      "started": 1235589.248058425,
      "finished": 1235935.382219941,
      "duration_s": 346.13418586808257,
      "exclusive": false,
      "assigned_tests": 881
    },
    {
      "index": 10,
      "pid": 120618,
      "exit_code": 0,
      "started": 1235589.740630549,
      "finished": 1235959.700267253,
      "duration_s": 369.9596575361211,
      "exclusive": false,
      "assigned_tests": 971
    },
    {
      "index": 11,
      "pid": 235997,
      "exit_code": 0,
      "started": 1236050.556884791,
      "finished": 1236155.310529967,
      "duration_s": 104.75365128810517,
      "exclusive": true,
      "assigned_tests": 286
    }
  ],
  "predicted_worker_seconds": [
    738.7090000000001,
    576.786,
    496.7989999999998,
    496.7990000000002,
    496.79900000000004,
    496.7990000000002,
    496.79990679522496,
    496.7996666666664,
    496.79977777777793,
    496.7995555555557,
    496.79990679522507,
    118.00500000000001
  ],
  "prediction_acceptance": "not-evidence-of-current-pass",
  "weight_source": "hosted-relative-fallback",
  "outcome": "PASS",
  "errors": [],
  "completed_tests": 9084,
  "exit_code": 0,
  "total_wall_seconds": 578.1731009311043,
  "host_peak_used_bytes": 36437331968,
  "host_total_bytes": 130662936576,
  "memory_samples": 579,
  "memory_limit_exceeded": false,
  "raw_record_directory": "/home/admin/code/ergane/.factory/worktrees/253-the-local-gate-uses-the-host-it-runs-on/us1/.cache/parallel-ea86bd4925224699bf9ecc06f7b4983f"
}
```

Pasted gate command output:

```text
parallel gate records: .cache/parallel-ea86bd4925224699bf9ecc06f7b4983f
{"status": "PASS", "errors": []}
```

## Retained failed first full run

The first invocation of the same full command failed on an existing polling test.
Its 3 ms wall deadline elapsed after one request; its assertion expected two.
The full failed result was retained. A standalone diagnostic recheck passed,
then the entire unchanged command was repeated on the same exact source, with
all checks enabled. The successful result above is from that complete repeat;
the standalone recheck does not supply a handoff verdict.

Pasted first full-run counters and command outcome:

```json
{
  "run_id": "b6cc95298d734aeb9bf6090637648b36",
  "outcome": "FAIL",
  "errors": [
    "worker 6: failed: ['exit-1', 'call-failed:tests/test_205_us4_memory_boundaries.py::test_pending_retain_is_polled_through_terminal_deadline_and_backoff']"
  ],
  "exit_code": 1,
  "total_wall_seconds": 578.1626370570157,
  "host_peak_used_bytes": 34890416128,
  "memory_limit_exceeded": false
}
```

```text
parallel gate records: .cache/parallel-ab4b92ff4c504e13b63ae352b4803c4d
{"status": "FAIL", "errors": ["worker 6: failed: ['exit-1', 'call-failed:tests/test_205_us4_memory_boundaries.py::test_pending_retain_is_polled_through_terminal_deadline_and_backoff']"]}
```

Pasted failing assertion excerpt:

```text
>       assert len(forever.requests) >= pending_polls + 2
E       AssertionError: assert 4 >= (3 + 2)
E        +  where 4 = len([<Request('GET', 'http://memory.test/openapi.json')>, <Request('POST', 'http://memory.test/v1/default/banks/personal-m... <Request('GET', 'http://memory.test/v1/default/banks/personal-main/operations/00000000-0000-4000-8000-000000000002')>])
E        +    where [<Request('GET', 'http://memory.test/openapi.json')>, <Request('POST', 'http://memory.test/v1/default/banks/personal-m... <Request('GET', 'http://memory.test/v1/default/banks/personal-main/operations/00000000-0000-4000-8000-000000000002')>] = <tests.test_205_us4_memory_boundaries.FakeHindsight object at 0xe0cb3c194fe0>.requests

tests/test_205_us4_memory_boundaries.py:340: AssertionError
```

Standalone diagnostic command and pasted output:

```text
uv run pytest -q tests/test_205_us4_memory_boundaries.py::test_pending_retain_is_polled_through_terminal_deadline_and_backoff
============================== 1 passed in 0.11s ===============================
```

The source identities above freeze the exact code and tests that were run.
The later evidence commit changes only this evidence document; it adds no
implementation or test changes. Independent factory gates, judge and protected
speculative-merge checks still determine acceptance.

## Exact output preflight

The repository-local `ergane` entry point was put on `PATH`; the check and pinned
inputs are unchanged:

```text
ergane check output . --base-ref d9086b805c93a1da2d3cd9309145a072cf9d978b --write-scope worktree --diff-size-limit 98304
```

Pasted output immediately before the full handoff command:

```text
output: PASS
has_diff: yes
patch_bytes: 41211
limit_bytes: 98304
```

The same read-only check is rerun immediately before return, after this bounded
evidence document is committed. Full logs remain in ignored `.cache/253/`.

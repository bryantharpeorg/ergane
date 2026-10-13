# US1 evidence — blocked on balance interpretation

This is planning and development evidence, not a completed handoff or runtime
PASS. The candidate full gate and declared handoff gate have not run because the
local-12 balance control remains red pending an operator interpretation.

The production planner used the committed observations without changing their
weights. The repository also contains older local subset observations; none
matches the current inventory binding. The scheduling record therefore labels
the complete hosted observation as `hosted-relative-fallback` and retains
`acceptance: not-evidence-of-current-pass`.

The whole 233 module weighs 738.709 seconds in that committed observation.
With 11 concurrent lanes, their equal share is 526.063 seconds. Even optimal
packing cannot put that indivisible group below 1.15 times the equal share.
The unchanged exclusive group occupies the last lane and runs after the wave.
Default local-4 and local-8 meet the raw equal-share bound. Local-12 meets the
indivisible-group lower bound but exceeds the raw equal share by 40.422%.

The operator ferry asks whether scenario 1 is evaluated at the undeclared
local-4 default, whether “ideal share” includes the largest indivisible group,
or whether refinement must change the criterion. No requirement has been
relaxed, and the local-12 equal-share control is retained as failing.

## Production planning output

Collected and unique assignments are counted from the actual production plans.
Lane seconds remain historical relative-cost hints. This snapshot was made
before adding this evidence-only document, with code and tests already present.

Source head: `a6da2b0bbab5fa5c3e86661c3b480284b71383c8` (implementation working-tree edits included).

Source content SHA-256: `3bbf1430dd0dfcb75dcecdab026a3e95189821368ed3c32c0e6056c4775f4e1a`.

```json
{
  "acceptance": "not-evidence-of-current-pass",
  "weight_source": "hosted-relative-fallback",
  "matched_local_observations": 0,
  "fallback_observations": 1,
  "whole_233_seconds": 738.7090000000001,
  "profiles": [
    {
      "profile": "local-4",
      "assigned_tests": 9082,
      "unique_assigned_tests": 9082,
      "collected_tests": 9082,
      "worker_seconds": [
        1928.8963333333315,
        1928.8965734618907,
        1928.8969067952246,
        118.00500000000001
      ],
      "ideal_concurrent_equal_share": 1928.8966045301488,
      "largest_ratio_to_equal_share": 1.0000001567036176
    },
    {
      "profile": "local-8",
      "assigned_tests": 9082,
      "unique_assigned_tests": 9082,
      "collected_tests": 9082,
      "worker_seconds": [
        826.6705555555557,
        826.6699999999998,
        826.669573461891,
        826.669555555556,
        826.6700000000002,
        826.6703512396693,
        826.6697777777774,
        118.00500000000001
      ],
      "ideal_concurrent_equal_share": 826.6699733700642,
      "largest_ratio_to_equal_share": 1.000000704253826
    },
    {
      "profile": "local-12",
      "assigned_tests": 9082,
      "unique_assigned_tests": 9082,
      "collected_tests": 9082,
      "worker_seconds": [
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
      "ideal_concurrent_equal_share": 526.0627103264046,
      "largest_ratio_to_equal_share": 1.4042223208363418
    }
  ]
}
```

## Development output

Command:

```text
uv run pytest -q tests/test_253_local_gate_width.py tests/test_237_parallel_gate.py tests/test_237_hosted_profiles.py tests/test_251_balanced_shards.py tests/test_220_partition_inventory.py tests/test_220_partition_execution.py
```

Pasted tool output (complete logs remain in ignored `.cache/253/`):

```text
=========================== short test summary info ============================
FAILED tests/test_253_local_gate_width.py::test_production_local_plan_uses_hosted_weights_and_reviewed_splits
================== 1 failed, 174 passed in 171.15s (0:02:51) ===================
```

The separate history-focused run exercised the existing history controls as
well as the new fallback control:

```text
====================== 43 passed, 38 deselected in 0.36s =======================
```

A new inventory-matching control first failed with stale local observations
winning over hosted weights, then passed after binding local observation
selection to the current inventory.

## Candidate runtime and memory

Not measured yet. No supervisor PASS, wall-time result or peak-memory claim is
made. The unchanged command remains:

```text
ERGANE_LOCAL_PROFILE=local-12 uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
```

An ignored measurement wrapper is prepared to sample `/proc/meminfo` every
second, record `MemTotal - MemAvailable`, and terminate the candidate gate and
ask the operator if used memory exceeds 80,000,000,000 bytes.

No manifest, hosted profile, workflow, timeout, systemd unit or required-context
name was changed. The complete declared handoff remains outstanding.

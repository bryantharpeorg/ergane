# US1 balanced-shard evidence

Historical source: successful **push run 38281192433**, attempt 1, on
`eff364e4dada5c9e8f78842472878a087c0d31d7`. The GitHub artifact reader supplied
all eight `ergane-221-worker-38281192433-1-<partition>` archives and the
`ergane-221-collection-38281192433-1` archive. The jobs reader returned
`status: completed, conclusion: success` for each `full-0` through `full-7`
and the required `test` job (114929571661). The downloaded aggregate says:

```json
{"schema": "ergane.ci-evidence.221-aggregate/1", "verdict": "PASS", "reasons": []}
```

## Deterministic regeneration

Download the worker and collection artifacts into a fresh directory (GitHub CLI
requires the Operator's normal repository access):

```bash
gh run download 38281192433 --repo bryantharpeorg/ergane \
  --pattern 'ergane-221-worker-38281192433-1-*' \
  --pattern 'ergane-221-collection-38281192433-1' \
  --dir .cache/us1/regenerate-38281192433
uv run python -m scripts.ci_evidence.timing_history junit \
  --junit .cache/us1/regenerate-38281192433/ergane-221-worker-*/lane-junit.xml \
  --plan .cache/us1/regenerate-38281192433/ergane-221-collection-38281192433-1/collection/plan.json \
  --groups scripts/ci_evidence/groups.json --workflow test \
  --run-id 38281192433 --attempt 1 --output .cache/us1/regenerated-hosted.json
cmp .cache/us1/regenerated-hosted.json scripts/ci_evidence/hosted-timings.json
```

The regeneration and comparison above were run with the downloaded bytes,
arranged in that artifact layout. The command output was:

```json
{"status": "RECORDED", "run_id": "38281192433", "runner_class": "hosted", "junit_files": 8, "nodes": 8854, "modules": 488, "split_nodes": 296, "sha256": "5b5ba0911cfcd1b0af0feb9d0f96562e170661d4685613ef8775efebb2f5c5e2"}
```

`cmp` exited 0. Reversing XML input order also produces byte-identical output in
the automated control. No timestamp or local path is emitted. The observation
records the original source/lock/inventory/configuration bindings and eight XML
hashes. Exact `test_lanes_nodeid` properties retain parametrized and class cases;
foreign, duplicate, missing, malformed and failing cases refuse. Whole-module
sums and shared callable prefixes keep the hints bounded. All 296 recorded cases
of the three declared split modules retain their individual durations. The
sibling file is loaded by `timing_history.declared`; old local observations stay
local. Every hint retains `acceptance: not-evidence-of-current-pass`.

## Production planner at the implementation head

The production `partition.collect_inventory`, `timing_history.scheduling_record`,
`partition.build_plan(workers=8, profile='hosted-8')` and `partition.validate_plan`
were run at the checkout below. Pasted tool output (seconds rounded to six
places):

```json
{
  "profile": "hosted-8",
  "checkout_sha": "d78536382a48a29676c95d1a691384ea7375835c",
  "collected": 8986,
  "assigned": 8986,
  "unique_assigned": 8986,
  "exact_membership": true,
  "validation_errors": [],
  "predicted_seconds": [
    771.312,
    771.312,
    771.311,
    771.312,
    771.312,
    771.312,
    771.312,
    771.311
  ],
  "largest_seconds": 771.312,
  "known_modules": 487,
  "current_modules": 490,
  "module_coverage_percent": 99.388,
  "unknown_cases": 111
}
```

The maximum is **771.312 seconds**, below 780. The completeness check compares
all collected ids with the assignment, including its length and unique-id count.
`test_repository_hosted_plan_is_complete_and_within_target` repeats this exact
production path at the checked-out head and checks the target, coverage and
existing conflict scope. Policy review authorizes all tests in the three split
modules; other modules keep their whole-module grouping. The existing coupled
declaration is unchanged, including its host-local scope.

111 cases remain unknown. New cases in a declared split module receive its
largest recorded case estimate; they do not become measured observations. Unknown
whole modules retain the largest historical whole-group estimate. Whole-module
historical sums are scheduling hints when membership changes. No historical
hint supplies a current PASS.

## Development checks

The initial declared-module controls failed before implementation:

```text
============================== 8 failed in 1.68s ===============================
```

The JUnit importer controls also failed before implementation:

```text
====================== 15 failed, 12 deselected in 0.84s =======================
```

Focused handoff command:

```bash
uv run pytest -q tests/test_251_balanced_shards.py tests/test_220_partition_inventory.py tests/test_237_timing_history.py tests/test_220_partition_execution.py tests/test_234_partition_result_capacity.py
```

Pasted focused result:

```text
======================= 137 passed in 123.11s (0:02:03) ========================
```

The unchanged handoff gate is `uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400`. Full logs and gate records stay under the ignored `.cache/` directory. The required context, workflow job graph, profiles, gates and deadlines are unchanged.

Lane-selection control: a declared module present only in the fresh deselected inventory remains known, and only selected cases are assigned. The real regular-lane planner also returned:

```text
regular hosted plan: selected 8747 deselected 239 validation errors []
```

## Required handoff gate: retry timed out, not a PASS

The factory's prior retry ran the unchanged gate on
`d78536382a48a29676c95d1a691384ea7375835c`. Re-auditing its retained records
at that exact checkout also exited 1. Pasted audit output:

```text
{"status": "FAIL", "errors": ["supervisor cancelled or cancellation evidence absent"]}
```

The gate exited 1. Its supervisor recorded `cancelled: true`; the ownership
records identify the final worker's reason as `timeout`. No cancel file was
created. Recorded worker outcomes (seconds rounded for this bounded excerpt):

| Worker | Exclusive | Exit | Wall seconds | Completed cases |
| --- | --- | --- | --- | --- |
| 0 | false | 0 | 1536.947 | 2800 |
| 1 | false | 0 | 2298.234 | 3546 |
| 2 | false | 0 | 1446.971 | 2354 |
| 3 | true | 124 | 97.780 | 192 of 286 |

No failed test phase was recorded. This is incomplete coverage, not a passing
handoff. The local plan's predicted totals were
`82222.46369922812 / 82222.4639604524 / 82222.46341375478 / 18045.59410744859`;
its old local module hints are not the refreshed hosted observations.

The raw phase sums show repeated module-fixture startup: the first
`activation_stage` consumer in worker 0 cost 271.575 seconds, worker 1 cost
270.232 seconds, and worker 2 cost 270.788 seconds. That module fixture calls
`_module_process` to execute all 160 historical child cases. Splitting the module
across processes repeats its setup; whole-module JUnit timings charged that
setup to one case. The combined-pipeline worker also contains a single
516.499-second case hidden by its local module average. This limits what
the hosted prediction alone proves.

The plan permits neither edits to `tests/test_233_activation_stage_regression.py`
nor deadline/profile/job-graph changes. Recovery needs refinement before those
paths or responsibilities can be changed. Full supervisor, phase and ownership
records remain under the ignored
`.cache/parallel-90f80ed3647542d8a6bb95ecad1d0460` directory.

# US1 evidence

Hosted-8 maximum: **738.709 s**, within 780 s; all 8,979 nodes assigned once.

## Hosted hints

Source: green push `38346101251`, attempt 1, checkout
`b82a30dc09e9d227707cc3307ea8dd8bb13e0be9`; all eight worker exits are 0.
Coverage: 489/490 current modules (99.795918%), with 265 individual
costs for 219/237. The original hosted plan supplies the source inventory.

Deterministic regeneration (Bash; download into a fresh directory):

```bash
gh run download 38346101251 --repo bryantharpeorg/ergane \
  --pattern 'ergane-221-collection-*' --pattern 'ergane-221-worker-*' \
  --dir .cache/251/source
junit_args=()
for xml in .cache/251/source/ergane-221-worker-*/lane-junit.xml; do
  junit_args+=(--junit "$xml")
done
uv run python -m scripts.ci_evidence.timing_history from-junit \
  --plan .cache/251/source/ergane-221-collection-38346101251-1/collection/plan.json \
  --run-id 38346101251 --attempt 1 \
  --split-module tests/test_219_validator_parity.py \
  --split-module tests/test_237_combined_pipeline.py \
  "${junit_args[@]}" --output .cache/251/refreshed-hosted-timings.json
cp .cache/251/refreshed-hosted-timings.json scripts/ci_evidence/hosted-timings.json
```

Pasted regeneration output; a second generation compared byte-identically:

```text
{"modules": 489, "output_sha256": "28e1cf2169a63c40f6aaf00d7224e9381bde5c05265941f2762f9b32a8d6029b", "per_test_durations": 265, "run_id": "38346101251", "status": "OK"}
```

## Production planner

Production `partition.build_plan` used fresh collection (`-o addopts= -q`),
committed `timing_history.declared` hints, current HEAD/lock, and `hosted-8`.
Pasted production plan report (reproduced at the story head):

```text
hosted-8: collected=8979 assigned=8979 unique=8979 exhaustive=True validation_errors=[]
partition=0 tests=33 predicted_seconds=738.709
partition=1 tests=825 predicted_seconds=713.993
partition=2 tests=1227 predicted_seconds=713.994
partition=3 tests=1782 predicted_seconds=713.994
partition=4 tests=1552 predicted_seconds=713.994
partition=5 tests=1096 predicted_seconds=713.993
partition=6 tests=1342 predicted_seconds=713.994
partition=7 tests=1122 predicted_seconds=713.993
largest_predicted_seconds=738.709
```

Hosted unknown groups use the nearest-rank 95th percentile observed scheduling
group, floored at 60 s; partial modules retain their observed lower bound plus
that allowance. Observed heavy costs remain unchanged. Local estimates still use
the largest-group fallback. Tests preserve uncertainty and stale-record refusals.

Local production control output:

```text
{"assigned": 8979, "collected": 8979, "declared_modules_whole": true, "identical_partitions_without_declaration": true, "profile": "local-4", "unique_assigned": 8979}
```

## Checks

```bash
uv run pytest -q tests/test_251_balanced_shards.py tests/test_220_partition_inventory.py tests/test_237_timing_history.py tests/test_220_partition_execution.py tests/test_234_partition_result_capacity.py
```

Pasted final focused result:

```text
======================= 130 passed in 123.40s (0:02:03) ========================
```

Required handoff command (unchanged `ergane.yaml`):

```bash
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
```

Pasted complete handoff rerun output at code checkpoint `eef6fac`:

```text
{"status": "PASS", "errors": []}
worker_exits=[0, 0, 0, 0] cancelled=False assigned=8979
```

The first invocation recorded an activity-start/read race in the unchanged
amended-spec test (`amended.drifted` was still false):

```text
{"status": "FAIL", "errors": ["worker 1: failed: ['exit-1', 'call-failed:tests/test_131_us5_bounded_reads.py::test_a_landed_amended_spec_still_renders_amended']"]}
```

The same test passed unchanged in isolation (`1 passed in 1.09s`) and in the
complete unchanged rerun above. Full logs stay in ignored `.cache/251/`.

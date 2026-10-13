# US1 evidence

**Blocked on S1:** predicted maximum 971.599 s exceeds 780 s.

## Hosted hints

Source: green push `38346101251`, attempt 1, checkout
`b82a30dc09e9d227707cc3307ea8dd8bb13e0be9`; all eight worker exits are 0.
Coverage: 489/490 current modules (99.79591836734694%), with 265 individual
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
{"modules": 489, "output_sha256": "557db00e7777672fe9e4d3da43b615dd0017b55e10835f674fe3b08d56efbdb5", "per_test_durations": 265, "run_id": "38346101251", "status": "OK"}
```

## Production planner

Production `partition.build_plan` used fresh collection (`-o addopts= -q`),
committed `timing_history.declared` hints, current HEAD/lock, and `hosted-8`.
Pasted plan report (also reproduced at the final evidence commit):

```text
hosted-8: collected=8976 assigned=8976 unique=8976 exhaustive=True validation_errors=[]
partition=0 tests=1194 predicted_seconds=971.599
partition=1 tests=1021 predicted_seconds=971.599
partition=2 tests=944 predicted_seconds=971.599
partition=3 tests=865 predicted_seconds=971.599
partition=4 tests=1158 predicted_seconds=971.599
partition=5 tests=923 predicted_seconds=971.599
partition=6 tests=966 predicted_seconds=971.599
partition=7 tests=1905 predicted_seconds=971.598
largest_predicted_seconds=971.599
```

Changed 220/237 timing-test memberships and new 251 cost 779.342, 739.064
and 738.709 s under existing fallbacks. Total 7772.791 s exceeds the target
even at ideal packing. Estimation changes require refinement.

Local production control output:

```text
{"assigned": 8976, "collected": 8976, "declared_modules_whole": true, "identical_partitions_without_declaration": true, "profile": "local-4", "unique_assigned": 8976}
```

## Checks

```bash
uv run pytest -q tests/test_251_balanced_shards.py tests/test_220_partition_inventory.py tests/test_237_timing_history.py tests/test_220_partition_execution.py tests/test_234_partition_result_capacity.py
```

Pasted final focused result:

```text
======================= 127 passed in 117.45s (0:01:57) ========================
```

Full `declared_gates` remains pending the S1 blocker.

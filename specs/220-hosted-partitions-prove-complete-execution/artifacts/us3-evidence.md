# 220-US3 evidence — aggregation fails closed

Committed evidence for US3 (T013–T018). It records exact focused checks and
the factory-identical size check. It is bounded, not a substitute for the outer
loop: the declared handoff gate and independent pipeline run again after return.

## Revision and source files

- Pinned base: `2eb5e9f06f3d1aaa2f5903afb85dfe39f5173616`.
- Implementation candidate before this evidence file: `d7767bdf`.
- US3 files (SHA256):
  - `scripts/ci_evidence/aggregate.py` —
    `c49603f89a0c943d25064c01e0d5fb8242a07347d9f81991c388a13a92429223`
  - `tests/test_220_aggregate_evidence.py` —
    `3819b35134138b46e96049fc11332d2adf4a18025fa24e8833218796f8a63ac2`
- The US1/US2 modules are imported and used for their existing validators, not
  rewritten. `record_serial.py` and `pytest_record.py` are unchanged.

## Exact checks

```text
uv run pytest -q tests/test_220_aggregate_evidence.py
11 passed in 18.67s; exit 0

uv run pytest -q tests/test_220_partition_execution.py tests/test_220_aggregate_evidence.py
41 passed in 63.66s; exit 0

uv run pytest -q
8046 passed, 58 skipped in 1329.43s; exit 0

uv run ergane check output . --base-ref 2eb5e9f06f3d1aaa2f5903afb85dfe39f5173616 \
  --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 51175
limit_bytes: 98304
```

The focused test was run red before each implementation checkpoint. The US2
worker controls were run again after the aggregator changed.

## What the committed tests prove

- A dedicated positive control proves a current plan, fresh collection and
  successful independent jobs for collection, serial control and every declared
  partition produce one attributable PASS: identity and inventory digests match,
  the union is the complete ordered disjoint inventory, every partition has a
  unique successful job, successful process and one setup/call/teardown outcome
  per assigned node.
- Aggregation re-reads each packet, hash-bound raw event stream and result, and
  reuses the US2 raw-phase validator to prove exactly one setup/call/teardown
  execution per assigned node.
- Missing, duplicate, unexpected, stale, wrong-revision and wrong-attempt
  results fail even when result filenames and passing totals are plausible.
- A valid one-pass summary, seal and successful independent job cannot hide the
  six-row duplicate-execution stream.
- Collection, cancellation, timeout, setup failure, teardown failure, missing
  seal, skipped collection and a missing partition job fail and name partition
  0; missing raw collection and phase failures also name the node.
- Malformed and 64 MiB-plus-one-byte manifest JSON, altered plans, unsafe
  paths, an empty job ID and a failed independent job fail closed. A successful
  worker result cannot override a failed job conclusion.
- No aggregate CLI result was committed as evidence; the module and tests own
  the contract, and the handoff gate is declared separately.

## Size and boundaries

- The pre-evidence patch was **44890 bytes**, comfortably below the preferred
  64 KiB unit and the hard 96 KiB ceiling of 98304 bytes. The complete story
  patch is rechecked after this evidence file is added.
- No dependency, retry loop, success conversion or local gate was changed. No
  active aggregate gate was added. Future Operator qualification remains
  post-return.

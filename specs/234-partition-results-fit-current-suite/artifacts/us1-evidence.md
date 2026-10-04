# US1 execution evidence

## Debugger recovery on the fresh accepted base

Base: `c92f3cc3d2100e9cbc46bb82d3eef85344d1c492`. Restored only the three
declared Writes from the final archived return
`f3b267c47a72899128a9fb013a0e54c682900b4e`; historical planning was not restored.
Current publisher SHA-256:
`44491cc5a027937096bc5ad51839d829d18d4c86d1bcf6672fba08f060241717`.
Current regression module SHA-256:
`980691e45453a239b211cd9a75f216694c9dc930865b5d1eee786bda89526e7b`.

The supplied hosted failure (PR #777, source
`3fda3581e504b778b708dacb5f4a4a9643f5fc0c`, tested checkout
`bc85c480d3a4a739618ae46bb0a1a5e569954406`, required run `37165576595`, job
`111327670362`, attempt 1) was:

```text
test_large_failed_and_interrupted_results_stay_fail_closed
KeyError: 'test_generated_capacity.py::test_interrupted_control'
1 failed, 8230 passed, 76 skipped in 2738.27 seconds
```

Bounded focused reproduction, before changing the synchronization:
`uv run pytest -q tests/test_234_partition_result_capacity.py::test_interruption_waits_for_control_after_slow_prefix`
(exit 1). A real six-second second test outlasted the first-call-armed
five-second timeout. Retained raw evidence contained the intended hanging node
in collection but only four prefix phase rows; its setup had never run:

```text
E KeyError: 'test_generated_capacity.py::test_interrupted_control'
1 failed in 6.18s
process: status=timeout, exit_code=null, observed_exit_code=124, observed=true
collection: 4 nodes, including test_interrupted_control
raw phases: 4; terminal=incomplete; complete_seal=false
events_sha256=ba63d7dd41aa156e23f2fe7fa91fdd8187e19668776173036176ed630174eaa1
```

The corrected fixture writes a separate `interrupted-entered` marker inside
the intended control's call after reading its durably recorded setup. The
existing recorder's `--arm-timeout-on` watches that marker, while its ready
marker still proves the first passing call. The 120-second safety deadline and
five-second armed deadline remain. Assertions require exact collection order,
all prefix phases, and an entry snapshot matching the retained setup before
arming. Neither recorder nor hook production code changed. Generated temporary
repositories declare their own pytest root. The consumer-oversized fixture now
writes exactly 67,108,865 bytes; the archived construction wrote 402,653,203.

Final development command (exit 0):

```text
uv run pytest -q tests/test_234_partition_result_capacity.py tests/test_220_partition_execution.py tests/test_220_aggregate_evidence.py
47 passed in 116.55s (0:01:56)
```

Fresh execution receipts and the complete gate record follow below once run.
Large JSON, raw streams and complete logs are kept in ignored fixture-owned
paths outside this patch.

Independent Kimi judgment, source verification, native speculative-merge
checks, protected delivery and genuine attestation remain required outside
this builder's handoff. These local receipts grant no live activation or
pilot approval and make no delivery-time claim. The separate Stage A SIGTERM
qualification hold remains independent and unexplained by this repair.

## Archived return (history only; does not qualify the revised source)

- Source: worktree branch `factory/234-partition-results-fit-current-suite/us1`, base `1967c78df2934ba21e2b5b9e652dceafbfb33728`.
- Repair: `scripts/ci_evidence/run_partition.py` changes only `MAX_RESULT_BYTES` from `1048576` to `8388608`.
- Red control: `uv run pytest -q tests/test_234_partition_result_capacity.py` exited `1` with `refusal: partition result exceeds 1048576 bytes`.
- Focused control: `uv run pytest -q tests/test_234_partition_result_capacity.py` exited `0`; `5 passed` (latest non-success control replay also exited `0`; `1 passed`).
- Real worker control: `uv run python - <<'PY' ... _lab/_worker ...` generated 6,000 disposable tests, recorded the full serial reference, and exited `0`.
- Published result: `3283514` bytes; SHA-256 `7b840617a3fab7243e61c8a1d6691f593502aef0e61768c726a5a68d61be6b6b`; terminal `complete`; packet seal `complete`.
- Raw evidence: events SHA-256 `5715a532f7694b208cb752d0c839de78efb6817c01077fce22c987fbf834ec09`; packet SHA-256 `13638781f2d32b4589149e86bb76364f0d7fd875bba4f5510b2593ff89f339a5`.
- Actual aggregate consumer returned `PASS`; all 6,000 identities, 18,000 phase rows, per-phase outcomes, millisecond duration values, source identity, and artifact digests matched.
- Negative controls: wrong `source_head` returned `FAIL` naming `source_head`; a removed raw test returned `FAIL` with `missing-test-id`; a foreign assignment returned `FAIL` because it did not equal the trusted plan.
- Bound controls: exactly `8388608` bytes were preserved byte for byte; `8388609` bytes were refused without creating a result; malformed JSON and a `402653203`-byte aggregate manifest were refused; cumulative parser input remained refused. The original `67108865` claim counted six-byte escape sequences as one byte and was inaccurate.
- Publication controls: identical replay was idempotent; different bytes were refused and left the original result unchanged; refused writes left no partial output or staging residue.
- Failure controls: a real failed 6,001-test run exited `1`, remained `failed`, retained raw digests, had no complete seal, and the aggregate returned `FAIL` because the raw evidence was not complete.
- Interrupted control: a real timed-out run exited `124`, remained `incomplete`, retained raw digests, had no complete seal, and the aggregate returned `FAIL` because the raw evidence was not complete.

### Archived gate record

- Exact output/hygiene preflight before complete gate: `PASS`; diff `22138` bytes, limit `98304`.
- Complete declared gate (`uv run pytest -q`): `PASS`; `8249 passed, 58 skipped, 26 warnings in 1545.83s`.
- Exact output/hygiene preflight before return: `PASS`.
- Revalidated exact output/hygiene preflight: `PASS`; diff `22222` bytes.
- Revalidated complete declared gate (`uv run pytest -q`): `PASS`; `8249 passed, 58 skipped, 25 warnings in 1528.88s`.

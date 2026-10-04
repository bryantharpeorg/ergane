# US1 execution evidence

## Debugger recovery on the fresh accepted base

Base: `c92f3cc3d2100e9cbc46bb82d3eef85344d1c492`. Restored only the three
declared Writes from the final archived return
`f3b267c47a72899128a9fb013a0e54c682900b4e`; historical planning was not restored.
The plan's `_build_result` citation was resolved by symbol at
`scripts/ci_evidence/run_partition.py:738` (line hint 731 had moved).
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

### Fresh current-source execution receipts

Receipt command: `uv run python -` with the regression module's `_lab`,
`_worker_command`, `_worker`, `CapacityRun`, actual `_aggregate` consumer and
executable test controls. The 6,000-test reference was recorded in full. The
original-limit child ran the actual worker with only this runtime override:

```python
from scripts.ci_evidence import run_partition as w
w.MAX_RESULT_BYTES = 1048576
raise SystemExit(w.main())
```

Exit 0 for the complete receipt driver. Its tool output is pasted below.
The `publication-byte-bound` payload is eight MiB of `A` bytes: it tests the
publisher's byte contract, not acceptance as a valid evidence document.

```jsonl
{"control": "original-publication-bound", "exit": 2, "raw_seal": "complete", "result_exists": false, "stderr": "refusal: partition result exceeds 1048576 bytes"}
{"aggregate": "PASS", "bytes": 3270494, "checkout_sha": "3151af768eed06f15e2f10699c7740d38ffb41f7", "control": "scalable-real-worker-and-consumer", "events_sha256": "5e2a2f05d2a9c8f017ca92bd5c6a00e45ae5a7e3fd4eae933f62a86dcbf1b29b", "exit": 0, "packet_sha256": "673981953d3a54d95f74c2f42baf3fda6d8f5aa03e98233cfe3a6ee83f7132d1", "phase_rows": 18000, "result_sha256": "6b3f67f0aec8d84f0d0b30e7ec88292c5fb2c382d6762f8300d5055f2905b5a4", "seal": "complete", "serial_events_sha256": "bb14cef6bcb09bcc8c577ee1d211b3123fa971d41627a3b01695d1fd810a5acb", "serial_packet_sha256": "0bb389248d6faa35773257937e6c32dab6e62ac38df94a2363313704499a7b70", "terminal": "complete", "tests": 6000}
{"aggregate": "FAIL", "control": "wrong-source", "errors": ["partition 0 recorded identity mismatch: source_head is dddddddddddddddddddddddddddddddddddddddd, declared bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"]}
{"aggregate": "FAIL", "control": "missing-test", "errors": ["partition 0 missing-test-id:test_generated_capacity.py::test_generated_capacity_result_scale_005999"]}
{"aggregate": "FAIL", "control": "foreign-assignment", "errors": ["partition 0 result assignment does not equal the trusted plan"]}
{"bytes": 10, "control": "malformed-manifest.json", "refusal": "invalid JSON in aggregate manifest"}
{"bytes": 67108865, "control": "oversized-manifest.json", "refusal": "aggregate manifest exceeds 67108864 bytes: /home/admin/code/ergane/.factory/worktrees/234-partition-results-fit-current-suite/us1/.cache/us1-current-receipts-02/bounds/oversized-manifest.json"}
{"allowed_bytes": 8388608, "allowed_sha256": "b16bd32b101132fd0102461bc75ea65442c37293ac881ae953486c8ac26a7388", "control": "publication-byte-bound", "cumulative_refusal_assertion": "PASS", "oversized_bytes": 8388609, "oversized_exists": false}
{"assertions": "PASS", "control": "publication-replay-replacement-and-failed-link", "refused_exists": false, "retained_bytes": "{\"valid-evidence\":false}\n", "retained_files": ["result.json"]}
{"aggregate": "FAIL", "bytes": 3271192, "complete_seal": false, "control": "failed", "errors": ["partition 0 raw evidence is not complete: exit-1,call-failed:test_generated_capacity.py::test_failure_control"], "events_sha256": "5d4a2ca1e89c38cbb90a0e35a2b6ab1a9e0c855e0beb2ed9c06a815ceca2dba8", "observed_exit": 1, "packet_sha256": "e8605e2959659f0548c2df6cd6f0e8079c63d7247e6e61c50438999a068cb750", "phase_rows": 18003, "process": {"exit_code": 1, "observed": true, "observed_exit_code": 1, "status": "completed"}, "result_sha256": "e6c533419609442a4979022dbd43c10232b8d64f7329a4b8bcc4cbdfda29a30e", "terminal": "failed", "tests": 6001}
{"aggregate": "FAIL", "bytes": 3270876, "complete_seal": false, "control": "interrupted", "errors": ["partition 0 raw evidence is not complete: process-timeout,session-absent"], "events_sha256": "0a338d56ee0d0f487682221446dbb5abcfe4e87c11ab04b50a29c7e628820c67", "observed_exit": 124, "packet_sha256": "53786f1fa1cf922d2c6f4e955d63416d5e292f403f09be1caac8b1f11c8e4e8e", "phase_rows": 18001, "process": {"exit_code": null, "observed": true, "observed_exit_code": 124, "status": "timeout"}, "result_sha256": "b173da318b4b77fe51cea8ac622652eb59d68e3b59c532ddd4d6e6d884cfef75", "terminal": "incomplete", "tests": 6001}
{"control": "large-interruption-entry", "phase_rows_before_arming": 18001, "setup": {"duration_ms": 0.15164900105446577, "event": "phase", "mono_ns": 388493624490339, "nodeid": "test_generated_capacity.py::test_interrupted_control", "outcome": "passed", "phase": "setup"}}
{"aggregate_refusal_assertion": "PASS", "assertions": "PASS", "collection": ["test_generated_capacity.py::test_generated_capacity_result_scale_000000", "test_generated_capacity.py::test_generated_capacity_result_scale_000001", "test_generated_capacity.py::test_generated_capacity_result_scale_000002", "test_generated_capacity.py::test_interrupted_control"], "control": "slow-prefix-after-repair", "exit": 124, "phase_rows_before_arming": 10, "prefix_call_duration_ms": 6000.281949003693, "setup_before_arming": {"duration_ms": 0.20560098346322775, "event": "phase", "mono_ns": 388511551868482, "nodeid": "test_generated_capacity.py::test_interrupted_control", "outcome": "passed", "phase": "setup"}}
```

### Complete local handoff

Gate source: `9126958207a2bc39bfe824fd135310a8ac96f51b` (publisher and
regression hashes above). Command: `uv run pytest -q`; process exit 0.
Started 2026-10-04 02:54:28 UTC; returned 03:19:56 UTC. Actual summary:

```text
8250 passed, 58 skipped, 26 warnings in 1527.28s (0:25:27)
```

All six new controls passed in the complete run, including the original
large hanging-node setup assertion and the new bounded slow-prefix control.
The older execution and aggregate modules were preserved byte for byte.

Exact preflight command, unchanged for every measurement:

```sh
ergane check output . --base-ref c92f3cc3d2100e9cbc46bb82d3eef85344d1c492 --write-scope worktree --diff-size-limit 98304
```

Before the complete gate, process exit 0:

```text
output: PASS
has_diff: yes
patch_bytes: 36082
limit_bytes: 98304
```

Final output preflight after the complete gate, process exit 0:

```text
output: PASS
has_diff: yes
patch_bytes: 37382
limit_bytes: 98304
```

Large JSON, raw streams and complete logs are kept in ignored fixture-owned
paths outside this patch.

Independent Kimi judgment, source verification, native speculative-merge
checks, protected delivery and genuine attestation remain required outside
this builder's handoff. These local receipts grant no live activation or
pilot approval and make no delivery-time claim. The separate Stage A SIGTERM
qualification hold remains independent and unexplained by this repair.

## Archived return (history only; does not qualify the revised source)

The prior run was terminal KILLED and received no acceptance. Attempt 2
reran the unchanged publisher and regression module; its timings below are
preserved as historical receipts, not qualification of this repaired source.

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

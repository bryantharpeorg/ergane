# 220-US2 evidence — a worker proves its assigned phases and real termination

Bounded, committed evidence for US2 (T007–T012). Full raw logs stay outside the
judged diff; this file keeps the exact commands, revision, exit statuses,
artifact hashes and the one fact each refusal names. Nothing here replaces the
outer loop: the deterministic gates are re-run and the diff is judged after
this node returns.

## Revision under test

- Branch `factory/220-hosted-partitions-prove-complete-execution/us2`, HEAD
  `1a605cdb` (`Restore 220-US2 draft with operator regression controls`),
  merge-base with the landing branch `350d5460`.
- Files owned by US2:
  - `scripts/ci_evidence/run_partition.py` — sha256
    `aa8bc650e8c2beebac11394eb1da4dcff566c5b9e289d636f82a26b476086a79`
  - `tests/test_220_partition_execution.py` — sha256
    `161b451e27d1623c1e1bd0a49f433422fb1ca6d872bce352d60f79e263819c02`
- The landed 218 predecessor is unmodified. `git hash-object` returns
  `2d1f1b44bc6a1fa2aca454bac7f2495276703698` for
  `scripts/ci_evidence/record_serial.py` and
  `f8c8a2235cbb8b6453eb3b1add7d17977927293e` for
  `scripts/ci_evidence/pytest_record.py`, equal to their HEAD blobs.

## Observed red before the repair (T007-T010)

`uv run pytest -q tests/test_220_partition_execution.py` on the restored draft:
exit 1, `4 failed, 24 passed in 31.32s`. The four failures were uncaught
tracebacks inside the worker, not bounded refusals:

- `partition_session_null` — `NoneType.get` in `_check_session_rows`.
- `serial_collection_null` — `NoneType.get` in `_check_serial`.
- `serial_run_inputs_null` — `NoneType.get` on a null `run_inputs`.
- `huge_duration` — `OverflowError` converting a 501-digit JSON integer to
  `float` in `_check_duration`.

The four acceptance scenarios and the other 14 mutation controls already
passed; the repair changed no scenario test and removed no control.

## Repair

`scripts/ci_evidence/run_partition.py` only; the recorder and the tests are
untouched. The 218 identity, schema and CLI stay exactly as landed.

1. `_check_duration` handles an integer duration without a float conversion
   (bounded by `MAX_DURATION_MS`, so an arbitrarily large JSON integer is
   refused, not crashed on) and still refuses a negative or non-finite value.
2. `_load_packet` now requires a usable `phases.collection` and `phases.session`
   summary with a boolean `observed`, so a sealed packet whose phase block is
   null is refused at load instead of dereferenced later.
3. `_check_serial` requires the serial control's `run_inputs` to be an object
   before reading its declared pytest arguments.
4. `main` refuses any input failure with one bounded message instead of letting
   an unexpected shape escape as a traceback; a refusal exits 2 and publishes
   no result file, so an absent result still fails closed.

## Observed green after the repair

- Focused: `uv run pytest -q tests/test_220_partition_execution.py` -> exit 0,
  `28 passed in 31.23s` (scenarios 1-4 plus the 18 operator controls).
- Preserved controls: `uv run pytest -q
  tests/test_184_declared_release_headroom.py
  tests/test_185_required_ci_headroom.py tests/test_gates.py
  tests/test_218_serial_evidence.py tests/test_220_partition_inventory.py` ->
  exit 0, `118 passed, 1 warning in 40.72s`.
- Declared handoff gate (`ergane.yaml` `gates.test`, `uv run pytest -q`, with
  the 1800-second pin) -> exit 0, `8014 passed, 58 skipped, 25 warnings in
  1282.09s`.

The gate above ran on the frozen code and tests named by the sha256 values at
the top of this file. Only this artifact file was written afterwards; no code or
test the gate exercised changed.

## Every mutated control refuses with one bounded fact

Driving the committed control bodies against the same fixtures, each mutation
exits 2, prints `{"status": "REFUSED", "errors": [<one fact>]}` on stdout, and
publishes no result file. One representative fact per control:

| control | refusal (bounded, truncated here only) |
| --- | --- |
| `raw_session_failure` | `partition raw session exit status disagrees with the packet summary` |
| `negative_duration` | `raw phase row setup has an implausible duration: -1` |
| `nan_duration` | `partition raw phase stream row 2 is not strict JSON: ... NaN` |
| `infinite_duration` | `partition raw phase stream row 2 is not strict JSON: ... Infinity` |
| `duplicate_raw_key` | `partition raw phase stream row 2 is not strict JSON: duplicate JSON key: outcome` |
| `unknown_raw_field` | `raw phase event carries unexpected fields: unrecognized_control_field` |
| `serial_stale_digest` | `serial control raw phase stream does not match the packet's recorded event artifact` |
| `serial_failure_resealed` | `serial control raw session exit status disagrees with the packet summary` |
| `serial_missing_other_partition` | `serial control is not a complete baseline: setup-unobserved:test_beta.py::test_beta_one,...` |
| `serial_collection_mismatch` | `serial control raw collection does not equal the complete inventory order` |
| `child_path_traversal` | `recorded child output is not a bounded relative path: '../outside-child.txt'` |
| `child_symlink_escape` | `recorded child output is a symlink, not recorded evidence` |
| `events_symlink_escape` | `partition raw phase stream is a symlink, not recorded evidence` |
| `malformed_events_block` | `recorder packet has no complete events artifact block` |
| `partition_session_null` | `recorder packet has no usable session phase summary` |
| `serial_collection_null` | `recorder packet has no usable collection phase summary` |
| `serial_run_inputs_null` | `serial control records no run inputs` |
| `huge_duration` | `raw phase row setup has an implausible duration: <501-digit integer>` |

## Three-versus-six raw-phase control (T010)

`_duplicate_phase_rows` appends a second copy of one node's setup/call/teardown
rows with strictly increasing `mono_ns`, then repairs the packet's events digest
and seal, so identity, collection, process, job inputs and the one-pass summary
all remain valid. The worker re-derives execution from the hash-bound raw
stream and refuses
`duplicate-phase-execution:<nodeid>:call=2,setup=2,teardown=2` while the sealed
summary still says complete. The untouched record verifies `PASS`, so the
refusal is caused by the duplicate execution alone. The same test refuses a
ghost test id (`unexpected-test-id:test_ghost.py::test_ghost`), a dropped
assigned node (`missing-test-id:<nodeid>`), and another run attempt
(`attempt`); a stale collection refuses before any recorder process starts and
leaves no record directory.

## Bounds and exclusions

- Story diff against merge-base `350d5460`, measured with the repository's own
  `factory.verify.diffbounds.assembled`: **87.2 KiB** (89,3xx bytes) against the
  unchanged 96 KiB hard limit (`diff_refusal_bytes: 98304` in `ergane.yaml`).
  The three files are `run_partition.py` 46,941 B, this file 8,1xx B and
  `tests/test_220_partition_execution.py` 34,082 B. The evidence above is
  charged to that same budget; no control or scenario was dropped to fit.
- No dependency and no new module: the worker reuses the planner's strict
  decoder and bounded reader (`partition._decode_json`, `partition._read_bytes`)
  and drives the landed recorder CLI/schema exactly as landed.
- Exclusions honored: no retry loop, no continue-on-error success conversion,
  and no change to the local gate (`ergane.yaml`, `tests/test_gates.py`).
- Future hosted, native merge-group and landed-tree evidence is collected by the
  Operator after this node returns; no criterion here depends on a future
  landing.

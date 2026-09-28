# 220-US2 evidence — a worker proves its assigned phases and real termination

Bounded, committed evidence for US2 (T007–T012). Full raw logs stay outside the
judged diff; this file keeps the exact commands, revision, exit statuses,
artifact hashes and the one fact each refusal names. Nothing here replaces the
outer loop: the deterministic gates are re-run and the diff is judged after this
node returns.

## Revision under test

- Branch `factory/220-hosted-partitions-prove-complete-execution/us2`, HEAD
  `5693dcd5` (`220-us2: prove the timeout window against host speed`), merge-base
  with the landing branch `350d5460`.
- US2-owned files (sha256):
  - `scripts/ci_evidence/run_partition.py` —
    `aa8bc650e8c2beebac11394eb1da4dcff566c5b9e289d636f82a26b476086a79`
  - `tests/test_220_partition_execution.py` —
    `add69f9b8774d968c1293ee00f68c8c38b0b63820b1080446216b6635a119294`
- The landed 218 predecessor is unmodified: `git hash-object` returns
  `2d1f1b44bc6a1fa2aca454bac7f2495276703698` for
  `scripts/ci_evidence/record_serial.py` and
  `f8c8a2235cbb8b6453eb3b1add7d17977927293e` for
  `scripts/ci_evidence/pytest_record.py`, equal to their HEAD blobs.

## Why this attempt exists (merge-queue rejection)

Queue history: `2026-09-28T06:54:52Z CHECKS_FAILED` on the required check `test`
(run 36386562059, job 108813050755, `uv run pytest -q`); the target head had not
moved. The verbatim log tail ends at
`tests/test_198_us2_refinement_record.py::test_duplicate_record_sections_are_refused PASSED [ 16%]`
with no pytest failure line after it, and its last timestamp is 23 minutes
before the queue reported the failure — a run killed while it had stopped
reporting, not a test that exited nonzero. This attempt therefore re-read every
window US2 owns for one the *host* decides.

One was there, in the previous revision (`b4bedfa1`) of the file above: the
timeout control asked the recorder for `--timeout-seconds 1`, a deadline armed
at launch. The fixture's first passing call spends three seconds, so a host slow
enough to spend that one second booting the child pytest kills the run before it
records anything, and the control then fails on its own missing evidence.
Reproduced red under CPU contention (`taskset -c 0` plus six busy loops on that
CPU) with the previous revision's file placed at `tests/test_220_prev_probe.py`,
green on the idle host:

    $ uv run pytest -q tests/test_220_prev_probe.py -k timeout
    FAILED ...::test_scenario_2_failure_or_absent_seal_survives[timeout-suite3-124-incomplete]
    E   KeyError: 'test_suite.py::test_ready'
    1 failed, 27 deselected in 12.53s

## Repair

`--timeout-seconds` stays declared, now as a 120-second launch backstop, and the
window that ends the run is armed on the recorder's own evidence: the
`--ready-file` marker the landed 218 plugin touches only once a passing
call-phase report is fsynced (`--arm-timeout-on`, `--armed-timeout-seconds 1`).
The policy difference is proved by a committed pair of public controls rather
than asserted:

- `test_scenario_2_the_timeout_is_armed_on_evidence_not_on_launch` — the slow
  fixture armed on the recorded call: the slow first call survives, the sleeping
  node records no call, the partition is `incomplete` with no seal.
- `test_scenario_2_a_launch_armed_window_records_nothing_to_compare` — the same
  fixture and the same one-second window armed at launch: it closes inside the
  three-second first call, so the partition records no passing call at all,
  which is the evidence a slow host produces too.

Neither outcome depends on host speed (3 s > 1 s on any host). No scenario test
changed, no control was removed, and `run_partition.py` is untouched by this
attempt; the landed 218 recorder and its schema are untouched.

## Observed red, then green (T007–T012)

The restored draft was red first: `uv run pytest -q
tests/test_220_partition_execution.py` exited 1 with `4 failed, 24 passed`, and
the repair it needed is the one `run_partition.py` (unchanged here) still
carries — uncaught tracebacks became bounded refusals for a null phase block
(`_load_packet`), a null serial `run_inputs` (`_check_serial`) and an integer
duration too large to convert (`_check_duration`), with `main` refusing any
input failure as exit 2 and publishing no result instead of raising.

- Focused: `uv run pytest -q tests/test_220_partition_execution.py` -> exit 0,
  `30 passed in 44.07s`.
- Focused under the contention above (`taskset -c 0`, six busy loops): exit 0,
  `30 passed in 433.20s` — the same conditions that made the previous revision
  red, green now.
- Preserved controls: `uv run pytest -q
  tests/test_184_declared_release_headroom.py
  tests/test_185_required_ci_headroom.py tests/test_gates.py
  tests/test_218_serial_evidence.py tests/test_220_partition_inventory.py` ->
  exit 0, `118 passed, 1 warning in 35.05s`.
- Declared handoff gate (`ergane.yaml` `gates.test`, `uv run pytest -q`) -> exit
  0, `8016 passed, 58 skipped, 25 warnings in 1292.43s`, inside the 1800-second
  pin. The gate ran on the frozen code and tests named above; only this artifact
  file was written afterwards.

## Every mutated control refuses with one bounded fact

Each mutation exits 2, prints `{"status": "REFUSED", "errors": [<one fact>]}` on
stdout and publishes no result file. One fact per control:

- `raw_session_failure` — `partition raw session exit status disagrees with the packet summary`
- `negative_duration` — `raw phase row setup has an implausible duration: -1`
- `nan_duration`, `infinite_duration` — `partition raw phase stream row 2 is not strict JSON: ... NaN|Infinity`
- `duplicate_raw_key` — `partition raw phase stream row 2 is not strict JSON: duplicate JSON key: outcome`
- `unknown_raw_field` — `raw phase event carries unexpected fields: unrecognized_control_field`
- `serial_stale_digest` — `serial control raw phase stream does not match the packet's recorded event artifact`
- `serial_failure_resealed` — `serial control raw session exit status disagrees with the packet summary`
- `serial_missing_other_partition` — `serial control is not a complete baseline: setup-unobserved:...`
- `serial_collection_mismatch` — `serial control raw collection does not equal the complete inventory order`
- `child_path_traversal` — `recorded child output is not a bounded relative path: '../outside-child.txt'`
- `child_symlink_escape`, `events_symlink_escape` — `... is a symlink, not recorded evidence`
- `malformed_events_block` — `recorder packet has no complete events artifact block`
- `partition_session_null` — `recorder packet has no usable session phase summary`
- `serial_collection_null` — `recorder packet has no usable collection phase summary`
- `serial_run_inputs_null` — `serial control records no run inputs`
- `huge_duration` — `raw phase row setup has an implausible duration: <501-digit integer>`

## Three-versus-six raw-phase control (T010)

`_duplicate_phase_rows` appends a second copy of one node's setup/call/teardown
rows with strictly increasing `mono_ns`, then repairs the packet's events digest
and seal, so identity, collection, process, job inputs and the one-pass summary
all remain valid. The worker re-derives execution from the hash-bound raw stream
and refuses `duplicate-phase-execution:<nodeid>:call=2,setup=2,teardown=2` while
the sealed summary still says complete; the untouched record verifies `PASS`, so
the duplicate execution is the only cause. The same test refuses a ghost test id
(`unexpected-test-id:test_ghost.py::test_ghost`), a dropped assigned node
(`missing-test-id:<nodeid>`) and another run attempt (`attempt`); a stale
collection refuses before any recorder process starts and leaves no record
directory.

## Bounds and exclusions

- Story diff against merge-base `350d5460`, measured with the repository's own
  `factory.verify.diffbounds.assembled`: **95,733 bytes** against the unchanged
  96 KiB hard ceiling (`diff_refusal_bytes: 98304`) — above the 64 KiB preferred
  size, which the plan allows without an exception. The three files are
  `run_partition.py` 45,693 B, `tests/test_220_partition_execution.py` 37,926 B
  and this file 9,001 B. Evidence is charged to that same budget; no control or
  scenario was dropped to fit.
- No dependency and no new module: the worker reuses the planner's strict
  decoder and bounded reader (`partition._decode_json`, `partition._read_bytes`)
  and drives the landed recorder CLI/schema exactly as landed.
- Exclusions honored: no retry loop, no continue-on-error success conversion,
  no change to the local gate (`ergane.yaml`, `tests/test_gates.py`).
- The merge-queue log tail places no US2 test at its stop point, so this attempt
  claims no more than it can prove: it removes the one window in US2's own
  content that the host decided. The Operator's post-return qualification
  re-runs the exact candidate, native merge group and landed tree; no criterion
  here depends on a future landing.

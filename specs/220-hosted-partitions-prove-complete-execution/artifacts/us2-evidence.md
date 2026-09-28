# 220-US2 evidence — a worker proves its assigned phases and real termination

Bounded, committed evidence for US2 (T007–T012). Full raw logs stay outside the
judged diff; this file keeps the exact commands, revision, exit statuses,
artifact hashes and the one fact each refusal names. Nothing here replaces the
outer loop: the deterministic gates are re-run and the diff is judged after this
node returns.

## Revision under test

- Branch `factory/220-hosted-partitions-prove-complete-execution/us2`, pinned
  base `97305008` (`9730500895a45d4ba43a2f11aa2a13dae2b87192`, the landing-branch
  head this attempt was prepared from). The code and tests under test are
  `957d8e6a`, the preserved US2 candidate restored onto that base for corrected
  verification; this evidence file is committed on top of it.
- US2-owned files (sha256):
  - `scripts/ci_evidence/run_partition.py` —
    `aa8bc650e8c2beebac11394eb1da4dcff566c5b9e289d636f82a26b476086a79`
  - `tests/test_220_partition_execution.py` —
    `add69f9b8774d968c1293ee00f68c8c38b0b63820b1080446216b6635a119294`
- The landed predecessors are unmodified: `git hash-object` returns
  `2d1f1b44bc6a1fa2aca454bac7f2495276703698` for
  `scripts/ci_evidence/record_serial.py` and
  `f8c8a2235cbb8b6453eb3b1add7d17977927293e` for
  `scripts/ci_evidence/pytest_record.py`; the landed US1 planner files
  (`scripts/ci_evidence/partition.py`, `scripts/ci_evidence/groups.json`,
  `tests/test_220_partition_inventory.py`) are outside this diff.

## What the worker proves (T007–T011)

`python -m scripts.ci_evidence.run_partition run|verify` drives the landed 218
recorder with its real CLI and schema — never a rewritten one — over one
validated partition assignment, in assigned collection order, and binds the
partition and the ordered-assignment digest into the recorder's own identity
with `--run-input`. Before anything executes it checks the repository's actual
`git rev-parse HEAD`, the plan's binding (checkout, lock, inventory,
configuration, group policy, timings) against a fresh collection of the declared
pytest arguments, and the assignment as a duplicate-free, disjoint, ordered
subset of that collection.

The accepted evidence is the hash-bound raw phase stream plus the recorder's
real subprocess status, re-derived independently of the packet's summary:

- exactly one execution per node and phase (`duplicate-phase-execution`), because
  the recorder's finalizer maps both three and six phase rows into one sealed
  one-pass summary;
- a recorded collection equal to the assignment (`unexpected-test-id`,
  `missing-test-id`, `collection-order-drift`);
- recorder identity and run inputs equal to the declaration, including the run
  attempt, so another attempt's evidence cannot substitute;
- a seal present exactly on a complete packet, recomputed over the packet body;
- an independently derived terminal state equal to the packet's terminal and
  process claims, so a summary cannot replace a killed or failed run;
- the declared skip/xfail policy honoured where a node executed;
- for a complete partition, every assigned node's outcome signature equal to the
  serial control of the same checkout (`outcome-drift`).

The published result document is transport, never a completion seal: it carries
no `seal` field, references the raw events and packet by sha256, and reports the
GitHub job conclusion as unavailable because worker evidence never reads it. A
refused partition publishes no result at all, so an absent result fails closed.

## The timeout window is armed on recorded evidence

The timeout control does not ask the recorder for a launch-armed deadline. Its
120-second `--timeout-seconds` is a backstop; the window that ends the run is
armed on the recorder's own evidence, the `--ready-file` marker the landed 218
plugin touches only once a passing call-phase report is fsynced
(`--arm-timeout-on`, `--armed-timeout-seconds 1`). A window armed at launch
measures host boot speed rather than the timeout path (constitution II), and a
prior revision doing exactly that was reproduced red under CPU contention. Two
committed controls pin the difference, neither depending on host speed (3 s >
1 s on any host):

- `test_scenario_2_the_timeout_is_armed_on_evidence_not_on_launch` — armed on the
  recorded call: the slow first call survives, the sleeping node records no
  call, the partition is `incomplete` with no seal.
- `test_scenario_2_a_launch_armed_window_records_nothing_to_compare` — the same
  fixture and window armed at launch: it closes inside the three-second first
  call, so the partition records no passing call at all.

## Observed checks (T012, this attempt)

- Focused: `uv run pytest -q tests/test_220_partition_execution.py` -> exit 0,
  `30 passed in 44.93s`.
- Preserved controls: `uv run pytest -q
  tests/test_184_declared_release_headroom.py
  tests/test_185_required_ci_headroom.py tests/test_gates.py
  tests/test_218_serial_evidence.py tests/test_220_partition_inventory.py` ->
  exit 0, `118 passed, 1 warning in 43.12s`.
- Declared handoff gate (`ergane.yaml` `gates.test`, `uv run pytest -q`) -> exit
  0, `8035 passed, 58 skipped, 25 warnings in 1310.96s`, inside the 1800-second
  pin. The gate ran on the frozen code and tests named above; only this artifact
  file was written afterwards.
- Exact output preflight, run before the gate and again immediately before
  return: `uv run ergane check output . --base-ref
  9730500895a45d4ba43a2f11aa2a13dae2b87192 --write-scope worktree
  --diff-size-limit 98304` -> `output: PASS`, `patch_bytes: 95959`,
  `limit_bytes: 98304`.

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

- Story diff against the pinned base `97305008`, measured with the repository's
  own `ergane check output`: **95959 bytes** against the unchanged 96 KiB hard
  ceiling (`diff_refusal_bytes: 98304`) — above the 64 KiB preferred size, which
  the plan allows without an exception. `run_partition.py` is 45,693 B and
  `tests/test_220_partition_execution.py` is 37,926 B. Evidence is charged to
  that same budget; no control or scenario was dropped to fit.
- No dependency and no new module: the worker reuses the planner's strict decoder
  and bounded reader (`partition._decode_json`, `partition._read_bytes`) and
  drives the landed recorder CLI/schema exactly as landed.
- Exclusions honored: no retry loop, no continue-on-error success conversion, no
  change to the local gate (`ergane.yaml`, `tests/test_gates.py`).
- The Operator's post-return qualification re-runs the exact candidate, native
  merge group and landed tree; no criterion here depends on a future landing.

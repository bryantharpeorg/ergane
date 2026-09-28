# 220-US2 evidence — a worker proves its assigned phases and real termination

Bounded, committed evidence for US2 (T007–T012). Full logs stay outside the
judged diff; this file keeps the exact commands, exit statuses, artifact
hashes and the one fact each refusal names. Nothing here replaces the outer
loop: gates are re-run and judged after this node returns.

## Revision under test

- Branch `factory/220-hosted-partitions-prove-complete-execution/us2`.
- Committed base `67ee2f2f` (`Restore 220-US2 draft with operator regression
  controls`). Its `us2-evidence.md` was an unfinished recovery note; this file
  replaces that note.
- Repair: `scripts/ci_evidence/run_partition.py` (worktree), against the
  operator's regression controls in `tests/test_220_partition_execution.py`.
- `sha256 scripts/ci_evidence/run_partition.py` =
  `81ed6af9bc2b2af4a4456b2c0097dc0af39df54c7adeb8205d76e5cc45a06a8d`
- `sha256 tests/test_220_partition_execution.py` =
  `656cfc6b3502f49022b0a6d74d8ef2bd4560e2e677f59faeae036a5531ff2fdd`
- The landed 218 recorder is unmodified: `git diff HEAD --stat` names only
  `scripts/ci_evidence/run_partition.py`, and `git hash-object` still returns
  `2d1f1b44bc6a1fa2aca454bac7f2495276703698` for
  `scripts/ci_evidence/record_serial.py` and
  `f8c8a2235cbb8b6453eb3b1add7d17977927293e` for
  `scripts/ci_evidence/pytest_record.py` (their HEAD blobs).

## Observed red, before the repair

`uv run pytest -q tests/test_220_partition_execution.py` on the restored draft:
exit 1, `14 failed, 10 passed`. Thirteen negatives were accepted as `PASS
complete` and one raised an uncaught `AttributeError`; the positives and story
scenarios already passed, and were preserved unchanged.

## Observed green, after the repair

`uv run pytest -q tests/test_220_partition_execution.py` -> exit 0,
`24 passed in 27.79s` (scenarios 1-4 plus the 14 operator controls).

Each control is refused for its own cause (worker stderr, captured by driving
the committed test bodies against the same fixtures):

| control | refusal |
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

Every refusal exits 2, names one fact, and publishes no result file, so an
absent result still fails closed. The positive controls (a real recorder
subprocess, a real sealed packet, real setup/teardown/kill outcomes, and the
unchanged serial reference) still pass: the plan's three-versus-six
raw-phase control is refused as
`duplicate-phase-execution:<nodeid>:call=2,...` while the sealed one-pass
summary and its repaired seal stay valid.

## Preserved controls

- `uv run pytest -q tests/test_184_declared_release_headroom.py
  tests/test_185_required_ci_headroom.py tests/test_gates.py
  tests/test_218_serial_evidence.py tests/test_220_partition_inventory.py` ->
  exit 0, `118 passed, 1 warning in 35.22s`.
- Declared handoff gate `uv run pytest -q` (`ergane.yaml` `gates.test`, 1800 s
  pin) on the frozen code and tests -> exit 0, `7998 passed, 58 skipped,
  25 warnings in 1290.66s`.

## Bounds and what changed

- Story diff against merge-base `617984f8`: 85,548 bytes, below the unchanged
  `diff_refusal_bytes` hard limit (98,304 bytes). The Operator
  approved keeping US2 above the old 64 KiB planning threshold; no test,
  control or evidence was dropped to fit.
- The repair adds no dependency and no new module: it reuses the planner's
  strict decoder and bounded reader (`partition._decode_json`,
  `partition._read_bytes`) for row-level and artifact-level input, and the
  landed recorder CLI/schema are driven exactly as landed.
- Gaps closed: strict per-row decoding (duplicate keys, `NaN`/`Infinity`,
  lone surrogates), a closed key set per raw event, finite non-negative
  durations, raw session exit vs packet session vs recorded process exit,
  the serial control's own hash binding, complete-inventory raw coverage of
  the serial baseline, its raw collection order, and containment/symlink
  refusal for the events and child-output artifacts.

Future hosted, native merge-group and landed-tree evidence is collected by the
Operator after this node returns; no criterion here depends on a future
landing.

# US1 evidence — a serial run retains every phase and its actual identity

revision: `df248fe98b8bc18e3dcdef7248d6ff362df5772d`
branch: `factory/218-ci-evidence-measures-complete-delivery/us1`
tools: CPython 3.12.3, pytest 9.1.1 (uv-managed `.venv`)

## Commands and exits (exact)

| command | exit | verbatim summary line (bounded) |
| --- | --- | --- |
| `uv run pytest -q tests/test_218_serial_evidence.py` | 0 | `6 passed in 4.71s` |
| `uv run pytest -q` (declared handoff gate, `ergane.yaml`) | 0 | `7455 passed, 58 skipped, 21 warnings in 856.86s (0:14:16)` |

Final-gate wall clock 856.86 s, inside the preserved 1800 s local boundary; the
gate command is byte-identical to `ergane.yaml:34`.  The preserved
corpus-parity control ran unchanged in the same gate process:
`tests/test_133_us4_corpus_parity.py::test_both_faces_agree_over_every_corpus_spec PASSED`
(109.17 s call, listed in the gate's own slowest-20 summary).  Full gate log
stays outside this diff; the two lines above are the complete retained
summary.

## Source artifact hashes (sha256, at the revision above)

| path | bytes | sha256 |
| --- | --- | --- |
| `scripts/ci_evidence/pytest_record.py` | 4182 | `5bcfbc38f64ca1f6dc1183d9739840e4d9af1d5ebd3b27ad7a0ac10503ce393c` |
| `scripts/ci_evidence/record_serial.py` | 22627 | `d2545cdae4fd8e7a6b1634efd64ecbb715c60224db080078a7f78b7d3d53f34e` |
| `tests/test_218_serial_evidence.py` | 14868 | `d61798f2fcd6316e1fa83f483a5d1a06b76d5b75de12da88a0bd4cda47b1b59e` |

## Scenario controls exercised by the committed tests

- **S1** recorded exit equals the uninstrumented control's exit (0), and the
  recorded inventory equals the control's `pytest --collect-only -q` order
  (`test_pass`, `test_skip`, `test_xfail`, `test_xpass`).
- **S1** packet: `terminal.state == "complete"` with `seal.kind ==
  "complete"`; setup/call/teardown results and per-phase durations retained
  per node in collection order; hook events carry `mono_ns`, asserted
  nondecreasing; strict xfail recorded `skipped` + `wasxfail: "known"` +
  `xfail_strict: true`; non-strict xpass recorded `passed` + `wasxfail:
  "loose"` + `xfail_strict: false`; summary counts 1/1/1/1
  (passed/skipped/xfailed/xpassed), zero failed.
- **S2** fixtures (setup failure, teardown failure, collection error):
  packet `terminal.state == "failed"`, no `seal` key, and the passing call
  reports exist beside the failing phase — teardown-failure keeps
  `call.outcome == "passed"` with `teardown.failed == 1`; setup failure
  yields `call_absent_reason == "setup-failed"` and is classified failed,
  never a missing-test success; collection error names
  `collection-error:<nodeid>` in `terminal.reasons` with the control's own
  exit status (2) propagated unchanged.
- **S3** identity binds repository, checkout SHA, source head, event SHA,
  workflow, run/attempt/job identity, runner, dependency-lock digest and
  actual pytest/Python tool versions as separate fields, and refuses a second binding of the same
  workflow/run/attempt/job with any differing field (exit 2, no packet, no
  events, prior binding preserved); a non-hex checkout SHA is refused
  (exit 2).
- **S4 interruption** is armed on durable event evidence: the hook touches
  the ready marker only after at least one passing call-phase report is
  fsynced (`ERGANE_RECORD_READY_FILE`, set only by the fixture-only
  `--ready-file` seam, inert in ordinary recorder use), then the wrapper
  applies a real 2 s armed timeout (`--arm-timeout-on` +
  `--armed-timeout-seconds`, both fixture-only and otherwise unset) while
  later work is incomplete.  Packet: `process.status == "timeout"`,
  `terminal.state == "incomplete"`, no `seal`, session unobserved, the
  observed passing call retained in the inventory and in
  `summary.passed == 1`, the hanging node `call_absent_reason ==
  "process-terminated"`.
- **S4 secrets**: the declared secret is excluded from the packet and from
  the full child-output artifact (artifact carries `[REDACTED]`, `redacted:
  true`); the bounded excerpt stays ≤ 2048 bytes and references the full
  artifact by sha256; required outcomes are not truncated (`summary.passed
  == 1`, `collected == 2`).

## Exclusions verified

`.github/workflows/test.yml` and `ergane.yaml` are byte-identical; `git
diff adds only the four planned US1 source/evidence paths; the plan hash and
refinement-record edits are the prepared story metadata.  No workflow, gate,
test policy, installed CLI or dependency change; no new dependency was added —
the recorder uses only the standard library plus the already-approved `pytest`
plugin surface it drives.

## Diff accounting

New bytes: 4182 + 22627 + 14868 = 41677, plus this artifact (5.4 KiB) —
the story diff stays under the 64 KiB `DIFF_INPUT_LIMIT` bound
(`factory/verify/diffbounds.py:47`, 65536 bytes) with headroom; no control
was dropped to fit.

## Post-return (Operator, not this node)

Exact candidate, native merge-group and landed evidence under
`docs/ci-q07-refinement-2026-09-22/contracts.md`; no activation or
publication authority is claimed or altered by this node.

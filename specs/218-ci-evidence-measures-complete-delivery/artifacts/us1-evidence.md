# US1 evidence — a serial run retains every phase and its actual identity

revision: `ddbac1f16202568aebfd6d665b64cdf456c1f107`
branch: `factory/218-ci-evidence-measures-complete-delivery/us1`
tools: CPython 3.12.3, pytest 9.1.1 (uv-managed `.venv`)

## Commands and exits (exact)

| command | exit | verbatim summary line (bounded) |
| --- | --- | --- |
| `uv run pytest -q tests/test_218_serial_evidence.py` | 0 | `6 passed in 4.29s` |
| same command, rerun after the last edit | 0 | `6 passed in 4.22s` |
| `uv run pytest -q` (declared handoff gate, `ergane.yaml`) | 0 | `7455 passed, 58 skipped, 22 warnings in 870.14s (0:14:30)` |
| `uv run pytest -q tests/test_133_us4_corpus_parity.py tests/test_089_validate_checks_fixes.py "tests/test_102_unprovable_criteria.py::test_the_real_corpus_verdict_is_unchanged"` — rerun on the exact final tree, after this artifact was written | 0 | `11 passed, 9 warnings in 280.76s (0:04:40)` |

Gate wall clock 870.14 s, inside the preserved 1800 s local boundary; the
gate command is byte-identical to `ergane.yaml:34`.  The preserved
corpus-parity control ran unchanged in the same gate process:
`tests/test_133_us4_corpus_parity.py::test_both_faces_agree_over_every_corpus_spec PASSED`
(110.30 s call, listed in the gate's own slowest-20 summary).  Full gate log
stays outside this diff; the two lines above are the complete retained
summary.

## Source artifact hashes (sha256, at the revision above)

| path | bytes | sha256 |
| --- | --- | --- |
| `scripts/ci_evidence/pytest_record.py` | 4182 | `5bcfbc38f64ca1f6dc1183d9739840e4d9af1d5ebd3b27ad7a0ac10503ce393c` |
| `scripts/ci_evidence/record_serial.py` | 22639 | `6d888525b4f8dec1ceb20ea276241e0b3c15541c981967439abdef3b4b9b5544` |
| `tests/test_218_serial_evidence.py` | 14920 | `0c2a374965899ee892bdb5d55d2cddee45f291458a865c3b162998c33634fed4` |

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
  tool versions as separate fields, and refuses a second binding of the same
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
status` names exactly the four planned new paths and nothing else.  No
workflow, gate, test policy, installed CLI or dependency change; no new
dependency was added — the recorder uses only the standard library plus the
already-approved `pytest` plugin surface it drives.

## Diff accounting

New bytes: 4182 + 22639 + 14920 = 41741, plus this artifact (5.3 KiB) —
the story diff stays under the 64 KiB `DIFF_INPUT_LIMIT` bound
(`factory/verify/diffbounds.py:47`, 65536 bytes) with headroom; no control
was dropped to fit.

## Post-return (Operator, not this node)

Exact candidate, native merge-group and landed evidence under
`docs/ci-q07-refinement-2026-09-22/contracts.md`; no activation or
publication authority is claimed or altered by this node.

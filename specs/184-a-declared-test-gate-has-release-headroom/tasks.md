# Tasks: a declared test gate has release headroom

## User Story 1 - The full repository gate can finish before its declared boundary

- [ ] T001 [US1-S1] Add a failing regression that reads the repository's real
  active manifest through production configuration readers and proves the
  exact `uv run pytest -q` command, declared 1800-second test deadline and
  immutable 1800-second dispatch pin.
- [ ] T002 [US1-S2] Extend the regression through the actual workflow activity
  scheduling seam and prove the loaded pin yields the existing 1860-second
  heartbeat bound without waiting for the deadline.
- [ ] T003 [US1-S1] Change only `ergane.yaml`'s test deadline from 900 to 1800
  and update its adjacent measurement comment; do not change the gate command,
  generic defaults, ladder or any other manifest setting.
- [ ] T004 [US1-S3] Run and preserve the existing nonzero-exit, short-timeout,
  malformed-declaration, omitted-deadline, 600/660, 900/960 and immutable-pin
  controls.
- [ ] T005 [US1-S4] Run the exact declared full gate, require exit code 0 and a
  complete pytest summary before 1800 seconds, and record its runtime plus a
  bounded scan for earlier `FAILED` or `ERROR` results.
- [ ] T006 [US1-S5] Demonstrate that an input already pinned to 900 remains 900
  after the repository declaration changes, while a fresh input reads 1800.

## Verification

- [ ] The spec validator reports zero findings, skipped criteria and warnings.
- [ ] The focused 163/184 tests pass without skips, retries or expected-failure
  waivers.
- [ ] The unchanged command `uv run pytest -q` completes green under the new
  declared deadline.

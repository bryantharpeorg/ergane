# Plan: a declared test gate has release headroom

## Implementation map

- `ergane.yaml:31-39` — keep the sole declared gate command byte-for-byte and
  change only its repository-owned `test` deadline from 900 to 1800. Update the
  adjacent measurement comment so it names the 2026-09-13 evidence and does
  not preserve the obsolete 599-second basis as current.
- `factory/verify/factory_yaml.py:1299` — `load_loop_config` already derives the
  immutable workflow watchdog basis from the effective manifest deadlines.
  Reuse it; production Python should not change for this story.
- `factory/workgraph/workflow.py:2896` — the workflow already schedules
  `run_gates` with the pinned basis plus `_GATE_HEARTBEAT_GRACE_S`. Exercise
  this seam without sleeping for the declared duration; do not add a timer.
- `tests/test_163_declared_gate_deadline.py:379` — existing tests prove generic
  900/960 and 600/660 behavior. Preserve them as controls. Add spec-184
  coverage in a focused module or a clearly isolated section that reads the
  real repository manifest and proves the new repository policy end to end.

## Test-first sequence

1. Add a failing regression that locates the repository root, loads its real
   `ergane.yaml` through the production config readers and asserts all of:
   exact test command, declared deadline 1800, and dispatch pin 1800. The test
   must fail against the current 900 declaration.
2. Drive the existing workflow scheduling test seam with that loaded 1800 pin
   and inspect the scheduled `run_gates` heartbeat timeout as 1860 seconds. Use
   a stub gate completing in microseconds; no wall-clock wait is in scope.
3. Change only the active manifest deadline and its adjacent explanation.
4. Run the focused 163/184 timeout tests. Preserve the literal 600/660 and
   900/960 controls, malformed-declaration cases, nonzero-exit behavior and
   actual short-timeout behavior.
5. Run the exact declared full gate once. A valid result includes a complete
   pytest summary and exit code 0 before 1800 seconds. Record runtime, final
   summary and bounded failure scan for operator qualification.

## Traps and non-goals

1. **A timeout verdict is not proof that no test failed.** Spec 159 timed out
   after earlier assertion failures. Inspect the bounded output for `FAILED`
   and `ERROR`, and require the final summary; merely surviving past 900
   seconds proves nothing about correctness.
2. **The manifest is the authority.** Do not change
   `VerificationConfig.gate_timeout_s`'s generic default, add a ladder dial or
   introduce a CLI override. Spec 163 already connects the manifest to both
   dispatch paths and the Temporal activity.
3. **Do not buy time by weakening the suite.** The command stays
   `uv run pytest -q`; no selection, skip, xfail, ordering, sharding or
   parallel-run change belongs here.
4. **Old pins stay old.** The killed 181 execution must be reset and relaunched
   after this story lands. No running workflow input or archived evidence is
   rewritten.
5. **This is not Docker work.** Specs 178/179 remain deferred until after
   0.6.0, and no container, account, model, route or publication setting moves.

## Independent qualification

After the factory lands US1, read the exact landing commit without fetching,
confirm the diff is limited to the declared policy and its regression tests,
load that commit's manifest through `load_loop_config`, and run the unchanged
full gate under a 1800-second external ceiling. Only then resolve
`verify/gate-timeout-headroom-collapses-under-concurrent-suites` and reset the
dependent release epics.

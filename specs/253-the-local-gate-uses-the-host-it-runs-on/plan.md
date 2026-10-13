# Plan: The local gate uses the host it runs on

## Reviewed source

Reviewed source: `810ad8cf` on `ergane-buildout` (251 landed). Recheck every anchor by symbol at the assignment base, especially after 235 lands.

- `scripts/ci_evidence/execution_profiles.py:8` — `profile`
- `scripts/ci_evidence/execution_profiles.py:20` — `validate`
- `scripts/ci_evidence/parallel_gate.py:81` — `consume`
- `scripts/ci_evidence/parallel_gate.py:427` — `run`
- `scripts/ci_evidence/partition.py:519` — `_load_groups`
- `scripts/ci_evidence/partition.py:647` — `build_plan`
- `scripts/ci_evidence/partition.py:684` — `_make_plan`
- `scripts/ci_evidence/timing_history.py:97` — `estimates`
- `scripts/ci_evidence/timing_history.py:354` — `scheduling_record`

## US1 design

**Width.** Add `local-8` and `local-12` beside `local-4` as reviewed literals in `execution_profiles.profile`. Add one resolver, for example `execution_profiles.local_profile(environ)`, that reads `ERGANE_LOCAL_PROFILE`, defaults to `local-4`, refuses an unknown name, and refuses a profile whose CPU count exceeds `len(os.sched_getaffinity(0))`. Every caller that names `LOCAL` today uses the resolver instead. In `parallel_gate.run`, take the CPU budget and the non-nested `maximum` from the resolved profile instead of the literal 4. `consume` reads the profile recorded in the plan and accepts exactly `{1, that profile's workers}`. The nested and scaled paths keep their single lane. The factory host has 20 cores and 121 GB and will declare `local-12` in its worker unit; that is an Operator change after landing.

**Weights.** In `parallel_gate.run`, the local scheduling record must use the hosted observation when no local one matches. The minimal change is to let `timing_history.estimates` fall back, for `runner_class='local'`, to the hosted observations as relative weights, and to label that fallback in the record. Packing only needs ratios, so do not scale the numbers. Predicted local seconds remain hints.

**Splits.** In `partition._load_groups`, apply declared `split_modules` for the local runner too, once weights come from a real observation. `groups.json` keeps exactly `test_219_validator_parity` and `test_237_combined_pipeline`; `test_233_activation_stage_regression` stays whole. Replace 251's local-whole control in `tests/test_251_balanced_shards.py` with one that proves 219/237 split locally and 233 stays whole.

**Unchanged:** the gate command and its current D-071 timeout (3,600 s) in `ergane.yaml`, the exclusive coupled group running alone after the concurrent wave, exactly-once completeness, and the hosted profile.

**Writes**:
- `scripts/ci_evidence/execution_profiles.py`
- `scripts/ci_evidence/parallel_gate.py`
- `scripts/ci_evidence/partition.py`
- `scripts/ci_evidence/timing_history.py`
- `tests/test_237_parallel_gate.py`
- `tests/test_237_hosted_profiles.py`
- `tests/test_251_balanced_shards.py`
- `tests/test_253_local_gate_width.py`
- `specs/253-the-local-gate-uses-the-host-it-runs-on/artifacts/us1-evidence.md`

Additional paths require refinement. Do not change `ergane.yaml`, `.github/workflows/*`, the hosted profile, the timeout or the required-context name.

**Development**: `uv run pytest -q tests/test_253_local_gate_width.py tests/test_237_parallel_gate.py tests/test_237_hosted_profiles.py tests/test_251_balanced_shards.py tests/test_220_partition_inventory.py tests/test_220_partition_execution.py`
**Handoff**: unchanged `declared_gates`. This story's own handoff gate is the first measurement of the new width, and its wall time goes into the evidence.
**Independent**: unchanged `declared_pipeline`, judge and protected speculative merge.

## Named traps

- **Your handoff gate runs on the old width.** The factory runs the gate with the *deployed* worker's code, not your candidate, so your own handoff gate will still take about 1,800–2,400 s at four lanes, under D-071's 3,600 s deadline. Do not read that as failure. For scenario 4, run the candidate's `parallel_gate` yourself on the factory host from your worktree, with the same command, and paste its supervisor record. The judge sees only the diff.
- **test_233 stays whole.** Its module-scoped `activation_stage` fixture costs about 270 s and is rebuilt in every process that holds one of its tests. Do not add it to `split_modules`, and do not edit `tests/test_233_activation_stage_regression.py`.
- **The declaration lives in the worker environment, not the repo.** Do not add a key to `ergane.yaml` and do not edit systemd units. Test the resolver with an injected environment and an injected CPU count. Never read the real host's affinity in a unit control.
- **Memory is the real ceiling, not cores.** Twelve concurrent pytest processes, each spawning subprocess-heavy stage drivers, are new load for this host. A past test-server orphan leak exhausted its memory (see the host's history). Record peak used memory during the run, from `free` sampling or `/proc/meminfo`, and stop and ask if it exceeds about 80 GB rather than lowering the width on your own. For scenario 4, run the candidate gate with `ERGANE_LOCAL_PROFILE=local-12` set in your own shell.
- **Hints are not evidence of a pass.** Keep `acceptance: not-evidence-of-current-pass` on every record, including the hosted-as-local fallback.
- **The exclusive group still serializes.** Keep `_make_plan`'s reserve of one executor for `coupled:exclusive-*` groups, and keep `consume`'s refusal when an exclusive allocation overlaps another.

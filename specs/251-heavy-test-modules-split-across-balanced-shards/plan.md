# Plan: Heavy test modules split across balanced shards

## Reviewed source

Reviewed accepted source: `e223beea` on `ergane-buildout` (246 landed). Recheck every anchor below by symbol at the assignment base.

- `scripts/ci_evidence/partition.py:518` — `_load_groups`
- `scripts/ci_evidence/partition.py:444` — `_split_isolation`
- `scripts/ci_evidence/partition.py:648` — `build_plan`
- `scripts/ci_evidence/partition.py:685` — `_make_plan`
- `scripts/ci_evidence/partition.py:796` — `validate_plan`
- `scripts/ci_evidence/timing_history.py:91` — `estimates`
- `scripts/ci_evidence/timing_history.py:177` — `declared`
- `scripts/ci_evidence/timing_history.py:194` — `main`
- `scripts/ci_evidence/prepare_activation.py:502` — `_plan`
- `tests/test_220_partition_inventory.py:745` — `test_split_requires_source_bound_observed_isolation`

## US1 design

**Declared module splits.** Extend the group policy with a reviewed list of splittable modules, for example `"split_modules": ["tests/test_219_validator_parity.py", …]`. `_load_groups` assigns each member of a declared module its own `split:<nodeid>` group. That applies to parametrized and non-parametrized tests alike. Undeclared modules keep `module:` grouping. Apply declared splits only when building the hosted profile; the local profile (`execution_profiles.LOCAL`, used by `parallel_gate`) keeps `module:` grouping for declared modules too, so the local gate's membership is unchanged by this story (FR-006). Keep refusing unknown modules, duplicates, and any overlap between a split module and a `coupled_groups` member. Retire the commit-bound `_split_isolation` requirement for declared modules. The PR review of `groups.json` is the authority, and the hosted partitions run on separate VMs. Either delete the old `corpus_splits` proof path or leave it unused; don't keep two live mechanisms with different rules.

**Timing hints.** Add a deterministic `timing_history` subcommand that reads the JUnit XML files of a completed hosted run (each partition writes `lane-junit.xml` into its `ergane-221-worker-<run>-<attempt>-<partition>` artifact). It emits one hosted observation that `estimates` accepts. Emit node-level durations, at least for declared split modules, so one 12-minute test is not averaged into its module. Commit the refreshed observation where `declared` reads it, built from push run 38281192433 or a later green push run. If its size makes `groups.json` unwieldy or hits an input bound, move hints to a sibling committed file that `declared` reads, and keep it bounded. Document the regeneration command in the evidence file. Respect the existing `runner_class` matching: hosted hints must be recorded as hosted.

**Target.** The largest predicted partition in the hosted-8 plan must be ≤ 780 s. A per-test largest-first replay of run 38281192433 gives 11.9 minutes (714 s), set by the single longest test. If the planner's own assignment misses 780 s by a small margin after correct hints and splits, record the actual figure and stop; don't widen scope.

**Writes**:
- `scripts/ci_evidence/partition.py`
- `scripts/ci_evidence/timing_history.py`
- `scripts/ci_evidence/groups.json`
- one new committed hints file under `scripts/ci_evidence/`, only if needed (see above)
- `tests/test_220_partition_inventory.py`
- `tests/test_237_timing_history.py`
- `tests/test_251_balanced_shards.py`
- `specs/251-heavy-test-modules-split-across-balanced-shards/artifacts/us1-evidence.md`

Additional paths require refinement. Don't change `.github/workflows/*.yml`, execution profiles, gates, deadlines or the required-context name.

**Development**: `uv run pytest -q tests/test_251_balanced_shards.py tests/test_220_partition_inventory.py tests/test_237_timing_history.py tests/test_220_partition_execution.py tests/test_234_partition_result_capacity.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge, and protected speculative merge.

## Named traps

- **test_233 must stay whole.** Its module-scoped `activation_stage` fixture costs about 270 s and is rebuilt in every process holding one of its tests. Do not list it in `split_modules`. The hosted-8 maximum is 771.3 s with or without it (Operator replay, 2026-10-12). If you see a reason to split it anyway, stop and ask; do not edit `tests/test_233_activation_stage_regression.py`.
- **The local gate is the handoff gate, and its hints are unusable.** Local timing records predict about 82,222 s per local partition, so per-test packing there is arbitrary. The first epic's local gate timed out three times with one worker at 2,298 s. Keep declared splits out of the local profile (FR-006) and prove it with a planner control. Do not try to fix local hints in this story.

- **The old proof tests pin the removed rule.** `tests/test_220_partition_inventory.py` asserts refusals such as "split isolation proof" and "unproved non-parametrized split". Replace them with controls for the new rule: a declared module splits, an undeclared non-parametrized split still refuses, and an unknown module refuses. Don't delete coverage without a replacement.
- **Coupled groups win.** `exclusive-process-supervision` lists node ids from several modules. A declared split module must not silently break a coupled group. Refuse the overlap, or exclude coupled members from the split explicitly.
- **Hints are not evidence of a pass.** `estimates` requires `acceptance: not-evidence-of-current-pass` and refuses unrecognized observations. Keep that contract.
- **Heavy tests are slow locally too.** Don't run the three heavy modules in focused development. Their behaviour is unchanged, and the full gate runs them.
- **The evidence must be visible in the diff.** Paste the planner's eight predicted partition totals and the regeneration command output into the evidence file. The judge sees only the diff and these criteria.

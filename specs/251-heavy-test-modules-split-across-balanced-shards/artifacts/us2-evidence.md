# US2 evidence

The production hosted-8 maximum is **738.709 s** in both the unchanged scratch
copy and the copy with one additional spec directory. The live bound remains
780 s, with complete assignment and production plan validation in both copies.

## Operator interpretation

The Operator explicitly approved interpreting FR-007's hosted unknown per-node
figure as the **nearest-rank 95th percentile of known per-node costs, floored at
1 s**, rather than the existing largest-known-node fallback (576.786 s). Each
added case is charged the larger of that p95 figure and its module's recorded
per-node mean. The estimates output records `growth_unknown_seconds` and
`grown_modules`; the hints remain `not-evidence-of-current-pass`.

Whole modules with complete compact hints use an increased count as the
plan-approved growth proxy, because their old hash cannot prove membership.
Node-level hints check the actual recorded set is a strict subset and apply the
same per-added-node allowance, including the extra validator-corpus case in the
declared split module. Historical individual costs are preserved. Shrunk,
replaced, unrecorded and incomplete modules retain the conservative fallback;
the ordinary unknown value and all local estimate calculations are unchanged.
No hint schema, bound, module declaration, execution profile or gate was edited.

## Scratch-copy production plans

`test_extra_spec_keeps_hosted_balance_and_live_repository_check` copies current
source without caches, initializes a disposable git repository, and uses fresh
full collection plus the committed hints through `partition.build_plan`.
It then adds only `specs/999-251-growth-control/spec.md`. Both copies run the
balance suite's controls, excluding the scratch-copy test itself to avoid
recursion. Each plan is exhaustive, disjoint and accepted by `validate_plan`;
local declared-module membership is also checked in each copy.

The added split case costs 6.004351239669859 s (its recorded module mean), above
the 3.644555555555556 s p95. The largest partition grows by 0 s. Assertions also
check every grown whole module's history-plus-added-cases formula. Pasted output:

```text
unchanged live check: 8 passed, 1 deselected in 5.20s
extra-spec live check: 8 passed, 1 deselected in 5.24s
scratch hosted-8: before=738.709s after=738.709s added_cases=1 allowance=6.004s
unchanged worker_seconds=[738.7090000000001, 724.6860000000001, 724.6859999999997, 724.6865555555557, 724.6865555555557, 724.6862222222218, 724.6865555555556, 724.6856666666661]
extra-spec worker_seconds=[738.7090000000001, 725.5440000000001, 725.544, 725.5443512396689, 725.5435555555556, 725.5437777777777, 725.5445555555555, 725.5436666666666]
growth_unknown_seconds=3.644555556 grown_modules=['tests/test_219_validator_parity.py', 'tests/test_220_partition_inventory.py', 'tests/test_237_timing_history.py', 'tests/test_ergane_cli.py', 'tests/test_final_sweep.py', 'tests/test_forge_sweep.py']
```

## Focused verification

The salvaged regression tests and new p95 controls ran red before implementation:

```text
======================== 14 failed, 35 passed in 33.37s ========================
```

The added-node p95 controls also ran red before that allowance was implemented:

```text
========================= 2 failed, 38 passed in 0.39s =========================
```

Final focused command (heavy modules are collected, never executed here):

```bash
uv run pytest -q -s tests/test_251_balanced_shards.py tests/test_220_partition_inventory.py tests/test_237_timing_history.py tests/test_220_partition_execution.py tests/test_234_partition_result_capacity.py
```

Pasted result, including growth, percentile/floor, shrink/replacement, incomplete
history, unknown-group and local-estimate controls:

```text
======================= 146 passed in 148.57s (0:02:28) ========================
```

## Handoff

Unchanged declared gate:

```bash
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
```

Pasted complete gate output and raw-record summary at the implementation/evidence
checkpoint (only this evidence file is updated afterward):

```text
parallel gate records: .cache/parallel-f36a44b11cd742aeb3bfeb40fc534deb
{"status": "PASS", "errors": []}
tested_head=370ebf62384938b96d128615f82711ee0d3f6bcf
worker_exits=[0, 0, 0, 0] cancelled=False assigned=9035
audited_outcomes=9035
worker_seconds=[1749.307, 1481.775, 1620.364, 108.768]
```

Exact pinned output preflight, before the gate and immediately before return
(the repository virtualenv supplies the `ergane` executable):

```bash
ergane check output . --base-ref e3b3766690302e4eb73c95b6bacc1688fd6a1dc5 --write-scope worktree --diff-size-limit 98304
```

Pasted pre-gate result:

```text
output: PASS
has_diff: yes
patch_bytes: 25965
limit_bytes: 98304
```

Complete logs and raw gate records remain in ignored `.cache/`. Independent
pipeline, judge and protected landing remain the factory's responsibility.

The plan's live-check line anchor moved; the named symbol
`test_committed_policy_balances_fresh_hosted_inventory_and_preserves_local_membership`
governs and was resolved in `tests/test_251_balanced_shards.py`.

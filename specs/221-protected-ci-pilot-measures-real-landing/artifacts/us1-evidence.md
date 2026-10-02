# US1 evidence — 221-protected-ci-pilot-measures-real-landing

- branch: `factory/221-protected-ci-pilot-measures-real-landing/us1`
- base revision: `e641ce72b74f42fb471c9fd7a0486a1286e747d3`
- date: 2026-10-02
- decision authority: local frozen arithmetic only; actual deployment,
  pilot and release qualification remain post-return Operator work.

## Commands, output and exits (exact)

- Focused development check: `uv run pytest -q
  tests/test_221_pilot_decision.py` -> exit 0, `17 passed in 0.11s`.
- Complete declared gate (`factory.yaml` `gates.test`):
  `uv run pytest -q` -> exit 0, `8227 passed, 58 skipped,
  1452.57s`.
- Exact output and hygiene preflight before the complete gate:
  `.venv/bin/ergane check output . --base-ref
  e641ce72b74f42fb471c9fd7a0486a1286e747d3 --write-scope worktree
  --diff-size-limit 98304` -> exit 0, `output: PASS`, `has_diff: yes`,
  `patch_bytes: 40884`, `limit_bytes: 98304`.
- Final exact preflight: same command after this evidence -> exit 0,
  `output: PASS`, `has_diff: yes`, `patch_bytes: 44164`,
  `limit_bytes: 98304`.

## Source hashes (SHA-256)

```text
fcc30261f14d201a3ef0ee237b2f6599b7d30436ac1054d3486a9ed4b608e5f3  scripts/ci_evidence/evaluate_pilot.py
818075f44199acd5feaf1a79b4b8a3bb44e03d6ecf779b531088e7982888c607  tests/test_221_pilot_decision.py
```

## Verified decision contract

- The positive control exercises the accepted 224
  `delivery.import_cohort` producer for both cohorts and its literal
  report shape. Reports measure `pr_to_merge`,
  `implementation_return_to_merged_at`, and proxy intervals in minutes
  with authoritative `from`/`to` endpoints; the evaluator preserves
  those endpoints and computes PR timing from the timestamp difference.
  It does not require or invent a `seconds` field.
- Scenario 1: distinct one-to-one matched pairs pass at 899 and 900
  seconds and hold at 901 seconds; complete-delivery and runner-minute
  ratios pass at or below 0.70 and 1.20 and hold above those
  boundaries; median equality is inclusive.
- Scenario 2: recurring rollout, unsuccessful, shared, rebuild, retry
  and push work is accounted once; qualification work stays separate;
  incomplete push work prevents `PASS`.
- Scenario 3: fewer than five valid pairs, missing timestamps, stale
  revisions, ineligible evidence, zero merged PRs, malformed intervals
  and unsealed reports produce `HOLD` with named reasons and unavailable
  thresholds rather than zero or invented ratios.
- Scenario 4: `SHADOW_ASSESSMENT` permits only correctness/plausibility
  assessment, is never activation-eligible, and cannot override a
  failed actual threshold.

## Writes

- `scripts/ci_evidence/evaluate_pilot.py`
- `tests/test_221_pilot_decision.py`
- `specs/221-protected-ci-pilot-measures-real-landing/artifacts/us1-evidence.md`

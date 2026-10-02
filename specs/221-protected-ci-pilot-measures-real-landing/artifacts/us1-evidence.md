# US1 evidence

- Revision: `b746a1f29ecf3633adceb86d52877aa9026eecf3`
- Base: `b746a1f29ecf3633adceb86d52877aa9026eecf3`
- Producer: accepted `scripts/ci_evidence/delivery.py:472` (`import_cohort`)
  emitted minutes plus explicit `from`/`to` endpoints; no `seconds` field was
  invented. Threshold tests convert only the producer-reported interval and
  preserve unsuccessful, retry, rebuild, shared and push costs from the report.
- Focused gate: `uv run pytest -q tests/test_221_pilot_decision.py`
  — exit `0`, `5 passed`.
- Complete declared handoff gate: `uv run pytest -q` — exit `0`,
  `8215 passed, 58 skipped in 1450.65s`.
- Exact output preflight:
  `PATH="$PWD/.venv/bin:$PATH" ergane check output . --base-ref
  b746a1f29ecf3633adceb86d52877aa9026eecf3 --write-scope worktree
  --diff-size-limit 98304` — exit `0`, `output: PASS`, `patch_bytes: 42259`.
- Scenarios covered: PASS/FAIL at 899/900/901 seconds and 0.70/1.20 ratio
  boundaries, independent threshold failure, missing complete-delivery evidence,
  all-attempt cost/qualification/seal controls, fewer-than-five matching,
  missing and stale baseline/candidate revisions, mixed boundaries, zero
  merges, omitted unsuccessful work, observation reuse, and shadow/estimate
  evidence held to plausibility only.
- Sources: `scripts/ci_evidence/evaluate_pilot.py`
  `sha256:cc851f54e34ea8b626b224974da61b193805d64ef30f249597744b014961058a`;
  `tests/test_221_pilot_decision.py`
  `sha256:ebecb2610d2028c0d483badcf6f72f15634a14762509e7f8fd8c88a3d85b3e28`.
- Future hosted/landing qualification remains a separate Operator action.

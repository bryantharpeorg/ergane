# US1 evidence

- Revision: `1ab27a8e14b7a1d8898a2c8547c7bd090c84dc90`
- Base: `1ab27a8e14b7a1d8898a2c8547c7bd090c84dc90`
- Producer: `scripts/ci_evidence/delivery.py:472` (`import_cohort`) supplied the literal minutes-plus-endpoints report shape. No importer field was manufactured and no accepted producer report was edited.
- Threshold tests use `implementation_return_to_merged_at` and require `pr_to_merge`; one-to-one matching and expected source revisions are declared separately. Missing, stale, unavailable observations, zero merges, mixed boundaries, non-actual evidence or any cohort seal gap hold.
- First preflight: `PATH="$PWD/.venv/bin:$PATH" ergane check output . --base-ref 1ab27a8e14b7a1d8898a2c8547c7bd090c84dc90 --write-scope worktree --diff-size-limit 98304` — exit `0`, `output: PASS`, `patch_bytes: 41973`.
- Focused gate after correcting the shipped entrypoint and ineligible-cohort ratios: `uv run pytest -q tests/test_221_pilot_decision.py` — exit `0`, `6 passed`.
- Final focused rerun after adding 899-second and inverse-threshold controls:
  `uv run pytest -q tests/test_221_pilot_decision.py` — exit `0`, `6 passed`.
- Complete declared handoff gate: `uv run pytest -q` — exit `0`, `8216 passed, 58 skipped in 1443.08s`.
- Final preflight: `PATH="$PWD/.venv/bin:$PATH" ergane check output . --base-ref 1ab27a8e14b7a1d8898a2c8547c7bd090c84dc90 --write-scope worktree --diff-size-limit 98304` — exit `0`, `output: PASS`, `patch_bytes: 45436`.
- Future hosted/landing qualification remains a separate Operator action.
- Source hashes: `scripts/ci_evidence/evaluate_pilot.py` `sha256:febc1af802de509ed3bba1b2cc5dec1b07dbb459966996b430827dfa0af26ad8`; `tests/test_221_pilot_decision.py` `sha256:5494e5da83b2cfea3f3f714245f813208acd17ab0cc68108c03515decad1675f`.

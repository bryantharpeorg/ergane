# US1 evidence

- Base: `88b57153af9fb4d33c0276ca0119a312a06dad15`; branch tip before this staged worktree diff: `88b57153af9fb4d33c0276ca0119a312a06dad15`.
- Producer boundary: `scripts/ci_evidence/delivery.py` supplied its literal accepted report through `import_cohort`: `minutes` plus authoritative `from`/`to` endpoints, including failed, retry, rebuild, shared, push and separately classified qualification work. Tests do not manufacture an importer field or alter producer reporting to fit expected values.
- Focused controls exercise 899/900/901-second PR-opening medians, 0.70/0.72 delivery, 1.20/1.21 cost ratios, independent threshold failures and unavailable metrics. They verify five distinct successful PRs on each side, one-to-one matching, exact frozen source revisions, all-work totals, unsuccessful retention, qualification separation, incomplete-push HOLD, shadow/estimate limits and real CLI stdout/output modes.
- Frozen-cohort controls for a sixth declared pair prove missing and stale expected revisions retain the predeclared cohort, report exact offending side/PR reasons, set all three measured metric summaries/ratios unavailable, and end HOLD even when five other pairs pass.
- First preflight: `uv run ergane check output . --base-ref 88b57153af9fb4d33c0276ca0119a312a06dad15 --write-scope worktree --diff-size-limit 98304`; exit `0`, `output: PASS`, `patch_bytes: 49457`, `limit_bytes: 98304`.
- Focused gate: `uv run pytest -q tests/test_221_pilot_decision.py`; exit `0`, `8 passed`, `58 live-tier checks skipped`.
- Complete declared handoff gate: `uv run pytest -q`; exit `0`, `8218 passed, 58 skipped, 26 warnings in 1454.03s`.
- Final focused rerun after requiring a true report seal: `uv run pytest -q tests/test_221_pilot_decision.py`; exit `0`, `8 passed`, `58 live-tier checks skipped`.
- Complete final declared handoff gate: `uv run pytest -q`; exit `0`, `8218 passed, 58 skipped, 25 warnings in 1452.67s`.
- Final preflight: `uv run ergane check output . --base-ref 88b57153af9fb4d33c0276ca0119a312a06dad15 --write-scope worktree --diff-size-limit 98304`; exit `0`, `output: PASS`, `patch_bytes: 50322`, `limit_bytes: 98304`.
- Source hashes (before final preflight): `scripts/ci_evidence/evaluate_pilot.py` `sha256:63041924290e9f56ded4f66d5d8380be45aeda2ae7e4d3c3feadd6e01488927d`; `tests/test_221_pilot_decision.py` `sha256:2f007e14048c9aa0a496a95d618855ce30ea552eac6752d891b3fa5e8bfe0e38`.
- No online activation, real pilot, statistical guarantee, full-release dependency or pilot acceptance is claimed. Operator qualification remains post-return.

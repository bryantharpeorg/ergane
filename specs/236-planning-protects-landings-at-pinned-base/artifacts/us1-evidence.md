# US1 builder evidence

Source facts:

- Frozen event base: `ff546bc5d22d4ea0676601881498fc69d01715b4`.
- Branch: `factory/236-planning-protects-landings-at-pinned-base/us1`.
- Changed production boundary: `scripts/ci_evidence/planning_only.py`.
- New real Git/event controls: `tests/test_236_planning_landings_use_pinned_base.py`.

Completed builder checks:

- `uv run pytest -q tests/test_236_planning_landings_use_pinned_base.py` — 12 passed, 1 warning.
- `uv run pytest -q tests/test_236_planning_landings_use_pinned_base.py tests/test_229_planning_only_ci.py tests/test_230_required_ci_evidence.py tests/test_landed.py` — first run had 3 schedule-order failures because the new history preflight ran before an existing schedule negative; after ordering the guard after schedule reconciliation, the unchanged command passed 119 tests with 1 warning.
- The new controls execute the workflow-rendered production command for pull request, native merge-group and protected push. The positive candidate has a candidate-only landing commit and an advanced `origin/main` ref; all three routes return `planning_checks` PASS at the exact frozen base without full pytest.
- Negative controls cover observed, historical, rescued and attested provenance; mixed landed/unlanded stories; shared-requirement drift; criterion, FR and Work Graph mutations; disappearance; moving and SHA-shaped refs; candidate-only history; shallow ancestry; failed and malformed readers; missing keys; and stale release hashes. The failed landing-history route stays on `planning_checks`, names the failed reconciliation check and does not invoke fallback.
- The reader path records no `fetch`, `update-ref` or `push` invocation during fingerprint validation.

Pending outside this builder evidence:

- Unchanged complete declared gate and independent pipeline execution are pending here and will be recorded only after the actual commands finish.
- Actual native full-gate PASS, independent Kimi PASS, exact protected head, merge-group and push results, and genuine per-story attestation remain pending with the Operator. No activation, pilot, release, acceptance, hosted admission or speed benefit is claimed.

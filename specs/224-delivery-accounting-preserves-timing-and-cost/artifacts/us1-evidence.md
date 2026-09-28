# US1 evidence — 224-delivery-accounting-preserves-timing-and-cost

- branch: `factory/224-delivery-accounting-preserves-timing-and-cost/us1`
- base revision: `617984f86d6b5e139f5641c3e9bc97c669a9936b` (HEAD before
  this story's diff)
- date: 2026-09-28

## Commands and exits (exact)

- failing first (TDD):
  `uv run pytest -q tests/test_224_delivery_accounting_boundaries.py`
  -> exit 1, `12 failed in 0.31s`; first failure excerpt:
  `assert 90.0 == 125.0` in
  `test_real_return_and_proxy_endpoints_literal` (the importer reported
  90/30 for the 09:55 return / 10:00 verify start / 12:00 merge control).
- after the repair, focused:
  `uv run pytest -q tests/test_224_delivery_accounting_boundaries.py tests/test_218_delivery_accounting.py`
  -> exit 0, `17 passed in 0.21s`.
- profile integration correction (operator-approved below): `uv run pytest -q tests/test_218_profile_validator.py::test_scenario_3_baseline_report_preserves_delivery_and_source_hashes`
  -> exit 0, `1 passed`.
- focused after correction:
  `uv run pytest -q tests/test_224_delivery_accounting_boundaries.py tests/test_218_delivery_accounting.py tests/test_218_profile_validator.py::test_scenario_3_baseline_report_preserves_delivery_and_source_hashes`
  -> exit 0, `18 passed in 0.46s`.
- full declared gate (ergane.yaml `test`): `uv run pytest -q`
  -> exit 0, `7986 passed, 58 skipped, 25 warnings in 1267.02s
  (0:21:07)`.

## Independent literal controls (importer + shipped CLI)

Fixtures are literal dictionaries; every expectation below is derived in
the test from the literal timestamps with `datetime.strptime` arithmetic,
never from the importer's own helpers.

- timeline (return 09:55, verify 10:00 -> 10:30, merge 12:00):
  `implementation_return_to_merged_at.minutes == 125.0 ==
  (12:00 - 09:55) / 60` and `verification_start_proxy.minutes == 120.0 ==
  (12:00 - 10:00) / 60` with `proxy.to == 12:00` (never the 10:30
  verification finish) — exercised through `import_cohort` and the
  subprocess CLI with `--out`; `pr_to_merge == 180.0` and
  `factory_recognition_delay == 5.0` stay intact.
- absent return -> `implementation_return_to_merged_at is None` (unknown,
  never the verification finish, never zero); the proxy still ends at
  merged_at (120.0) and the report stays sealed.
- wrong-source return (event `head_sha` of another attempt) -> cannot
  supply -> stays unknown, report stays sealed.
- two return events on one `(pr, head_sha)` at 09:55 and 10:15 ->
  `ContradictoryDuplicate` refusal; malformed return (missing `at`) and a
  return after merged_at -> `Refusal` (CLI exit 2, `refusal:` on stderr);
  an identical duplicate return event is idempotent (still 125.0, sealed).
- completed push (9 PR job minutes + 10 push job minutes, cutoff after
  the push ends) -> `totals.rollout_runner_minutes == 19.0` charged once,
  `cost_per_merged_pr == 19.0 / 1`, `observed == 19.0`; the same push
  declared twice still charges once; a push with no exported
  `event: push` run -> `missing-push:` gap.
- retries, cancelled attempts, shared merge group and one-time
  qualification stay separate and exactly once: 10 + 5 cancelled PR
  minutes + 60 shared minutes allocated once over [651, 652] + 10 push
  minutes -> `rollout_runner_minutes == 93.0`, `shared == 60.0`,
  `observed == 91.0`, `unsuccessful == 5.0`, `one_time_qualification ==
  7.0`, `cost_per_merged_pr == 31.0 / 3`.
- incomplete evidence keeps named gaps and holds comparison:
  `missing-job:`, `missing-attempt:` (declared attempt not exported),
  `wrong-revision:`, `missing-push:` (completed push with no joined
  `event: push` run), `missing-page:runs`; with any gap,
  `cost_per_merged_pr` and `comparison` stay `None`.
- declared push attempt with no exported run -> `missing-attempt:`; a job
  completing after the declared cutoff -> `insufficient-cutoff:` gap;
  `unfinished-push:` preserved for incomplete pushes.
- zero merged PRs -> `undefined_because == "zero merged PRs"` with
  `runner_minutes is None`; zero recurring cost with a merged PR ->
  `undefined_because == "zero baseline cost"`, no finite ratio.
- input immutability: every CLI exercise hashes its evidence files
  before and after (`read_bytes` compare) — byte-identical; `--out` is
  the importer's only write and colliding `--out` is refused.

## Operator correction

The prior gate run was red only at
`tests/test_218_profile_validator.py:380` because its delivery fixture
declares no `implementation_return`; FR-001 now correctly leaves that
real interval unknown and the profile report names it. The Operator
authorized one narrow assertion correction in
`tests/test_218_profile_validator.py` only: expect
`["implementation_return_to_merged_at", "factory_recognition_delay"]`.
No profile production code, source hash, fixture or other assertion was
changed.

## Ownership and diff budget

- base: `617984f86d6b5e139f5641c3e9bc97c669a9936b`
- changed paths:
  `scripts/ci_evidence/delivery.py`,
  `tests/test_218_delivery_accounting.py`,
  `tests/test_218_profile_validator.py`,
  `tests/test_224_delivery_accounting_boundaries.py`,
  and this evidence file.
- whole-story diff: 43,268 bytes, within the 98,304-byte declared
  refusal bound.

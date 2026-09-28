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
- full declared gate (factory.yaml `test`): `uv run pytest -q`
  -> exit 1, `1 failed, 7985 passed, 58 skipped, 26 warnings in
  1268.08s (0:21:08)`.
  - the one red test is outside this story's declared writes:
    `tests/test_218_profile_validator.py::test_scenario_3_baseline_report_preserves_delivery_and_source_hashes`
    — see "Operator fork" below.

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

## Operator fork (blocked, marker path)

`uv run pytest -q` is red on exactly one test outside this story's
declared writes: `tests/test_218_profile_validator.py:380` pins
`report["unknown_intervals"] == ["factory_recognition_delay"]` while its
delivery-report fixture declares no `implementation_return` event — with
the FR-001 correction the real interval is now (correctly) unknown and
the 218-US3 profile report lists it as unknown. The full gate is otherwise
green (7985 passed, 58 skipped, exactly this 1 failed). The question with
options and lean was ferried to `$ATTEMPT_ARCHIVE/question` at 00:58Z; no
answer arrived within the bounded window.

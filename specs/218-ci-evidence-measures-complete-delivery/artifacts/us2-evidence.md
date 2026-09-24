# US2 evidence — delivery and hosted cost are reconstructed without dropping failed work

revision: `75317a7395e030cd638af82d0f655dec76dec55f`
branch: `factory/218-ci-evidence-measures-complete-delivery/us2`
tools: CPython 3.12.3, pytest 9.1.1 (uv-managed `.venv`)

## Commands and exits (exact)

| command | exit | verbatim summary line (bounded) |
| --- | --- | --- |
| `uv run pytest -q tests/test_218_delivery_accounting.py` | 0 | `5 passed in 0.12s` |
| `uv run pytest -q tests/test_218_delivery_accounting.py tests/test_218_serial_evidence.py tests/test_133_us4_corpus_parity.py` | 0 | `15 passed, 5 warnings in 114.30s (0:01:54)` |
| `uv run pytest -q` (declared handoff gate, `ergane.yaml`) | 0 | `7460 passed, 58 skipped, 21 warnings in 858.35s (0:14:18)` |

Final-gate wall clock 858.35 s, inside the preserved 1800 s local
boundary; the gate command is byte-identical to `ergane.yaml`.  The
preserved corpus-parity control ran unchanged in the same focused process
(`tests/test_133_us4_corpus_parity.py`, 15 tests together with the new and
US1 files).  Full gate log stays outside this diff; the three lines above
are the complete retained summary.

## Source artifact hashes (sha256, at the revision above)

| path | bytes | sha256 |
| --- | --- | --- |
| `scripts/ci_evidence/delivery.py` | 22499 | `f8df2b4375fcd1257878c7805cc74b54a1a6a24acc3ef6c31b397cff232917c2` |
| `tests/test_218_delivery_accounting.py` | 16751 | `fbc1087bbe0553781d7ffb406b5193b5646523ecd04e87ccd3581b0e5b7b4dda` |

## Scenario controls exercised by the committed tests

- **S1** the four delivery intervals are each computed from their own
  declared endpoints and are distinct — implementation-return→`merged_at`
  90.0 min, verification-start proxy 30.0 min, PR-to-merge 180.0 min,
  factory-recognition delay 5.0 min; a PR with unknown merge state yields
  `None` (unknown) for each interval whose endpoint is missing, never 0.
- **S2** every actual job attempt counts once, including startup and
  collector time inside each job interval and including a cancelled retry:
  PR 651 owns 10+15+15+10 = 50 runner-minutes over 4 attempts; elapsed wall
  time is the union of job intervals (100.0 min, not the 110-minute sum);
  the shared merge-group job (60 runner-minutes) counts once and is
  allocated once over the declared cohort of two (30 each);
  `cost_per_merged_pr.runner_minutes` = 55.0 over 2 merged PRs;
  `unsuccessful_runner_minutes` = 15.0 and stays counted.
- **S3** missing page (`missing-page:runs expected=2 observed=1`), wrong
  revision (`wrong-revision:<pr>:<identity>:bound=… declared=…`) and
  unfinished push (`unfinished-push:<commit>`) are named gaps; the seal
  stays `false`, `cost_per_merged_pr` and `comparison` are `None` (never
  zero-filled), and coverage is reported (declared vs observed runs).
  Contradictory duplicates of one job identity with different completion
  are refused outright (nothing written, `ContradictoryDuplicate`);
  identical transport copies dedupe (`run_transport_copies == 1`).
- **S4** zero merged PRs → `cost_per_merged_pr.runner_minutes` is `None`
  with `undefined_because: "zero merged PRs"`; the cancelled one-time
  qualification attempt's 25 runner-minutes stay counted and are reported
  in a separate `one_time_qualification` block, excluded from rollout
  totals (rollout 10.0, observed 35.0, unsuccessful 25.0).
- **Read-only** the CLI contract test feeds exported JSON files plus a
  cohort manifest and asserts every input file's bytes are unchanged after
  import and that only `--out` is written; a `--out` colliding with an
  input is refused.

## Exclusions honored

No live API mutation, no token storage, no fabricated timestamps: every
timestamp in fixtures is a declared export value; the importer performs no
network call and mutates no store, writing only the report document.

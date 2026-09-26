# US3 evidence

Branch head/base at measurement `7f265953023dfc009eecc5a6bb5086ffe0356258`.
Corpus `209` members, source
digest `faf0c2174e4337faaf8d3fa5e0383112f60d29de673d9c97f2c381d25132e59a`.

## Focused controls

- `uv run pytest -q tests/test_219_corpus_batches.py`: `9 passed` in `60.22s`, exit `0`.
- `uv run pytest -q tests/test_219_validator_parity.py`: `8 passed` in `134.83s`, exit `0`.
- `uv run pytest -q tests/test_219_validator_freshness.py`: `4 passed`, exit `0`.
- `uv run pytest -q tests/test_219_corpus_batches.py
  tests/test_219_validator_parity.py tests/test_219_validator_freshness.py`:
  `21 passed` in `195.02s`, exit `0`.
- Controls prove exact refreshed `cases`; worker refusals for `0`, `5`, `2.5`;
  launch counts for workers `1..4`; `--hosted` one worker; failed, missing,
  duplicate and foreign case refusal; byte mutation rereading; concurrent
  invocation state separation; and metric fields without a wall-clock threshold.

## Matched full-corpus measurement

Both runs used the real current target and pinned baseline repository from the
worktree root, with `--work-dir "$PWD/.us3-work"` and nested unique run state.
The serial and parallel runs had the same corpus digest and every execution
agreed across ordered report and CLI streams.

| phase | one worker | four workers |
| --- | ---: | ---: |
| elapsed wall seconds | `353.21` | `97.27` |
| library processes | `2` | `8` |
| real CLI launches | `418` | `418` |
| members seconds | `351.233` | `94.964` |
| startup seconds | `0.124` | `0.496` |
| merge seconds | `0.063` | `0.037` |
| longest member batch seconds | `2.812` | `2.719` |

The observed four-worker reduction is `3.63x` for member work and `3.63x` for
the measured wall interval. This is one host's paired full-corpus evidence, not
a benchmark guarantee, hosted pilot claim, or landing proof. The raw documents
were not copied into this bounded artifact; this summary records their
`input_manifest_sha256` values (`fc81b0…b70`, `cc0cf6…9cb`) and source digest.

Final source SHA-256: driver
`3030a7533d9bd1ed2c9fe2bae37af72baaaad358ca78916a81b1a0d71d607792`, predecessor
parity tests
`9c341a473cb595efcc1b270785fdcd2b11575f9b17d561290347b175234033fa`, batch
tests `fc4501fe2e8916121857bf7a7d46acd5aa43bae35953b7b35d1f1f4f3050fc03`, docs
`f0ad38cdf831898054333f94a3cb0a8f3112788514a0a6138ea4865285d11a80`.

Canonical assembled `judge_input` plus `assembled` for base
`7f265953023dfc009eecc5a6bb5086ffe0356258` is `50949` of `98304`; six
sections, no truncation.

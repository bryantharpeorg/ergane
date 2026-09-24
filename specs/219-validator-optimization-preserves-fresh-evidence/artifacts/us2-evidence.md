## US2 evidence

- Candidate revision: `25e2b18a2e1a3b0de835f68101c0dfc37a742a6d`.
- Baseline revision: `787ba8503855dca30a5b67c39feca463d0663666`.

## Parity

Command:

```sh
uv run pytest -q \
  tests/test_089_validate_checks_fixes.py \
  tests/test_102_unprovable_criteria.py \
  tests/test_133_us3_validate_spec_composition.py \
  tests/test_133_us4_corpus_parity.py \
  tests/test_219_validator_parity.py \
  --disable-warnings
```

Output/exit: `35 passed, 9 warnings in 206.44s (0:03:26)`, exit `0`.
`tests/test_219_validator_parity.py::test_full_corpus_reference_and_candidate_agree`
enumerated and exercised all 206 direct corpus members in separate worker
processes and trees. The compared channels were library `verdict`, `findings`,
`refusals`, `advisories`, `information`, `skipped`, `checked`,
`judge_evidence`, plus CLI `stdout`, `stderr`, and `exit_status`. The driver
recorded separate findings-store paths, distinct worker PIDs and roots, matched
corpus contents, a locked-environment match, and equal normalized public-results
SHA-256 hashes. Negative controls corrupt one deep-copied side: a severity flip
plus verdict, an invented finding, a removed checked layer, and a removed corpus
member; each comparison failed by its intended channel.

## Matched profile

Command:

```sh
uv run python -m scripts.ci_evidence.compare_validator --profile \
  --candidate-root "$PWD" \
  --reference-root /tmp/ergane-us2-profile/reference \
  --candidate-specs-root /tmp/ergane-us2-profile/candidate/specs \
  --reference-specs-root /tmp/ergane-us2-profile/reference-corpus/specs \
  --candidate-target-repo "$PWD" \
  --reference-target-repo "$PWD" \
  --repeats 3 \
  --output .ergane/us2/profile.json
```

Exit `0`. The matched compact workload enumerated 24 fixture members three
times per side (`inputs_match: true`, `locked_environment_matches: true`).
Median counts/times:

| side | raw reads | YAML parses | parse seconds | wall seconds |
| --- | ---: | ---: | ---: | ---: |
| reference | 984 | 720 | 0.770373611 | 0.836957483 |
| candidate | 984 | 168 | 0.718465398 | 0.787976055 |

Reference population variance was `0.7703385245986283` s² for parse seconds and
`0.0000035632358337187514` s² for wall seconds; candidate was
`0.000003966921625503268` s² and `0.00000786587063894176` s². `cProfile`
observed 24 `read_roadmap` calls and 24 `_check_frontmatter` calls per side.
This is bounded fixture evidence, not an overall-latency guarantee and not a
claim that any later percentage-based delivery target passed.

## Final gate

Command: `uv run pytest -q`.

Output/exit: `7472 passed, 58 skipped, 22 warnings in 825.87s (0:13:45)`,
exit `0`. The terminal summary is complete. The full serial run passed after
the focused controls; this node therefore does not hold the optimization. The
unavailable live-tier services produced their normal environment-only skips and
warnings; full raw gate logs stay outside this diff.

## Qualification

The focused qualification passed and the complete serial run passed and
terminated with no assertion failure or contention evidence.

## Source-artifact hashes

```text
dd33c1cca9447a0bbfe5c896d257901fdb70b1da192013ac33701cd589531262  scripts/ci_evidence/compare_validator.py
8e52704669c49cbe8711ea2679d0bc88b68923ee1e1c617b5a929af3974ed039  tests/test_219_validator_parity.py
675bdf4951bbf6139fae319fcff75748dbd2de7e7778ac20b9a4eb7b479db288  docs/ci/validator-qualification.md
```

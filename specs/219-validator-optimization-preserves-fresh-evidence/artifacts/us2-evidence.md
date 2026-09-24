## US2 evidence

- Candidate branch base revision: `608eebba89fc22051f4c98de8b2bae708d88eebe`.
- Candidate story-code diff SHA-256:
  `7a30eb8db8015fea71e90d9d515078e9ce411d494b9e10cb572877d9a9a9ddfc`.
- Baseline revision: `787ba8503855dca30a5b67c39feca463d0663666`.

The baseline fixture now resolves the parent of the latest commit that touches
`factory/roadmap/models.py` instead of `HEAD^`, because the salvage commit sits
above US1 and the latter expression selected the optimized US1 revision as the
reference. That selection caused the matched profile to compare `168` parses on
both sides; the correction restores true pre-US1 reference execution.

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

Focused correction check command:

```sh
uv run pytest -q tests/test_219_validator_parity.py
```

Output/exit: `4 passed in 143.30s (0:02:23)`, exit `0`.

Matched profile command:

```sh
uv run python -m scripts.ci_evidence.compare_validator --profile \
  --candidate-root "$PWD" \
  --reference-root /tmp/ergane-us2-diag/reference-actual \
  --candidate-specs-root /tmp/ergane-us2-diag/specs \
  --reference-specs-root /tmp/ergane-us2-diag/specs \
  --candidate-target-repo tests/fixtures/spec_validate/target-repo \
  --reference-target-repo tests/fixtures/spec_validate/target-repo \
  --repeats 3 \
  --output /tmp/ergane-us2-profile.json
```

Exit `0`. The matched compact workload enumerated 24 fixture members three
times per side (`inputs_match: true`, `locked_environment_matches: true`).
Median counts/times:

| side | raw reads | YAML parses | parse seconds | wall seconds |
| --- | ---: | ---: | ---: | ---: |
| reference | 984 | 720 | 0.6303222915157676 | 0.6954189650714397 |
| candidate | 984 | 168 | 0.5717877577990294 | 0.6399713158607483 |

Reference population variance was `0.0000003436526716903394` s² for parse
seconds and `0.0000011202548254618007` s² for wall seconds; candidate was
`0.000001855421007422037` s² and `0.000004024541089754689` s². `cProfile`
observed 24 `read_roadmap` calls and 24 `_check_frontmatter` calls per side.
This is bounded fixture evidence, not an overall-latency guarantee and not a
claim that any later percentage-based delivery target passed.

## Final gate

Command: `uv run pytest -q`.

Output/exit: `7472 passed, 58 skipped, 21 warnings in 823.18s (0:13:43)`,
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
a8d8b9c03b3643ad9b0af411d41efc75c9b3651724a935073a8c50a7a417681a  tests/test_219_validator_parity.py
675bdf4951bbf6139fae319fcff75748dbd2de7e7778ac20b9a4eb7b479db288  docs/ci/validator-qualification.md
```

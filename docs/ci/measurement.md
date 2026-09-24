# CI measurement protocol

`scripts/ci_evidence/profile_validator.py` is the US3 profile and baseline
report boundary.  It is read-only over the validator and writes only its
declared output.

## Profile

```sh
uv run python -m scripts.ci_evidence.profile_validator \
  --target "$PWD" \
  --specs-root "$PWD/specs" \
  --revision "$(git rev-parse HEAD)" \
  --repository bryantharpeorg/ergane \
  --workflow test.yml \
  --output "$PWD/.cache/profile"
```

The script enumerates every direct `specs/<dir>/spec.md` at each run and
profiles the complete set.  It does not sample the corpus or change validator
behavior.  `cProfile` records `_check_frontmatter` and `read_roadmap` counts
and cumulative time; independent monotonic counters record raw `Path.read_text`
cost and YAML parse cost.  The committed scenario-1 test profiles the actual
206-member corpus; it bounds that run at 600 seconds and observes the local
cost in its exact evidence.  A separately requested profile export still
requires an Operator-coordinated idle window.  Neither profile is a substitute
for hosted delivery observations.

The profile export binds explicit command, revision, repository/run identity,
environment identity, fresh corpus membership, outcome counts and SHA-256
source hashes.  Missing identity fields are named unavailable rather than
zero-filled.  The monotonic elapsed duration is not derived from log timestamp
gaps; timestamps are cross-process identity only.

The export records the source hashes of the corpus controls 089, 102 and 133
and every validator phase outcome, including skipped layers.  Running those
controls remains the preserved correctness authority; profiling itself does
not replace them.

## Baseline report

The `--report` mode reads frozen profile exports, a frozen selection manifest
and the US2 delivery report.  It reports sample counts, outcomes, median and
range, queue intervals, unknown intervals and one-time cost separately.  A
rollout comparison requires at least five authentic hosted observations whose
profile exports exactly match the selection and whose identity resolves in a
sealed delivery cohort.  Local fixtures and the 30--40 minute estimate are
never measured savings or a test guarantee.

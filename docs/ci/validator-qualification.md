# Validator qualification (219 US2)

## Independent parity

`scripts/ci_evidence/compare_validator.py` compares the pinned pre-US1 validator
with the candidate. The reference is detached from
`787ba8503855dca30a5b67c39feca463d0663666`; before a worktree is created the
driver proves the exact commit object exists (fetching only that revision from
the declared `origin` when needed) and that detached
`factory/roadmap/models.py` has SHA-256
`1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e`.

Each side runs in its own process and tree, with a fresh enumeration of the
corpus, a copied input overlay and target repository, and its own
`ERGANE_ROOT` findings store. The real library call and real `ergane spec
validate --json` renderer are driven for every member. The comparison covers
refusals, advisories, information, skipped layers, checked order, findings,
judge evidence, CLI JSON, plain stdout, stderr, and exit status. Paths are
normalized only to the declared corpus, target, runtime, and checkout roots;
report ordering and semantic fields are not reordered or erased.

```bash
uv run python scripts/ci_evidence/compare_validator.py \
  --candidate-root . \
  --target . \
  --specs-root specs \
  --work-dir "$PWD/.cache/219-parity" \
  --output /tmp/validator-parity.json
```

A nonzero exit and the `corpus:`, channel, `cli_`, or library/CLI reasons name
the drift. Negative controls deliberately flip a severity, remove a checked
layer, invent a finding, or remove a corpus member from one side; each must make
the comparison fail.

## Profiles

The profile mode reuses the 218 profiler and runs each side in its own process
and tree over the same corpus. It requires the same corpus inventory and source
digest, matching Python environment, and identical `uv.lock` hashes. It reports
raw-read and YAML-parse counts, the selected costs, and monotonic time
distributions (mean, median, range, variance, and standard deviation). It
supports only a claim that selected YAML parse work was reduced; it does not
claim the 30–40 minute delivery target.

```bash
uv run python scripts/ci_evidence/compare_validator.py \
  --mode profile \
  --candidate-root . \
  --target . \
  --specs-root specs \
  --work-dir "$PWD/.cache/219-profile" \
  --observations 3 \
  --output /tmp/validator-profiles.json
```

At least three matched observations are required. A profile with too few runs,
changed raw reads, no parse-count reduction, or no median parse-cost reduction is
held and exits nonzero rather than reported as a benefit.

## Serial qualification

Focused validator timing is never sufficient. `evaluate_qualification_evidence`
consumes a 218 serial packet (`ergane.ci-evidence.serial/1`) beside the focused
result. If the packet is incomplete, timed out, exited nonzero, or carries failed
or errored calls, optimization remains held and those earlier failures stay in
the evaluation. A terminal `complete` packet with exit code `0` is the only state
that does not hold the optimization. Full raw child output remains outside the
judged diff; its committed packet points to its hash.

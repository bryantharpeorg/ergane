# US1 implementation evidence

- Revision: `64acbad06396083491eeaa53bf3d3e28ecfdf879`.
- Scope: the actual dormant hosted workflow, provider-derived v2 manifest assembly, aggregated attribution, and executable negative controls. No hosted activation or release authority is claimed.

## Tool verification

Downloaded the official `actionlint_1.7.12_linux_arm64.tar.gz` from
`https://github.com/rhysd/actionlint/releases/tag/v1.7.12`. The disposable
archive is under the git-ignored `.cache/tooling/`; the same binary path is used
for both workflow-context checks:

- command: `sha256sum .cache/tooling/actionlint.tar.gz`
- output: `325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6  .cache/tooling/actionlint.tar.gz`
- command: `.cache/tooling/actionlint --version`
- output: `1.7.12`
- command: `.cache/tooling/actionlint -shellcheck= -pyflakes= .github/workflows/test.yml`
- result: exit `0`, no diagnostics.

## Executable controls

Focused command:

```bash
uv run pytest -q tests/test_227_hosted_shadow_execution.py tests/test_220_shadow_workflow.py tests/test_220_aggregate_evidence.py tests/test_220_partition_execution.py tests/test_185_required_ci_headroom.py
```

Result: `74 passed in 71.91s`

Complete declared gate:

```bash
uv run pytest -q
```

Result: `8077 passed, 58 skipped, 25 warnings in 1333.64s (0:22:13)`. The two
expected live tiers did not run because their server and credential
prerequisites were absent.

Exact output/hygiene preflight:

```bash
uv run ergane check output . --base-ref 64acbad06396083491eeaa53bf3d3e28ecfdf879 --write-scope worktree --diff-size-limit 98304 --json
```

Result: `passed=true`; `total_bytes=55037`; `hygiene_violations=[]`; the ceiling
was not raised. A final preflight is repeated immediately before return.
Final preflight result: `passed=true`; `hygiene_violations=[]`; the assembled
diff remained below `98304` bytes.

Positive controls:

- Execution uses the workflow-selected step documents and real shell rendering. It completes serial recording, fresh collection, one four-worker planner, all workers, and aggregation in disposable staging roots.
- The eight-node small suite is split into four nonempty module groups. Runner values retain their literal spaces: `Hosted Serial Runner 01`, `Hosted Collect Runner 03`, `Hosted Worker {0..3} Runner`, and `Hosted Aggregate Runner 02`.
- The recorder/worker argument reports show only `-q` (plus one assigned nodeid list for each worker). No runner fragment enters the pytest command.
- Each serial/worker packet records its declared run, attempt, checkout, job, and runner.
- The v2 manifest derives all four expected job/runner pairs from frozen current-attempt provider metadata; the aggregate job runner remains independent.
- Worker outcome projections equal the corresponding serial outcome subsets, and the aggregate payload reports `PASS` with the complete disjoint inventory.
- The scaled serial recorder with a `0.05`-second child deadline reports a real timeout, non-success, and incomplete sealed terminal evidence.

Negative controls:

- Provider metadata refuses an absent partition job, a duplicate job name, the wrong run attempt, the wrong head SHA, an unsuccessful job, and an empty runner.
- Mutating worker result and raw packet identity together cannot manufacture a match against the independent provider job runner or expected job id.
- Restoring the hosted serial child deadline to `1800` is rejected by the deadline policy.
- Seven reverse-placement mutations bind checkout or runner context at job-level `env` instead of its consuming step and are rejected.
- Existing aggregate, worker, serial, required CI headroom, triggers, locked setup, selection, opt-in, four-worker, phase-order, and failure controls continue to pass.

## Artifact hashes

```text
723826e91d55893f9144dfdacc6210eb9421dc00f1043b947185b39019adf1a0  .github/workflows/test.yml
176d1ea7b6abc4bbc6405113cadb46cde71d6d73c8c52f2caa73ba3891ea37a6  scripts/ci_evidence/aggregate.py
ce765affa0b8d4b19f7d2cb9ff0357221d1331e6d012085ed7071950e8c65368  scripts/ci_evidence/shadow_manifest.py
68dcce09f6e30e3cbd7110d079eacc9469de6594b6ba37fa5b05bb65fc745f24  tests/test_227_hosted_shadow_execution.py
3909516b2fe0dafeb9c247f7f36e3af3aad523aaf02973a04fbf600eab9258a5  tests/test_220_shadow_workflow.py
13dfd627f4dc07eeb54b0db190448d8dd0982da16a8248276a4e0e3d45849332  docs/ci/hosted-qualification.md
```

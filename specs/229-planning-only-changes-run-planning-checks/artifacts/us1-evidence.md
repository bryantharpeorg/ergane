# Spec 229 US1 implementation evidence

**Candidate**: uncommitted `us1` worktree on
`factory/229-planning-only-changes-run-planning-checks/us1`, assembled against
frozen base `6f964f0428776998f7b73c667eb6e6be0d275ca`.
Policy digest: `82c01bd4f1f3c6f1a8de84bdb4139decbeef10f7bb1a80b1c5ec9c8e97c9c73f`.
Limit: `98,304` bytes, declared by `ergane.yaml`.

## Exact commands and local observations

```text
# checksums.txt: 433028cf0ba3c42163ea1a668dedce30fcdbe84fe912b1a5e288c006eab8a4f5
# linux/arm64 tarball: 325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6
.cache/actionlint-1.7.12/actionlint --version
# => 1.7.12
.cache/actionlint-1.7.12/actionlint -shellcheck= -pyflakes= .github/workflows/test.yml
# => exit 0 before the gate and before return
```

```text
uv run pytest -q tests/test_229_planning_only_ci.py \
  tests/test_185_required_ci_headroom.py \
  tests/test_220_shadow_workflow.py tests/test_219_test_lanes.py
# => 98 passed in 77.70s
```

```text
.venv/bin/ergane check output . --base-ref 6f9644f0428776998f7b73c667eb6e6be0d275ca \
  --write-scope worktree --diff-size-limit 98304
# preflight before evidence: PASS; assembled worktree patch = 82,962 bytes
# immediate pre-return restart: PASS; assembled worktree patch = 86,527 bytes
```

```text
uv run pytest -q
# => 8,091 passed, 58 skipped, 25 warnings
# => 1,332.81s wall clock by pytest's reported total, including host contention
```

The local unfiltered run is the declared factory gate. Its totals are observed;
this is not a hosted qualification and contains no latency forecast or
avoided-time estimate. The required independent factory verification pipeline
runs again after return and produces the authoritative hosted verdict.

## Executable behavior observed

- All three raw event shapes select planning for a plan-only diff. Positive
  evidence records the tested tree, event, base, candidate, checkout, source,
  changed paths, four required checks and durations.
- PR source/head and tested merge identities remain distinct; source-head
  checkout refusal and native speculative-code membership both select full tests.
- Unknown/code/test/configuration/helper/governance paths, mixed sets, renames,
  deletions, symlinks and executable mode changes select the unchanged literal
  `uv run pytest -q` fallback and preserve both change paths.
- Malformed and stale raw events, missing/unavailable identity, dirty or
  untracked inputs select full tests with a recorded reason.
- The supported validator checks real small trios. `validate_spec`,
  `derive_workgraph`, landed fingerprint and corpus reconciliation are separate
  checks. Invalid trios, false landed identity, broken release hashes/counts/
  membership/edges/schedules fail planning validation without laundering.
- Rendered-workflow controls assert the exact four-step required surface,
  zero-fee checkout, route identity/command, event payload inputs, report
  target, 60-minute deadline, triggers, permissions and dormant shadow opt-ins.
  Missing, replaced, masked, skipped and source-confused routes fail closed.

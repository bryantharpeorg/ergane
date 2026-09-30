# US1 planning-only execution evidence

**Scope**: local validation only. This artifact makes no hosted-runtime or latency claim.

## Identities

- Frozen base: `c294f184d1616e8a2c7327176eb533bf403fa6ac`.
- Final implementation commit: `1216b908fce4a10ca68a93d9585d03db87d528f5`.
- Final implementation tree: `30dad257b593646d377574c30eae49e221284a95`.
- Router SHA-256: `649cf892333a5a82986f6c067a1fd383865adedefd79e43929a9923d13111d61`.
- Required workflow: `.github/workflows/test.yml`, job `test`, 60-minute deadline,
  locked `uv sync --locked`, full-history checkout, `contents: read` +
  `actions: write`, PR/mock-group/protected-push triggers, and dormant 220 shadow.
- Mandatory integrity command: `uv run pytest -q tests/test_229_planning_only_ci.py`.
- Rendered route command: `uv run python scripts/ci_evidence/planning_only.py --event-name
  github.event_name --event-file github.event_path --repo-root . --report
  planning-only-route.json`.

## Real-content checkpoint

Command: `uv run pytest -q tests/test_229_planning_only_ci.py`.

- Result: PASS, 41 tests, zero local failures. The full checkpoint was 46.99 s.
- Positive: the plan-plus-DAG fixture passed through rendered, real route processes for
  `pull_request`, `merge_group`, and `push`, with distinct PR source and tested merge
  commits.
- Negative: mixed non-planning, test/helper/configuration/unknown, rename, mode/symlink,
  and stale/dirty/empty identity cases selected bounded recorded full fallback (exit 5);
  planning deletion returned exit 2. The tests did not execute the real full suite for
  route choice.
- Planning-integrity negatives: unselected valid trio passed; missing plan, malformed
  trio, relevant deletion, stale reference hash, landed-story drift, dangling/cyclic
  edges, changed graph identity/edges, wrong hash/count/release counts, schedule
  omission/order/capacity, missing empty schedule projections refused independently.
- Failure-path evidence: every route exit now records candidate/tree identity, selected
  and actual check status, return status, and observed duration; unavailable identities
  are explicitly `unknown`/`unavailable`; supplied event names remain present.

## Workflow check

Command: `.ergane/cache/actionlint-v1.7.12-linux_arm64/actionlint -shellcheck= -pyflakes= .github/workflows/test.yml`.

- Result: PASS, zero output.
- Binary version: `1.7.12`, linux/arm64.
- Release checksum verified: `325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6`.

## Frozen preflight

Command: `PATH=$PWD/.venv/bin:$PATH ergane check output . --base-ref
c294f184d1616e8a2c7327176eb533bf403fa6ac --write-scope worktree
--diff-size-limit 98304`.

- Result: `PASS`.
- Assembled patch: 85736 bytes; limit 98304 bytes.

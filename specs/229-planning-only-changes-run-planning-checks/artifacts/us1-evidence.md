# US1 planning-only execution evidence

**Scope**: local validation only. The declared independent pipeline remains
mandatory and is outside this node. No hosted timing or avoided-time claim is
made.

## Identities

- Frozen base: `c294f184d1616e8a2c7327176eb533bf403fa6ac`.
- Implementation commit: `df8162a467112e9ee159056ae4660c902c3938aa`.
- Implementation tree: `2fbfa492d2eb582583ca7505a55b8f4a09580f6e`.
- Router SHA-256: `b2838048fc3b84b0843377c7c32211a3e32519bf736744711bba98ca6f339284`.
- Required workflow: `.github/workflows/test.yml`, job `test`, 60-minute
  deadline, full-history checkout, locked `uv sync --locked`, `contents: read` +
  `actions: write`, PR/merge-group/protected-push triggers, and dormant 220
  shadow jobs.
- Integrity command: `uv run pytest -q tests/test_229_planning_only_ci.py`.
- Rendered route command: `uv run python scripts/ci_evidence/planning_only.py
  --event-name github.event_name --event-file github.event_path --repo-root .
  --report planning-only-route.json`.

## Real-content checkpoint

Command: `uv run pytest -q tests/test_229_planning_only_ci.py`.

- Result: PASS, 43 tests, zero failures; exit `0` in `53.09s`.
- The plan-plus-DAG fixture passed rendered real route processes for
  `pull_request`, `merge_group`, and `push`; the PR source and tested merge
  commits remain distinct.
- Literal Git filenames containing backslashes preserved their filenames as
  complete unknown paths and selected the recorded full fallback.
- Mixed code/test/configuration/unknown, rename, mode/type, symlink, empty-diff,
  stale-checkout and dirty-input cases selected the recorded full fallback
  (`exit 5`); planning deletion refused with `exit 2`. Route tests did not execute
  the real full suite.
- Unselected valid content passed; missing plan/tasks, malformed complete
  content, deletion, stale reference hash, landed-story drift, dangling/cyclic
  edges, changed nodes/edges, wrong hashes/counts, schedule
  omission/order/capacity and missing projections refused independently.
- Every route exit records candidate/tree identity, event identity where known,
  selected checks and status, child returncode where applicable, observed
  duration, and explicit unavailable fields.

## Workflow check

Command: `.ergane/cache/actionlint-v1.7.12-linux_arm64 -shellcheck=
-pyflakes= .github/workflows/test.yml`.

- Result: PASS, zero output; exit `0`.
- Binary version: `1.7.12`, linux/arm64.
- Release checksum: `325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6`.

## Focused old/new controls

Command: `uv run pytest -q tests/test_229_planning_only_ci.py
tests/test_185_required_ci_headroom.py tests/test_220_shadow_workflow.py
tests/test_219_test_lanes.py`.

- Result: PASS, `131 passed, 1 warning in 125.64s (0:02:05)`; exit `0`.
- The warning was the existing legacy-manifest `factory.yaml` deprecation notice.

## Full gate

Command: `uv run pytest -q`.

- Result: PASS, `8124 passed, 58 skipped, 25 warnings in 1366.29s (0:22:46)`;
  exit `0`.
- The collected count was 8182. Skips were the existing live-tier
  environment-required controls. Full log: `/tmp/ergane-full-suite-recovery.log`.

## Frozen preflight

Command: `PATH=$PWD/.venv/bin:$PATH ergane check output . --base-ref
c294f184d1616e8a2c7327176eb533bf403fa6ac --write-scope worktree
--diff-size-limit 98304`.

- Pre-full-gate result: PASS, `87666` bytes against `98304`.
- Post-full-gate result: PASS, `87666` bytes against `98304`; exit `0`.
- Evidence-included final result: PASS, `91723` bytes against `98304`; exit `0`.

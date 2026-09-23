# US5 scorer readiness evidence

## Commands and results

- Source revision: `283464e0c2154205146857f261a7cbe452ee312d`.
- First new-test result: `ImportError: cannot import name 'scorer_readiness'`; no scorer source existed.
- `uv run pytest tests/test_195_us5_scorer_boundary.py -q` → `11 passed, 1 warning in 0.86s`.
- Focused integration (`tests/test_195_us5_scorer_boundary.py`,
  `tests/test_195_us4_builder_boundary.py`, `tests/test_195_us7_activity_execution.py`,
  `tests/test_195_us8_executable_identity.py`, `tests/test_195_us9_deployment_identity.py`,
  `tests/test_declared_control_plane.py`, `tests/test_roadmap_activities_off_the_event_loop.py`,
  `tests/test_ergane_build.py`, `tests/test_subscription_judge_workflow.py`) →
  `113 passed, 5 warnings in 19.78s`.
- Candidate size: `git diff HEAD --no-ext-diff --no-color | wc -c` → `41675` bytes.
- Full handoff gate: `uv run pytest -q` → `7439 passed, 58 skipped, 21 warnings
  in 846.39s (0:14:06)`. The trailing Temporal connection retries are teardown
  noise from test-owned ephemeral servers; no test failed.
- Remaining prerequisite: the 194/199 pending-review policy must qualify and
  activate the real combined path. Strict scoring stays inactive; collection is
  guarded prospectively.

## Contract

`freeze_scoring_requirements` reads the graph-declared target manifest and
standards once, never cwd. Both direct and roadmap dispatch freeze the same
versioned payload. The workflow carries `node_id` and frozen policy only on new
`scorer-readiness-boundary` histories; absent requirements retain legacy calls
and replay.

`run_judge` guards immediately before either backend. It persists a judge-scope
receipt bound to invocation, delivery, node, candidate, criteria, route,
backend, model, reasoning, and actual worker boot identity. A refusal returns
`JudgeOutcome.UNAVAILABLE` with `readiness_unavailable=true`, writes a distinct
`readiness_unavailable` journal row, makes no provider call, and leaves route or
credential ownership unchanged. A malformed payload raises non-retryable
`SCORER_READINESS_CONTRACT`.

Negative and boundary controls cover both backend identities, stale builder
receipt isolation, legacy behavior/replay, typed unavailable consumption as
pending by an explicit fake 194 consumer, route-owner retention, duplicate
deliveries, and malformed input. The existing subscription workflow regression
remains the real cancellation/reap proof. US5 adds no retry, fallback, readback,
CLI, documentation, or review-timer ownership.

# US1 local-validation evidence

## Identity

- Frozen base: `d4c8555a37e483adc6989e8a83f87be8c9b69ea5`.
- Router: `62fb3486f279970b423e250cf1c633196584ab40afc11ef8a00d0feffb52916d`.
- Workflow: `27caebdd2cd8d6c6211862ff6aaa4744a08051ba62cbc66ef822bd764b854dcb`.
- New controls: `28717950a52072e893b4fa26f441ca28adf90e3722ea04daae2f8b2ab98184b6`.

## Checkpoint before unfiltered regression

- Ran `.cache/actionlint/actionlint -shellcheck= -pyflakes= .github/workflows/test.yml`. The actionlint binary was checksum-verified as release 1.7.12. The command had no findings.
- Ran `uv run pytest -q tests/test_229_planning_only_ci.py`. Result: 37 passed in 42.47 seconds. This exercised real disposable histories through the rendered workflow command for pull-request source/base, synthetic tested merge, native merge-group and protected push identities. The valid real release declaration selected planning checks; source and tested checkout confusion selected full tests.
- Independently refused incomplete, dirty, stale and zero identities; mixed and unknown paths; tests/helpers/configuration changes; renames, deletions, symlinks and mode changes; source-head substitution; planning deletion; stale reference hash; changed landed identity; dangling or cyclic dependencies; wrong derived nodes/edges; wrong scenario/task/aggregate counts; bad trio hashes; and bad local/global schedule membership, ordering or capacity. A fallback child recorded literal `uv run pytest -q` and propagated its controlled failure.
- The supported validator's advisory and skipped-semantic-review channels remained separate; semantic judgment stayed unavailable rather than being reported approved.

## Focused controls

- Ran `uv run pytest -q tests/test_229_planning_only_ci.py tests/test_185_required_ci_headroom.py tests/test_220_shadow_workflow.py tests/test_219_test_lanes.py`. Result: 125 passed, 1 warning, in 109.79 seconds. The old compatible policy controls, timeout, triggers, permissions, locked setup, shadow opt-in graph and separate 219 selector contract passed.

## Preflight and qualification boundary

- Ran the exact frozen-base factory check with `--base-ref d4c8555a37e483adc6989e8a83f87be8c9b69ea5 --write-scope worktree --diff-size-limit 98304`. Result: `output: PASS`, 77,972 bytes used against the 98,304-byte limit.
- This is local validation, not hosted qualification. It contains no forecast or speedup claim. The unchanged full factory gate and independent hosted pipeline are separate; local results do not grant release authority.

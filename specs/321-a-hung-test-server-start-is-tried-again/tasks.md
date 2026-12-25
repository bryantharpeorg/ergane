# Tasks: A hung test server start is tried again

One story. Its development command is in `plan.md`, in the Refinement Record. Do not run
`ergane`, `temporal`, `claude` or `codex` at any point (plan trap 13). The story ends at its
development command, and the factory runs the declared gates after you stop.

## Phase 1: User Story 1 - A server start that hangs is stopped and tried again

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] Write the failing tests first in `tests/test_time_skipping_start_retries.py`, named after their scenarios and run for both starts (plan traps 6 to 12, 14 and 15). Run the new tests (`-k us1`) on the unchanged `tests/conftest.py` with `ERGANE_TEST_PHASE_LIMIT_S=5` and `--tb=line`, and paste only the summary and the ids of the failing tests into `specs/321-a-hung-test-server-start-is-tried-again/artifacts/us1-evidence.md`. Say which new tests already pass there: scenario 7 must.
- [ ] T002 [US1-S1] [US1-S2] [US1-S3] [US1-S7] [US1-S8] (FR-001, FR-002, FR-005, FR-007) In `tests/conftest.py`, add the limit, give each try of `_retrying_start` that limit, and raise the last failure as `plan.md` says (plan traps 1, 4 and 6).
- [ ] T003 [US1-S4] [US1-S5] [US1-S6] [US1-S9] (FR-003, FR-004, FR-006) In the same function, end the processes and delete the unfinished downloads of a try that ends without an environment (plan traps 1, 2, 3, 5 and 15).
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] [US1-S7] [US1-S8] [US1-S9] Bring the docstrings up to date, then run the development command. Paste the `pytest -q` summary and `git status --short` into `specs/321-a-hung-test-server-start-is-tried-again/artifacts/us1-evidence.md`, keeping the file to about 2 KB. Then stop.

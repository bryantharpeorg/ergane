# Tasks: a required CI gate has release headroom

## User Story 1 - The protected full-suite job tolerates measured runner variance

- [ ] T001 [US1-S1] Add a failing regression that parses the repository's real
  `.github/workflows/test.yml` and requires job `test` to declare a 60-minute
  whole-job deadline.
- [ ] T002 [US1-S2] Extend the same real-workflow regression to preserve the
  `test` workflow/job identity, `ubuntu-latest`, pull-request, merge-group and
  buildout/main push triggers, checkout/setup steps, `uv sync --locked` and
  exact `uv run pytest -q` command.
- [ ] T003 [US1-S3] Add controlled 30-minute and omitted-deadline copies and
  prove the policy refuses both without a wall-clock wait.
- [ ] T004 [US1-S1] Change only `.github/workflows/test.yml` job `test`'s
  `timeout-minutes` from 30 to 60; do not edit any other workflow or command.
- [ ] T005 [US1-S4] Run the focused 185, release-path and init-wiring controls,
  then the exact complete `uv run pytest -q` suite; require exit code 0 and a
  complete summary with a bounded `FAILED`/`ERROR` scan.

## Node Verification

- [ ] The spec validator reports zero findings, skipped criteria and warnings.
- [ ] The diff contains only the required-test workflow timeout and its focused
  regression tests.
- [ ] The unchanged complete suite finishes successfully on the exact
  candidate before the node returns.

## Post-Return Operator Qualification

- [ ] T006 After the node returns and the factory opens its pull request,
  preserve the exact candidate through the normal pull-request head and native
  merge-group `test` checks; record both successful run identities and confirm
  both completed within 60 minutes before qualifying the landing or
  dispatching dependents. T006 is not part of US1's implementer slice and is
  not scored by the pre-PR judge.

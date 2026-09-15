# Plan: a required CI gate has release headroom

## Implementation map

- `.github/workflows/test.yml:1-20` — preserve the required workflow's name,
  triggers, job id, runner and every step; change only job `test`'s
  `timeout-minutes` from 30 to 60.
- `tests/test_185_required_ci_headroom.py` — add focused policy coverage that
  parses the real checked-in workflow, proves its exact protected surface and
  exercises 30-minute and omitted-deadline negative controls without waiting
  for either deadline.
- `tests/test_release_path.py:327` — `test_release_path_builds_validates_and_stops_without_pypi_credentials` and
  `tests/test_ergane_init_wiring.py:417` — `test_wiring_writes_a_workflow_whose_jobs_are_the_gates` preserve the existing workflow
  trigger, merge-group and required-check controls. Reuse their YAML handling
  conventions where useful; do not replace or weaken them.
- `.github/workflows/test-release.yml` and `.github/workflows/release.yml` —
  explicit non-targets. Their manual/tag triggers and publication boundaries
  must remain byte-identical in this story.

## Test-first sequence

1. Add a failing regression that reads `.github/workflows/test.yml` from the
   repository root and asserts job `test` has a 60-minute whole-job deadline.
   It must fail against the current 30-minute declaration.
2. Extend the policy helper over the same real YAML and assert the exact job
   identity, runner, trigger coverage, setup steps and `uv run pytest -q`
   command. Exercise controlled copies with 30 minutes and no deadline and
   require both to fail immediately.
3. Change only `jobs.test.timeout-minutes` from 30 to 60.
4. Run the focused 185 tests plus existing release-path and init-wiring
   controls. Confirm the diff contains no other workflow or runtime change.
5. Run the unchanged `uv run pytest -q` suite and capture its complete summary,
   exit code and duration. Scan bounded output for `FAILED` and `ERROR` before
   treating completion as green.

## Traps and non-goals

1. **A timeout can hide an earlier failure.** Memory
   `4c38d1c7-47ec-497b-9ca9-a1d9189154b0` records the spec-159 trap. PR565's
   first merge-group tail was passing through 87 percent, but qualification
   still requires the final summary; do not infer the remaining tests passed.
2. **There are two deadline planes.** Spec 184 owns the factory's per-gate
   1800-second pin. GitHub owns this whole-job 60-minute ceiling. Do not change
   a factory default or claim one policy automatically configures the other.
3. **Do not buy time by weakening work.** Keep `uv run pytest -q` exact. No
   skip, xfail, selection, order, sharding, concurrency or cache shortcut is
   authorized.
4. **Test the real workflow.** PyYAML can parse unquoted `on` as boolean under
   YAML 1.1; follow the existing repository convention so a parser quirk does
   not produce a vacuous trigger assertion.
5. **A fast retry is not the fix.** PR565 may pass on a faster runner and land
   184, but the recorded 30-minute cancellation remains a release defect until
   this new policy itself passes head and native merge-group checks.
6. **No publication or container work.** Docker remains outside 0.6 and the
   manual/tag release workflows are untouched. This story does not dispatch,
   publish, change credentials or alter the merge queue.

## Independent qualification

After US1 lands, read the exact buildout commit without substituting a nearby
checkout. Confirm the diff is limited to `.github/workflows/test.yml` and the
focused regression, parse the landed workflow, and run the unchanged full
suite to a complete green summary. Require the candidate's exact head run and
native merge-group run both to have completed successfully before resolving
`release/the-required-merge-group-suite-has-no-runner-variance-headroom` or
dispatching specs 181 and 183.

This phase is owned by the operator after the node returns. Its run identities
must not appear in US1 acceptance scenarios, functional-requirement mappings or
story-tagged tasks: the factory has not opened a pull request when the judge
scores US1, so requiring those identities there creates an impossible cycle.

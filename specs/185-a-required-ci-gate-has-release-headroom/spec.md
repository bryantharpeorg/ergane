---
state: landed
# Source-attested 2026-09-15: US1 165417ad3cdb39a721f34d216ef89c021ed9e98e.
depends_on_landed:
  - 184-a-declared-test-gate-has-release-headroom
fixes:
  - release/the-required-merge-group-suite-has-no-runner-variance-headroom
---

# Feature Specification: a required CI gate has release headroom

**Created**: 2026-09-13

## Why this repair exists

Spec 184 raises the factory's repository-owned full-test deadline from 900 to
1800 seconds. GitHub's independently declared required `test` job still has a
30-minute whole-job ceiling. PR565 proved that these are separate deadline
planes: its candidate passed the agent full suite in 708.91 seconds, the
factory gate and judge, and its pull-request head suite, but the native
merge-group run was cancelled by GitHub at the 30-minute job boundary while
pytest was still making passing progress at 87 percent.

The merge-group SHA and PR candidate have the same Git tree, so this was not a
merge-only source difference. A faster retry may pass, but that would not give
the required landing gate reliable runner-variance headroom. The protected
merge-group check is the gate that tests the speculative landing, and a release
cannot depend on drawing a fast hosted runner.

The timeout lesson from specs 159 and 184 remains a trap: a cancelled or timed
out suite is not a pass. Qualification must inspect bounded output for earlier
failures and require the complete pytest summary and exit code 0. The first
PR565 merge-group tail contained continuous `PASSED` output through 87 percent,
but this spec does not claim that its unexecuted final 13 percent passed.

## User Scenarios & Testing

### User Story 1 - The protected full-suite job tolerates measured runner variance (Priority: P1)

As the release operator, I can rely on the required pull-request and
merge-group test job to run the unchanged full repository suite with enough
whole-job headroom for observed hosted-runner variance, without weakening the
tests or changing how the merge queue protects the buildout branch.

**Independent Test**: Parse the repository's real
`.github/workflows/test.yml`, prove job `test` keeps its exact triggers, setup
steps and `uv run pytest -q` command while declaring a 60-minute job ceiling,
and prove a controlled copy restored to 30 minutes fails the policy check. Run
the unchanged complete suite and require its final pytest summary and exit code
0. Protected pull-request and merge-group execution is qualified separately by
the operator after the node returns and the factory opens the pull request; it
is not evidence this pre-PR story or its judge can produce.

**Acceptance Scenarios**:

1. **Given** the checked-in required-test workflow, **When** its real YAML is
   parsed, **Then** job `test` declares `timeout-minutes: 60`, runs on
   `ubuntu-latest`, and still executes exactly `uv sync --locked` followed by
   `uv run pytest -q`.
2. **Given** the required landing triggers, **When** the workflow is inspected,
   **Then** `pull_request`, `merge_group`, and pushes to `ergane-buildout` and
   `main` remain covered, with the check/job identity still `test`.
3. **Given** a controlled workflow copy whose job deadline is reduced to 30
   minutes or omitted, **When** the regression policy is applied, **Then** it
   refuses that copy rather than silently using a default.
4. **Given** the full repository suite, **When** it runs under the widened
   whole-job boundary, **Then** every existing test, skip, selection and
   ordering rule remains active and pytest reaches a complete green summary.
## Functional Requirements

- **FR-001**: `.github/workflows/test.yml` MUST declare
  `jobs.test.timeout-minutes: 60`.
- **FR-002**: The repair MUST preserve workflow name `test`, job id `test`,
  `ubuntu-latest`, the `pull_request`, `merge_group`, `ergane-buildout` and
  `main` triggers, and the existing checkout, uv setup and `uv sync --locked`
  steps.
- **FR-003**: The full-suite step MUST remain exactly `uv run pytest -q`; the
  implementation MUST NOT omit, select, skip, xfail, reorder, shard or
  parallelize tests to obtain a shorter result.
- **FR-004**: A committed regression MUST read the repository's real workflow,
  prove FR-001 through FR-003, and include controlled 30-minute and missing
  deadline negative cases. A fixture containing only `60` is insufficient.
- **FR-005**: The implementation MUST be limited to the required-test workflow
  policy and its regression tests. It MUST NOT change factory Python, the
  manifest's 1800-second gate pin, generic defaults, other GitHub workflows,
  dependencies, package behavior or release identity.
- **FR-006**: The repair MUST NOT change agents, personas, models, routes,
  attempt budgets, credentials, Docker/container scope, the paused roadmap,
  publication permissions or merge-queue rules.

## Post-Return Operator Qualification

These checks are mandatory release evidence but are deliberately outside US1's
acceptance scenarios, functional-requirement mapping and implementer task
slice. They can exist only after the agent returns and the factory creates the
pull request, so the pre-PR judge must not require or score them.

1. Run the unchanged complete suite on the exact landed candidate and retain
   its complete green summary and exit code 0.
2. Require the exact candidate's pull-request head `test` run and native
   speculative merge-group `test` run both to complete successfully within the
   widened 60-minute whole-job boundary before treating the repair as landed
   and qualified.
3. A missing run, a timed-out or cancelled run, or a successful retry of
   pre-repair PR565 is insufficient and does not authorize downstream dispatch.

## Scope Boundaries

- This story repairs only the whole-job deadline of the required `test`
  workflow. It does not change `.github/workflows/test-release.yml`,
  `.github/workflows/release.yml`, any release trigger or any publication job.
- It does not repair or absorb the implementation scope of specs 180 through
  184. Specs 181 and 183 take a fresh dispatch only after this story lands.
- A PR565 retry remains on the normal protected queue and may land spec 184; it
  neither resolves this finding nor authorizes a manual merge.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
```

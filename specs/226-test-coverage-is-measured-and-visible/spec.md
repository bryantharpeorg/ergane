---
state: draft
depends_on_landed: []
---

# Test coverage is measured and visible

**Planning status: TBD. Release assignment: TBD.**

The Operator requested a documented coverage plan on 2026-09-28. This trio
records that plan; it does not authorize implementation, new dependencies,
service enrollment, workflow activation, dispatch or a repository visibility
change. The existing `draft` state represents TBD intent. No release or
roadmap selection is amended by this document.

## Problem and intended result

Ergane has a large test suite but no measured code-coverage percentage in the
inspected configuration. At source revision
`617984f86d6b5e139f5641c3e9bc97c669a9936b`, the test workflow runs plain pytest,
the development dependencies contain no coverage collector, and the README
has no coverage badge. The successful September 27 build
[36357281482](https://github.com/bryantharpeorg/ergane/actions/runs/36357281482)
collected 8,032 tests and spent 24 minutes 56 seconds in its test step. Those
are dated observations, not a coverage percentage or a continuing size claim.

The intended result is reproducible line and branch coverage for production
Python, useful test metrics in GitHub Actions, file-level reports, and an
updating README coverage badge. Measurement works while the repository is
private and after it becomes public; publication is not a prerequisite.

## Scope and boundaries

Measure executable production Python in `factory/`, including files never
imported by tests. Tests, fixtures and third-party packages are outside the
source denominator. Measure Python subprocesses that exercise the candidate's
production code; explicitly report any unsupported execution boundary. Coverage
shows execution, not whether assertions prove correct behavior.

Full-suite push runs provide the authoritative branch baseline. PR and native
merge-group runs retain their actual test selection, including any selection
policy later accepted from specs 219-221. A partial selection is useful evidence
but cannot replace the full-suite branch baseline. Live-tier skips, deselections,
failures and incomplete reports remain visible.

Use pytest-cov/coverage.py for collection and GitHub Actions for local-to-CI
reporting. Codecov is the proposed history, changed-code reporting and numeric
badge service, subject to the open dependency/service decision. GitHub's native
workflow badge reports test status; it does not supply a coverage percentage.

Initial rollout is report-only: no invented baseline, arbitrary minimum,
required Codecov status, new test selection, extra parallel pool, automatic
coverage-raising test campaign, or production factory behavior change. A later
review may set minimum and changed-code coverage policies from measured data.

## User Scenarios & Testing

### User Story 1 - Measure production code with a reproducible report (Priority: P1)

As a contributor, I can run the suite once and see how much production code it
exercised, which paths it missed, and what the run actually tested.

**Independent Test**: Run a disposable Python package through the real collector
with independently calculated line and branch counts, an untouched module, and
a function invoked only in a Python subprocess. Check the emitted reports and
actual process exit; do not infer expected values from the reporting helper.

**Acceptance Scenarios**:

1. **Given** measured source containing exercised lines, an unvisited branch and a never-imported module, **When** the coverage command runs, **Then** line and branch counts and percentages are separately correct, the untouched module remains in the denominator, and test and dependency code are excluded.
2. **Given** candidate code reached only through a Python subprocess, **When** the same command runs with the supported subprocess configuration, **Then** that execution appears in the candidate's report, unrelated fixture repositories do not enter the denominator, and any unsupported boundary is named.
3. **Given** one completed test invocation, **When** its results are exported, **Then** terminal, XML, JSON, HTML and JUnit outputs agree on their declared metrics and carry source revision, tool/configuration identity, selection, outcome and live-tier limitations without rerunning the suite for each format.
4. **Given** a failing test, collection error, interrupted run or absent measurement, **When** reports are produced where possible, **Then** the original unsuccessful exit remains unsuccessful, incompleteness is explicit, and no fabricated zero or complete-baseline claim is emitted.

### User Story 2 - Read coverage and test results in GitHub Actions (Priority: P1)

As an Operator, I can inspect coverage, test outcomes and missing evidence from
one workflow summary and download the corresponding file-level report.

**Independent Test**: Exercise the summary renderer with literal reports and the
workflow contract with success, test failure, collection failure and missing
artifact controls. Preserve the native required-check identity and triggers.

**Acceptance Scenarios**:

1. **Given** a successful full-suite run, **When** its reporting steps finish, **Then** the Actions summary shows separate line and branch percentages, passed/failed/error/skipped/xfail/xpass and deselected counts, duration, source identity and links to retained machine-readable and HTML reports.
2. **Given** a selected PR or merge-group run or a run with unavailable live tiers, **When** its summary is rendered, **Then** the actual selection and limitations remain explicit and the run cannot masquerade as the full-suite branch baseline.
3. **Given** a test failure or incomplete reporting step, **When** normal failure cleanup can run, **Then** available diagnostics are retained, the test failure stays authoritative, missing coverage is named, and no successful baseline publication occurs; cancellation without finalization makes no report-completeness claim.
4. **Given** the existing required test check and a measured instrumentation comparison, **When** CI integration is reviewed, **Then** PR, native merge-group and both declared push triggers, the protected test-check identity and 60-minute deadline survive, the suite is not duplicated just to emit reports, and added elapsed time and runner cost are recorded without claiming an unmeasured improvement.

### User Story 3 - Combine parallel coverage without losing execution scope (Priority: P1)

As an Operator, I can trust a combined report from the accepted partitioned CI
path to describe exactly one candidate, run attempt and declared selection.

**Independent Test**: Combine real raw coverage data from disposable partitions
with overlapping execution and unequal source sizes; compare against a matched
serial control. Remove or alter a partition to prove completeness and identity
checks rather than averaging reported percentages.

**Acceptance Scenarios**:

1. **Given** all expected successful partitions for the same candidate, attempt, collection and coverage configuration, **When** raw coverage data is combined, **Then** unioned execution yields the serial control's counts without percentage averaging or duplicate line counting.
2. **Given** a missing, failed, cancelled, mismatched or prior-attempt partition, **When** aggregation runs, **Then** a named incomplete result prevents authoritative publication and cannot replace the independent test-execution verdict.
3. **Given** routine or targeted test selection and distinct PR and merge-group candidates, **When** coverage is aggregated, **Then** selection provenance and the tested checkout identity remain distinct, source paths normalize only to the same candidate, and the full-suite baseline stays separate.
4. **Given** the accepted serial/partition execution contract at implementation time, **When** coverage is integrated, **Then** existing completion seals, worker limits and failure checks remain authoritative and collection adds neither a second scheduler nor nested execution parallelism.

### User Story 4 - Show current coverage in the README (Priority: P2)

As a repository reader, I can see test status and measured coverage, then follow
the coverage badge to the matching report and history.

**Independent Test**: Exercise upload selection and badge-link generation using
literal push/PR/merge-group identities, successful and incomplete reports, and
service failures. Prove the actual service and rendered badge on a separately
authorized hosted run before claiming the integration is operational.

**Acceptance Scenarios**:

1. **Given** the approved reporting service and a successful full-suite branch report, **When** the report is published, **Then** the README has separate test-status and numeric coverage badges with explicit branch and metric meaning and a link to the corresponding detailed report.
2. **Given** an older successful report, a missing baseline or a newer incomplete run, **When** the badge and linked report are read, **Then** report provenance identifies the last measured commit/run, unavailable coverage is not a made-up percentage, and an old result is not represented as measurement of the newer candidate.
3. **Given** either private or public repository visibility, **When** the approved upload and badge access configuration is used, **Then** coverage reporting works without requiring a visibility change and upload credentials never appear in source, README URLs, logs or downloadable reports.
4. **Given** an unavailable service, unsupported event or absent upload credentials, **When** the optional publication step runs, **Then** GitHub reports remain available, the publication outcome is explicit, and the initial rollout introduces neither a new required check nor a coverage-percentage gate.

## Functional Requirements

- **FR-001**: The source denominator MUST include all executable production Python under `factory/`, including unimported files, and MUST NOT include tests, fixtures or third-party dependencies.
- **FR-002**: Reports MUST distinguish executed/total lines from executed/total branches and MUST NOT relabel a combined tool percentage as line-only or branch-only coverage; undefined ratios MUST remain unavailable.
- **FR-003**: Collection MUST account for supported Python subprocess execution against the candidate and name any unsupported boundaries without importing unrelated source into the result.
- **FR-004**: One invocation MUST produce consistent terminal, XML, JSON, HTML and JUnit evidence with revision, configuration, selection, outcome and completeness provenance, preserving unsuccessful process exits.
- **FR-005**: Actions summaries MUST show coverage, test outcomes, deselection, duration, live-tier limitations and accessible report artifacts; missing readings MUST remain explicit.
- **FR-006**: Authoritative branch baselines MUST come only from complete successful full-suite branch runs; selected, failed, interrupted, PR and merge-group measurements MUST retain their own scope and identity.
- **FR-007**: CI integration MUST preserve the required `test` context, native merge-group verification, declared PR/push events, existing deadlines and outcome authority, and MUST measure added runtime/cost without a duplicate report-only test pass.
- **FR-008**: Reporting MUST retain available failure diagnostics without turning a failed test invocation into success or a missing report into complete evidence.
- **FR-009**: Parallel aggregation MUST combine raw coverage data only after validating every expected partition's candidate, run/attempt, selection, outcome and tool/configuration identity; it MUST NOT average percentages.
- **FR-010**: Missing or inconsistent partitions MUST prevent authoritative publication, and coverage MUST NOT replace the accepted complete-execution checks or add nested parallel execution.
- **FR-011**: The README MUST distinguish test status from a measured numeric coverage badge and bind each displayed coverage result to its branch, metric and report provenance.
- **FR-012**: Service integration MUST support the chosen private/public access model, keep upload credentials out of published artifacts, and make unavailable publication explicit while retaining GitHub-native reports.
- **FR-013**: Initial measurement and service reporting MUST remain report-only; coverage thresholds and required service checks MUST await a separately reviewed policy based on measured evidence.
- **FR-014**: Implementation MUST reconcile with the then-accepted 219-221 CI topology and existing workflow-contract tests rather than assuming planned APIs have landed or editing immutable historical stories.

## Work Graph

The four proposed stories are deliberately ordered because CI/report ownership
is shared. Cross-spec landing prerequisites remain a refinement TBD.

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-005, FR-006, FR-007, FR-008, FR-013, FR-014]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-006, FR-009, FR-010, FR-014]
US4:
  depends_on: []
  depends_on_merged: [US3]
  implements: [FR-006, FR-011, FR-012, FR-013]
```

## TBD before readiness

- ERGANE-TODO: Assign a release and implementation scope; documenting this plan does not admit it to an existing release or dispatch it.
- ERGANE-TODO: Approve and pin development dependencies and any new actions; decide Codecov enrollment/access under constitution Principle III. GitHub-native measurement remains independently useful.
- ERGANE-TODO: Reconcile accepted 219-221 source and workflow ownership, choose the integration baseline and cross-spec landing prerequisites, and complete a whole-trio Refinement Record with concrete preserved/replacement tests before readiness.

Numeric coverage thresholds are deliberately deferred until a stable measured
baseline exists. That later policy decision is outside this report-only spec.

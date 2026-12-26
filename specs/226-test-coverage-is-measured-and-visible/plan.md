# Plan: Test coverage is measured and visible

**TBD draft.** Reviewed against repository source
`617984f86d6b5e139f5641c3e9bc97c669a9936b` on 2026-09-28. All implementation
paths and commands below describe future work. This change writes only this
specification trio; it creates no measurement or operational authorization.

## Current evidence and reuse

| Surface | Verified behavior and consequence |
| --- | --- |
| `pyproject.toml` | The dev group declares pytest and pytest-asyncio; pytest options contain verbosity/duration reporting, with no coverage configuration. Add an approved collector as a dev dependency, not a runtime requirement. |
| `ergane.yaml` | The declared test gate is `uv run pytest -q`; the landing branch is `ergane-buildout`. Keep coverage opt-in for this rollout instead of adding instrumentation to every factory attempt. |
| `.github/workflows/test.yml` | One required `test` job runs on PR, merge_group and pushes to ergane-buildout/main, with a 60-minute deadline. |
| `tests/test_185_required_ci_headroom.py` | The effective `_protected_workflow_surface` asserts the entire current step list; a duplicate earlier definition also exists. Integration must reconcile the assertions under an accepted decision while retaining trigger, identity, deadline and failure controls. |
| `tests/conftest.py` | `pytest_terminal_summary` reports unexercised live tiers. Preserve that reporting and do not turn missing external credentials into an invented live test result. |
| `scripts/ci_evidence/record_serial.py` and `scripts/ci_evidence/pytest_record.py` | Existing 218 evidence distinguishes process exit and phase evidence. Inspect those contracts for reuse; coverage is an additional artifact, never a completion seal. |
| Specs 219, 220 and 221 | Test-lane selection, partition execution and protected activation already have owners. Their plans are integration context, not proof every proposed interface is present. |
| `README.md` | No current test/coverage badges. Numeric coverage must come from generated evidence rather than a hand-edited number. |

The run linked in spec.md supplies the dated test count and duration. No report
exists from which to recover a baseline percentage. Keep that reading unknown
until an instrumented suite actually completes.

## Measurement contract

Recommend compatible pinned pytest-cov and coverage.py releases supporting the
chosen Python versions and subprocess tracing. Version/API selection and
approval remain TBD; do not add them while this spec is draft. Put branch and
source settings in the repository's coverage configuration and explicit coverage
flags on the measurement invocation. Avoid globally injecting coverage flags
into nested pytest commands or changing the ordinary manifest gate.

Measure all production Python in the source tree, with missed files included.
Derive line and branch ratios separately from their counters; coverage tools may
also emit a combined percentage, which must be labeled if retained. Treat a zero
denominator as unavailable, not fabricated zero or 100 percent. Audit exclusions
instead of broadly omitting CLI, workflow or error-handling modules to raise the
number. If shipped Python outside the current package needs measurement later,
expand the declared denominator explicitly and record the policy change.

Use one invocation to export `reports/coverage.xml`, `reports/coverage.json`,
`reports/htmlcov/` and `reports/junit.xml`. Preserve raw coverage data when
aggregation is required and ignore generated reports/data in Git. A proposed
local command, after dependency/configuration approval, is:

```bash
uv run pytest -q --cov=factory --cov-branch \
  --cov-report=term-missing:skip-covered \
  --cov-report=xml:reports/coverage.xml \
  --cov-report=json:reports/coverage.json \
  --cov-report=html:reports/htmlcov \
  --junitxml=reports/junit.xml
```

This command alone is not proof of subprocess coverage. Resolve the supported
coverage subprocess mechanism for the pinned releases, propagate absolute
configuration/data locations where child working directories change, isolate
writers, and prove a child-only function appears in the combined data. Inspect
nested pytest, separate interpreters, process termination and Temporal workflow
execution boundaries. A child with its own source copy must match the candidate
before any path normalization; never count fixture packages as production.

Pair coverage with run identity: repository, checked-out commit/tree, source PR
head where distinct, event, branch/base, workflow run and attempt, Python and
collector versions, coverage configuration digest, collection/selection identity,
started/completed times, process outcome and completeness. Show live-tier skips
and policy deselections. Recover counts from real result evidence; JUnit alone
does not necessarily encode deselected tests or collection failures. Reuse
existing compatible evidence where possible and add only the missing report
fields rather than introducing another execution ledger.

## US1: local measurement and artifacts

Own dependency/configuration changes in `pyproject.toml`, `uv.lock` and
`.gitignore`; add the local reporting instructions in `docs/ci/coverage.md`.
Put any small normalization/export helper in `scripts/ci_evidence/coverage_report.py`.
Proposed new controls live in `tests/test_226_coverage_collection.py`.

The disposable fixture must include an untouched source module, a missed branch,
a child-only execution, unrelated fixture source, failing tests and collection
errors. Compare literal independently computed counters across reports. Preserve
process exit even when the reporting helper fails; distinguish execution failure
from report unavailability. Keep the source denominator and unsupported boundary
notes visible. Store bounded authentic evidence in
`specs/226-test-coverage-is-measured-and-visible/artifacts/us1-evidence.md`.

## US2: GitHub summaries and retained artifacts

Integrate the approved collector into the accepted serial test invocation,
keeping report generation in the same test pass. Render a compact Markdown table
to GitHub's step summary with separate line/branch counters and percentages,
test outcomes, errors, deselections, duration, selection and identity. Add
artifact download links and HTML viewing instructions. Proposed retention is
seven days, matching the existing partition qualification plan; record the
actual value in the summary. Reports contain source, so keep their access within
the repository's chosen access model.

Own `.github/workflows/test.yml`, the necessary narrow update to
`tests/test_185_required_ci_headroom.py`, the reporting helper/docs, and new
`tests/test_226_coverage_ci.py`. Reconcile the entire protected-surface assertion
rather than deleting it to permit arbitrary workflow changes. New actions require
the approval/pinning decision already listed as TBD. No workflow rerun just to
emit another format, blanket continue-on-error on tests, or privileged execution
of contributor code for reporting.

Use failure-aware summary/artifact steps that preserve pytest's result and name
absent reports. Killed jobs can lack final output; label that absence, never claim
cleanup always succeeded. Begin with a hosted full-suite baseline and a matched
uninstrumented run on the same source/runner/selection. Record added elapsed time
and recurring runner cost, including failures; choose any later performance limit
from those measurements. Do not silently increase deadlines or narrow selection.
Store compact evidence in
`specs/226-test-coverage-is-measured-and-visible/artifacts/us2-evidence.md`.

## US3: partition aggregation and selection provenance

Add `scripts/ci_evidence/coverage_combine.py` and
`tests/test_226_coverage_aggregation.py`, using the accepted 220/221 worker and
collector contracts after the integration TBD is resolved. Own the necessary
ordered workflow/report-doc edits. If those execution surfaces are still absent,
refine the schedule or split the future story before dispatch; do not implement
the parallel CI platform inside this coverage story.

Each expected worker emits raw coverage data plus the bound run/attempt/source,
configuration and selection identity. Validate the expected partition inventory,
independent outcomes and evidence identity before combining. Restrict input to
this attempt's artifacts, normalize only same-source paths, union executed lines
and arcs with coverage.py, then generate the same report formats as serial runs.
Do not sum overlapping execution or average per-partition percentages. Reject
configuration/version mismatches instead of silently mixing their denominators.

Serial full-suite pushes remain the branch baseline. Routine/targeted PR and
merge-group coverage use distinct labels and service flags; their selected test
sets do not reduce the production-source denominator. Missing/failed/cancelled
partitions may supply partial diagnostics but cannot update the authoritative
baseline. Existing partition completion and required-check outcomes stay separate
from coverage publication. Retain the accepted worker limit and avoid nested
parallel pools. Evidence belongs in
`specs/226-test-coverage-is-measured-and-visible/artifacts/us3-evidence.md`.

## US4: service history and README badges

Recommend Codecov for history, changed-code reports and the numeric badge, using
the same generated report. Its enrollment, upload authentication, supported merge
queue events, private-repository access and reviewed action version are unresolved
service decisions. Collection and GitHub summaries must work before enrollment.

Own the ordered workflow integration, proposed `codecov.yml`, `README.md`, report
docs and new `tests/test_226_coverage_publication.py`. Keep GitHub's native test
badge separate from Codecov's numeric metric. Use an explicit branch initially
bound to `ergane-buildout`; a later default/landing branch change updates that
binding deliberately. Confirm what the service percentage means and document any
difference from the separately calculated line/branch percentages. A badge may
cache the last successful report; its link must expose commit/run provenance.

Upload complete baseline and selected-run reports under distinct scope labels;
never let a selected or failed run overwrite the full-suite branch baseline.
Disable required service status checks and percentage thresholds initially. A
service outage or absent credentials must report publication unavailability while
retaining GitHub reports and the independent test conclusion. Keep upload secrets
out of source and outputs; any private badge access mechanism must be the service's
intended read-only mechanism, never the upload credential. Verify badge rendering
and access again when repository visibility changes without making this spec
responsible for changing it. Evidence belongs in
`specs/226-test-coverage-is-measured-and-visible/artifacts/us4-evidence.md`.

## Named traps

- **Many tests are not measured coverage**: test count, collection completeness and source coverage are different readings; only collector counters establish percentages.
- **Imported-only measurement inflates the result**: an untouched module must remain in the denominator; verify it with a real fixture.
- **The displayed percentage may combine metrics**: retain separate line/branch counters and label the service's badge metric accurately.
- **Child execution can disappear**: pin the supported subprocess mechanism and prove child-only execution with changed working directories; an ordinary parent trace is insufficient.
- **Partial execution is not a branch baseline**: preserve source, selection, run/attempt and completeness identity from collection through badge publication.
- **Percentages do not compose**: combine raw execution data only after inventory validation; missing partitions and unequal sizes are negative controls.
- **A timeout can hide earlier failures**: the recalled 159 diagnosis showed assertion failures before timeout. Preserve both the failure details and the interruption/runtime evidence.
- **Workflow shape is already asserted**: reconcile the effective 185 contract and duplicate definition with accepted CI ownership; preserve negative controls and immutable landed spec history.
- **One extra full-suite run costs real time**: generate formats from one invocation and measure overhead against the same source and test selection.
- **Shared-host residue is not this run's residue**: use disposable directories and before/after identities where cleanup is tested; do not scan or clean unrelated shared paths.
- **Main is not automatically the landing baseline**: read the manifest and actual event, preserving distinct branch results and explicit badge targeting.
- **Green coverage is not behavioral proof**: preserve real CLI, gate, lifecycle and merge-group checks; reporting never substitutes for their outcomes.

## Validation and completion boundaries

This draft has four stories with explicit scenario tasks and merge ordering. Its
three sentinels intentionally prevent executable derivation. Before readiness,
resolve them together and add a real whole-trio Refinement Record identifying
accepted source, concrete assertions, preserved/replaced tests, owned writes and
cross-spec scheduling. A structural draft validation is not that readiness review.

During implementation, run the new story's focused controls plus the existing
serial evidence, live-tier reporting and protected workflow checks it touches.
Handoff remains the literal declared gate `uv run pytest -q`; independent
verification remains the actual PR and native merge-group pipeline. The sole
Operator qualifies hosted overhead, full-suite baseline, aggregation parity and
actual badge/report provenance on the returned source. None is established by a
fixture or an unexecuted command in this plan.

Completion requires an actual successful full-suite baseline with line and branch
percentages, working CI summaries/downloads, verified same-attempt aggregation,
and a correctly scoped updating badge. Report the real percentage then. Numeric
thresholds and changed-code gating remain a separate post-baseline policy decision.

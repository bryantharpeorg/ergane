# Tasks: Test coverage is measured and visible

All tasks are proposed and unchecked. Resolve the three spec.md TBDs and complete
whole-trio refinement before implementation. Documentation, dependency approval,
service enrollment, workflow activation and dispatch are separate boundaries.
Every story retains the declared gate and independent pipeline. Shared workflow
and report-document writes follow the explicit merged-story edges.

## Phase 1: User Story 1 - Measure production code with a reproducible report

- [ ] T001 [US1-S1] Add literal-count collection controls in `tests/test_226_coverage_collection.py` for measured source, a missed branch and a never-imported module; exclude test/dependency source and assert line, branch and undefined-ratio semantics independently.
- [ ] T002 [US1-S2] Extend `tests/test_226_coverage_collection.py` with child-only execution, changed child working directories and unrelated fixture source; prove the pinned subprocess mechanism includes only candidate code and reports unsupported boundaries.
- [ ] T003 [US1-S3] After approval, add compatible dev dependencies/configuration in `pyproject.toml` and `uv.lock`, generated-output rules in `.gitignore`, a narrow export helper if needed in `scripts/ci_evidence/coverage_report.py`, and the opt-in single-run command in `docs/ci/coverage.md`; compare terminal/XML/JSON/HTML/JUnit counters and identity in the collection controls.
- [ ] T004 [US1-S4] Prove failing-test, collection-error, interrupted-run and absent-data behavior in `tests/test_226_coverage_collection.py`; preserve real process failure and distinguish partial or unavailable evidence from a complete baseline.
- [ ] T005 [US1-S3] Run focused controls and the declared gate; record exact source, command, tool/configuration identity, literal expected/actual counters and outcomes in `specs/226-test-coverage-is-measured-and-visible/artifacts/us1-evidence.md` without committing bulky generated reports.

## Phase 2: User Story 2 - Read coverage and test results in GitHub Actions

- [ ] T006 [US2-S1] Add `tests/test_226_coverage_ci.py` with real-report rendering controls; implement the summary in `scripts/ci_evidence/coverage_report.py` and integrate same-invocation collection plus named artifacts into `.github/workflows/test.yml` under the accepted CI topology.
- [ ] T007 [US2-S2] Exercise selected PR, merge-group, full-suite push, live-tier skip and deselection evidence in `tests/test_226_coverage_ci.py`; render actual source/selection identity and baseline eligibility instead of inferring them from a green job.
- [ ] T008 [US2-S3] Add failure/missing-report/cancellation controls in `tests/test_226_coverage_ci.py` and the corresponding workflow reporting conditions; retain available diagnostics without masking pytest failure or manufacturing a complete baseline.
- [ ] T009 [US2-S4] Reconcile `tests/test_185_required_ci_headroom.py` with the approved reporting shape while preserving required check, event, deadline and negative controls; document matched-source instrumentation timing/cost and artifact retention in `docs/ci/coverage.md` without narrowing the suite or changing deadlines.
- [ ] T010 [US2-S4] Run focused controls and the declared gate; commit compact workflow-contract and report evidence to `specs/226-test-coverage-is-measured-and-visible/artifacts/us2-evidence.md`; actual hosted baseline and overhead qualification remain separately authorized Operator execution.

## Phase 3: User Story 3 - Combine parallel coverage without losing execution scope

- [ ] T011 [US3-S1] Add `tests/test_226_coverage_aggregation.py` with real overlapping raw coverage data and unequal partition source sizes; implement `scripts/ci_evidence/coverage_combine.py` using the accepted collector interfaces and independently compare unioned counters to a serial control.
- [ ] T012 [US3-S2] Add missing, failed, cancelled, wrong-candidate, wrong-configuration and stale-attempt partition controls in `tests/test_226_coverage_aggregation.py`; refuse authoritative publication on each named incompleteness while keeping diagnostic evidence and execution verdicts distinct.
- [ ] T013 [US3-S3] Preserve selection, event and speculative checkout identity through `scripts/ci_evidence/coverage_combine.py`; test same-candidate path normalization and prove selected runs cannot replace the full-suite branch baseline or shrink the production denominator.
- [ ] T014 [US3-S4] Wire the accepted partition artifact/collector contract into `.github/workflows/test.yml`, reconcile relevant assertions in `tests/test_226_coverage_ci.py` and `tests/test_185_required_ci_headroom.py`, and update `docs/ci/coverage.md`; retain completion seals, failure checks and worker limits without a new parallel pool.
- [ ] T015 [US3-S1] Run focused controls and the declared gate; write bounded serial/combined counter equality, negative-control outcomes and exact source evidence to `specs/226-test-coverage-is-measured-and-visible/artifacts/us3-evidence.md`.

## Phase 4: User Story 4 - Show current coverage in the README

- [ ] T016 [US4-S1] After service approval, add `tests/test_226_coverage_publication.py` and reviewed report-only service configuration in `codecov.yml`; integrate scoped upload in `.github/workflows/test.yml` and separate test-status/coverage badges in `README.md`, preserving any affected workflow assertions in `tests/test_185_required_ci_headroom.py`.
- [ ] T017 [US4-S2] Test successful full-suite, selected, old, failed and absent-baseline upload decisions in `tests/test_226_coverage_publication.py`; document badge metric, explicit branch, cache/last-report semantics and report provenance in `docs/ci/coverage.md`.
- [ ] T018 [US4-S3] Prove upload credential exclusion and private/public access configuration in `tests/test_226_coverage_publication.py`; document supported authentication and visibility-transition verification in `docs/ci/coverage.md` without enrolling a service or changing repository visibility through test execution.
- [ ] T019 [US4-S4] Exercise service outage, absent credentials and unsupported events in `tests/test_226_coverage_publication.py`; retain GitHub artifacts and explicit publication outcomes with no new required coverage check or percentage threshold.
- [ ] T020 [US4-S1] Run focused controls and the declared gate; record bounded source, upload-policy and badge-target evidence in `specs/226-test-coverage-is-measured-and-visible/artifacts/us4-evidence.md`; hosted service enrollment, real report upload and rendered-badge qualification remain Operator actions after approval.

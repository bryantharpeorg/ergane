# Tasks: Qualification evidence and accounting

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - A frozen comparison preserves identity, units and missing evidence

- [ ] T001 [US1-S1] Add failing identity/cutoff/immutable-successor cases in `tests/test_217_us1_metrics.py` with two targets, same local ids and changed source bytes.
- [ ] T002 [US1-S2] Add known-total reset/counter/cache/reasoning and clipped overlapping-interval cases, including unexplained decreases and missing window baselines.
- [ ] T003 [US1-S3] Cover duplicate/conflicting sources, independent integer id namespaces, zero outcomes, partial dimensions and subscription cost ambiguity.
- [ ] T004 [US1-S4] Cover absent/legacy stores, WAL consistency, bounded pages/time/bytes, unsafe references, secret exclusion and before/after schema/content equality.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement strict immutable types, bounded projections and accounting in new `factory/operator_qualification/__init__.py`, `factory/operator_qualification/models.py`, `factory/operator_qualification/readers.py` and `factory/operator_qualification/metrics.py`; reuse existing meanings without whole-store fetches or migrations.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run focused accounting tests and complete handoff gates; retain exact compact reports in `specs/217-qualification-inputs-and-accounting-freeze-their-evidence/artifacts/us1-accounting.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

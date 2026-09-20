# Tasks: Qualified operator provider eligibility

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - Availability proves the permitted route without changing credentials

- [ ] T001 [US1-S1] Add real adapter/common-policy tests in `tests/test_212_us1_eligibility.py` for explicit order, role, route/source/freshness and last-launch recheck.
- [ ] T002 [US1-S2] [US1-S3] Cover Console/API versus subscription, owner contention, missing/expired/unknown capability and qualified versus arbitrary quota/reset evidence.
- [ ] T003 [US1-S4] Snapshot protected profile/config identities and forbid model probes, login/logout/refresh/config writes and secret-bearing errors.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Implement `factory/operator/provider_models.py`, `factory/operator/provider_status.py`, common policy in `factory/controlplane/config.py`, status-only methods in both `factory/operator/providers/` native modules and195 readiness integration.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run focused eligibility/credential/config and full handoff gates; retain compact proof in `specs/212-operator-provider-eligibility-is-qualified-and-read-only/artifacts/us1-eligibility.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

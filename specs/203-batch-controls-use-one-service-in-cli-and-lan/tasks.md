# Tasks: CLI and LAN batch controls

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - CLI controls and packaged skills use the same batch owner

- [ ] T001 [US1-S1] [US1-S2] Add real parser/handler tests in `tests/test_203_us1_batch_cli.py`, covering exact commands, text/JSON history, read-only access, stale requests and accepted-versus-completed outcomes.
- [ ] T002 [US1-S3] [US1-S4] Add canonical skill/Claude compatibility and built wheel/rebuilt-sdist tests, proving no source-tree import or invented scheduling API.
- [ ] T003 [US1-S1] [US1-S2] Implement `factory/cli/nouns/batch.py` and the shared typed service in `factory/supervision/client.py`; preserve auto-discovery and existing commands.
- [ ] T004 [US1-S3] [US1-S4] Update `.agents/skills/away-mode/SKILL.md`, its packaged Claude compatibility entry, `factory/cli/skills.py` and `pyproject.toml` only as required for exact payload delivery; preserve 198's refinement skill.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Document controls/upgrade barriers in `docs/cli/batch.md` and `docs/operator-supervision.md`; update the manifest contract in `specs/002-verification-gating/contracts/factory-yaml.md` without changing the active manifest.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run CLI/package tests and all handoff gates; capture installed-command proof in `specs/203-batch-controls-use-one-service-in-cli-and-lan/artifacts/us1-cli.md`.

## Phase 2: User Story 2 - The ordinary LAN page uses the CLI's guarded controls

- [ ] T007 [US2-S1] [US2-S2] Add real local HTTP/server tests in `tests/test_203_us2_lan_controls.py` for readable status/history, the same service as CLI and two-browser repeated/stale mutations.
- [ ] T008 [US2-S3] Add authentication/actor, CSRF/origin/Host, body/concurrency/time bounds, escaping, read-only GET and unsupported reply tests with an effect fake that fails if called.
- [ ] T009 [US2-S4] Add bundled asset, installed command, server/browser restart and client-detach tests; no active batch is recreated from display state.
- [ ] T010 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Implement `factory/operator_web/server.py`, `factory/operator_web/__init__.py` and allowlisted assets under `factory/operator_web/static/`; call the shared batch service and existing guarded decision interface, without another authority store.
- [ ] T011 [US2-S1] [US2-S3] [US2-S4] Add serve/bootstrap configuration to `factory/cli/nouns/batch.py` and required payload declarations to `pyproject.toml`; document local/LAN TLS and authentication setup in `docs/operator-supervision.md`.
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run actual-listener/security/package tests and all handoff gates; capture bounded browser-width and HTTP proof in `specs/203-batch-controls-use-one-service-in-cli-and-lan/artifacts/us2-lan.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

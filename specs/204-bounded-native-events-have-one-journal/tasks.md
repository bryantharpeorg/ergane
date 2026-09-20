# Tasks: Event journal and native capture

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

Test first and complete the declared handoff gates for every story.
No live deployment or external account/service changes are authorized by tests.

## Phase 1: User Story 1 - A cursor reads bounded attributable events and visible gaps

- [ ] T001 [US1-S1] Add initially failing target/run/invocation identity and cursor ordering cases in `tests/test_204_us1_journal.py`.
- [ ] T002 [US1-S2] Add duplicate acknowledgement and conflicting-redelivery cases with byte-preservation assertions.
- [ ] T003 [US1-S3] Cover size/count/age bounds, full disk, stale cursors, source gaps, bounded pruning and safe redacted input errors.
- [ ] T004 [US1-S4] Add actual CLI read/status tests for absent/legacy stores, explicit runtime binding and built-wheel/rebuilt-sdist installation outside the checkout.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] Implement `factory/events/__init__.py`, `factory/events/models.py`, `factory/events/journal.py` and `factory/events/policy.py` with closed envelopes, idempotent writes, bounded reads and retention.
- [ ] T006 [US1-S3] [US1-S4] Add optional events policy to `factory/verify/factory_yaml.py` and `factory/verify/models.py`, explicit event-store binding to `factory/supervision/runtime_bindings.py`, and read-only `factory/cli/nouns/events.py` plus `docs/cli/events.md`; leave the active manifest unchanged.
- [ ] T007 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run focused journal/config/CLI and full handoff gates; retain compact proof in `specs/204-bounded-native-events-have-one-journal/artifacts/us1-journal.md`.

## Phase 2: User Story 2 - Codex turn and tool metadata arrives without whole-file polling

- [ ] T008 [US2-S1] Add actual Codex adapter integration with a disposable structured producer in `tests/test_204_us2_codex_capture.py`, preserving native identity without claiming process-control authority.
- [ ] T009 [US2-S2] Assert bounded new-byte reads, bounded partial/item state and terminal-once consumption as the source grows.
- [ ] T010 [US2-S3] [US2-S4] Cover truncation/rotation, malformed/oversized/unknown/duplicate records, source replacement, disabled capture and unavailable capability; verify heartbeat, cancellation, final evidence and salvage survive.
- [ ] T011 [US2-S1] [US2-S2] [US2-S3] Implement `factory/events/source_reader.py` and `factory/events/codex.py` with allowlisted bounded projections and explicit gap receipts.
- [ ] T012 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Integrate the owned observer task in `factory/workgraph/adapter.py` without changing the final-evidence decoder contract or adding a process owner; retain affected existing decoder/adapter tests.
- [ ] T013 [US2-S1] [US2-S2] [US2-S3] [US2-S4] Run focused adapter/evidence and full handoff gates; retain compact proof in `specs/204-bounded-native-events-have-one-journal/artifacts/us2-codex.md`.

## Phase 3: User Story 3 - Claude turn hooks provide bounded observation only

- [ ] T014 [US3-S1] Add actual home-seeding and fixed hook fixture cases in `tests/test_204_us3_claude_capture.py`, checking attribution and empty non-directive responses.
- [ ] T015 [US3-S2] Cover interruption, StopFailure, delayed transcript flush, cancelled hooks and missing native identity without claiming complete turn/background coverage.
- [ ] T016 [US3-S3] Add actual Linux sandbox/watchdog tests for concurrent hooks, oversized input, lock contention, forbidden writes/network, hung descendants, full spool and teardown containment.
- [ ] T017 [US3-S4] Add protected-content, personal-hook exclusion and attempted ephemeral-home commit cases; retain existing diff refusal.
- [ ] T018 [US3-S1] [US3-S2] [US3-S3] Implement fixed observer and parser in `factory/events/collector.py` and `factory/events/claude.py`, with bounded persistent source identity and gap accounting.
- [ ] T019 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Integrate owned-home seeding, restricted bwrap collector invocation and contained teardown in `factory/workgraph/adapter.py`; qualify exact capabilities and report unavailable versions.
- [ ] T020 [US3-S1] [US3-S2] [US3-S3] [US3-S4] Run focused sandbox/adapter/diff tests and full handoff gates; retain compact proof and later real-client matrix requirements in `specs/204-bounded-native-events-have-one-journal/artifacts/us3-claude.md`.

## Dependency and integration review

Use this spec's graph and exact declared prerequisite packages. Each task
remains assigned to one story. All common runtime-file writers are ordered
across packages; independent modules may run in parallel. The final activation
owner must prove its actual callers and registration, not just helper tests.

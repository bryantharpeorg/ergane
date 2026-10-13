# Tasks: The local gate uses the host it runs on

## Phase 1: User Story 1 - A story's local gate finishes in about a third of today's time

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] Write failing tests in `tests/test_253_local_gate_width.py`. Cover hosted-as-local weights; the `ERGANE_LOCAL_PROFILE` resolver (default `local-4`, each of `local-4`/`local-8`/`local-12`, unknown-name refusal, too-few-CPUs refusal); the resolved CPU budget; the exact supervisor bound in `consume`; local per-test splits for 219/237, and test_233 kept whole.
- [ ] T002 [US1-S2] Add `local-8` and `local-12` and the `ERGANE_LOCAL_PROFILE` resolver to `scripts/ci_evidence/execution_profiles.py`, and take width and CPU budget from the resolved profile in `scripts/ci_evidence/parallel_gate.py`. Update `tests/test_237_parallel_gate.py` and `tests/test_237_hosted_profiles.py` without weakening any refusal.
- [ ] T003 [US1-S1] Let `scripts/ci_evidence/timing_history.py` weight the local profile from the committed hosted observation when no local one matches, labelled as a fallback and never as a pass.
- [ ] T004 [US1-S3] Apply declared splits to the local profile in `scripts/ci_evidence/partition.py`, and replace 251's local-whole control in `tests/test_251_balanced_shards.py`.
- [ ] T005 [US1-S4] Run the candidate's `parallel_gate` with the unchanged command on the factory host from the worktree. Paste its supervisor record, total wall seconds and peak memory into `specs/253-the-local-gate-uses-the-host-it-runs-on/artifacts/us1-evidence.md`, together with the production local plan's predicted lanes.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Run the unchanged `declared_gates` and return for the unchanged pipeline, judge and protected landing.

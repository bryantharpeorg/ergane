# Tasks: The gate sees its host's profile

## Phase 1: User Story 1 - A gate runs at the width its host declared

- [ ] T001 [US1-S1] [US1-S3] [US1-S5] Write the failing controls first in `tests/test_259_gate_sees_host_profile.py`: scenario 1 through the `env-probe` worktree, scenario 3's `local_profile` gate with `local-12`, and scenario 5's whole-tuple pin. Run them on your unchanged base and paste the failing reading into `specs/259-the-gate-sees-its-hosts-profile/artifacts/us1-evidence.md`: the probe shows no `ERGANE_LOCAL_PROFILE`, and the gate resolves `local-4 4`.
- [ ] T002 [US1-S1] [US1-S5] Add `ERGANE_LOCAL_PROFILE` as the last entry of `SCRUBBED_ENV_ALLOWLIST` in `factory/verify/gates.py`, with the comment the plan requires. Change nothing else in `factory/`.
- [ ] T003 [US1-S2] [US1-S4] Add scenario 2, the nested-worktree gate through `BwrapGateExecutor` under the `BWRAP_PRESENT` skip guard, and scenario 4's `local-99` refusal plus the unset and exported-empty defaults, to `tests/test_259_gate_sees_host_profile.py`.
- [ ] T004 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Run the plan's development set: the new file plus `tests/test_gates.py`, `tests/test_us5_gates.py` and `tests/test_253_local_gate_width.py`, all unedited. All must pass, with the bwrap scenario passing on a host that has bwrap.
- [ ] T005 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] Paste the passing run into `specs/259-the-gate-sees-its-hosts-profile/artifacts/us1-evidence.md`, including the bwrap scenario's PASS or its named skip. Run the unchanged `declared_gates`, then return for the unchanged pipeline, judge and protected landing.

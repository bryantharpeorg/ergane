# Tasks: The 0.8.0 release has one declared identity

## Phase 1: User Story 1 - Every release surface says 0.8.0

- [ ] T001 [US1-S1] [US1-S2] [US1-S4] Move the release tests' target boundary, current-release literals and current-story docstrings to 0.8.0 in `tests/test_release_identity.py`, `tests/test_release_notes.py` and `tests/test_release_path.py`. Re-point the existing byte-identity check at `docs/releases/0.8.0.md` and this spec's approved artifact, and replace the 0.7.0 content pins with phrases from the approved 0.8.0 notes. Move the future-version fixture in `tests/test_087_us3_skills_status.py` to 0.9.0. Add, remove or rename no test. The release tests fail first.
- [ ] T002 [US1-S1] Declare 0.8.0 in `pyproject.toml` and refresh `uv.lock`.
- [ ] T003 [US1-S2] Copy the approved notes artifact to `docs/releases/0.8.0.md` and index it above v0.7.0 in `docs/releases/README.md`.
- [ ] T004 [US1-S3] Update the current-release statements in `README.md`, `docs/getting-started.md`, `docs/cli/README.md` and `docs/onramp.html`.
- [ ] T005 [US1-S4] Point `.github/workflows/release.yml` at `docs/releases/0.8.0.md`.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Build the wheel and sdist, install the wheel into a clean environment, and write `specs/260-the-0-8-0-release-has-one-declared-identity/artifacts/us1-evidence.md` with the versions, the `ergane --version` output, the notes `cmp` result and the focused test results. Run the unchanged `declared_gates` and return for the pipeline, judge and protected landing.

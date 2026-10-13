# Tasks: The 0.7.0 release has one declared identity

## Phase 1: User Story 1 - Every release surface says 0.7.0

- [ ] T001 [US1-S1] [US1-S2] [US1-S4] Move the release tests' target boundary and current-release literals to 0.7.0 in `tests/test_release_identity.py`, `tests/test_release_notes.py` and `tests/test_release_path.py`. Add the byte-identity check for `docs/releases/0.7.0.md`. They fail first.
- [ ] T002 [US1-S1] Declare 0.7.0 in `pyproject.toml` and refresh `uv.lock`.
- [ ] T003 [US1-S2] Copy the approved notes artifact to `docs/releases/0.7.0.md` and index it in `docs/releases/README.md`.
- [ ] T004 [US1-S3] Update the current-release statements in `README.md`, `docs/getting-started.md`, `docs/cli/README.md` and `docs/onramp.html`.
- [ ] T005 [US1-S4] Point `.github/workflows/release.yml` at `docs/releases/0.7.0.md`.
- [ ] T006 [US1-S1] [US1-S2] [US1-S3] [US1-S4] Build the wheel and sdist, install the wheel into a clean environment, and write `specs/254-the-0-7-0-release-has-one-declared-identity/artifacts/us1-evidence.md` with the versions, the `ergane --version` output, the notes `cmp` result and the focused test results. Run the unchanged `declared_gates` and return for the pipeline, judge and protected landing.

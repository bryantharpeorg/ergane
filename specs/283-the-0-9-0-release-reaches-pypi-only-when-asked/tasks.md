# Tasks: The 0.9.0 release reaches PyPI only when asked

One story. The development command is in `plan.md`, under the story's
Refinement Record entry. Do not run `ergane` at any point (plan trap 11). The
story ends at its development command, and the factory runs the declared gates
after you stop.

## Phase 1: User Story 1 - Every release surface says 0.9.0, and PyPI is reached only when asked

- [ ] T001 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] Write the failing tests first. Move the release tests' target boundary, current-release literals and current-story docstrings to 0.9.0 in `tests/test_release_identity.py`, `tests/test_release_notes.py` and `tests/test_release_path.py`, as the plan's US1 design lists them. Re-point the byte-identity check at `docs/releases/0.9.0.md` and this spec's approved artifact. Move the future-version fixture in `tests/test_087_us3_skills_status.py` to 0.10.0. Add the three tests the plan names at the end of `tests/test_release_path.py`. Rename no test (plan trap 5). Run the development command on your unchanged base, and paste the failures into `specs/283-the-0-9-0-release-reaches-pypi-only-when-asked/artifacts/us1-evidence.md`.
- [ ] T002 [US1-S1] Declare 0.9.0 in `pyproject.toml` and refresh `uv.lock` (plan trap 10).
- [ ] T003 [US1-S2] Copy the approved notes artifact to `docs/releases/0.9.0.md` with `cp`, and index it above v0.8.0 in `docs/releases/README.md`.
- [ ] T004 [US1-S3] Update the current-release statements in `README.md`, `docs/getting-started.md`, `docs/cli/README.md` and `docs/onramp.html`, and add the README's not-on-PyPI sentence word for word from the plan.
- [ ] T005 [US1-S4] [US1-S5] In `.github/workflows/release.yml`, gate the `Publish to PyPI` step on `PUBLISH_TO_PYPI`, update its comment and the header's FR-011 paragraph, and point the release at `docs/releases/0.9.0.md`. Change no other line (plan traps 6, 7 and 12).
- [ ] T006 [US1-S6] Add the `PUBLISH_TO_PYPI` check to the dry-run mirror in `tests/test_release_path.py`, after the credential check (plan traps 8 and 9).
- [ ] T007 [US1-S1] [US1-S2] [US1-S3] [US1-S4] [US1-S5] [US1-S6] Run the development command from the plan. Paste into the evidence the notes `cmp` result, the passing run with the three new tests by name, and `git diff --stat` (plan trap 13). Then stop. The factory runs the declared gates on your worktree.

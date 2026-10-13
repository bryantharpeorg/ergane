# Plan: The 0.7.0 release has one declared identity

## Reviewed source

Reviewed source: `fc4b05fb` on `ergane-buildout`. 175 (`the-0-6-0-release-has-one-declared-identity`) is the model: it set up these surfaces for 0.6.0, landed as #601–#603. Recheck by symbol at the assignment base, after 235 lands.

- `RELEASE_VERSION` (`tests/test_release_identity.py:30`)
- `tests/test_release_notes.py:89` — `test_public_bytes_have_no_private_or_unsupported_release_claims`
- `tests/test_release_notes.py:107` — `test_current_onboarding_examples_and_commands_are_reconciled`
- the `--notes-file` assertion on `publish-github-release` (`tests/test_release_path.py:599`)
- the GitHub release job's `--notes-file docs/releases/0.6.0.md` (`.github/workflows/release.yml:131`)

## US1 design

Change the declared version in `pyproject.toml` to 0.7.0, and refresh `uv.lock` with `uv lock`. Only the `ergane-cli` package version entry should change.

Copy the approved notes artifact to `docs/releases/0.7.0.md` with `cp`. Do not retype or reflow it. Add a `## v0.7.0` section above `## v0.6.0` in `docs/releases/README.md`.

Move each current-release statement to 0.7.0 in `README.md` (support boundary, notes link, container-guide line), `docs/getting-started.md` (the "In 0.6.0, a package-only installation…" sentence), `docs/cli/README.md` (the `ergane --version` example) and `docs/onramp.html` (the provenance line and the support-boundary paragraph). Keep the historical v0.5.0 on-ramp label.

In `.github/workflows/release.yml`, change only the `--notes-file` path.

In the three release tests, move the target boundary and every current-release string literal to 0.7.0. Add one check that `docs/releases/0.7.0.md` is byte-identical to the approved artifact.

**Writes**:
- `pyproject.toml`
- `uv.lock`
- `docs/releases/0.7.0.md`
- `docs/releases/README.md`
- `README.md`
- `docs/getting-started.md`
- `docs/cli/README.md`
- `docs/onramp.html`
- `.github/workflows/release.yml`
- `tests/test_release_identity.py`
- `tests/test_release_notes.py`
- `tests/test_release_path.py`
- `specs/254-the-0-7-0-release-has-one-declared-identity/artifacts/us1-evidence.md`

Additional paths require refinement. Do not edit the approved notes artifact.

**Development**: `uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected speculative merge.

## Named traps

- **The notes text is approved; don't edit it.** If a test needs different wording in the notes, stop and ask. Do not reword the notes to fit a test.
- **The public-bytes guard matches substrings.** It refuses `sk-` anywhere, and that substring hides inside ordinary words. The approved notes were checked against every forbidden string. Any new 0.7.0 prose you add to README or onramp must pass the same guard.
- **The CLI version example carries a commit.** `docs/cli/README.md` shows `ergane 0.6.0 (e23fb9c)`. Use the form the existing test accepts (`ergane 0.7.0 (`), not an invented SHA.
- **Do not touch release mechanics.** No tag, no publish, no `main` promotion, and no change to workflow triggers or targets beyond the notes path.
- **The evidence must be visible in the diff.** Paste the built artifacts' versions, the clean-install `ergane --version` output, the notes `cmp` result and the focused test results into the evidence file.

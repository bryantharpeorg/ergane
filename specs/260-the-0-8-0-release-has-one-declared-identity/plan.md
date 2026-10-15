# Plan: The 0.8.0 release has one declared identity

## Reviewed source

Reviewed source: `54eb58f5` on `ergane-buildout`. 254 (`the-0-7-0-release-has-one-declared-identity`) is the model: it moved these surfaces from 0.6.0 to 0.7.0 and landed as #836 (`7d50c132`). Recheck by symbol at the assignment base, after 225 and 258 land.

- `RELEASE_VERSION` (`tests/test_release_identity.py:30`)
- `tests/test_release_identity.py:127` — `test_wheel_builds_without_docker_context_exclusions`, whose docstring names "The 0.7.0 story"
- `tests/test_release_notes.py:22` — `test_release_note_index_lists_the_070_notes_before_060_history`
- `tests/test_release_notes.py:35` — `test_notes_summarize_the_verified_delta_and_upgrade_path`
- `tests/test_release_notes.py:80` — `test_support_boundary_is_explicit_and_deferral_is_named`
- `tests/test_release_notes.py:99` — `test_public_bytes_have_no_private_or_unsupported_release_claims`
- `tests/test_release_notes.py:118` — `test_current_onboarding_examples_and_commands_are_reconciled`
- `tests/test_release_path.py:519` — `test_matching_tag_rehearsal_denies_external_children_and_does_not_publish`, whose docstring names a v0.7.0 rehearsal
- `tests/test_release_path.py:599` — `test_github_release_job_is_post_package_and_uses_canonical_notes`, the `--notes-file` assertion
- `tests/test_087_us3_skills_status.py:241` — `test_newer_incompatible_manifest_is_explicitly_unsupported`, the "future package version" fixture
- the GitHub release job's `--notes-file docs/releases/0.7.0.md` (`.github/workflows/release.yml:151`)
- the declared version (`pyproject.toml:3`) and the `ergane-cli` lock entry (`uv.lock:42`)
- the release index's `## v0.7.0` section (`docs/releases/README.md:5`)
- the README support boundary and notes link (`README.md:120`) and its container-guide line (`README.md:136`)
- the getting-started package-only sentence (`docs/getting-started.md:189`)
- the CLI README `ergane --version` example (`docs/cli/README.md:33`)
- the onramp support-boundary provenance line (`docs/onramp.html:233`) and the demo paragraph's 0.7.0 sentence (`docs/onramp.html:249`)

`git grep -n "0\.7\.0" -- ':!specs' ':!docs/releases/0.7.0.md'` at the reviewed source finds the surfaces above, the module docstrings of `tests/test_release_identity.py` and `tests/test_release_notes.py` (which move with their modules), and two that stay: `docs/decisions.md`, an immutable log, and a history comment in `tests/test_237_complete_review_input.py`. Nothing else in the tree pins the current release.

## US1 design

Change the declared version in `pyproject.toml` to 0.8.0, and refresh `uv.lock` with `uv lock`. Only the `ergane-cli` package version entry should change.

Copy the approved notes artifact to `docs/releases/0.8.0.md` with `cp`. Do not retype or reflow it. Add a `## v0.8.0` section above `## v0.7.0` in `docs/releases/README.md`.

Move each current-release statement to 0.8.0 in `README.md` (support boundary, notes link, container-guide line), `docs/getting-started.md` (the "In 0.7.0, a package-only installation…" sentence), `docs/cli/README.md` (the `ergane --version` example) and `docs/onramp.html` (the provenance line and the support-boundary sentence in the demo paragraph). Keep the historical v0.5.0 on-ramp label.

In `.github/workflows/release.yml`, change only the `--notes-file` path.

In the three release tests, move the target boundary and every current-release string literal to 0.8.0, and the docstrings that name the current story or rehearsal. Point `RELEASE_NOTES` and `APPROVED_NOTES` in `tests/test_release_notes.py` at the 0.8.0 notes and this spec's artifact. The existing byte-identity test then checks the new pair. Replace the 0.7.0 content pins in `test_notes_summarize_the_verified_delta_and_upgrade_path` ("speed and stability", "eight hosted partitions", "Balanced shards" and the rest) with phrases that occur in the approved 0.8.0 notes, such as their bold item names and section headings.

In `tests/test_087_us3_skills_status.py`, move the schema-2 mismatch fixture's `package_version` and its matching `installed_version` assertion from 0.7.0 to 0.9.0. Its comment says it claims a future package version, and 0.7.0 is a past one once 0.8.0 is declared.

**Writes**:
- `pyproject.toml`
- `uv.lock`
- `docs/releases/0.8.0.md`
- `docs/releases/README.md`
- `README.md`
- `docs/getting-started.md`
- `docs/cli/README.md`
- `docs/onramp.html`
- `.github/workflows/release.yml`
- `tests/test_release_identity.py`
- `tests/test_release_notes.py`
- `tests/test_release_path.py`
- `tests/test_087_us3_skills_status.py`
- `specs/260-the-0-8-0-release-has-one-declared-identity/artifacts/us1-evidence.md`

Additional paths require refinement. Do not edit the approved notes artifact, `docs/releases/0.7.0.md` or `docs/releases/0.6.0.md`.

**Development**: `uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected speculative merge.

## Named traps

- **The notes text is approved; don't edit it.** If a test needs different wording in the notes, stop and ask. Do not reword the notes to fit a test. If the Operator later amends the notes, the artifact and `docs/releases/0.8.0.md` change together in one commit, as #839 did for 0.7.0.
- **The notes describe 225 and 258 as landed.** This story depends on both. If either changes scope before it lands, the notes need the Operator's re-approval before dispatch, not a reword by the builder.
- **The public-bytes guard matches substrings.** It refuses `sk-` anywhere, and that substring hides inside ordinary hyphenated words. It also refuses "supported container", which hides inside "unsupported container". The approved notes were checked against every forbidden string. Any new 0.8.0 prose you add to README or onramp must pass the same guard.
- **The CLI version example carries a placeholder.** `docs/cli/README.md` shows `ergane 0.7.0 (<git-revision>)`. Keep the placeholder and use the form the existing test accepts (`ergane 0.8.0 (`), not an invented SHA.
- **Don't add, remove or rename tests in the four modules without need.** Each module's hosted timing hint is keyed by a hash of its test node ids. A changed node set is planned at an unknown-module estimate until the hints are refreshed. Since #884, `tests/test_251_balanced_shards.py` flags an over-budget plan with a `HostedBudgetWarning` and no longer fails, but a renamed test still costs planning accuracy. The byte-identity check already exists; re-point it, don't add another.
- **Do not touch release mechanics.** No tag, no publish, no `main` promotion, and no change to workflow triggers or targets beyond the notes path.
- **The evidence must be visible in the diff.** Paste the built artifacts' versions, the clean-install `ergane --version` output, the notes `cmp` result and the focused test results into the evidence file.

# Plan: The 0.9.0 release reaches PyPI only when asked

## Reviewed source

Reviewed at `258260380b8314ce8989434fbcf0f288ccc845c6` on `ergane-buildout`
(#987, 282 US3). 282 US4 was still in the merge queue. It writes under
`operator/` and its own tests, and none of the files below. Recheck every
anchor by symbol at your assignment base; the line numbers are hints.

260 (`the-0-8-0-release-has-one-declared-identity`) is the model for the
version move. It moved these same surfaces from 0.7.0 to 0.8.0 and landed as
#891 (`a9e6e49d`). Since then, 277 US3 (#949) rewrote the wheel METADATA read in
`release.yml` and its dry-run mirror. Nothing else has touched the release path.

- the declared version (`pyproject.toml:3`) and the `ergane-cli` lock entry
  (`uv.lock:42`)
- the release index's `## v0.8.0` section (`docs/releases/README.md:5`)
- the README support boundary and notes link (`README.md:120`) and its
  container-guide line (`README.md:136`)
- the getting-started package-only sentence (`docs/getting-started.md:189`)
- the CLI README `ergane --version` example (`docs/cli/README.md:33`)
- the onramp provenance line (`docs/onramp.html:233`) and the demo paragraph's
  0.8.0 sentence (`docs/onramp.html:249`)
- the workflow's header comment, FR-011 paragraph (`.github/workflows/release.yml:7`)
- the `Publish to PyPI` step and its step-level `if:`
  (`.github/workflows/release.yml:133`)
- the `Create canonical-notes release` step's `gh release create` and its
  `--notes-file docs/releases/0.8.0.md` (`.github/workflows/release.yml:161`)
- `RELEASE_VERSION` (`tests/test_release_identity.py:30`), the module docstring
  (`tests/test_release_identity.py:1`), and the docstring of
  `test_wheel_builds_without_docker_context_exclusions`, which names "The 0.8.0
  story" (`tests/test_release_identity.py:127`)
- in `tests/test_release_notes.py`: the module docstring, `RELEASE_NOTES` and
  `APPROVED_NOTES` (`tests/test_release_notes.py:13`),
  `test_release_note_index_lists_the_070_notes_before_060_history` (`:22`),
  `test_notes_summarize_the_verified_delta_and_upgrade_path` (`:37`),
  `test_release_metadata_points_at_the_note_index` (`:58`),
  `test_changed_links_and_documented_commands_resolve` (`:66`),
  `test_support_boundary_is_explicit_and_deferral_is_named` (`:87`),
  `test_public_bytes_have_no_private_or_unsupported_release_claims` (`:106`) and
  `test_current_onboarding_examples_and_commands_are_reconciled` (`:125`)
- in `tests/test_release_path.py`: the dry-run mirror's publish gate, the
  comment `# Publish gate: only proceed if both tag and credential are present.`
  (`tests/test_release_path.py:270`) through `echo "PUBLISH: would publish
  $WHEEL"` (`:281`); `_run_release_workflow_dry_run` (`:119`), which copies
  `os.environ` and then applies `env`;
  `test_matching_tag_rehearsal_denies_external_children_and_does_not_publish`
  (`:649`), whose docstring names a v0.8.0 rehearsal; and
  `test_github_release_job_is_post_package_and_uses_canonical_notes` (`:721`)
- `test_newer_incompatible_manifest_is_explicitly_unsupported`
  (`tests/test_087_us3_skills_status.py:241`), the "future package version"
  fixture

`git grep -n "0\.8\.0" -- ':!specs' ':!docs/releases/0.8.0.md'` at the reviewed
source finds the surfaces above and one that stays: `docs/decisions.md`, an
immutable log. The `0.8.0` and `0.9.0` image references in
`tests/test_engine_upgrade.py`, and the `0.9.0` values in
`tests/test_057_us3_constitution_age.py` and the two `tests/test_205_*` memory
tests, are synthetic fixtures with their own meaning. They do not name the
current release, and they stay.

Other tests read `release.yml` too. `tests/test_219_test_lanes.py` pins its
triggers, the `required-check` permissions and gate, and both `needs` edges.
`tests/test_release_path.py` pins the job-level `if:` of `build-and-publish`
and `publish-github-release`, the step order, the only publishing action,
the release job's permissions, and a denylist of container and upload tokens.
None of these changes.

## Dispatch

One story. It writes the release workflow, its tests and the version surfaces,
and nothing under `factory/`. Dispatch it after 282 is marked landed, because
the approved notes describe 282 as landed (`depends_on_landed`). Build it on
whichever builder Bryan names. The development command builds the wheel and
sdist several times, once per dry run, and takes a few minutes.

## US1 design

### The version moves to 0.9.0

Change the declared version in `pyproject.toml` to 0.9.0, and refresh
`uv.lock` with `uv lock`. Only the `ergane-cli` package's version entry should
change.

Copy the approved notes artifact to `docs/releases/0.9.0.md` with `cp`. Do not
retype or reflow it. Add a `## v0.9.0` section, with `- [0.9.0](0.9.0.md)`,
above `## v0.8.0` in `docs/releases/README.md`.

Move each current-release statement to 0.9.0: in `README.md`, the support
boundary, the notes link and the container-guide line; in
`docs/getting-started.md`, the sentence "In 0.8.0, a package-only installation…";
in `docs/cli/README.md`, the `ergane --version` example; and in
`docs/onramp.html`, the provenance line and the support-boundary sentence in the
demo paragraph. Keep the historical v0.5.0 on-ramp label. Leave the README's and
getting-started's `uv tool install ergane-cli` lines as they are. In `README.md`,
directly after the line that ends with the
`[docs/releases/0.9.0.md](docs/releases/0.9.0.md).` link, add this sentence
as its own paragraph, word for word:

```markdown
0.9.0 is not published to PyPI, so `uv tool install ergane-cli` installs 0.8.0.
The 0.9.0 notes say how to install it from the release tag.
```

In the release tests, move the target boundary and every current-release string
literal to 0.9.0, along with the docstrings that name the current story or
rehearsal:

- `tests/test_release_identity.py`: `RELEASE_VERSION`, the module docstring and
  the "The 0.8.0 story" docstring.
- `tests/test_release_notes.py`: point `RELEASE_NOTES` at
  `docs/releases/0.9.0.md` and `APPROVED_NOTES` at this spec's
  `artifacts/release-notes-0.9.0.md`. The existing byte-identity test then checks
  the new pair.
  - The index test gains `## v0.9.0` and `[0.9.0](0.9.0.md)`, and its order
    assertion becomes v0.9.0 < v0.8.0 < v0.7.0 < v0.6.0. Keep its name (trap 5).
  - In `test_notes_summarize_the_verified_delta_and_upgrade_path`, replace the
    0.8.0 content pins with phrases from the approved 0.9.0 notes: `# Ergane
    0.9.0`, `from 0.8.0`, `## What changed since 0.8.0`, `## Install`,
    `## Release scope`, `## Known issues`, the two links, and the bold item
    names, for example `**PyPI publication is a switch.**`.
  - `test_release_metadata_points_at_the_note_index` expects 0.9.0.
  - `test_changed_links_and_documented_commands_resolve` expects exactly the
    notes' one command,
    `uv tool install --force "git+https://github.com/bryantharpeorg/ergane@v0.9.0"`.
  - The support-boundary, public-bytes and onboarding tests move to 0.9.0. The
    forbidden list names `ghcr.io/bryantharpeorg/ergane:0.9.0` and
    `releases/0.9.0/download/compose.yaml`. The onboarding test also asserts
    `"ergane 0.8.0 (" not in cli_readme`, and that the README, with its
    whitespace folded, contains `0.9.0 is not published to PyPI`.
- `tests/test_release_path.py`: the rehearsal docstring names v0.9.0, and the
  release-job test expects `--notes-file docs/releases/0.9.0.md`.

In `tests/test_087_us3_skills_status.py`, move the schema-2 mismatch fixture's
`package_version`, and its matching `installed_version` assertion, from 0.9.0
to 0.10.0. Its comment says it claims a future package version, and 0.9.0 is
the current one once this lands. The values are only echoed back, so nothing
compares them as strings.

### PyPI publication is a switch

In `.github/workflows/release.yml`, change the `Publish to PyPI` step's `if:`
to exactly:

```yaml
        if: github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v') && vars.PUBLISH_TO_PYPI == 'true'
```

Replace the step's two comment lines with:

```yaml
        # Gate: publish only from a tag push, and only when the repository
        # variable PUBLISH_TO_PYPI is exactly 'true' (D-096). Otherwise the tag
        # builds, validates and creates the GitHub release, and nothing reaches
        # PyPI. On a fork or a branch run this step is skipped.
```

Add one sentence to the header comment's FR-011 paragraph: "PyPI publication
is further switched by the repository variable PUBLISH_TO_PYPI (D-096): unless
it is exactly `true`, a version tag builds, validates and releases on GitHub
without uploading." Change nothing else in the `build-and-publish` job.

In the `publish-github-release` job, change only `--notes-file
docs/releases/0.8.0.md` to `--notes-file docs/releases/0.9.0.md`. Keep
`--verify-tag`.

There is no path to publish 0.9.0 itself to PyPI later, and none is wanted
(D-096). Re-running a tag's run is possible only within GitHub's 30-day window,
and the trigger admits only a tag push. A later PyPI publication takes the next
version number, with the variable set before its tag is pushed.

### The tests prove the switch

In the dry-run mirror in `tests/test_release_path.py`, change the publish-gate
comment to name all three conditions. After the `PYPI_TOKEN` check and before
`echo "PUBLISH: would publish $WHEEL"`, add:

```bash
if [ "${PUBLISH_TO_PYPI:-}" != "true" ]; then
    echo "STOP: PUBLISH_TO_PYPI is not true; PyPI publishing is switched off"
    exit 0
fi
```

Add three tests at the end of the module:

- `test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on`
  parses the workflow, finds the `build-and-publish` step named `Publish to
  PyPI`, and asserts its `if` equals the exact string above and its `uses` is
  still `pypa/gh-action-pypi-publish@release/v1`.
- `test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off` runs
  `_run_release_workflow_dry_run` with `GITHUB_REF_TAG` set to `v` plus the
  declared version, `PYPI_TOKEN` set to a placeholder, and `PUBLISH_TO_PYPI` set
  to `""`. It asserts exit 0, a `STOP:` line containing `PUBLISH_TO_PYPI`, and
  no `PUBLISH:`.
- `test_a_matching_tag_with_a_credential_publishes_once_pypi_is_switched_on`
  runs the same dry run with `PUBLISH_TO_PYPI` set to `true`, and asserts exit
  0 and `PUBLISH: would publish` in stdout.

### Writes

- `pyproject.toml`
- `uv.lock`
- `docs/releases/0.9.0.md`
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
- `specs/283-the-0-9-0-release-reaches-pypi-only-when-asked/artifacts/us1-evidence.md`

Any other path needs refinement first. Do not edit the approved notes artifact,
or `docs/releases/0.8.0.md`, `0.7.0.md` or `0.6.0.md`.

## Named traps

1. **The notes text is approved; don't edit it.** If a test needs different
   wording in the notes, stop and ask. Do not reword the notes to fit a test.
   If the Operator later amends the notes, the artifact and
   `docs/releases/0.9.0.md` change together in one commit, as #839 did for
   0.7.0.
2. **The notes describe 282 as landed.** This story depends on it. If 282
   changes scope before it lands, the notes need the Operator's re-approval
   before dispatch, not a reword by the builder.
3. **The public-bytes guard matches substrings.** It refuses `sk-` anywhere, and
   that substring hides inside ordinary hyphenated words. It also refuses
   "supported container", which hides inside "unsupported container". The
   approved notes were checked against every forbidden string. Any new 0.9.0
   prose you add to the README or the onramp must pass the same guard.
4. **The CLI version example carries a placeholder.** `docs/cli/README.md`
   shows `ergane 0.8.0 (<git-revision>)`. Keep the placeholder, in the form the
   existing test accepts (`ergane 0.9.0 (`), not an invented SHA.
5. **Rename no test, and add only the three this plan names.** A module's
   hosted timing hint is keyed by its test node ids. Since 277 US1, stale hints
   flag the shard balance with a warning instead of failing the gate, but a
   renamed test still costs planning accuracy. Do not refresh
   `scripts/ci_evidence/hosted-timings.json`; a refreshed timing file written by
   a builder is invented evidence.
6. **The switch is a step condition, not a job condition.** `tests/test_release_path.py`
   pins both job-level `if:` strings exactly, and `tests/test_219_test_lanes.py`
   pins the triggers and the `needs` edges. Change only the `Publish to PyPI`
   step's `if:`. Do not comment the step out, remove it, or move it. The
   order test requires it after validation, and the action list must stay
   exactly `pypa/gh-action-pypi-publish@release/v1`.
7. **No uploads, no assets.** The denylist test refuses `release upload` in the
   executable graph, and FR-004 forbids assets. The GitHub release carries the
   notes only. Do not add `gh release upload`, files after `gh release create`,
   or an artifact-upload action.
8. **The mirror's STOP line must not contain `PUBLISH:`.** Every
   no-publish test asserts `"PUBLISH:" not in result.stdout`. `PUBLISH_TO_PYPI`
   is safe, because it has no colon after `PUBLISH`.
9. **The mirror inherits the gate's environment.** `_run_release_workflow_dry_run`
   copies `os.environ` and then applies `env`. The switched-off test must set
   `PUBLISH_TO_PYPI` to `""` explicitly, not rely on its absence. Put the switch
   check after the credential check, so the existing no-credential and
   mismatched-tag tests keep stopping where they stop today.
10. **`uv lock` may need the index.** If it cannot resolve offline, change only
    the `version` line of the `ergane-cli` entry in `uv.lock` by hand. That is
    the only change `uv lock` makes for a version bump. Paste the `git diff
    uv.lock` into the evidence.
11. **You are not given the factory's CLI (D-081).** Do not run `ergane`,
    including the wheel you build. `tests/test_release_identity.py` reads the
    version banner in-process. Installing the wheel and running `ergane
    --version` is the Operator's release check after landing.
12. **Do not touch release mechanics.** No tag, no publish, no repository
    variable, and no `main` promotion. In `release.yml`, change only the lines
    this plan names.
13. **The judge sees only the diff (D-037).** Paste into the evidence the
    `cmp` result for the notes, the built artifacts' file names and versions
    from the identity test's run, and the development command's passing run,
    including the three new tests by name.

## Open questions for Bryan

None. Bryan approved the release notes on 2026-12-08 at 8:21 PM CT, at the
SHA-256 recorded in the spec's scope. Their install section tells readers to
install from the tag, because 0.9.0 is not on PyPI and stays off it. A later
PyPI publication takes the next version number.

## Refinement Record

```yaml
version: 1
reviewed_revision: 258260380b8314ce8989434fbcf0f288ccc845c6
stories:
  US1:
    tests:
    - path: tests/test_release_identity.py
      status: existing
      disposition: replace
      assertion: RELEASE_VERSION and the current-story docstrings move from 0.8.0 to 0.9.0; every metadata, artifact, installed-version and banner check is unchanged and now holds 0.9.0.
      decision: spec.md FR-001
    - path: tests/test_release_notes.py
      status: existing
      disposition: replace
      assertion: The notes pair points at docs/releases/0.9.0.md and this spec's approved artifact, the index lists v0.9.0 above v0.8.0, the content pins are phrases from the 0.9.0 notes, the documented command is exactly the notes' install command, the boundary, public-bytes and onboarding checks name 0.9.0, and the README says 0.9.0 is not published to PyPI; the byte-identity check, the link resolution and every forbidden private string are unchanged.
      decision: spec.md FR-002, FR-003 and FR-007; docs/decisions.md D-096
    - path: tests/test_release_path.py
      status: existing
      disposition: replace
      assertion: The release-job test expects the 0.9.0 notes; the dry-run mirror stops before publishing unless PUBLISH_TO_PYPI is true; three new tests pin the step-level if and prove both sides of the mirror's switch; the job-level conditions, step order, the only publishing action, the denylist, the trigger and the existing rehearsal tests are unchanged.
      decision: spec.md FR-004, FR-005 and FR-006; docs/decisions.md D-096
    - path: tests/test_087_us3_skills_status.py
      status: existing
      disposition: replace
      assertion: The schema-2 mismatch fixture claims 0.10.0, a future package version above the declared 0.9.0; the unsupported-manifest outcome is unchanged.
      decision: spec.md FR-001
    - path: tests/test_219_test_lanes.py
      status: existing
      disposition: preserve
      assertion: The release workflow's triggers, required-check gate and needs edges are unchanged.
      decision: spec.md FR-005
    preserved_behavior:
    - A tag whose version disagrees with pyproject.toml is still refused before any build or upload (FR-012 of the release path).
    - The release still gates on the tagged commit's green test check (D-073).
    - The 0.8.0, 0.7.0 and 0.6.0 notes are byte-for-byte unchanged.
    - No workflow other than release.yml and test-release.yml can publish, and test-release.yml is untouched.
    checks:
      development:
      - uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py tests/test_219_test_lanes.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. After landing and the main promotion: install the built wheel into a clean environment and read ergane --version; push v0.9.0 with PUBLISH_TO_PYPI unset and confirm the run skips the PyPI step and creates the GitHub release.'
    writes:
    - pyproject.toml
    - uv.lock
    - docs/releases/0.9.0.md
    - docs/releases/README.md
    - README.md
    - docs/getting-started.md
    - docs/cli/README.md
    - docs/onramp.html
    - .github/workflows/release.yml
    - tests/test_release_identity.py
    - tests/test_release_notes.py
    - tests/test_release_path.py
    - tests/test_087_us3_skills_status.py
    - specs/283-the-0-9-0-release-reaches-pypi-only-when-asked/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```

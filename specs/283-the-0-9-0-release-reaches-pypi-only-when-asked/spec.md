---
state: landed
depends_on_landed:
- 282-the-operator-acts-in-bounded-turns
---

# The 0.9.0 release reaches PyPI only when asked

## Scope and authority

On 2026-12-08 Bryan asked for an internal release: "I want to cut a release to
whatever the next version should be but not publish it to pypi". He suggested
commenting out the release workflow's PyPI step. The Operator proposed a switch
instead, because `tests/test_release_path.py` requires that step, and Bryan
asked for this draft ("Yes, draft it"). D-096 records the decision.

This story does two things:

1. **The declared release identity moves from 0.8.0 to 0.9.0**, the way 254 did
   for 0.7.0 and 260 for 0.8.0. The release notes text is
   `specs/283-the-0-9-0-release-reaches-pypi-only-when-asked/artifacts/release-notes-0.9.0.md`.
   Bryan approved it on 2026-12-08 at 8:21 PM CT ("Approve the notes"), at
   SHA-256 `d81e192c399b6af2d15af242cbadf70f00aa198bcbfd1c556576b31777fbaa25`.
   The story copies the approved bytes. It does not write or reword them.
2. **PyPI publication becomes opt-in.** The release workflow's `Publish to
   PyPI` step runs only when the repository variable `PUBLISH_TO_PYPI` is
   `true`. Without it, a version tag still passes the required `test` check
   (D-073), builds and validates the package, and creates the GitHub release,
   and nothing reaches PyPI. 0.9.0 itself stays internal. A later PyPI
   publication takes the next version number, with the variable set before its
   tag is pushed.

A switch rather than a one-off is deliberate. Internal releases may recur, and
a hand-made GitHub release would skip the required check and the wheel
validation.

The story does not tag, publish, set the variable, or promote `main`. Each of
those remains a separate Operator action.

## User Scenarios & Testing

### User Story 1 - Every release surface says 0.9.0, and PyPI is reached only when asked (Priority: P1)

As an Operator cutting 0.9.0, the package, the CLI, the notes, the onboarding
pages and the release workflow all name the same version. Tagging `v0.9.0`
builds, validates and releases on GitHub what was reviewed, and publishes to
PyPI only when the repository says to.

**Independent Test**: Run `tests/test_release_identity.py`, which builds the
wheel and sdist from the story head, reads their metadata and reads the CLI's
version banner in-process. Compare `docs/releases/0.9.0.md` byte for byte with
the approved notes artifact. Run `tests/test_release_notes.py`,
`tests/test_release_path.py` and `tests/test_087_us3_skills_status.py`.
Installing the wheel into a clean environment and running `ergane --version`
is the Operator's release check after landing, not the builder's, because a
builder does not run the CLI (D-081).

**Acceptance Scenarios**:

1. **Given** the story head, **When** the wheel and sdist are built, **Then**
   both artifacts declare version 0.9.0, and the CLI's version banner begins
   `ergane 0.9.0 `.
2. **Given** the approved notes artifact, **When** `docs/releases/0.9.0.md` is
   read, **Then** it is byte-identical to the artifact, and
   `docs/releases/README.md` indexes v0.9.0 above v0.8.0. The 0.8.0, 0.7.0 and
   0.6.0 notes are unchanged.
3. **Given** the onboarding pages (`README.md`, `docs/getting-started.md`,
   `docs/cli/README.md`, `docs/onramp.html`), **When** they are read, **Then**
   each current-release statement names 0.9.0. The Docker/container support
   boundary is stated for 0.9.0, the canonical notes link points at
   `docs/releases/0.9.0.md`, and the historical v0.5.0 record stays labelled as
   history. The README says that 0.9.0 is not published to PyPI and that its
   notes say how to install it.
4. **Given** `.github/workflows/release.yml`, **When** the GitHub release job is
   read, **Then** it releases with `--notes-file docs/releases/0.9.0.md` and
   `--verify-tag`, and uploads no assets.
5. **Given** `.github/workflows/release.yml`, **When** the `Publish to PyPI`
   step is read, **Then** its `if:` is exactly `github.event_name == 'push' &&
   startsWith(github.ref, 'refs/tags/v') && vars.PUBLISH_TO_PYPI == 'true'`.
   The step still follows the validation step and still uses
   `pypa/gh-action-pypi-publish@release/v1`. The triggers, the job-level
   conditions, the permissions and every other step are unchanged.
6. **Given** the release path's dry-run mirror, **When** it runs with a
   matching tag and a credential but without `PUBLISH_TO_PYPI=true`, **Then**
   it stops with a `STOP:` line that names `PUBLISH_TO_PYPI` and prints no
   `PUBLISH:` line. **When** it runs with the same tag, the credential and
   `PUBLISH_TO_PYPI=true`, **Then** it reaches its `PUBLISH:` line.

## Functional Requirements

- **FR-001**: `pyproject.toml` and `uv.lock` MUST declare `ergane-cli` 0.9.0.
  The release-identity tests MUST move their target boundary to 0.9.0 and keep
  every existing metadata, artifact and installed-version check. The
  skills-status mismatch fixture that claims a future package version MUST
  claim 0.10.0.
- **FR-002**: `docs/releases/0.9.0.md` MUST be a byte-identical copy of the
  approved notes artifact, and the release index MUST list it above v0.8.0. The
  0.8.0, 0.7.0 and 0.6.0 notes MUST NOT change.
- **FR-003**: The README, getting-started, CLI README and onramp current-release
  statements MUST name 0.9.0, including the Docker/container support boundary.
  The README MUST say that 0.9.0 is not published to PyPI, and point at its
  notes for the install.
- **FR-004**: The GitHub release job MUST release the 0.9.0 notes file with
  `--verify-tag`. It MUST NOT upload assets.
- **FR-005**: The `Publish to PyPI` step MUST run only when the repository
  variable `PUBLISH_TO_PYPI` is exactly `true`, through the step-level `if:` in
  Acceptance Scenario 5. The workflow's header comment MUST say so. No trigger,
  job-level condition, permission or other step changes.
- **FR-006**: The dry-run mirror in `tests/test_release_path.py` MUST gate its
  publish line on `PUBLISH_TO_PYPI=true`, after its credential check, and the
  tests MUST prove both sides of that gate. A test MUST pin the step-level
  `if:` of the parsed workflow.
- **FR-007**: The public-bytes guard in `tests/test_release_notes.py` MUST keep
  refusing private paths, credential-like prefixes and unsupported container
  claims, now for 0.9.0. The documented-commands check MUST expect exactly the
  approved notes' install command.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007]
  consumes: {}
```

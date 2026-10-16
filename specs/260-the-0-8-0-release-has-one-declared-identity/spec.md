---
state: landed
depends_on_landed:
- 225-independent-diff-and-judge-budgets
- 258-a-node-ejected-from-the-merge-queue-is-noticed
---

# The 0.8.0 release has one declared identity

## Scope and authority

Drafted on 2026-10-15 as the release-identity story for 0.8.0 (D-076). The release notes text at `specs/260-the-0-8-0-release-has-one-declared-identity/artifacts/release-notes-0.8.0.md` was approved by the Operator on 2026-10-15 at 5:36 PM CT, at SHA-256 `2f723bd2111f6f2023a382245bd35fe2351ee3a62117c3bbf7580d7f45a5e194`. The story copies the approved bytes; it does not write or reword them. This story moves the repository's declared release identity from 0.7.0 to 0.8.0, the same way 254 did for 0.7.0. It does not tag, publish, or promote `main`; those remain separate Operator actions.

## User Scenarios & Testing

### User Story 1 - Every release surface says 0.8.0 (Priority: P1)

As an Operator cutting 0.8.0, the package, the CLI, the notes, the onboarding pages and the release workflow all name the same version, so tagging `v0.8.0` publishes exactly what was reviewed.

**Independent Test**: Build the wheel and sdist from the story head and read their metadata. Install the wheel into a clean environment and run `ergane --version`. Compare `docs/releases/0.8.0.md` byte for byte with the approved notes artifact. Run `tests/test_release_identity.py`, `tests/test_release_notes.py`, `tests/test_release_path.py` and `tests/test_087_us3_skills_status.py`.

**Acceptance Scenarios**:

1. **Given** the story head, **When** the wheel and sdist are built and the wheel is installed into a clean environment, **Then** both artifacts declare version 0.8.0 and `ergane --version` prints `ergane 0.8.0 (`.
2. **Given** the approved notes artifact, **When** `docs/releases/0.8.0.md` is read, **Then** it is byte-identical to `specs/260-the-0-8-0-release-has-one-declared-identity/artifacts/release-notes-0.8.0.md`, and `docs/releases/README.md` indexes v0.8.0 above v0.7.0. `docs/releases/0.7.0.md` and `docs/releases/0.6.0.md` are unchanged.
3. **Given** the onboarding pages (`README.md`, `docs/getting-started.md`, `docs/cli/README.md`, `docs/onramp.html`), **When** they are read, **Then** each current-release statement names 0.8.0. The Docker/container support boundary is stated for 0.8.0, the canonical notes link points at `docs/releases/0.8.0.md`, and the historical v0.5.0 record stays labelled as history.
4. **Given** `.github/workflows/release.yml`, **When** the GitHub release job is read, **Then** it publishes `--notes-file docs/releases/0.8.0.md`, and the release path's existing package-only and rehearsal controls still pass.

## Functional Requirements

- **FR-001**: `pyproject.toml` and `uv.lock` MUST declare `ergane-cli` 0.8.0. The release-identity tests MUST move their target boundary to 0.8.0 and keep every existing metadata, artifact and installed-version check. The skills-status mismatch fixture that claims a future package version MUST claim one above 0.8.0.
- **FR-002**: `docs/releases/0.8.0.md` MUST be a byte-identical copy of the approved notes artifact, and the release index MUST list it. The 0.7.0 and 0.6.0 notes MUST NOT change.
- **FR-003**: The README, getting-started, CLI README and onramp current-release statements MUST name 0.8.0, including the Docker/container support boundary.
- **FR-004**: The release workflow MUST publish the 0.8.0 notes file. No other workflow step, trigger or publication target changes.
- **FR-005**: The public-bytes guard in `tests/test_release_notes.py` MUST keep refusing private paths, credential-like prefixes and unsupported container claims, now for 0.8.0.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
```

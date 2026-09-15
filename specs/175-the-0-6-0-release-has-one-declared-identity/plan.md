# Implementation Plan: the 0.6.0 release has one declared identity

## Landed baseline and reuse

- `pyproject.toml:3` is the release source and currently reads 0.5.0;
  `uv.lock:42` repeats generated editable-root metadata and must be
  regenerated. The Changelog URL currently points at the decision log.
- `factory/cli/main.py:132` delegates package identity to `cli_version`; do
  not create a second version reader.
- `factory/cli/skills.py:_source_version` owns installed skill version
  provenance. Preserve current-filesystem and unavailable-version behavior.
- `.github/workflows/release.yml:21` is currently a Docker image preflight,
  and the package publisher at line 42 depends on it. The image publisher at
  line 100 and Compose release-asset publisher at line 168 are outside the
  revised 0.6.0 boundary and must be unreachable/removed from that release
  graph without weakening the PyPI tag/version gate.
- `tests/test_release_path.py:327` and
  `tests/test_release_path.py:760` own captured release safety and
  agent/ordinary-CI publication refusal. Extend their executable graph checks.
- `tests/test_distribution_install.py` owns outside-checkout artifact and
  installation proof.
- `tests/test_087_us3_skills_status.py:191` and line 260 copy 0.5.0 while
  meaning “current”; derive metadata. The schema-2 0.6.0 “newer than current”
  fixture must advance so its relationship remains true after the bump.
- `tests/test_engine_upgrade.py:246`,
  `tests/test_engine_identity.py:165` and
  `tests/test_087_us2_skills_install.py:243` use literal versions as real
  transition/arbitrary/invalid fixture data. Do not sweep them mechanically.
- `docs/cli/README.md:28` is a current version example. `README.md`,
  `docs/onramp.html` and historical transcripts contain both maintained
  commands and explicitly historical 0.5.0 observations.

These anchors resolve on observed buildout
`1421889c0e1bc31a6c9ccd76d6abf30301ec3a0a`. Re-resolve every path and symbol
against the dependency-complete dispatch base.

## Implementation

### US1 — Package identity and portable artifacts

Start with tests that distinguish a package-identity change from copied text.
Update `[project].version` to 0.6.0 and only generated root metadata that
records it. Keep runtime consumers on installed metadata. Where an assertion
means “current”, derive project or installed metadata; retain literal versions
only as labelled historical, mismatch or upgrade fixtures.

Build wheel and source distribution into disposable directories, inspect
filename and METADATA identity, and install the wheel with the checkout hidden.
Prove `ergane --version`, canonical skills and compatibility aliases from the
installed artifact. Package contents that happen to include container resources
are compatibility data, not evidence or a claim of supported Docker operation.

### US2 — Canonical notes and unchanged package onboarding

Create `docs/releases/README.md` and `docs/releases/0.6.0.md`, and point the
package Changelog metadata at the index. Generate the major-improvement summary
from the exact v0.5.0-to-candidate delta and link only maintained package,
operator, CLI and compatibility guidance.

State the support boundary without euphemism: 0.6.0 publishes no GHCR image or
Compose asset and does not qualify Docker/container operation. Deferred 178/179
own future container repair and lifecycle qualification. Preserve the README's
software-delivery overview and existing package command flow. Keep historical
0.5.0 records labelled; do not globally replace versions. Validate every
changed link/command and scan public bytes for private paths, credentials,
account identity and raw packet evidence.

### US3 — Package-only release graph

Keep the tag-only trigger, tag/version preflight, wheel/source build,
distribution validation and PyPI trusted-publisher boundary. Remove the Docker
preflight as a prerequisite and make every Docker/Buildx/QEMU/GHCR/cosign/image
and Compose-asset path absent from the 0.6.0 release graph.

After package publication succeeds, a narrow contents-write job may create the
tag-bound GitHub release from the committed canonical notes. It must verify the
pushed tag, refuse mismatching/non-tag inputs and never upload a Compose asset.
Captured tests parse permissions, needs, conditions, `uses` and executable
`run` fields; a plausible job name or comment is not proof of reachability.
Factory execution remains entirely non-publishing.

## Traps

1. **One source, many consumers.** Example strings do not change wheel metadata.
2. **Tests can pin the past accidentally.** Derive “current”; preserve real
   old/new, mismatch and upgrade fixtures.
3. **Removing the image job is not weakening package safety.** Tag/version
   refusal and artifact validation must still precede PyPI.
4. **No image means no Compose asset.** Publishing a file that names an absent
   0.6.0 image would recreate an unsupported public route.
5. **Source presence is not support.** Existing engine code or packaged
   container resources must not become a release claim.
6. **A tag rehearsal must not publish.** Capture every external child; do not
   dispatch either release workflow.
7. **The tag is spent once.** The factory does not create or push `v0.6.0`.
8. **Release notes are a claim surface.** Exclude private evidence, credentials,
   account identity, host paths and qualifications that did not happen.
9. **Preserve the holds.** This spec depends on landed continuations 180 and 181
   plus held 161; it does not ready, dispatch, authorize or qualify the private
   pilot.
10. **README is not the changelog.** Preserve the overview and onboarding flow;
    detailed delta prose belongs under `docs/releases/`.
11. **Each slice owns its evidence.** Do not let one story accumulate all
    version, docs and workflow changes near the 65,536-byte refusal.
12. **Candidate SHA follows landing.** Production code cannot predict its squash
    SHA; the operator records it during final qualification.

## Qualification

Each story runs its focused suites and the declared full gate independently.
After all three land, qualify the exact head by rebuilding wheel/source twice,
comparing metadata and contents, installing the wheel outside the checkout,
validating packaged skills, re-running README/onboarding/link checks, parsing
the release graph and exercising captured matching/mismatching tags. Confirm
there is no 0.6.0 image/Compose publication path and no tag or release exists.
Promotion, PyPI publication, GitHub release creation and public installed-wheel
verification occur only in the later operator release sequence.

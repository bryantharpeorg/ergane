---
state: landed
# Source-attested 2026-09-15: US1 84941a1c73621854f2fdeb81134bcd041c690409.
depends_on_landed:
  - 056-the-factory-ships-as-a-package
  - 185-a-required-ci-gate-has-release-headroom
fixes:
  - release/a-valid-wheel-is-reported-missing-when-grep-q-closes-the-pipe
---

# Feature Specification: a wheel content check consumes the whole listing

**Created**: 2026-09-13

## Why this repair exists

PR562 built a valid wheel in GitHub head CI, then failed the release-path dry
run with `VALIDATION-FAIL: personas.yaml missing from wheel`. The wheel build
itself succeeded. The same immutable candidate's exact release-path test passed
ten times under Python 3.12.3, and the candidate differs from its passing base
only in the spec-182 test module.

The validator runs `unzip -l "$WHEEL" | grep -q ...` under `set -o pipefail`.
Once `grep -q` sees the member it may close the pipe while `unzip` is still
writing. A 1,000-run probe against one wheel whose listing visibly contains
`factory/personas.yaml` produced ten executions where grep returned success and
unzip died on SIGPIPE. The negated pipeline therefore enters the missing-file
branch for a member that is present. The same unsafe check exists in the dry-run
mirror and both release workflows.

## User Scenarios & Testing

### User Story 1 - A present wheel member cannot be reported missing (Priority: P1)

As a release operator, I can validate a wheel with a long archive listing
without the member check turning a successful early match into a false release
failure.

**Independent Test**: Run the real dry-run release mirror with a controlled
listing producer that emits the exact member followed by more output than a
small pipe can retain. The validator must consume the complete listing, accept
the member, and stop before publication because no tag or credential exists.

**Acceptance Scenarios**:

1. **Given** a valid wheel listing containing the exact member
   `factory/personas.yaml` followed by enough trailing records to expose an
   early-closing consumer, **When** the dry-run release validator runs under
   `pipefail`, **Then** it completes validation successfully and reaches the
   existing no-publication stop.
2. **Given** an otherwise valid wheel listing that omits
   `factory/personas.yaml`, **When** the same validator runs, **Then** it exits
   nonzero with the existing named missing-member failure and never reaches a
   publish step.
3. **Given** the dry-run mirror, the production release workflow and the
   TestPyPI rehearsal workflow, **When** their wheel-member checks are reviewed,
   **Then** all three use exact member matching that consumes the listing to EOF
   and none uses an early-exit consumer whose SIGPIPE can become the membership
   result.
4. **Given** the repaired release checks, **When** the focused regression and
   the repository's declared full gate run, **Then** the existing wheel name,
   tag/version, credential and publish-boundary assertions remain active and
   green.

## Functional Requirements

- **FR-001**: A present exact archive member `factory/personas.yaml` MUST make
  the content check pass regardless of how much listing output follows it.
- **FR-002**: The content check MUST consume the producer's complete listing;
  it MUST NOT use `grep -q`, `head`, or another successful early-exit consumer
  in a `pipefail` pipeline whose upstream SIGPIPE changes the result.
- **FR-003**: An archive that omits the exact member MUST still fail closed with
  the existing `personas.yaml missing from wheel` diagnosis.
- **FR-004**: The dry-run mirror, `.github/workflows/release.yml`, and
  `.github/workflows/test-release.yml` MUST carry equivalent exact,
  full-consumption membership semantics.
- **FR-005**: A committed dynamic regression MUST exercise the real dry-run
  shell seam with a controlled valid listing whose matching member is followed
  by enough output to make the previous early-close pattern fail
  deterministically. A missing-member control MUST exercise the same seam.
- **FR-006**: Existing distribution-name validation, tag/version agreement,
  credential gates, operator-only triggers and no-publication behavior MUST
  remain unchanged.
- **FR-007**: The repair MUST NOT change package contents, project version,
  dependencies, Docker/container behavior, publication permissions or release
  outputs beyond preventing the false missing-member result.
- **FR-008**: Focused release-path tests and the repository's declared full
  test gate MUST pass without skips, retries or expected-failure waivers.

## Scope Boundaries

- This repair does not implement or modify the spec-182 command-token change.
- It authorizes no publication, tag creation, TestPyPI/PyPI/GHCR access,
  credential inspection, Docker action, worker deployment or routing change.
- It does not remove the container jobs from the current workflows; that
  already-approved package-only 0.6 boundary belongs to spec 175.
- It does not waive or rerun PR562's failed check to manufacture a green result.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008]
```

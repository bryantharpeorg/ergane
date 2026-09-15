---
state: landed
# Source-attested 2026-09-15: US1 87a22815013be5f7216fe23607844d5461ab6f7f;
# US2 1cfa637837e4aefb1cdb636f1a234c0501c04e0e.
depends_on_landed:
  - 184-a-declared-test-gate-has-release-headroom
fixes:
  - gates/the-local-gate-is-red-on-a-branch-github-ci-calls-green-so-neither-signal-can-be-trusted-alone
---

# Feature Specification: the local gate measures only its own residue

**Created**: 2026-09-13

## Why this repair exists

The exact landed spec-184 tree completed its full suite in 835.95 seconds under
the widened 1,800-second boundary, but the operator-host result was still red
for two unrelated shared-filesystem reasons. First, an empty stale
`/tmp/.git` directory made `ergane status <temporary-specs-root>` accept `/tmp`
as a repository solely because the marker existed, then fail all 30 status
tests when Git correctly refused it. Second, after that empty marker was
removed, the closing-step residue test rejected preserved qualification clones
created before the test because it scans every Ergane-named directory in the
host's shared temporary root.

Both mechanisms disappear inside clean factory and GitHub sandboxes, which is
why the same source can pass there while the independent local gate is red.
Deleting preserved evidence is not a repair. The local gate must distinguish a
real repository from a lookalike marker and must measure only residue created
by the operation under test.

## User Scenarios & Testing

### User Story 1 - A lookalike Git marker is not a repository (Priority: P1)

As an operator reading a specs corpus outside a repository, I receive the
existing attestation-only status view even when an ancestor contains an empty
or invalid `.git` marker, while real repositories and linked worktrees still
receive observed-landing evidence.

**Independent Test**: Create a controlled directory tree whose ancestor has an
empty `.git` directory but is not a Git repository, invoke the real status
readiness path over a corpus below it, and require exit code 0 with the named
attestation-only basis. Pair it with real-repository and linked-worktree
controls so rejecting an invalid marker cannot disable observed landing.

**Acceptance Scenarios**:

1. **Given** a specs corpus below an ancestor containing an empty `.git`
   directory that Git does not recognize, **When** status discovers the
   readiness basis, **Then** it treats that candidate as no repository and
   returns the attestation-only view without a traceback or command failure.
2. **Given** the same invalid marker beneath a higher valid repository,
   **When** discovery walks the ancestors, **Then** the valid repository is
   selected rather than the invalid nearer marker.
3. **Given** a normal checkout whose `.git` is a directory or a linked worktree
   whose `.git` is a file, **When** status discovers the repository, **Then**
   observed landing, the declared landing branch and the no-fetch evidence
   path remain available.
4. **Given** a valid repository whose branch or landing head cannot be read,
   **When** status renders readiness, **Then** it degrades conservatively and
   names the read failure rather than inventing observed landings.

### User Story 2 - A closing-step check measures only new residue (Priority: P1)

As a release operator on a shared host, I can run the exact full gate without
deleting older qualification clones: the closing-step test permits directories
that existed before its invocation and still fails if the invocation itself
leaves a new Ergane temporary directory containing a specs corpus.

**Independent Test**: Under a controlled temporary root, seed an unrelated
Ergane-named directory containing `specs/`, snapshot the candidate set, run the
real rebound closing-step seam, and require the pre-existing directory to be
ignored. In a negative control, inject one new surviving directory after the
snapshot and require the residue policy to fail naming that new path.

**Acceptance Scenarios**:

1. **Given** an Ergane-named temporary directory containing `specs/` that
   exists before the closing-step seam runs, **When** the residue assertion is
   evaluated, **Then** that directory does not fail the test and is neither
   modified nor deleted.
2. **Given** the closing-step seam leaves a new Ergane-named directory
   containing `specs/`, **When** the before/after residue assertion is
   evaluated, **Then** the test fails and identifies the new survivor.
3. **Given** one old survivor disappears while one new survivor appears,
   **When** the residue assertion compares identities, **Then** the new path is
   still detected; equal counts cannot mask it.
4. **Given** the repaired test, **When** it runs its existing install seam,
   **Then** the schedule, registration and registry-file non-mutation
   assertions remain active and unchanged.

## Functional Requirements

- **FR-001**: Repository discovery for status MUST NOT accept a `.git` path by
  existence alone; the selected ancestor MUST be a repository Git recognizes.
- **FR-002**: Discovery MUST continue past an invalid nearer marker so that a
  higher valid repository can still be selected.
- **FR-003**: The repair MUST preserve support for ordinary checkouts and
  linked worktrees whose `.git` marker is a file.
- **FR-004**: Status over a corpus with no valid containing repository MUST
  retain its current successful attestation-only rendering and MUST NOT fetch,
  write a runtime store or manufacture landing evidence.
- **FR-005**: A valid repository whose branch or head read fails MUST retain a
  conservative, visible degraded basis rather than aborting the whole status
  command or reporting an observed landing.
- **FR-006**: The closing-step residue assertion MUST compare the identities
  of relevant temporary paths before and after the operation and MUST fail only
  for new survivors attributable to that invocation.
- **FR-007**: The residue test MUST include a pre-existing-directory control, a
  new-survivor negative control and an equal-count replacement control.
- **FR-008**: The repair MUST NOT delete or alter pre-existing temporary
  directories, qualification clones, archives, evidence stores or user files
  to make the suite pass.
- **FR-009**: Existing assertions that the closing step creates no schedule,
  registration or registry change MUST remain active.
- **FR-010**: The implementation MUST NOT change agents, models, routes,
  credentials, attempt budgets, Docker scope, publication, merge-queue rules,
  the 1,800-second manifest deadline or any GitHub workflow.
- **FR-011**: Independent qualification MUST run the unchanged complete
  `uv run pytest -q` command on the shared operator host with preserved
  historical Ergane temp directories still present and require exit code 0.

## Scope Boundaries

- This repair is limited to status repository discovery and the closing-step
  test's own residue measurement. It does not introduce a general temp-file
  reaper or authorize cleanup of historical directories.
- It does not absorb the separate fixture leak recorded as
  `tests/mkdtemp-fixtures-leak-tmp-dirs-every-gate-run`.
- It does not weaken the closing-step invariant: a new surviving directory
  created by the exercised seam must remain a test failure.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-010]
US2:
  depends_on: []
  implements: [FR-006, FR-007, FR-008, FR-009, FR-010, FR-011]
```

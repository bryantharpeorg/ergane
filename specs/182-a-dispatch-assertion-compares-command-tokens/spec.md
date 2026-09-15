---
state: landed
# Source-attested 2026-09-15: US1 abdc03df27b4bae816c3b2520c55f7490a632182.
depends_on_landed:
  - 110-the-demo-dispatches-the-story-it-promised
  - 183-a-wheel-content-check-consumes-the-whole-listing
fixes:
  - gates/a-worktree-path-containing-ownership-is-mistaken-for-build-ship
---

# Feature Specification: a dispatch assertion compares command tokens

**Created**: 2026-09-13

## Why this repair exists

Spec 180 US1 reached its full deterministic gate with 6,698 passing tests and
one false failure in `test_probe_refusal_prints_stderr_and_a_remedy_and_dispatches_nothing`.
The test first proved that the CLI seam saw exactly one `install` invocation,
then separately joined every argument and searched the result for the substring
`ship`. The factory worktree path contains `subscription-ownership`; the four
characters at the end of `ownership` therefore looked like a dispatch even
though no `build ship` command ran.

The mechanism reproduces on both 180's unchanged base
`752cb595ec07120e4f61b2bcede4357e611dc61d` and candidate
`5cf28074efd9d90cd511f9c22cc1cc5a849c0dd4`: the exact test passes from a
neutral path and fails from a path containing `ownership`. This one-story
repair makes the assertion describe command structure rather than incidental
characters in an argument. It changes no demo or factory runtime behavior.

## User Scenarios & Testing

### User Story 1 - A path cannot impersonate a dispatch command (Priority: P1)

As a factory operator, I can build an epic whose worktree path contains the
letters `ship` without an unrelated demo refusal test claiming that the story
dispatched work.

**Independent Test**: Drive the real demo prepare-phase refusal seam with a
synthetic answers-file path containing `subscription-ownership`, record its
complete CLI argument vectors, and compare command tokens rather than joined
argument text.

**Acceptance Scenarios**:

1. **Given** a failed sandbox probe and an answers-file path containing
   `ownership`, **When** the demo prepare phase returns, **Then** the test proves
   the only CLI command was `install`, the status is nonzero, and no dispatch
   sentinel exists without mistaking path text for a command.
2. **Given** an invocation whose command tokens are exactly `build ship`,
   **When** the dispatch predicate is exercised, **Then** the negative control
   detects it even when no other argument contains the word `ship`.
3. **Given** an `install` invocation with an arbitrary argument containing
   `ship`, **When** the same predicate is exercised, **Then** it is not
   classified as `build ship`.
4. **Given** the repaired test on the normal repository gate, **When** the full
   suite runs, **Then** all existing probe stderr, remedy, sentinel and
   no-dispatch assertions remain active and green.

## Functional Requirements

- **FR-001**: The no-dispatch assertion MUST compare the CLI command tokens
  that identify `build ship`; it MUST NOT search arbitrary joined argument
  strings for a substring.
- **FR-002**: A committed regression MUST put `ownership` in an argument path
  and prove that the path alone cannot satisfy the dispatch predicate.
- **FR-003**: A committed negative control MUST prove that an actual
  `build ship` argument vector is detected.
- **FR-004**: The repaired refusal test MUST retain its nonzero status, emitted
  sandbox stderr, named remedy, exact `install` verb, and absence of both
  preparation and dispatch sentinels.
- **FR-005**: The implementation MUST remain test-only and MUST NOT alter demo
  preparation, dispatch, worktree, gate, worker, route or credential behavior.
- **FR-006**: The focused regression and the repository's declared full test
  gate MUST pass from the factory worktree.

## Scope Boundaries

- This repair does not implement or modify any spec 180 requirement.
- It does not waive a gate failure, skip a test, rename an epic or weaken the
  demo's refusal behavior.
- It authorizes no worker deployment, route/model change, account access,
  Docker action, publication or manual edit of 180's active worktree.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
```

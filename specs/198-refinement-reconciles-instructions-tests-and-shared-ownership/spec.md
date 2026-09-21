---
state: landed
# Attested landed 2026-09-21. US1 fa7d4b00d4dd (#610), US2
# c35071d534a2 (#616), and US3 6d93f381e907 (#617) were independently
# observed on ergane-buildout by ancestry and content. US2 and US3 passed their
# exact-head and merge-group checks, and stable patch identity ties each landed
# diff to its verified story head. US1's later recovery attempt was killed only
# after its earlier landing was proved; that recovery state does not supersede
# the immutable landing evidence.
---

# Coherent refinement and testing

## Outcome and scope

This implementation spec delivers **coherent refinement and testing** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 198). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - The builder receives one coherent testing brief (Priority: P1)

As an operator, I want the factory's actual assembled prompt to agree with the
story's focused development checks and complete handoff obligations, so agents
stop repeating expensive gates because two instructions disagree.

**Why this priority**: The current fixed prompt creates the conflict on every attempt.
**Independent Test**: Assemble representative real-format trios through
`build_attempt_prompt`; exercise the adapter-facing prompt path with a fake agent
and compare source/evidence sections without making a provider call.

**Acceptance Scenarios**:

1. **Given** a plan declaring focused development checks and complete handoff gates,
   **When** its attempt prompt is assembled, **Then** the fixed advice uses focused
   checks during editing, complete declared gates at handoff, and appropriate
   reruns after relevant changes/failures, without a conflicting universal
   full-suite-after-every-task directive; assembly tests capture this boundary.
2. **Given** the same assembled prompt, **When** its verification instructions are
   inspected, **Then** independent verification remains authoritative, required
   gates and judge evidence dependencies remain intact, and a builder's report of
   success cannot substitute for a verdict; negative fixtures retain these rules.
3. **Given** a story with an explicit checkpoint/commit contract or one without a
   special contract, **When** its prompt is assembled, **Then** it follows the
   declared contract or advises useful incremental checkpoints respectively,
   without forcing one commit per task or one commit per story; existing salvage
   and worktree lifecycle tests remain unchanged and pass.
4. **Given** retries, operator answers and standards resolution from the existing
   prompt fixtures, **When** the new advice is delivered through the actual assembly
   caller, **Then** each node still receives only its task slice and its unchanged
   source/answer/evidence content, with no duplicate skill loads or new provider
   calls introduced by assembly; focused integration evidence is committed.

### User Story 2 - Validation exposes missing refinement decisions honestly (Priority: P1)

As a refiner, I can declare a small structured review record inside the plan and
have the existing validator reject incomplete or inconsistent declarations before
an agent discovers them in a paid attempt. This is a completeness/reference check,
not an automated judgment that the intended behavior is correct.

**Why this priority**: A checklist hidden in prose cannot expose a missing owner or
an unresolved product decision consistently at the current validation boundary.
**Independent Test**: Run `validate_spec` and the CLI over temporary opted-in trios,
including missing test references, unresolved questions and unordered shared writes.

**Acceptance Scenarios**:

1. **Given** one valid version-1 refinement record covering every graph story,
   **When** `validate_spec` and `ergane spec validate --json` run against an explicit
   local target, **Then** they report the same checked record and reference findings
   through the existing report channels, without running declared commands, making
   network calls or changing target/spec files; temporary-tree hashes prove purity.
2. **Given** malformed/duplicate/unsupported records, missing or extra story keys,
   unresolved questions, incomplete replacement decisions, unsafe reference paths,
   or nonexistent references marked existing, **When** validation runs, **Then** it
   refuses with the owning story/field and a stable reason while still reporting
   independent existing validation findings; negative fixtures name each refusal.
3. **Given** complete development/handoff/independent/release declarations and shared
   write paths, **When** the record is checked against the derived graph, **Then**
   handoff and independent verification cannot be replaced with development subsets,
   and multiple writers require merge order or an explicit justified concurrency
   disposition; reuse existing graph/contention semantics and expose any unresolved
   cross-spec writer rather than treating a pass-edge as code availability.
4. **Given** a legacy trio with no refinement-record section, an opted-in record
   with a missing target, or a structurally complete but semantically contradictory
   fixture, **When** validation runs, **Then** absence is reported as not checked
   without changing legacy eligibility, target-dependent checks remain explicitly
   unavailable, and the report never claims semantic approval from record completeness.

5. **Given** an invalid opted-in record, including one edited after a previous
   successful validation, **When** direct-build or roadmap dispatch preflight runs,
   **Then** the same record checker refuses before an attempt starts, without
   treating the refusal as a provider outage; fake-start boundary tests prove that
   neither dispatch path bypasses the record and that legacy absence still proceeds.

### User Story 3 - Installed clients receive the same refinement contract (Priority: P1)

As an operator using either supported client, I can invoke Ergane's packaged
refinement guidance and obtain a source-indexed compatibility review without
reconstructing the procedure or importing conflicting global skill rules.

**Why this priority**: Repository-only templates do not reach an installed client.
**Independent Test**: Build wheel and sdist, rebuild the wheel from the sdist, install
into temporary operator roots through the existing installer, and exercise the
packaged fixtures with the real validator. Client behavior is qualified separately
in the release trial; archive presence alone does not prove an agent followed it.

**Acceptance Scenarios**:

1. **Given** canonical `refine-spec` skill source and its review-record reference,
   **When** source, wheel, sdist and sdist-rebuilt wheel are compared and installed
   into temporary operator roots, **Then** both supported client entry points resolve
   to the same complete payload and existing user-owned collisions are preserved;
   archive/install tests exercise the real packaging and installer boundaries.
2. **Given** packaged fixtures for an accepted behavior change, an unresolved product
   conflict and a stale test reference, **When** the examples prescribed by the skill
   are checked through the real validator, **Then** accepted replacement assertions
   cite their decision and preserved behavior, unresolved intent remains blocked,
   and stale references refuse; committed examples contain exact observed reports,
   not a claim that a language model performed the review.
3. **Given** two proposed stories writing one immutable decision log and another
   pair writing unrelated files, **When** the packaged ownership procedure and
   fixtures derive their graphs using actual task text, **Then** the first has
   explicit merge/integration ownership and preserved old entries while the second
   keeps available parallelism; cross-spec writers are called out for release-level
   ordering and are not silently waived by an intra-epic check.
4. **Given** the installed refinement instructions and capability examples,
   **When** their declared workflow is inspected and its commands are exercised
   against temporary fixtures, **Then** it reads current spec/test/decision evidence,
   distinguishes factual answers from product choices, keeps declared/available/
   executed capabilities distinct, uses one read per unchanged skill version within
   its working context, and ends with a review record plus validator report;
   it grants no implementation, readiness transition, escalation answer or dispatch.

## Functional Requirements

- **FR-001**: The actual builder prompt MUST advise focused development checks, complete declared handoff gates and reruns after relevant changes/failures without mandatory full gates after every task.
- **FR-002**: Independent verification, required merge-group checks, judge evidence ordering, test-first obligations and acceptance strength MUST remain unchanged.
- **FR-003**: Checkpoint advice MUST respect the declared story contract and preserve useful work without a universal per-task or per-story commit count.
- **FR-004**: Prompt delivery MUST preserve the existing story/task/source/answer/evidence boundaries and introduce no model calls or skill-loading loop.
- **FR-005**: An optional version-1 refinement record in plan.md MUST be checked through the existing validation composition and shared dispatch preflight; legacy absence MUST be explicitly not checked and MUST NOT become a new refusal.
- **FR-006**: Opted-in records MUST cover every declared story and name affected tests, dispositions, preserved/replacement assertions, decision sources, check boundaries, write ownership and unresolved questions using the plan's closed format.
- **FR-007**: Validation MUST refuse invalid structure, unsafe or unavailable existing references, unresolved questions, weakened handoff/independent declarations and unowned shared writes, while preserving every existing report channel and useful independent finding.
- **FR-008**: Record validation MUST be read-only, execute no declared commands, perform no network access and distinguish structural/reference coverage from semantic correctness or observed client execution.
- **FR-009**: One canonical refine-spec skill and all its references/fixtures MUST travel through the existing source, wheel, sdist, installer and supported client entry points with ownership/collision protections intact.
- **FR-010**: Refinement guidance MUST reconcile current behavior/test expectations, accepted decision sources, preserved quality, factual answers, unresolved product choices and declared/available/executed capability evidence before calling a review complete.
- **FR-011**: Shared-file refinement MUST reuse actual derived merge edges, name integration ownership for append-only decisions, preserve landed entries and expose cross-spec conflicts without adding another scheduler or contention engine.
- **FR-012**: Guidance MUST separate development, handoff, independent verification and release qualification, preserve all applicable selector/renderer/lifecycle checks, and avoid repeated unchanged skill reads where the client supports reuse.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
  - FR-003
  - FR-004
US2:
  depends_on: []
  implements:
  - FR-005
  - FR-006
  - FR-007
  - FR-008
US3:
  depends_on: []
  depends_on_merged:
  - US2
  implements:
  - FR-009
  - FR-010
  - FR-011
  - FR-012
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.

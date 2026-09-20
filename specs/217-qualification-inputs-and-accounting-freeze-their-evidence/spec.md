---
state: ready
depends_on_landed:
- 201-runtime-bindings-and-readiness-evidence-are-reusable
---

# Qualification evidence and accounting

## Outcome and scope

This implementation spec delivers **qualification evidence and accounting** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 199). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - A frozen comparison preserves identity, units and missing evidence (Priority: P1)

As an operator, I can trust what a comparison counted and see what it could not
establish instead of mistaking partial accounting for a savings claim.

**Independent Test**: Temporary source stores and frozen synthetic packets with
known totals cover resets, duplicates, overlaps, missing data and identity collisions.

**Acceptance Scenarios**:

1. **Given** selected source windows and a predeclared cohort, **When** evidence
   is imported, **Then** exact target/run/invocation/source identities, revisions,
   routes, cutoff and coverage remain attributable; changed inputs create a new
   packet, not an overwritten comparison.
2. **Given** cumulative counters, resets, cached input, reasoning and overlapping
   phases, **When** metrics are calculated, **Then** increments and interval
   unions are correct, cache/reasoning are not added twice and accumulated worker
   time remains distinct from elapsed wall time.
3. **Given** duplicate or conflicting copies, incomplete usage or zero completed
   outcomes, **When** totals are reported, **Then** duplicates count once,
   conflicts remain visible, unknown is not zero and undefined rates/costs are
   not fabricated; subscriptions are not treated as per-token API invoices.
4. **Given** absent/legacy stores or large source files, **When** the reader
   runs, **Then** it reads without schema creation/migration, uses bounded pages
   and names gaps/limits without claiming complete coverage or exposing secrets.

## Functional Requirements

- **FR-001**: Comparisons MUST freeze exact source/cohort/candidate identity and keep successor results distinct.
- **FR-002**: Accounting MUST preserve units, deduplicate identities, handle resets/overlap and retain unknown/conflicting evidence.
- **FR-003**: All evidence reads MUST be bounded and non-migrating with secret/hidden-reasoning exclusion.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
  - FR-003
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.

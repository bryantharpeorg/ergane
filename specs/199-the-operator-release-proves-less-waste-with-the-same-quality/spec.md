---
state: ready
depends_on_landed:
- 216-review-controls-and-activation-preserve-retained-holds
- 217-qualification-inputs-and-accounting-freeze-their-evidence
---

# Combined qualification and pilot evaluation

## Outcome and scope

This implementation spec delivers **combined qualification and pilot evaluation** within the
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

### User Story 2 - Known failure cases are proved through actual release boundaries (Priority: P1)

As an operator, a passing scenario packet means the real workflow/client boundary
was exercised, including its negative control, rather than a helper agreeing
with its own implementation.

**Independent Test**: Run repository integration tests against fake providers,
disposable processes/stores and Temporal time-skipping, then independently read
their exact candidate-bound result packet.

**Acceptance Scenarios**:

1. **Given** the fixed covered-case catalogue, **When** the offline qualification
   suite runs, **Then** every required case names its actual owning caller,
   exercised version, expected behavior, negative control and retained result;
   a missing/skipped/unsupported required case prevents a passing packet.
2. **Given** quiet waits, confirmed loops and incomplete telemetry, **When**
   supported consumers replay the incident shapes, **Then** unchanged waits
   cause no repeated model/notification work, qualified loops are detected and
   uncertainty never becomes silence-only termination; synthetic fixtures are
   labelled separately from historical source reproductions.
3. **Given** mixed holds, stop/deadline/resume, provider recovery and duplicate
   replies, **When** cross-feature races are exercised, **Then** only current
   authority acts once, each hold keeps its own release condition, preserved work
   and counts survive, and unrelated eligible work proceeds.
4. **Given** a deliberately broken detector, review approval, action fence or
   quality control, **When** the packet is evaluated, **Then** the corresponding
   negative control fails the qualification result rather than being hidden by
   lower token use or successful unrelated stories.

### User Story 3 - Pilot and client evidence determines an honest go or hold result (Priority: P1)

As an operator, I can see whether the exact release candidate satisfied the
agreed operator outcome and required quality, with limitations kept visible.

**Independent Test**: Pure evaluation of complete, held, conflicted and tampered
qualification packets covers each gate and both official-client capability matrices.

**Acceptance Scenarios**:

1. **Given** a frozen selection of 6–10 stories, **When** pilot evidence is
   evaluated, **Then** all selected work and every observed intervention remains
   in the denominator/history; any repeated covered avoidable intervention or
   unclassified material interruption holds qualification.
2. **Given** a required memory/review/recovery decision or an unexpected product
   question, **When** it is classified against the frozen rubric, **Then** it is
   counted separately from avoidable intervention and checked for required
   timing/evidence; disappearing or delaying it cannot improve the verdict.
3. **Given** real supported-client and host qualification evidence, **When** the
   release candidate is evaluated, **Then** actual launch/reconnect/owned stop,
   context scope, subscription route and page reply/control behavior are proven
   for the declared versions; help output, synthetic protocols or another
   candidate's PASS cannot substitute.
4. **Given** missing independent approval, failed required checks, missing human
   acceptance where applicable, lost work or an escaped defect, **When** the
   packet is evaluated, **Then** it is held with the exact reason despite favorable
   savings; complete matching evidence yields a qualification PASS without
   executing a release action.

### User Story 4 - One installed command renders a reviewable immutable packet (Priority: P1)

As an operator, I can read or share the same evidence-based qualification result
without a live dashboard, a running model or access to the source checkout.

**Independent Test**: Invoke the installed CLI outside the checkout on disposable
artifacts, including collisions, interrupted writes and malicious report text.

**Acceptance Scenarios**:

1. **Given** explicit frozen packet inputs, **When** the report command runs,
   **Then** JSON and readable Markdown agree on verdict, reasons, identities,
   coverage, counters and required evidence; no live dispatch or external
   provider/notification call occurs.
2. **Given** an existing output, changed evidence or an interrupted write,
   **When** publication to the local artifact directory is requested, **Then**
   exact duplicate content is idempotent, conflicting overwrite refuses and
   partial output cannot appear as a complete qualification packet.
3. **Given** malformed/oversized inputs, path escape or untrusted content,
   **When** the command parses/renders it, **Then** it refuses unsafe references
   or escapes content without executing embedded instructions/commands, exposing
   secrets or weakening a required gate.
4. **Given** a built wheel and rebuilt sdist in temporary installations,
   **When** help and report fixtures are invoked, **Then** the command and
   packaged schema/rubric resources resolve without source-tree imports and
   correctly distinguish evidence PASS from permission to release.

## Functional Requirements

- **FR-004**: The fixed covered-case matrix MUST exercise actual owners and negative controls, with missing required proof held.
- **FR-005**: Cross-feature qualification MUST preserve independent holds, exact authority, work and quality despite favorable metrics.
- **FR-006**: Pilot evaluation MUST enforce D39 on the complete preselected 6–10-story cohort and frozen classification.
- **FR-007**: Client and release qualification MUST bind actual capability and quality evidence to the exact candidate.
- **FR-008**: The installed report command MUST emit consistent immutable local artifacts without live effects or invented authority.
- **FR-009**: Report input/output and packaged resources MUST enforce declared bounds, path safety and honest completeness.

## Work Graph

```yaml
US2:
  depends_on: []
  implements:
  - FR-004
  - FR-005
US3:
  depends_on: []
  depends_on_merged:
  - US2
  implements:
  - FR-006
  - FR-007
US4:
  depends_on: []
  depends_on_merged:
  - US3
  implements:
  - FR-008
  - FR-009
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
